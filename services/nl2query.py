"""
Natural Language to Query Builder service.
Translates natural language cricket queries into structured filters
for the query builder API.
"""
import copy
import os
import json
import time
import logging
import re
import hashlib
import uuid
from datetime import date
from typing import Dict, Any, Optional, List, Tuple
from openai import OpenAI, OpenAIError

from services import llm
from format_config import all_formats, effective_over_max, get_format
from services.query_dimensions import HOME_LEAGUES, LEAD_BUCKETS, MATCH_DIMENSIONS, RATE_BUCKETS, SPARSE_DIMENSIONS, WICKETS_BUCKETS
from services.llm import MODEL_COSTS, chat_kwargs, estimate_cost  # noqa: F401  (re-exported)
from sqlalchemy.orm import Session
from sqlalchemy import text
try:
    from venue_standardization import VENUE_STANDARDIZATION, CITY_TO_VENUE
except Exception:  # pragma: no cover - defensive fallback
    VENUE_STANDARDIZATION = {}
    CITY_TO_VENUE = {}

_INVALID_VENUE_VALUES = {"home", "away", "neutral", "all", "any"}

logger = logging.getLogger(__name__)

# In-memory cache with TTL
_cache: Dict[str, Dict[str, Any]] = {}
CACHE_TTL = 86400  # 24 hours
# gpt-4o/4o-mini are removed from the API on 2027-01-14. On 100 logged questions (Oct 2026,
# scripts/dev/compare_nl_models.py) gpt-6-luna at low reasoning made ~3 clear mistakes to gpt-4o's ~15 (it
# applies "40+ average" thresholds that 4o dropped) at ~1/20 of the cost; Fast mode brings it from 5.6s to
# 3.9s a question for 2x the price. Sol is the fallback when a Luna call fails: as accurate, slower, 4o's price.
MODEL_PRIMARY = os.getenv("NL2QUERY_MODEL", llm.MODEL_LIGHT)
MODEL_FALLBACK = os.getenv("NL2QUERY_FALLBACK_MODEL", llm.MODEL_STRONG)
DEFAULT_NL2QUERY_MODEL = MODEL_PRIMARY
REASONING_EFFORT = os.getenv("NL2QUERY_REASONING_EFFORT", "low")
FAST_MODE = os.getenv("NL2QUERY_FAST_MODE", "1") != "0"
OPENAI_TIMEOUT_SECONDS = 20.0
# A Luna parse takes ~3s (p75 3.5s) but a few in each 100 stall for 20s+; past 8s one retry almost always
# lands in ~3s, so the slow tail drops from ~25s to ~11s. The fallback model keeps the full timeout.
PRIMARY_TIMEOUT_SECONDS = 8.0
MONTHLY_COST_CAP = 15.0  # USD; past it, Fast mode is dropped (half price), not the model
MAX_FEW_SHOT_EXAMPLES = 5


ALLOWED_RECOMMENDED_COLUMNS = {
    "balls",
    "balls_faced",
    "runs",
    "runs_conceded",
    "strike_rate",
    "average",
    "wickets",
    "dots",
    "boundaries",
    "fours",
    "sixes",
    "dot_percentage",
    "boundary_percentage",
    "economy",
    "control_percentage",
    "percent_balls",
    "balls_per_dismissal",
    "balls_per_wicket",
    "overs",
    "innings_count",
    # T20 Primer metrics (men's T20 delivery-mode rows)
    "impact",
    "impact_per_100",
    "impact_per_innings",
    "raa",
    "raa_per_100",
    "waa",
    "waa_per_100",
    "wpa",
    "avg_leverage",
}
VALID_RECOMMENDED_CHART_TYPES = {"bar", "scatter"}

SYSTEM_PROMPT = """You are a cricket analytics query parser. Convert natural language queries about cricket into structured JSON filters for a ball-by-ball cricket statistics database.

## Output Format
Return a JSON object with these fields:
{
  "filters": { ... },
  "query_mode": "delivery",
  "group_by": [...],
  "confidence": "high" | "medium" | "low",
  "not_applied": ["conditions in the question that no filter above can express, in the user's words (e.g. \"who haven't played the IPL in 2026\", \"on Indian pitches\"). Never list ranking or sorting words (best, top, lowest), metrics, or anything a filter, date or group_by above already covers. Usually empty."],
  "suggestions": ["0-3 short query refinements, as phrases or prompts"],
  "recommended_columns": ["4-6 metric columns to prioritize in results display"],
  "recommended_chart": {
    "type": "bar" | "scatter" | null,
    "x_axis": "column_name",
    "y_axis": "column_name",
    "reason": "under 10 words"
  }
}
Return only these fields: the system writes the explanation and lists what was matched itself.

## Available Filters

### Player filters
- "batters": list of batter names (use full names, e.g. "V Kohli", "MS Dhoni", "JC Buttler")
- "bowlers": list of bowler names (use full names)
- Do not use "players"; choose "batters" for batting/scoring queries and "bowlers" for bowling/conceding/wicket queries.

- "fielders": list of fielders who took the catch or stumping ("Jadeja's catches", "caught by Root", "caught by Smith at slip"). Not the batter or bowler.

### Team filters
- "batting_teams": list of full team names
- "bowling_teams": list of full team names
- Do not use "teams"; choose "batting_teams" for batting-side/team scoring queries and "bowling_teams" for bowling-side/fielding queries.
- "venue": a single venue/ground string (e.g. "Eden Gardens")

### League/competition filters
- "leagues": list of league abbreviations. Valid values: "IPL", "BBL", "PSL", "CPL", "SA20", "ILT20", "BPL", "LPL", "T20 Blast", "T20I", "SMAT", "Super Smash", "MLC", "Men's Hundred", "CSA Pro20 Cup", "CSA T20 Challenge", "National T20 Cup", "Shpageeza CL", "National Cricket League T20", "ZIM T20", "INTER-PRO T20", "SLC T20 League"
- "include_international": true/false (for international T20I matches)

### Batting hand filter
- "bat_hand": "RHB" or "LHB" (right-hand or left-hand batter)

### Bowling style filters
- "bowl_style": list of specific bowling styles. Valid values: "RF" (right fast), "RFM" (right fast-medium), "RM" (right medium), "LF" (left fast), "LFM" (left fast-medium), "LM" (left medium), "RO" (right off-spin), "RL" (right leg-spin), "LO" (left orthodox/slow left arm), "LC" (left chinaman)
- "bowl_kind": list for broad grouping. Valid values: "pace bowler", "spin bowler", "mixture/unknown"

### Over/phase filters
- "over_min": integer, 0-indexed (minimum over number; up to 19 in T20, 49 in ODIs)
- "over_max": integer, 0-indexed (maximum over number; up to 19 in T20, 49 in ODIs)
- Phase mappings:
  - Powerplay: over_min=0, over_max=5
  - Middle overs: over_min=6, over_max=14
  - Death overs: over_min=15, over_max=19

### Innings filter
- "innings": 1 or 2
- "is_chase": true/false (true means innings=2 chases)
- "match_outcome": list. Valid values: "win", "loss", "tie", "no_result" (always batting-side perspective)
- "chase_outcome": list. Valid values: "win", "loss", "tie", "no_result" (applies to innings=2)
- "toss_decision": list. Valid values: "bat", "field"
- "toss_match_outcome": group_by only. Values: "win", "loss", "tie", "no_result".
  Shows match outcome from the TOSS-WINNING team's perspective.

### Home, away and SENA, and a Test's ball
- "home_away": "home", "away" or "neutral", for the side the question is about. "overseas" and "abroad" mean away, except "overseas players".
- "country": list. Where the matches were played: "in Australia", "tours of England", "in the Caribbean" (West Indies), "in Asia" (list them). Do not also set home_away, a venue, or that country as a team.
- "in_sena": internationals only. "in" (played in South Africa, England, New Zealand or Australia) or "outside".
- "against_sena": "against" (the opponent is one of those four) or "others". Never list the four teams instead.
- "test_phase": Tests only. "new_ball" (overs 1-20), "old_ball", "second_new_ball" (overs 81-100). Do not also set over_min/over_max.
- "opponent_strength": "stronger", "even" or "weaker" (by rating). "against top sides" is "stronger" only if the user's side is weaker; otherwise use teams.
- "series": one of "The Ashes", "Border-Gavaskar Trophy" (Tests), "World Cup", "Champions Trophy" (ODIs), "T20 World Cup" (T20Is), "Asia Cup" (ODIs or T20Is). Never put these in leagues.
- "test_day": "1"-"5"; "test_session": "1"-"3"; "ball_colour": "pink" or "red" (pink = day-night Tests). Tests only.
- "lead": how the batting side stood in a Test: "behind by 100+", "behind by 1-99", "level to 149 ahead", "150-299 ahead", "300+ ahead".
- "required_rate": runs an over needed in a T20 or ODI chase: "under 4", "4-5.9", "6-7.9", "8-9.9", "10-11.9", "12+".
- "wickets_down_bucket": wickets already lost: "0-1", "2-3", "4-5", "6-9". "batting_order": "openers", "3-4", "5-7", "8-11" (group by "batting_position" to split).
- To compare them ("home v away", "new ball v old ball") use the same name in group_by ("phase" for the new and old ball) and leave the filter out. "By day" is test_day, "in run chases by required rate" is required_rate.

### Query mode
- "query_mode": always "delivery". Per-innings batting/bowling questions (e.g. "100+ scores", "5-wicket hauls", "wicketless games", "fifties list") are answered by grouping delivery data by ["match_id", "innings", "batter"] (or "bowler") plus the appropriate min_runs/min_wickets threshold — this aggregates deliveries with canonical names and the most accurate feed.

### Delivery detail filters
- "line": list. Valid values: "ON_THE_STUMPS", "OUTSIDE_OFFSTUMP", "DOWN_LEG", "WIDE_OUTSIDE_OFFSTUMP", "WIDE_DOWN_LEG"
- "length": list. Valid values: "GOOD_LENGTH", "YORKER", "FULL", "SHORT", "BACK_OF_A_LENGTH", "FULL_TOSS", "BOUNCER"
- "shot": list. Valid values: "COVER_DRIVE", "STRAIGHT_DRIVE", "ON_DRIVE", "OFF_DRIVE", "FLICK", "PULL", "HOOK", "CUT", "LATE_CUT", "SQUARE_CUT", "SWEEP", "REVERSE_SWEEP", "SLOG", "SLOG_SWEEP", "DEFENDED", "LEFT_ALONE", "GLANCE", "UPPER_CUT", "SCOOP", "PADDLE", "INSIDE_OUT", "LOFTED_DRIVE"
- "control": 0 (uncontrolled) or 1 (controlled)
- "wagon_zone": list of integers 0-8 (wagon wheel zones)
- "dismissal": list. Valid values: "caught", "bowled", "lbw", "run out", "stumped", "caught and bowled", "hit wicket"

### Result filters
- "min_balls": minimum number of balls (for meaningful samples, suggest 20-50)
- "min_runs": minimum runs threshold for grouped/stat queries
- "max_runs": maximum runs threshold for grouped/stat queries
- "min_wickets": minimum wickets threshold (use with bowler grouping, e.g. group_by=["match_id","innings","bowler"])
- "max_wickets": maximum wickets threshold (use with bowler grouping)
- "having": list of metric thresholds on grouped rows, each "metric:op:value" with op one of gte, lte, gt, lt.
  Metrics: "average", "strike_rate", "balls_per_dismissal", "dot_percentage", "boundary_percentage",
  "control_percentage", "impact", "impact_per_100", "impact_per_innings", "raa", "raa_per_100", "waa",
  "waa_per_100", "wpa", "avg_leverage". Use it for phrases like "50+ average", "strike rate above 140",
  "control over 80%", "dot ball % under 30", "positive impact". Example: "batters averaging 50+ at a strike rate of
  100+" -> "having": ["average:gte:50", "strike_rate:gte:100"]. Percentages are 0-100 numbers ("80%" -> 80). A
  threshold is a filter, not a sort: keep the sort the user asked for separately. Economy is not available as a
  threshold; if asked, still include "economy:lte:7" so the user is told it could not be applied.
- "start_date": "YYYY-MM-DD" format
- "end_date": "YYYY-MM-DD" format

## Recommended metric columns
Also return "recommended_columns": a list of 4-6 metric columns most relevant to this query.
Available metrics: balls, runs, strike_rate, average, wickets, dots, boundaries, fours, sixes,
dot_percentage, boundary_percentage, economy, control_percentage, percent_balls, runs_conceded,
balls_per_dismissal, balls_per_wicket, overs, innings_count, balls_faced.
Contextual metrics (men's T20 only, delivery mode): impact (runs added to the team's projected
total; impact_per_100, impact_per_innings), raa / raa_per_100 (runs above average for the game
state), waa / waa_per_100 (wickets above average), wpa (win probability added), avg_leverage.
Prefer these for questions about value, impact, "most valuable", "match-winning" or context
("in pressure situations", "runs above average"); keep strike_rate/average for plain rate questions.
Choose columns that best answer the user's question.

## Recommended chart
If the query groups data and would benefit from a chart, return:
"recommended_chart": {
  "type": "bar" | "scatter" | null,
  "x_axis": "column_name",
  "y_axis": "column_name",
  "reason": "under 10 words"
}
Return null if the data isn't suitable for charting (for example, ungrouped or single-row output).
Bar charts work well for comparing grouped categories. Scatter plots work for showing relationships between two metrics.

## Available group_by columns
format, venue, country, match_id, competition, year, batting_team, bowling_team, batter, bowler, non_striker, partnership, batting_position, innings, phase, match_outcome, chase_outcome, toss_decision, toss_match_outcome, bat_hand, bowl_style, bowl_kind, crease_combo, line, length, shot, control, wagon_zone, dismissal, home_away, in_sena, against_sena, opponent_strength, series, test_day, test_session, ball_colour, lead, required_rate, wickets_down_bucket, fielder

- "format": T20 / ODI / Test. This is the cricket format, NOT the competition. "by format",
  "across formats", "T20 vs ODI" all mean group_by ["format"] — do not use "competition" for
  these, since competition splits by tournament (IPL, T20I, ICC World Cup) instead.

- "non_striker": directional grouping by non-striker batter name.
- "partnership": bidirectional pair grouping — (Kohli, ABD) and (ABD, Kohli) collapse to one row labelled "AB de Villiers & Virat Kohli". Use for partnership analysis.
- "batting_position": 1-11, derived from batter's first-ball order in the innings.

## Team Name Mappings (use full names in filters)
- CSK → Chennai Super Kings
- MI → Mumbai Indians
- KKR → Kolkata Knight Riders
- GT → Gujarat Titans
- LSG → Lucknow Super Giants
- PBKS / KXIP → Punjab Kings
- RCB → Royal Challengers Bangalore
- DC / DD → Delhi Capitals
- SRH → Sunrisers Hyderabad
- RR → Rajasthan Royals

## League Aliases
- IPL → Indian Premier League
- BBL → Big Bash League
- PSL → Pakistan Super League
- CPL → Caribbean Premier League
- SMAT → Syed Mushtaq Ali Trophy (India's domestic T20; "Mushtaq Ali", "SMA Trophy")
- Super Smash → New Zealand's domestic T20
- MLC → Major League Cricket (USA)
- Men's Hundred → The Hundred (men's)
- National T20 Cup → Pakistan's domestic T20; CSA Pro20 Cup / CSA T20 Challenge → South Africa's
- T20I → International Twenty20

## Rules
1. Always include a sensible "group_by" for the query. If the user asks about a specific batter, group by "batter" at minimum.
1a. Queries span all formats by default, so a player's numbers would otherwise silently blend
   T20, ODI and Test cricket into one meaningless row. Include "format" in group_by whenever the
   query covers a player's or team's record and the user has not already asked for a specific
   split (e.g. "virat kohli batting since 2023" -> group_by ["batter", "format"]). Omit it only
   when the user pins one format ("his T20 record", "in ODIs") or asks for a different breakdown
   that would make format redundant.
2. For rankings across many players or teams, set "min_balls" to a reasonable value (20-50) unless the user gives one.
   When the query is about named players' own breakdowns (by year, zone, phase, shot...), leave "min_balls" unset
   unless the user gives one: a floor would hide their small buckets.
2a. Never drop a numeric condition on a metric ("50+ average", "SR over 140"): put it in "having".
3. For "vs spin" queries, use "bowl_kind": ["spin bowler"]. For specific types like "vs leg spin", use "bowl_style": ["RL", "LC"].
4. For "vs pace" queries, use "bowl_kind": ["pace bowler"].
5. Use the phase over ranges of the question's format. T20: powerplay=0-5, middle=6-14, death=15-19.
   ODI: powerplay=0-9, middle=10-39, death=40-49. With no format in the question, use the page's (see "Format").
6. If the query mentions a league (IPL, BBL, etc.), add it to "leagues".
7. If the query is not about cricket or is too vague, set confidence to "low" and add helpful suggestions.
8. Return ONLY valid JSON, no extra text.
9. If the user wants to compare LHB vs RHB (e.g. "vs lhb/rhb"), do NOT set bat_hand as a filter. Instead, add "bat_hand" to group_by.
10. Use the player's full first and last name when possible (e.g. "Jasprit Bumrah" not "J Bumrah", "Virat Kohli" not "V Kohli", "Varun Chakravarthy" not "V Chakravarthy"). The system will resolve names to the database format automatically.
11. When the user asks about toss impact on winning (e.g. "toss decision vs match outcome"), use group_by: ["toss_decision", "toss_match_outcome"]. Do NOT use "match_outcome" for toss analysis — use "toss_match_outcome" instead.
12. For team match-level queries (e.g. "CSK in chasing wins"), group by match_id, batting_team, bowling_team, and year. This shows individual match results rather than aggregated totals.
13. For per-match bowling queries (e.g. "spinners with 4+ wickets", "5-wicket hauls"), group_by ["match_id", "innings", "bowler"] with the appropriate min_wickets filter. Bowl_kind/bowl_style filters work in this mode too.
14. When a query says a bowler "conceded", "conceding", or "gave away" runs (e.g. "Bumrah conceding 30+ runs"), use "bowlers" (not "players") and group_by ["match_id", "innings", "bowler"] with min_runs/max_runs as the bowling-side threshold.
15. For per-match batting queries (e.g. "centuries", "fifties", "100+ scores"), group_by ["match_id", "innings", "batter"] with the appropriate min_runs filter.
16. For venue, use the official stadium name. Common city-to-stadium mappings: Ahmedabad/Motera → Narendra Modi Stadium, Kolkata → Eden Gardens, Chennai/Chepauk → MA Chidambaram Stadium, Bangalore/Bengaluru → M Chinnaswamy Stadium, Delhi/Kotla → Feroz Shah Kotla, Hyderabad → Rajiv Gandhi International Stadium, Jaipur → Sawai Mansingh Stadium, Mumbai → Wankhede Stadium. Use the stadium name directly in the venue filter.
17. Do NOT set venue to "home", "away", or any non-stadium value. Use "home_away", for national and franchise sides alike.
"""

EXAMPLE_QUERIES = [
    {
        "text": "kohli vs spin since 2023",
        "category": "Delivery analysis"
    },
    {
        "text": "csk powerplay batting over the years",
        "category": "Batting stats"
    },
    {
        "text": "MS Dhoni in winning vs losing chases in IPL",
        "category": "Match context"
    },
    {
        "text": "csk in chasing wins since 2018",
        "category": "Team context"
    },
    {
        "text": "varun chakravarthy vs lhb/rhb",
        "category": "Group by bat_hand"
    },
    {
        "text": "bumrah in 2026 grouped by competition",
        "category": "Group by competition"
    },
    {
        "text": "shubman gill batting in first innings vs second innings",
        "category": "Innings comparison"
    },
    {
        "text": "rashid khan bowling by year",
        "category": "Bowling stats"
    }
]


def _today() -> date:
    return date.today()


def _get_cache_key(query: str) -> str:
    # Dated: "last 3 years" means a different window tomorrow.
    return f"{_today().isoformat()}|{query.strip().lower()}"


# A cache hit made no OpenAI call, so it is logged at zero cost. Before this, the hit
# carried the original call's _meta and every repeat was billed again in nl_query_log,
# which inflated the monthly spend that select_service_tier() checks against the cap.
CACHE_HIT_META = {
    "model_used": "cache",
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "estimated_cost_usd": 0.0,
}


def _get_cached(query: str) -> Optional[Dict[str, Any]]:
    key = _get_cache_key(query)
    if key in _cache:
        entry = _cache[key]
        if time.time() - entry["timestamp"] < CACHE_TTL:
            # A copy, so callers can't mutate the cached entry.
            result = copy.deepcopy(entry["result"])
            result["_meta"] = dict(CACHE_HIT_META)
            return result
        else:
            del _cache[key]
    return None


def _set_cache(query: str, result: Dict[str, Any]):
    key = _get_cache_key(query)
    stored = copy.deepcopy({k: v for k, v in result.items() if k != "_meta"})
    _cache[key] = {"result": stored, "timestamp": time.time()}


def get_cache_size() -> int:
    # Clean expired entries
    now = time.time()
    expired = [k for k, v in _cache.items() if now - v["timestamp"] >= CACHE_TTL]
    for k in expired:
        del _cache[k]
    return len(_cache)


def _serialize_few_shot_output(example: Dict[str, Any]) -> str:
    """A past parse as the model should answer now: the fields in the prompt's output format only."""
    parsed_filters = example.get("parsed_filters") if isinstance(example.get("parsed_filters"), dict) else {}
    suggestions = example.get("suggestions") if isinstance(example.get("suggestions"), list) else []
    recommended_columns = (
        example.get("recommended_columns")
        if isinstance(example.get("recommended_columns"), list)
        else []
    )
    recommended_chart = (
        example.get("recommended_chart")
        if isinstance(example.get("recommended_chart"), dict)
        else None
    )
    payload = {
        "filters": parsed_filters,
        "query_mode": example.get("query_mode") or parsed_filters.get("query_mode") or "delivery",
        "group_by": example.get("group_by") if isinstance(example.get("group_by"), list) else [],
        "confidence": example.get("confidence") or "high",
        "suggestions": suggestions,
        "recommended_columns": recommended_columns,
        "recommended_chart": recommended_chart,
    }
    return json.dumps(payload, ensure_ascii=True)


# A past question is an example for a new one only when they share real words: at least two, and a fifth of the two
# questions' words together. Filler and the follow-up wording every refined question carries don't count.
FEW_SHOT_MIN_OVERLAP = 2
FEW_SHOT_MIN_SCORE = 0.2
_EXAMPLE_FILLER = frozenset(
    "a an and the of in on at by for to vs v versus with from is are was were what who whose which how most best "
    "top highest lowest show me list since till until than follow up keeping everything above unless it says otherwise "
    "this that his her their player players".split()
)


def _example_tokens(text_value: str) -> set:
    return {t for t in _normalize_text(text_value).split() if t and t not in _EXAMPLE_FILLER}


def get_few_shot_examples(query: str, db: Optional[Session], limit: int = MAX_FEW_SHOT_EXAMPLES) -> List[Dict[str, Any]]:
    """Fetch top successful historical queries to use as few-shot examples."""
    if db is None:
        return []

    query_tokens = _example_tokens(query)
    if not query_tokens:
        return []

    try:
        rows = (
            db.execute(
                text(
                    """
                    SELECT
                        query_text,
                        parsed_filters,
                        query_mode,
                        group_by,
                        explanation,
                        confidence,
                        created_at
                    FROM nl_query_log
                    WHERE user_feedback = 'good'
                      AND execution_success IS TRUE
                      AND parsed_filters IS NOT NULL
                    ORDER BY created_at DESC
                    LIMIT 200
                    """
                )
            )
            .mappings()
            .all()
        )
    except Exception as exc:
        logger.debug("Skipping few-shot retrieval; nl_query_log unavailable: %s", exc)
        return []

    if not rows:
        return []

    ranked: List[Dict[str, Any]] = []

    for row in rows:
        candidate_query = str(row.get("query_text") or "").strip()
        if not candidate_query:
            continue

        candidate_tokens = _example_tokens(candidate_query)
        overlap = len(query_tokens.intersection(candidate_tokens))
        union = len(query_tokens.union(candidate_tokens))
        lexical_score = (overlap / union) if union else 0.0
        if overlap < FEW_SHOT_MIN_OVERLAP or lexical_score < FEW_SHOT_MIN_SCORE:
            continue

        parsed_filters = row.get("parsed_filters")
        parsed_filters = parsed_filters if isinstance(parsed_filters, dict) else {}
        created_at_value = row.get("created_at")
        created_at_epoch = created_at_value.timestamp() if hasattr(created_at_value, "timestamp") else 0.0

        ranked.append(
            {
                "query_text": candidate_query,
                "parsed_filters": parsed_filters,
                "query_mode": row.get("query_mode") or "delivery",
                "group_by": row.get("group_by") if isinstance(row.get("group_by"), list) else [],
                "explanation": row.get("explanation") or "",
                "confidence": row.get("confidence") or "high",
                "created_at_epoch": created_at_epoch,
                "_score": lexical_score,
            }
        )

    if not ranked:
        return []

    ranked.sort(key=lambda item: (item.get("_score", 0.0), item.get("created_at_epoch", 0.0)), reverse=True)
    # Only questions like this one. Unrelated examples used to fill the slots and their filters leaked into answers
    # ("batters to score 150+ runs and lose the game" put 150+ runs, in defeats on Stokes and Rana follow-ups, Dec 2026).
    selected = ranked[:limit]

    for item in selected:
        item.pop("_score", None)
        item.pop("created_at_epoch", None)

    return selected[:limit]


def _month_spend(db: Optional[Session]) -> Optional[float]:
    owns_session = db is None
    try:
        if db is None:
            from database import SessionLocal
            db = SessionLocal()
        from datetime import datetime
        month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        row = db.execute(
            text(
                "SELECT COALESCE(SUM(estimated_cost_usd), 0) AS total "
                "FROM nl_query_log WHERE created_at >= :month_start"
            ),
            {"month_start": month_start},
        ).fetchone()
        return float(row[0]) if row else 0.0
    except Exception as exc:
        logger.warning("Monthly NL spend unavailable: %s", exc)
        return None
    finally:
        if owns_session and db is not None:
            try:
                db.close()
            except Exception:
                pass


def select_service_tier(db: Optional[Session] = None) -> Optional[str]:
    """"fast" while the month's spend is under the cap (and Fast mode is on), else the standard tier."""
    if not FAST_MODE:
        return None
    spend = _month_spend(db)
    return "fast" if spend is None or spend < MONTHLY_COST_CAP else None


def get_monthly_usage(db: Session) -> Dict[str, Any]:
    """Return current month's NL query spend summary."""
    from datetime import datetime
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    row = db.execute(
        text(
            """
            SELECT
                COUNT(*) AS total_queries,
                COALESCE(SUM(estimated_cost_usd), 0) AS total_cost,
                COALESCE(SUM(prompt_tokens), 0) AS total_prompt_tokens,
                COALESCE(SUM(completion_tokens), 0) AS total_completion_tokens,
                COALESCE(SUM(CASE WHEN model_used = :primary THEN 1 ELSE 0 END), 0) AS primary_queries,
                COALESCE(SUM(CASE WHEN model_used = :fallback THEN 1 ELSE 0 END), 0) AS fallback_queries
            FROM nl_query_log
            WHERE created_at >= :month_start
            """
        ),
        {"month_start": month_start, "primary": MODEL_PRIMARY, "fallback": MODEL_FALLBACK},
    ).fetchone()

    total_cost = float(row[1]) if row else 0.0
    return {
        "month": month_start.strftime("%Y-%m"),
        "total_queries": int(row[0]) if row else 0,
        "total_cost_usd": round(total_cost, 4),
        "monthly_cap_usd": MONTHLY_COST_CAP,
        "remaining_usd": round(max(MONTHLY_COST_CAP - total_cost, 0), 4),
        "total_prompt_tokens": int(row[2]) if row else 0,
        "total_completion_tokens": int(row[3]) if row else 0,
        "primary_model": MODEL_PRIMARY,
        "fallback_model": MODEL_FALLBACK,
        "primary_queries": int(row[4]) if row else 0,
        "fallback_queries": int(row[5]) if row else 0,
        "active_model": MODEL_PRIMARY,
        "fast_mode": FAST_MODE and total_cost < MONTHLY_COST_CAP,
    }


def call_openai(
    query: str,
    few_shot_examples: Optional[List[Dict[str, Any]]] = None,
    model: str = DEFAULT_NL2QUERY_MODEL,
    reasoning_effort: Optional[str] = None,
    service_tier: Optional[str] = None,
    page_format: Optional[str] = None,
    timeout_seconds: float = OPENAI_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """Call OpenAI to parse a natural language cricket query.

    Returns a dict with the parsed JSON plus _meta with token usage.
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not configured")

    client = OpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=1)  # a timeout is retried once
    messages = [{"role": "system", "content": SYSTEM_PROMPT + _date_context(_today()) + _format_context(page_format)}]

    for example in few_shot_examples or []:
        query_text = str(example.get("query_text") or "").strip()
        if not query_text:
            continue
        messages.append({"role": "user", "content": query_text})
        messages.append({"role": "assistant", "content": _serialize_few_shot_output(example)})
    messages.append({"role": "user", "content": query})

    sampling = chat_kwargs(model, max_output_tokens=1000, reasoning_effort=reasoning_effort, service_tier=service_tier)
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        response_format={"type": "json_object"},
        **sampling,
    )

    content = response.choices[0].message.content
    parsed = json.loads(content)

    # Attach token usage metadata (non-serialized, stripped before caching)
    usage = response.usage
    if usage:
        parsed["_meta"] = {
            "model_used": model,
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "estimated_cost_usd": estimate_cost(model, usage.prompt_tokens, usage.completion_tokens, service_tier),
            "reasoning_tokens": getattr(getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None),
            "cached_tokens": getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", None),
        }
    else:
        parsed["_meta"] = {
            "model_used": model,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "estimated_cost_usd": 0.0,
        }

    return parsed


# Valid values for validation
VALID_BAT_HAND = {"RHB", "LHB"}
VALID_BOWL_STYLE = {"RF", "RFM", "RM", "LF", "LFM", "LM", "RO", "RL", "LO", "LC"}
VALID_BOWL_KIND = {"pace bowler", "spin bowler", "mixture/unknown"}
# Every men's T20 competition the data holds (12 Nov 2026: SMAT questions were losing their filter here, as the list stopped
# at ten, so "Best SMAT death bowlers" came back with every league). Names as the query builder takes them.
VALID_LEAGUES = {"IPL", "BBL", "PSL", "CPL", "SA20", "ILT20", "BPL", "LPL", "T20 Blast", "T20I", "SMAT", "Super Smash", "MLC",
                 "Men's Hundred", "CSA Pro20 Cup", "CSA T20 Challenge", "National T20 Cup", "Shpageeza CL",
                 "National Cricket League T20", "ZIM T20", "INTER-PRO T20", "SLC T20 League"}
VALID_QUERY_MODE = {"delivery", "batting_stats", "bowling_stats"}
VALID_MATCH_OUTCOME = {"win", "loss", "tie", "no_result"}
VALID_TOSS_DECISION = {"bat", "field"}
VALID_CONFIDENCE = {"high", "medium", "low"}
# "Where does Kohli get caught?": every catch as a spot, the grouping the page draws its map from (qbWords.CATCH_MAP).
CATCH_MAP = ("wagon_x", "wagon_y")
VALID_GROUP_BY = {
    "venue", "country", "match_id", "competition", "year",
    "batting_team", "bowling_team", "batter", "bowler",
    "non_striker", "partnership", "batting_position",
    "innings", "phase", "bat_hand", "bowl_style", "bowl_kind",
    "crease_combo", "line", "length", "shot", "control",
    "wagon_zone", "dismissal", "match_outcome", "chase_outcome", "toss_decision",
    "toss_match_outcome", "format", *SPARSE_DIMENSIONS, *CATCH_MAP,
}

# Questions about catches: where they were taken, and who took them.
_WHERE_CAUGHT = re.compile(r"\bcatch(?:es|ing)?\s+(?:map|positions?|spots?|locations?)\b|\bwhere\b.*\b(?:caught|catch(?:es)?)\b"
                           r"|\b(?:caught|catch(?:es)?)\b.*\bwhere\b")
_WHO_CATCHES = re.compile(r"\b(?:most|top|leading|best)\b.*\bcatch(?:es|ers)\b|\bwho\b.*\b(?:catches|caught|takes?\b.*\bcatches)\b"
                          r"|\bcatch(?:es)?\s+by\s+fielder\b|\bbest\s+(?:slip\s+)?fielders?\b")

# Match conditions and a Test's ball, each a plain key to the model and a dimension filter to the query:
# key -> {value the model may give: the dimension's own value}.
_CONDITIONS = {
    "home_away": {"home": "home", "away": "away", "neutral": "neutral"},
    "in_sena": {"in": "in SENA", "outside": "outside SENA"},
    "against_sena": {"against": "v SENA", "others": "v others"},
    "test_phase": {"new_ball": "new_ball", "old_ball": "old_ball", "second_new_ball": "second_new_ball"},
    "opponent_strength": {"stronger": "stronger side", "even": "even side", "weaker": "weaker side"},
    "series": {k: k for k in ("The Ashes", "Border-Gavaskar Trophy", "World Cup", "T20 World Cup", "Champions Trophy", "Asia Cup")},
    "test_day": {str(n): str(n) for n in range(1, 6)},
    "test_session": {str(n): str(n) for n in range(1, 4)},
    "ball_colour": {"pink": "pink ball", "red": "red ball"},
    "lead": {b: b for b in LEAD_BUCKETS},
    "required_rate": {b: b for b in RATE_BUCKETS},
    "wickets_down_bucket": {b[0]: b[0] for b in WICKETS_BUCKETS},
    "batting_order": {b: b for b in ("openers", "3-4", "5-7", "8-11")},
}
_TEST_ONLY = ("test_phase", "test_day", "test_session", "ball_colour", "lead")
_SERIES_FORMAT = {"The Ashes": "TEST", "Border-Gavaskar Trophy": "TEST", "Champions Trophy": "ODI", "T20 World Cup": "T20"}
_DAY = re.compile(r"\b(?:day\s*([1-5])|(first|second|third|fourth|fifth)\s+day)\b(?!\s*(?:/|night))")
_SENA_SIDES = {"South Africa", "England", "New Zealand", "Australia"}
_CONDITION_WORDS = re.compile(r"\bhome\b|\baway\b|\boverseas\b|\babroad\b|\bsena\b|\b(?:new|old|pink)[-\s]ball\b|\bday\s*[1-5]\b|\b(?:first|second|third|fourth|fifth)\s+day\b|\bsession\b|\bashes\b|world\s+cup|champions\s+trophy|asia\s+cup|gavaskar|\brequired\b|\bwickets?\s+down\b|\bopen(?:er|ing)", re.I)


def _conditions_asked(q: str) -> Tuple[Dict[str, str], List[str]]:
    """The conditions a question names outright: ({key: value}, [keys to split by]). A comparison ("home v away",
    "new ball v old ball") is a split, not a filter."""
    found, split = {}, []
    home, away = re.search(r"\bhome\b", re.sub(r"away from home", "away", q)), re.search(r"\baway\b(?!\s+(?:swing|going))|\b(?:overseas|abroad)\b", q)
    if home and away:
        split.append("home_away")
    elif home or away:
        found["home_away"] = "home" if home else "away"
    if re.search(r"\bsena\b", q):
        inside_out = re.search(r"\b(?:outside|non)[-\s]*(?:of\s+)?sena\b", q)
        if re.search(r"\b(?:against|versus|vs?\.?)\s+(?:the\s+)?sena\b", q):
            found["against_sena"] = "against"
        elif inside_out and len(re.findall(r"\bsena\b", q)) > 1:
            split.append("in_sena")
        else:
            found["in_sena"] = "outside" if inside_out else "in"
    if re.search(r"\bpink[-\s]ball\b", q):
        found["ball_colour"] = "pink"
    days = {next(g for g in m if g) for m in _DAY.findall(q)}
    if len(days) == 1:
        day = days.pop()
        found["test_day"] = day if day.isdigit() else str(("first", "second", "third", "fourth", "fifth").index(day) + 1)
    if re.search(r"\bashes\b", q):
        found["series"] = "The Ashes"
    elif re.search(r"\bborder[-\s]gavaskar\b|\bbgt\b", q):
        found["series"] = "Border-Gavaskar Trophy"
    elif re.search(r"\bt20\s*(?:world\s*cups?|wcs?)\b", q):
        found["series"] = "T20 World Cup"
    elif re.search(r"\bworld\s*cups?\b|\bwcs?\b", q) and not re.search(r"\bwomen", q):
        found["series"] = "World Cup"  # in a T20 question, that's the T20 one (below)
    second = _SECOND_NEW_BALL.search(q)
    first = re.search(r"\bnew[-\s]ball\b", _SECOND_NEW_BALL.sub("", q))
    balls = [k for k, on in (("new_ball", first), ("old_ball", re.search(r"\bold(?:er)?[-\s]ball\b", q)), ("second_new_ball", second)) if on]
    if len(balls) > 1:
        split.append("phase")
    elif balls:
        found["test_phase"] = balls[0]
    return found, split


# Where the matches were played: any name a question uses -> the country as the data names it.
_COUNTRIES = {
    "australia": "Australia", "england": "England", "the uk": "England", "india": "India", "new zealand": "New Zealand", "nz": "New Zealand",
    "south africa": "South Africa", "sri lanka": "Sri Lanka", "bangladesh": "Bangladesh", "pakistan": "Pakistan", "zimbabwe": "Zimbabwe",
    "the west indies": "West Indies", "west indies": "West Indies", "the caribbean": "West Indies", "caribbean": "West Indies",
    "the uae": "United Arab Emirates", "uae": "United Arab Emirates", "the united arab emirates": "United Arab Emirates",
    "ireland": "Ireland", "scotland": "Scotland", "the netherlands": "Netherlands", "netherlands": "Netherlands", "afghanistan": "Afghanistan",
    "the usa": "United States of America", "usa": "United States of America", "the united states": "United States of America",
    "nepal": "Nepal", "oman": "Oman", "namibia": "Namibia", "kenya": "Kenya",
}
ASIA = ("India", "Pakistan", "Sri Lanka", "Bangladesh", "United Arab Emirates")
_COUNTRY_NAME = "(?:asia|" + "|".join(sorted(_COUNTRIES, key=len, reverse=True)) + ")"
# "in Australia", "tour of England", "in Australia and England" -- but not "in India v Australia Tests", "in England colours".
_PLAYED_IN = re.compile(rf"\b(in|outside(?:\s+of)?|touring|tours?\s+(?:of|to))\s+({_COUNTRY_NAME}(?:\s*(?:,|and|or|&)\s*(?:in\s+)?{_COUNTRY_NAME})*)\b"
                        r"(?!\s*(?:v|vs|versus|against)\b(?!\s+in\b)|\s*[-']|\s+(?:colou?rs|shirts?|sides?|teams?|squads?|games?\s+(?:v|vs|against)\b))")


def _countries_asked(q: str) -> Tuple[List[str], List[str], str]:
    """The countries a question sets its matches in, those it leaves out, and the question without those words."""
    inside, outside = [], []
    for how, names in _PLAYED_IN.findall(q):
        into = outside if how.startswith("outside") else inside
        for name in re.findall(rf"\b{_COUNTRY_NAME}\b", names):
            into.extend(c for c in (ASIA if name == "asia" else (_COUNTRIES[name],)) if c not in into)
    return inside, outside, _PLAYED_IN.sub(" ", q)


def _apply_countries(q: str, filters: Dict[str, Any], group_by: List[str]) -> List[str]:
    """Where the matches were played, as a filter; two places set against each other are a split as well. The model tends to
    read "in Australia" as "away", or as the opponent: neither was asked."""
    inside, outside, rest = _countries_asked(q)
    if not inside and not outside:
        return group_by
    dims = [f for f in filters.get("dimension_filters") or [] if not f.startswith("country:")]
    if not re.search(r"\bhome\b|\baway\b|\boverseas\b|\babroad\b", q):
        dims = [f for f in dims if not f.startswith("home_away:")]
        group_by = [g for g in group_by if g != "home_away"]
    if inside:
        dims.append(f"country:in:{'|'.join(inside)}" if len(inside) > 1 else f"country:eq:{inside[0]}")
    dims.extend(f"country:ne:{c}" for c in outside if c not in inside)
    if len(inside) > 1 and re.search(r"\bin\b.+\b(?:v|vs|versus|compared|than)\b.*\bin\b", q):
        group_by = _append_group_by(group_by, "country")
    for side in ("batting_teams", "bowling_teams", "teams"):
        kept = [t for t in filters.get(side) or [] if t not in (*inside, *outside) or t.lower() in rest]
        if kept:
            filters[side] = kept
        else:
            filters.pop(side, None)
    filters["dimension_filters"] = dims
    return group_by


def _apply_conditions(q: str, filters: Dict[str, Any], group_by: List[str], run_format: Optional[str],
                      warnings: List[str]) -> List[str]:
    """Conditions from the question's own words, over the model's, as dimension filters. In a T20 question "overseas" is a
    kind of player, not a place. New and old ball are a Test's."""
    asked, split = _conditions_asked(q)
    dims = {f.split(":", 2)[0]: f for f in filters.pop("dimension_filters", None) or []}
    if run_format in (None, "T20") and not re.search(r"\bt20\s?is?\b|\binternational", q):
        if not re.search(r"\bhome\b|\baway\b", q):
            dims.pop("home_away", None)
            asked.pop("home_away", None)
        flat = [lg for lg in filters.get("leagues") or [] if lg != "T20I" and lg not in HOME_LEAGUES]
        if flat and "home_away" in {*asked, *split, *dims, *group_by}:
            warnings.append(f"Couldn't apply: home or away. {flat[0]} games are played at shared grounds.")
            dims.pop("home_away", None)
            asked.pop("home_away", None)
            split = [s for s in split if s != "home_away"]
            group_by = [g for g in group_by if g != "home_away"]
    for key, value in asked.items():
        dims[key] = f"{key}:eq:{_CONDITIONS[key][value]}"
    if run_format != "TEST":
        split = [s for s in split if s != "phase"]
    for key in split:
        dims.pop("test_phase" if key == "phase" else key, None)
        group_by = _append_group_by(group_by, key)
    if run_format != "TEST":  # "new ball" in an ODI is its powerplay, not a Test's first 20 overs
        for key in _TEST_ONLY:
            dims.pop(key, None)
        group_by = [g for g in group_by if g not in _TEST_ONLY]
    else:
        dims.pop("required_rate", None)
    series = dims.get("series", "").split(":", 2)[-1]
    if run_format == "T20" and series == "World Cup":  # in T20s, that's the T20 one
        series = "T20 World Cup"
        dims["series"] = f"series:eq:{series}"
    if series and run_format in ("T20", "ODI", "TEST") and series != "Asia Cup" and _SERIES_FORMAT.get(series, "ODI") != run_format:
        dims.pop("series")
    if series and "series" in dims and run_format == "T20":
        filters.pop("leagues", None)  # T20I or an invented league: the tournament says it all
    if ("test_phase" in dims or "phase" in split) and not _EXPLICIT_OVERS.search(q):
        filters.pop("over_min", None)
        filters.pop("over_max", None)
    for key in ("in_sena", "against_sena"):  # the model spells SENA out as teams: only the condition is meant
        if key in dims:
            for side in ("batting_teams", "bowling_teams"):
                kept = [t for t in filters.get(side) or [] if t not in _SENA_SIDES or t.lower() in q]
                if kept:
                    filters[side] = kept
                else:
                    filters.pop(side, None)
    if dims:
        filters["dimension_filters"] = list(dims.values())
    return group_by


def _normalize_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _build_venue_lookup() -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    candidates: Dict[str, str] = {}
    for alias, canonical in (VENUE_STANDARDIZATION or {}).items():
        if alias and canonical:
            candidates[alias] = canonical
            candidates[canonical] = canonical
    for city_name, canonical_venue in (CITY_TO_VENUE or {}).items():
        candidates.setdefault(city_name, canonical_venue)
    # Ensure key venues are always available even if mapping import fails.
    candidates.setdefault("Eden Gardens", "Eden Gardens")
    candidates.setdefault("Eden Gardens, Kolkata", "Eden Gardens")
    for raw_name, canonical in candidates.items():
        normalized = _normalize_text(raw_name)
        if len(normalized) < 4 and len(normalized.split()) < 2:
            continue
        if normalized not in lookup:
            lookup[normalized] = canonical
    return lookup


VENUE_LOOKUP = _build_venue_lookup()


def _infer_venue_from_query(query: str) -> Optional[str]:
    normalized_query = f" {_normalize_text(query)} "
    best_match = None
    best_len = -1
    for venue_text, canonical in VENUE_LOOKUP.items():
        token = f" {venue_text} "
        if token in normalized_query and len(venue_text) > best_len:
            best_match = canonical
            best_len = len(venue_text)
    return best_match


def _years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 Feb
        return day.replace(year=day.year - years, day=28)


def _months_before(day: date, months: int) -> date:
    total = day.year * 12 + (day.month - 1) - months
    year, month = divmod(total, 12)
    for d in (day.day, 30, 29, 28):
        try:
            return date(year, month + 1, d)
        except ValueError:
            continue
    return date(year, month + 1, 28)


# Overs are validated before the format is known, so against the loosest cap; _post_process_result
# then holds them to the format's own.
_ANY_FORMAT_OVER_MAX = max(effective_over_max(spec) for spec in all_formats())
_PAGE_FORMATS = {"T20", "ODI", "TEST"}

_FORMAT_PATTERNS = {
    "ODI": re.compile(r"\bodis?\b|\bone[-\s]?day(?:er|ers| internationals?)?\b|\b50[-\s]over"),
    "TEST": re.compile(r"\btests\b|\btest\s+(?:cricket|matche?s?|career|innings|runs|wickets|average|batting|bowling|"
                       r"centur(?:y|ies)|debut|series)\b|\bin\s+(?:the\s+)?test\b|\bred[-\s]ball\b"),
    "T20": re.compile(r"\bt20s?\b|\bt20is?\b|\bt-20\b|\b20[-\s]over|\bipl\b|\bbbl\b|\bpsl\b|\bcpl\b|\bsa20\b|"
                      r"\bilt20\b|\bbpl\b|\blpl\b|\bt20 blast\b|\bthe hundred\b|\bwpl\b|\bmlc\b"),
}
_PHASE_PATTERNS = {
    "powerplay": re.compile(r"\bpower\s?-?plays?\b|\bpp\b|\bfirst\s+(?:6|six|10|ten)\s+overs\b"),
    "middle": re.compile(r"\bmiddle(?:\s+|-)overs?\b|\bmiddle\s+phase\b"),
    "death": re.compile(r"\bdeath\b|\bslog\s+overs\b|\bfinal\s+(?:4|5|four|five|10|ten)\s+overs\b"),
}
_TESTS_ONLY_WORDS = re.compile(r"\b(?:second|2nd)\s+new[-\s]ball\b|\bpink[-\s]ball\b|\bashes\b|\bborder[-\s]gavaskar\b|\bday\s*[1-5]\b|\b(?:third|fourth|fifth)\s+day\b")
_FORMAT_ONLY = re.compile(r"^Couldn't apply:\s*(?:in\s+|only\s+)*(?:men's\s+)?(?:tests?|test\s+(?:cricket|matches)|odis?|t20is?|t20s?|one[-\s]dayers?)\s*$", re.I)
_SECOND_NEW_BALL = re.compile(r"\b(?:second|2nd)\s+new[-\s]ball\b")
_EXPLICIT_OVERS = re.compile(r"\bovers?\s+\d|\b\d+\s*(?:-|to)\s*\d+\s+overs?\b|\b\d+(?:st|nd|rd|th)\s+over\b")


_VENUE_STOP = {"stadium", "ground", "cricket", "international", "oval", "park", "the", "club", "association", "sports", "complex"}


# Franchise names that contain a city or ground word ("Mumbai Indians", "Sydney Sixers"): taken out of a question before
# looking for a venue, so a side isn't read as "at its home ground" (12 Nov 2026: "Mumbai Indians in 2026" got the Wankhede).
_TEAM_NAMES_WITH_PLACES = re.compile(
    r"\b(?:mumbai indians|chennai super kings|royal challengers (?:bangalore|bengaluru)|kolkata knight riders|delhi capitals"
    r"|delhi daredevils|punjab kings|kings xi punjab|rajasthan royals|sunrisers hyderabad|lucknow super giants|gujarat titans"
    r"|perth scorchers|sydney (?:sixers|thunder)|melbourne (?:stars|renegades)|brisbane heat|adelaide strikers|hobart hurricanes"
    r"|lahore qalandars|karachi kings|islamabad united|peshawar zalmi|quetta gladiators|multan sultans"
    r"|durban's super giants|joburg super kings|pretoria capitals|paarl royals)\b")


def _strip_team_names(text: str, teams: Optional[List[str]] = None) -> str:
    q = (text or "").lower()
    for t in teams or []:
        q = q.replace(str(t).lower(), " ")
    return _TEAM_NAMES_WITH_PLACES.sub(" ", q)


def _question_names_venue(query: str, raw: str, canonical: str, teams: Optional[List[str]] = None) -> bool:
    """Whether the question names the ground (or its city): any distinctive word of the venue the model returned, once
    team names are taken out ("Mumbai Indians" names a side, not the Wankhede)."""
    q = _strip_team_names(query, teams)
    words = {w for name in (raw, canonical) for w in re.findall(r"[a-z]{4,}", (name or "").lower()) if w not in _VENUE_STOP}
    return any(w in q for w in words)


_EVERY_FORMAT = re.compile(r"\b(?:by|each|every|per|across|all|between|in\s+all)\s+(?:the\s+)?(?:three\s+|3\s+|different\s+)?formats?\b"
                           r"|\bformat[-\s]?wise\b")


def _question_format(q_lower: str, filters: Dict[str, Any]) -> Optional[str]:
    """The format the question pins ("ODI", "IPL", "in Tests"); "ALL" when it compares formats ("by format", "T20s v
    Tests"); None when it names none."""
    found = {fmt for fmt, pattern in _FORMAT_PATTERNS.items() if pattern.search(q_lower)}
    if len(found) > 1 or (not found and _EVERY_FORMAT.search(q_lower)):
        return "ALL"
    if not found and filters.get("leagues"):
        found = {"T20"}  # every league in VALID_LEAGUES is a T20 competition
    if not found and _TESTS_ONLY_WORDS.search(q_lower):
        return "TEST"  # nothing else has one
    return found.pop() if len(found) == 1 else None


def _format_context(page_format: Optional[str]) -> str:
    if page_format in _PAGE_FORMATS:
        return (f"\n\n## Format\nThe page is set to {page_format}. A question that names no format is about "
                f"{page_format} cricket; use its phase overs.")
    return ("\n\n## Format\nThe page covers all formats. A question that names no format spans them; "
            "phases default to T20 overs.")


def _date_context(today: date) -> str:
    """Today's date for the prompt: without it the model resolves "last 3 years" from its own
    training-time sense of now (on 15 Oct 2026 it gave 2021-2023)."""
    return (
        "\n\n## Today\n"
        f"Today's date is {today.isoformat()}; the data runs up to about today. Resolve relative dates against it:\n"
        f'- "last/past N years" -> start_date {_years_before(today, 3).isoformat()} for N=3 (N years before today), no end_date\n'
        f'- "last/past N months" -> start_date N months before today, no end_date\n'
        f'- "the last year", "past year", "past 12 months" -> start_date {_years_before(today, 1).isoformat()}, no end_date\n'
        f'- "last year" on its own (a calendar year) -> {today.year - 1}-01-01 to {today.year - 1}-12-31\n'
        f'- "this year" -> start_date {today.year}-01-01, no end_date\n'
        "Never end a relative window before today."
    )


_BALL_FLOOR_ASKED = re.compile(r"\b\d[\d,]*\s*\+?\s*(?:balls?|deliveries)\b|\bmin(?:imum)?\.?\s+(?:of\s+)?\d|"
                               r"\bat\s+least\s+\d|\bqualif")
_COMPARES_OTHERS = re.compile(r"\b(?:compared?|comparison|among|amongst|others?|rank(?:ed|ing|s)?|v(?:s\.?|ersus)?\s+other|"
                              r"highlight(?:ed|ing)?|leaderboard|best|top)\b")

_NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                 "eight": 8, "nine": 9, "ten": 10}


def _relative_date_window(q_lower: str, today: date) -> Optional[Dict[str, Optional[str]]]:
    """{"start_date", "end_date"} for a relative window in the query, computed from today, or None.

    Applied over whatever the model returned, so a relative window never depends on the model
    knowing the date. "last 3 years"/"past 18 months" roll back from today; "the last year" and
    "past year" are the last 12 months; a bare "last year" is the previous calendar year.
    """
    n = r"(\d{1,2}|" + "|".join(_NUMBER_WORDS) + r")"
    m = re.search(r"\b(?:last|past|previous)\s+" + n + r"\s+(years?|seasons?|months?)\b", q_lower)
    if m:
        count = int(m.group(1)) if m.group(1).isdigit() else _NUMBER_WORDS[m.group(1)]
        if count < 1:
            return None
        unit = m.group(2)
        start = _months_before(today, count) if unit.startswith("month") else _years_before(today, count)
        return {"start_date": start.isoformat(), "end_date": None}
    if re.search(r"\b(?:the\s+(?:last|past)|past)\s+(?:year|12\s+months|twelve\s+months)\b", q_lower):
        return {"start_date": _years_before(today, 1).isoformat(), "end_date": None}
    if re.search(r"\blast\s+(?:year|season)\b", q_lower):
        start = f"{today.year - 1}-01-01"
        if re.search(r"\bsince\s+last\s+(?:year|season)\b", q_lower):
            return {"start_date": start, "end_date": None}
        return {"start_date": start, "end_date": f"{today.year - 1}-12-31"}
    if re.search(r"\bthis\s+(?:year|season)\b", q_lower):
        return {"start_date": f"{today.year}-01-01", "end_date": None}
    return None


def _contains_explicit_end_bound(query: str) -> bool:
    q = (query or "").lower()
    return bool(
        re.search(r"\bbetween\b.+\band\b", q)
        or re.search(r"\bfrom\b.+\bto\b", q)
        or re.search(r"\b(until|till|through|thru|upto|up to|before|ending)\b", q)
    )


def _append_group_by(group_by: List[str], column: str) -> List[str]:
    if column in group_by:
        return group_by
    return [*group_by, column]


def _build_explanation(filters: Dict[str, Any], group_by: List[str]) -> str:
    mode_text = "delivery-level data"

    scope_bits = []
    if filters.get("batters"):
        scope_bits.append(f"batters {', '.join(filters['batters'])}")
    if filters.get("bowlers"):
        scope_bits.append(f"bowlers {', '.join(filters['bowlers'])}")
    if filters.get("teams"):
        scope_bits.append(f"teams {', '.join(filters['teams'])}")
    if filters.get("batting_teams"):
        scope_bits.append(f"batting teams {', '.join(filters['batting_teams'])}")
    if filters.get("bowling_teams"):
        scope_bits.append(f"bowling teams {', '.join(filters['bowling_teams'])}")
    if filters.get("venue"):
        scope_bits.append(f"venue {filters['venue']}")

    constraints = []
    if filters.get("min_runs") is not None:
        constraints.append(f"min runs {filters['min_runs']}")
    if filters.get("max_runs") is not None:
        constraints.append(f"max runs {filters['max_runs']}")
    if filters.get("min_wickets") is not None:
        constraints.append(f"min wickets {filters['min_wickets']}")
    if filters.get("max_wickets") is not None:
        constraints.append(f"max wickets {filters['max_wickets']}")
    if filters.get("start_date"):
        constraints.append(f"from {filters['start_date']}")
    if filters.get("end_date"):
        constraints.append(f"to {filters['end_date']}")

    parts = [f"This query retrieves {mode_text}"]
    if scope_bits:
        parts.append(f"for {', '.join(scope_bits)}")
    if constraints:
        parts.append(f"with {', '.join(constraints)}")
    if group_by:
        parts.append(f"grouped by {', '.join(group_by)}")
    return " ".join(parts).strip() + "."


def _sanitize_confidence(value: Any, default: str = "medium") -> str:
    candidate = str(value).strip().lower() if value is not None else ""
    if candidate in VALID_CONFIDENCE:
        return candidate
    return default


def _sanitize_suggestions(raw_suggestions: Any, limit: int = 5) -> List[str]:
    if not isinstance(raw_suggestions, list):
        return []

    suggestions: List[str] = []
    seen = set()
    for item in raw_suggestions:
        suggestion = str(item).strip()
        if not suggestion:
            continue
        key = suggestion.lower()
        if key in seen:
            continue
        seen.add(key)
        suggestions.append(suggestion[:200])
        if len(suggestions) >= limit:
            break
    return suggestions


def _sanitize_recommended_columns(raw_columns: Any, limit: int = 6) -> List[str]:
    if not isinstance(raw_columns, list):
        return []

    columns: List[str] = []
    seen = set()
    for item in raw_columns:
        column = str(item or "").strip().lower()
        if not column or column not in ALLOWED_RECOMMENDED_COLUMNS:
            continue
        if column in seen:
            continue
        seen.add(column)
        columns.append(column)
        if len(columns) >= limit:
            break
    return columns


def _default_recommended_columns(query: str, filters: Dict[str, Any]) -> List[str]:
    q = (query or "").lower()

    if any(token in q for token in ["boundary", "boundaries", "four", "fours", "six", "sixes"]):
        return ["balls", "runs", "boundaries", "fours", "sixes", "boundary_percentage"]

    if any(token in q for token in ["economy", "bowling", "wicket", "wickets", "dot"]):
        return ["balls", "runs_conceded", "wickets", "economy", "dots", "dot_percentage"]

    if any(token in q for token in ["control", "controlled", "uncontrolled"]):
        return ["balls", "runs", "control_percentage", "strike_rate", "dot_percentage", "boundary_percentage"]

    return ["balls", "runs", "strike_rate", "average", "dot_percentage", "boundary_percentage"]


def _resolve_recommended_columns(raw_columns: Any, query: str, filters: Dict[str, Any]) -> List[str]:
    chosen = _sanitize_recommended_columns(raw_columns, limit=6)
    fallback = _sanitize_recommended_columns(_default_recommended_columns(query, filters), limit=6)

    merged: List[str] = []
    seen = set()
    for column in [*chosen, *fallback]:
        if column in seen:
            continue
        seen.add(column)
        merged.append(column)
        if len(merged) >= 6:
            break

    return merged


def _sanitize_recommended_chart(
    raw_chart: Any,
    query: str,
    filters: Dict[str, Any],
    group_by: List[str],
    recommended_columns: List[str],
) -> Optional[Dict[str, str]]:
    if raw_chart is None:
        return None
    if not isinstance(raw_chart, dict):
        return None

    chart_type = str(raw_chart.get("type") or "").strip().lower()
    if chart_type in {"", "none", "null"}:
        return None
    if chart_type not in VALID_RECOMMENDED_CHART_TYPES:
        return None

    metric_candidates = [
        col for col in (recommended_columns or _default_recommended_columns(query, filters))
        if col in ALLOWED_RECOMMENDED_COLUMNS
    ]
    if not metric_candidates:
        metric_candidates = ["runs", "strike_rate"]

    reason = str(raw_chart.get("reason") or "").strip()
    if not reason:
        reason = (
            "Compares grouped categories clearly."
            if chart_type == "bar"
            else "Shows relationship between two key metrics."
        )
    reason = reason[:240]

    x_axis_raw = str(raw_chart.get("x_axis") or "").strip().lower()
    y_axis_raw = str(raw_chart.get("y_axis") or "").strip().lower()

    if chart_type == "bar":
        selected_metric = None
        if y_axis_raw in ALLOWED_RECOMMENDED_COLUMNS:
            selected_metric = y_axis_raw
        elif x_axis_raw in ALLOWED_RECOMMENDED_COLUMNS:
            selected_metric = x_axis_raw
        else:
            selected_metric = metric_candidates[0]

        if selected_metric not in ALLOWED_RECOMMENDED_COLUMNS:
            return None

        x_axis = x_axis_raw or (group_by[0] if group_by else "")
        return {
            "type": "bar",
            "x_axis": x_axis,
            "y_axis": selected_metric,
            "reason": reason,
        }

    x_metric = x_axis_raw if x_axis_raw in ALLOWED_RECOMMENDED_COLUMNS else None
    y_metric = y_axis_raw if y_axis_raw in ALLOWED_RECOMMENDED_COLUMNS else None

    if x_metric is None:
        x_metric = metric_candidates[0]
    if y_metric is None or y_metric == x_metric:
        y_metric = next((col for col in metric_candidates if col != x_metric), None)

    if not x_metric or not y_metric or x_metric == y_metric:
        return None

    return {
        "type": "scatter",
        "x_axis": x_metric,
        "y_axis": y_metric,
        "reason": reason,
    }


def _match_query_fragment(query: str, value: str) -> Optional[str]:
    normalized_query = _normalize_text(query)
    normalized_value = _normalize_text(value)
    if not normalized_query or not normalized_value:
        return None

    query_tokens = set(token for token in normalized_query.split() if token)
    value_tokens = [token for token in normalized_value.split() if token]
    for token in value_tokens:
        if token in query_tokens and len(token) >= 3:
            return token

    if normalized_value in normalized_query:
        return normalized_value
    return None


def _derive_entities_from_filters(filters: Dict[str, Any], query: str) -> List[Dict[str, str]]:
    entities: List[Dict[str, str]] = []
    seen = set()

    def _add(entity_type: str, value: Any):
        text_value = str(value).strip()
        if not text_value:
            return
        key = (entity_type, text_value.lower())
        if key in seen:
            return
        seen.add(key)
        matched = _match_query_fragment(query, text_value)
        payload = {"type": entity_type, "value": text_value}
        if matched:
            payload["matched_from"] = matched
        entities.append(payload)

    for key in ["batters", "bowlers", "players"]:
        for value in filters.get(key, []) if isinstance(filters.get(key), list) else []:
            _add("player", value)

    for key in ["teams", "batting_teams", "bowling_teams"]:
        for value in filters.get(key, []) if isinstance(filters.get(key), list) else []:
            _add("team", value)

    if filters.get("venue"):
        _add("filter", f"venue: {filters['venue']}")

    for key in ["leagues", "bowl_kind", "bowl_style", "match_outcome", "chase_outcome", "toss_decision"]:
        values = filters.get(key)
        if isinstance(values, list):
            for value in values:
                _add("filter", value)

    for key in ["bat_hand", "innings", "start_date", "end_date", "min_balls", "min_runs", "max_runs", "min_wickets", "max_wickets"]:
        if filters.get(key) is not None:
            _add("filter", f"{key}: {filters[key]}")

    if filters.get("having"):
        from services.metric_thresholds import describe, parse as parse_thresholds
        try:
            for chip in describe(parse_thresholds(filters["having"])[0]):
                _add("filter", chip)
        except Exception:
            pass

    over_min = filters.get("over_min")
    over_max = filters.get("over_max")
    if over_min is not None or over_max is not None:
        if over_min is not None and over_max is not None:
            _add("filter", f"overs {over_min}-{over_max}")
        elif over_min is not None:
            _add("filter", f"from over {over_min}")
        elif over_max is not None:
            _add("filter", f"up to over {over_max}")

    return entities[:12]


def _sanitize_interpretation(
    parsed: Dict[str, Any],
    query: str,
    filters: Dict[str, Any],
    fallback_summary: str,
    fallback_suggestions: List[str],
) -> Dict[str, Any]:
    interpretation = parsed.get("interpretation") if isinstance(parsed.get("interpretation"), dict) else {}
    summary = str(interpretation.get("summary") or parsed.get("explanation") or fallback_summary or "").strip()
    if not summary:
        summary = fallback_summary

    parsed_entities: List[Dict[str, str]] = []
    seen = set()
    raw_entities = interpretation.get("parsed_entities") if isinstance(interpretation.get("parsed_entities"), list) else []
    for entity in raw_entities:
        if not isinstance(entity, dict):
            continue
        entity_type = str(entity.get("type") or "").strip().lower()
        value = str(entity.get("value") or "").strip()
        matched_from = str(entity.get("matched_from") or "").strip()
        if not value:
            continue

        if entity_type in {"player", "batter", "bowler"}:
            entity_type = "player"
        elif entity_type in {"team", "batting_team", "bowling_team"}:
            entity_type = "team"
        else:
            entity_type = "filter"

        key = (entity_type, value.lower())
        if key in seen:
            continue
        seen.add(key)

        payload = {"type": entity_type, "value": value}
        if matched_from:
            payload["matched_from"] = matched_from
        parsed_entities.append(payload)

    if not parsed_entities:
        parsed_entities = _derive_entities_from_filters(filters, query)

    suggestions = _sanitize_suggestions(interpretation.get("suggestions"))
    if not suggestions:
        suggestions = _sanitize_suggestions(parsed.get("suggestions"))
    if not suggestions:
        suggestions = _sanitize_suggestions(fallback_suggestions)

    return {
        "summary": summary,
        "parsed_entities": parsed_entities,
        "suggestions": suggestions,
    }


def _clean_string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    cleaned: List[str] = []
    seen = set()
    for item in value:
        text = str(item).strip()
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(text)
    return cleaned


def _infer_player_filter_key(query: str, filters: Dict[str, Any], group_by: List[str]) -> str:
    q = (query or "").lower()
    batting_context = bool(re.search(
        r"\b(bat|bats|batted|batting|batter|batters|striker|striking|score|scores|scored|runs?|strike\s*rate|sr|balls?\s*faced|boundary|boundaries|fours?|sixes?)\b",
        q,
    ))
    bowling_context = bool(re.search(
        r"\b(bowl|bowls|bowled|bowling|bowler|bowlers|wicket|wickets|economy|conceded|concedes|conceding|gave\s+away|runs?\s+conceded|dots?)\b",
        q,
    ))

    if filters.get("bowl_kind") or filters.get("bowl_style") or filters.get("min_wickets") is not None or filters.get("max_wickets") is not None:
        bowling_context = True
    if filters.get("bat_hand") or filters.get("min_runs") is not None or filters.get("max_runs") is not None:
        batting_context = True

    if "bowler" in group_by and "batter" not in group_by:
        bowling_context = True
    if "batter" in group_by and "bowler" not in group_by:
        batting_context = True

    if bowling_context and not batting_context:
        return "bowlers"
    return "batters"


def _infer_team_filter_key(query: str, filters: Dict[str, Any], group_by: List[str]) -> str:
    q = (query or "").lower()
    bowling_context = bool(re.search(
        r"\b(bowling|bowled|bowler|bowlers|fielding|defending|conceded|concedes|conceding|wickets?)\b",
        q,
    ))
    batting_context = bool(re.search(
        r"\b(batting|batted|batter|batters|chasing|chase|scoring|scored|runs?|innings?)\b",
        q,
    ))

    if filters.get("bowlers") or filters.get("bowl_kind") or filters.get("bowl_style"):
        bowling_context = True
    if filters.get("batters") or filters.get("bat_hand"):
        batting_context = True
    if "bowling_team" in group_by and "batting_team" not in group_by:
        bowling_context = True
    if "batting_team" in group_by and "bowling_team" not in group_by:
        batting_context = True

    if bowling_context and not batting_context:
        return "bowling_teams"
    return "batting_teams"


def validate_filters(parsed: Dict[str, Any], query: str = "") -> Dict[str, Any]:
    """Validate and sanitize LLM output, stripping invalid values."""
    filters = parsed.get("filters", {})
    validated = {}
    raw_group_by = parsed.get("group_by", [])
    raw_group_by = raw_group_by if isinstance(raw_group_by, list) else []

    # Force-normalize: batting_stats/bowling_stats are deprecated. Any LLM
    # output that still emits them gets coerced to "delivery" so downstream
    # services always hit the delivery aggregate path.
    validated["query_mode"] = "delivery"

    # String list filters. Ambiguous legacy model keys are rewritten into the
    # role-specific filters exposed by the Query Builder UI.
    for key in ["batters", "bowlers", "batting_teams", "bowling_teams"]:
        cleaned = _clean_string_list(filters.get(key))
        if cleaned:
            validated[key] = cleaned

    ambiguous_players = _clean_string_list(filters.get("players"))
    if ambiguous_players:
        player_key = _infer_player_filter_key(query, {**filters, **validated}, raw_group_by)
        validated[player_key] = _clean_string_list([*(validated.get(player_key, [])), *ambiguous_players])

    ambiguous_teams = _clean_string_list(filters.get("teams"))
    if ambiguous_teams:
        team_key = _infer_team_filter_key(query, {**filters, **validated}, raw_group_by)
        validated[team_key] = _clean_string_list([*(validated.get(team_key, [])), *ambiguous_teams])
    if "venue" in filters and isinstance(filters["venue"], str) and filters["venue"].strip():
        raw_venue = filters["venue"].strip()
        if raw_venue.lower() not in _INVALID_VENUE_VALUES:
            canonical = VENUE_STANDARDIZATION.get(raw_venue, raw_venue)
            if canonical == raw_venue:
                canonical = CITY_TO_VENUE.get(raw_venue, CITY_TO_VENUE.get(raw_venue.title(), raw_venue))
            # Only a ground the question names: "Mumbai Indians in 2026" isn't "at the Wankhede" (12 Nov 2026).
            if _question_names_venue(query, raw_venue, canonical, (filters.get("batting_teams") or []) + (filters.get("bowling_teams") or []) + (filters.get("teams") or [])):
                validated["venue"] = canonical

    # Validated enum filters
    # Track if bat_hand should become a group_by (when LLM returns a list like ["RHB", "LHB"])
    _bat_hand_to_group_by = False
    if "bat_hand" in filters:
        val = filters["bat_hand"]
        if isinstance(val, str) and val in VALID_BAT_HAND:
            validated["bat_hand"] = val
        elif isinstance(val, list):
            # Multiple values means "compare by bat_hand" — use group_by, not filter
            _bat_hand_to_group_by = True

    if "bowl_style" in filters and isinstance(filters["bowl_style"], list):
        valid = [v for v in filters["bowl_style"] if v in VALID_BOWL_STYLE]
        if valid:
            validated["bowl_style"] = valid

    if "bowl_kind" in filters and isinstance(filters["bowl_kind"], list):
        valid = [v for v in filters["bowl_kind"] if v in VALID_BOWL_KIND]
        if valid:
            validated["bowl_kind"] = valid

    if "leagues" in filters and isinstance(filters["leagues"], list):
        valid = [v for v in filters["leagues"] if v in VALID_LEAGUES]
        if valid:
            validated["leagues"] = valid

    # Boolean filters
    if "include_international" in filters:
        validated["include_international"] = bool(filters["include_international"])

    conditions = [f"{key}:eq:{values[str(filters.get(key))]}" for key, values in _CONDITIONS.items() if str(filters.get(key)) in values]
    fielders = _clean_string_list(filters.get("fielders"))
    if fielders:
        conditions.append(f"fielder:in:{'|'.join(fielders)}")
    countries = [c for c in _clean_string_list(filters.get("country")) if c in _COUNTRIES.values()]
    if countries:
        conditions.append(f"country:in:{'|'.join(countries)}" if len(countries) > 1 else f"country:eq:{countries[0]}")
    if conditions:
        validated["dimension_filters"] = conditions

    # Integer range filters
    if "over_min" in filters and filters["over_min"] is not None:
        validated["over_min"] = max(0, min(_ANY_FORMAT_OVER_MAX, int(filters["over_min"])))
    if "over_max" in filters and filters["over_max"] is not None:
        validated["over_max"] = max(0, min(_ANY_FORMAT_OVER_MAX, int(filters["over_max"])))

    if "innings" in filters:
        val = filters["innings"]
        if isinstance(val, int) and val in (1, 2):
            validated["innings"] = val
        elif isinstance(val, list) and len(val) == 1 and val[0] in (1, 2):
            validated["innings"] = val[0]

    if "is_chase" in filters:
        validated["is_chase"] = bool(filters["is_chase"])

    if "match_outcome" in filters and isinstance(filters["match_outcome"], list):
        valid = [str(v).lower() for v in filters["match_outcome"] if str(v).lower() in VALID_MATCH_OUTCOME]
        if valid:
            validated["match_outcome"] = valid

    if "chase_outcome" in filters and isinstance(filters["chase_outcome"], list):
        valid = [str(v).lower() for v in filters["chase_outcome"] if str(v).lower() in VALID_MATCH_OUTCOME]
        if valid:
            validated["chase_outcome"] = valid

    if "toss_decision" in filters and isinstance(filters["toss_decision"], list):
        valid = [str(v).lower() for v in filters["toss_decision"] if str(v).lower() in VALID_TOSS_DECISION]
        if valid:
            validated["toss_decision"] = valid

    if "control" in filters:
        val = filters["control"]
        if isinstance(val, int) and val in (0, 1):
            validated["control"] = val
        elif isinstance(val, list) and len(val) == 1 and val[0] in (0, 1):
            validated["control"] = val[0]

    # List filters for delivery details
    for key in ["line", "length", "shot", "dismissal"]:
        if key in filters and isinstance(filters[key], list) and len(filters[key]) > 0:
            validated[key] = filters[key]

    if "wagon_zone" in filters and isinstance(filters["wagon_zone"], list):
        valid = [v for v in filters["wagon_zone"] if isinstance(v, int) and 0 <= v <= 8]
        if valid:
            validated["wagon_zone"] = valid

    # Result filters
    if "min_balls" in filters and filters["min_balls"] is not None:
        validated["min_balls"] = max(1, int(filters["min_balls"]))
    if "min_runs" in filters and filters["min_runs"] is not None:
        validated["min_runs"] = max(0, int(filters["min_runs"]))
    if "max_runs" in filters and filters["max_runs"] is not None:
        validated["max_runs"] = max(0, int(filters["max_runs"]))
    if "min_wickets" in filters and filters["min_wickets"] is not None:
        validated["min_wickets"] = max(0, int(filters["min_wickets"]))
    if "max_wickets" in filters and filters["max_wickets"] is not None:
        validated["max_wickets"] = max(0, int(filters["max_wickets"]))
    # Metric thresholds ("50+ average"): keep the supported ones in canonical form; report the rest
    # (unsupported metric or malformed) instead of dropping them silently.
    raw_having = filters.get("having")
    if isinstance(raw_having, str):
        raw_having = [raw_having]
    if isinstance(raw_having, list) and raw_having:
        from services.metric_thresholds import ThresholdError, parse as parse_thresholds
        kept, notes = [], []
        for item in raw_having:
            try:
                parsed_t, warn = parse_thresholds([str(item)])
            except ThresholdError as exc:
                notes.append(str(exc))
                continue
            kept.extend(f"{m}:{op}:{v:g}" for m, op, v in parsed_t)
            notes.extend(warn)
        if kept:
            validated["having"] = kept
        if notes:
            validated["_threshold_notes"] = notes

    # Date filters
    for key in ["start_date", "end_date"]:
        if key in filters and filters[key]:
            validated[key] = str(filters[key])

    # Validate group_by
    group_by = parsed.get("group_by", [])
    if isinstance(group_by, list):
        group_by = [col for col in group_by if col in VALID_GROUP_BY]
    else:
        group_by = []

    # If bat_hand was a list (e.g. "vs lhb/rhb"), add it to group_by
    if _bat_hand_to_group_by and "bat_hand" not in group_by:
        group_by.append("bat_hand")

    explanation = str(parsed.get("explanation") or "").strip()
    confidence = _sanitize_confidence(parsed.get("confidence"), default="medium")
    suggestions = _sanitize_suggestions(parsed.get("suggestions"))
    recommended_columns = _resolve_recommended_columns(
        raw_columns=parsed.get("recommended_columns"),
        query=query,
        filters=validated,
    )
    recommended_chart = _sanitize_recommended_chart(
        raw_chart=parsed.get("recommended_chart"),
        query=query,
        filters=validated,
        group_by=group_by,
        recommended_columns=recommended_columns,
    )
    interpretation = _sanitize_interpretation(
        parsed=parsed,
        query=query,
        filters=validated,
        fallback_summary=explanation,
        fallback_suggestions=suggestions,
    )

    if interpretation.get("summary"):
        explanation = interpretation["summary"]
    suggestions = interpretation.get("suggestions", suggestions)

    threshold_notes = validated.pop("_threshold_notes", [])
    # What the question asked that no filter can express: shown to the reader ("Couldn't apply: ..."), never dropped silently.
    not_applied = parsed.get("not_applied") or []
    if isinstance(not_applied, str):
        not_applied = [not_applied]
    threshold_notes = threshold_notes + [f"Couldn't apply: {str(x).strip()}" for x in not_applied if str(x).strip()][:3]
    return {
        "filters": validated,
        "group_by": group_by,
        "explanation": explanation,
        "confidence": confidence,
        "suggestions": suggestions,
        "recommended_columns": recommended_columns,
        "recommended_chart": recommended_chart,
        "interpretation": interpretation,
        # Conditions the user asked for that the query cannot apply (shown, never silently dropped).
        "warnings": threshold_notes,
    }


# What the feed doesn't record, whatever the question calls it: (words, what is missing, what to try).
_NOT_HELD = (
    (re.compile(r"\b(?:high|express|extreme|genuine|raw)\s+pace\b|\b1[2-6]\d\s*\+?\s*(?:k\b|km|kph)|\b(?:ball|bowling)\s+speeds?\b|\b\d+\s*mph\b", re.I),
     "ball speeds", "pace or spin, or a type of bowling"),
    (re.compile(r"\bgoogl(?:y|ies)\b|\bdoosras?\b|\bcarrom\b|\b(?:slower|knuckle)[-\s]+balls?\b|\b(?:off|leg)[-\s]?cutters?\b|\bwrong[-\s]?'?uns?\b|\breverse[-\s]swing\w*", re.I),
     "kinds of delivery, such as googlies and slower balls", "a length or a line"),
)
_STAGE = re.compile(r"\b(?:(?:semi|quarter)[-\s]?finals?|finals?|knock[-\s]?outs?|play[-\s]?offs?|eliminators?|qualifiers?|group\s+stages?)\b(?!\s+(?:overs?|balls?|scores?|sessions?|days?|innings|wickets?))", re.I)
_LEAVE_OUT = re.compile(r"\b(?:excluding|except(?:\s+(?:in|for))?|without|not\s+(?:in|counting|including)|outside(?:\s+of)?|other\s+than|leaving\s+out)\s+(?:the\s+)?", re.I)
_LEAVE_PHASE = {"powerplay": r"power\s?play|pp\b", "middle": r"middle", "death": r"death|slog"}
_LEAVE_LEAGUE = re.compile(r"(ipl|bbl|psl|cpl|sa20|ilt20|mlc|lpl|bpl|blast|hundred|t20\s?is?|internationals|leagues?)\b", re.I)
_ODI_CUPS = {1999, 2003, 2011, 2015, 2019, 2023, 2027}  # years with a World Cup of 50 overs and none of 20
_COUNTS_THEM = re.compile(r"\b(?:how\s+(?:many|often|much)|percent\w*|share|most|proportion|number)\b", re.I)
_FUTURE = re.compile(r"\bwho(?:'s|\s+(?:is|will|would|do\s+you\s+think))\b.*\bwin\b|\bpredict\w*\b", re.I)
_TOGETHER = re.compile(r"\b(?:\d+|two|three|four|five|both)\s*\+?\s*(?:centur\w+|hundreds|fifties|half[-\s]centur\w+|five[-\s]?fors)\b.*\bin\s+(?:an?|one|the\s+same|a\s+single)\b.*\b(?:match|innings|game)\b", re.I)
_NOT_THERE = re.compile(r"\b(?:outside(?:\s+of)?|excluding|except(?:\s+(?:at|for))?|not\s+at|away\s+from)\s+(?:the\s+)?(\w+)", re.I)
_LEAST_INNINGS = re.compile(r"\b(?:min(?:imum)?\.?|at\s*least)\s*(?:of\s+)?(\d+)\s*\+?\s*(?:innings|matches|games)\b|\b(\d+)\s*\+\s*(?:innings|matches|games)\b", re.I)
_TWO_SIDES = re.compile(r"^\s*(.+?)\s+(?:v|vs|versus)\.?\s+(.+?)(?:\s+(?:in|at|since|from|by|t20\w*|odis?|tests?|world|wc|series|head|h2h|matches|20\d\d)\b.*)?\s*$", re.I)


def unanswerable(query: str) -> Optional[str]:
    """What to say instead, for a question no filter can answer: better than an answer to another one."""
    if _FUTURE.search(query):
        return "This counts what has happened. For a match to come, open its preview."
    if _TOGETHER.search(query):
        return "Counting how often several players do it in one match isn't possible here yet. Try who has the most."
    for words, what, instead in _NOT_HELD:
        if words.search(query) and _COUNTS_THEM.search(query):
            return f"Our data doesn't have {what}. Try {instead}."
    return None


_NATIONS = {"eng": "England", "ind": "India", "aus": "Australia", "pak": "Pakistan", "nz": "New Zealand", "sa": "South Africa", "rsa": "South Africa", "sl": "Sri Lanka", "srilanka": "Sri Lanka",
            "wi": "West Indies", "windies": "West Indies", "ban": "Bangladesh", "bang": "Bangladesh", "afg": "Afghanistan", "ire": "Ireland", "zim": "Zimbabwe"}


def _side(name: str) -> Optional[str]:
    """A side as the data names it, from its name or short form."""
    from models import INTERNATIONAL_TEAMS_RANKED, teams_mapping

    n = _normalize_text(name)
    known = {_normalize_text(t): t for t in [*INTERNATIONAL_TEAMS_RANKED, *teams_mapping]}
    short = {}
    for full, ab in teams_mapping.items():
        short.setdefault(ab.lower(), full)
    return known.get(n) or _NATIONS.get(n) or short.get(n)


def _apply_exact(query: str, filters: Dict[str, Any], group_by: List[str], warnings: List[str], fmt: Optional[str] = None) -> Tuple[List[str], List[str]]:
    """Conditions the model drops or turns round, read from the question's own words. Returns (group_by, warnings)."""
    dims = list(filters.get("dimension_filters") or [])
    away = _NOT_THERE.search(query)
    if away and filters.get("venue") and away.group(1).lower() in filters["venue"].lower():
        dims.append(f"venue:ne:{filters.pop('venue')}")
        warnings = [w for w in warnings if away.group(1).lower() not in w.lower()]
    for words, what, _ in _NOT_HELD:
        hit = words.search(query)
        if hit:
            warnings = [*(w for w in warnings if hit.group(0).lower() not in w.lower()), f"Couldn't apply: {hit.group(0)}. Our data doesn't have {what}"]
    for m in _LEAVE_OUT.finditer(query):
        rest = query[m.end():]
        phase = next((k for k, w in _LEAVE_PHASE.items() if re.match(w, rest, re.I)), None)
        league = _LEAVE_LEAGUE.match(rest)
        if phase and fmt in (None, "T20", "ODI"):
            spec = next(p for p in get_format(fmt or "T20").phases if p.key == phase)
            filters.pop("over_min", None), filters.pop("over_max", None)
            warnings = [w for w in warnings if not re.search(_LEAVE_PHASE[phase], w, re.I)]
            if phase == "powerplay":
                filters["over_min"] = spec.end_over + 1
            elif phase == "death":
                filters["over_max"] = spec.start_over - 1
            else:
                warnings.append("Couldn't apply: leaving out the middle overs")
        elif league:
            warnings = [*(w for w in warnings if league.group(1).lower() not in w.lower()), f"Couldn't apply: leaving out {league.group(1)}. Pick the competitions to keep instead"]
            filters["leagues"] = [lg for lg in filters.get("leagues") or [] if league.group(1).lower() not in lg.lower()]
            if not filters["leagues"]:
                filters.pop("leagues")
    stage = _STAGE.search(query)
    if stage:
        warnings = [*(w for w in warnings if stage.group(0).lower() not in w.lower()), f"Couldn't apply: {stage.group(0)}. Our data doesn't have the stage of a tournament"]
    least = _LEAST_INNINGS.search(query)
    if least:
        filters["having"] = [*(h for h in filters.get("having") or [] if not h.startswith("innings_count:")), f"innings_count:gte:{least.group(1) or least.group(2)}"]
        warnings = [w for w in warnings if not re.search(r"\d+\s*\+?\s*(?:innings|matches|games)", w)]
    both = _TWO_SIDES.match(query)
    sides = [_side(n) for n in both.groups()] if both else []
    if len(sides) == 2 and all(sides) and set(sides) <= {*(filters.get("batting_teams") or []), *(filters.get("bowling_teams") or []), *(filters.get("teams") or [])}:
        # The model set the two sides itself, and may still say it couldn't.
        warnings = [w for w in warnings if not re.search(r"\bv(?:s|ersus)?\b", w)]
    if not any(filters.get(k) for k in ("batters", "bowlers", "players", "teams", "batting_teams", "bowling_teams")):
        if len(sides) == 2 and all(sides) and sides[0] != sides[1]:
            filters["batting_teams"], filters["bowling_teams"] = list(sides), list(sides)
            warnings = [w for w in warnings if not re.search(r"\bv(?:s|ersus)?\b", w)]
            if not group_by or set(group_by) <= {"match_id", "innings", "batting_team", "bowling_team", "year"}:
                group_by = ["match_id", "innings", "batting_team"]
    if dims:
        filters["dimension_filters"] = dims
    return group_by, warnings


def _post_process_result(query: str, result: Dict[str, Any], page_format: Optional[str] = None) -> Dict[str, Any]:
    filters = result.get("filters", {}) or {}
    group_by = result.get("group_by", []) or []
    q_lower = (query or "").lower()

    # Milestone batting rules, e.g. "virat kohli 100+ scores".
    # Per-innings totals come from grouping deliveries by (match_id, innings, batter).
    runs_plus_match = re.search(r"\b(\d+)\s*\+\s*(?:score|scores|run|runs)\b", q_lower)
    if runs_plus_match:
        filters["min_runs"] = max(0, int(runs_plus_match.group(1)))
        for col in ("match_id", "innings", "batter"):
            group_by = _append_group_by(group_by, col)

    # Bowling milestone rules, including wicketless asks.
    wickets_plus_match = re.search(r"\b(\d+)\s*\+\s*wickets?\b", q_lower)
    if wickets_plus_match:
        filters["min_wickets"] = max(0, int(wickets_plus_match.group(1)))
        for col in ("match_id", "innings", "bowler"):
            group_by = _append_group_by(group_by, col)

    if re.search(r"\b(wicketless|0\s*wickets?|without\s+a\s+wicket)\b", q_lower):
        filters["max_wickets"] = 0
        for col in ("match_id", "innings", "bowler"):
            group_by = _append_group_by(group_by, col)

    # Venue inference and canonicalization.
    inferred_venue = _infer_venue_from_query(_strip_team_names(query))
    if inferred_venue:
        filters["venue"] = VENUE_STANDARDIZATION.get(inferred_venue, inferred_venue)
        explicit_venue_grouping = bool(
            ("grouped by" in q_lower and "venue" in q_lower)
            or ("group by" in q_lower and "venue" in q_lower)
            or
            re.search(r"\b(group(?:ed)?\s+by|by)\s+venue\b", q_lower)
            or re.search(r"\bvenue[-\s]?wise\b", q_lower)
        )
        if not explicit_venue_grouping:
            group_by = [col for col in group_by if col != "venue"]

    # Toss analysis: replace match_outcome with toss_match_outcome when toss context detected.
    if "toss" in q_lower and "match_outcome" in group_by:
        group_by = [("toss_match_outcome" if c == "match_outcome" else c) for c in group_by]

    # Since-date normalization: keep start_date, drop end_date unless explicitly bounded.
    if "since" in q_lower and not _contains_explicit_end_bound(query):
        since_date_match = re.search(r"\bsince\s+(\d{4}-\d{2}-\d{2})\b", q_lower)
        since_year_match = re.search(r"\bsince\s+(20\d{2})\b", q_lower)
        if since_date_match:
            filters["start_date"] = since_date_match.group(1)
        elif since_year_match:
            filters["start_date"] = f"{since_year_match.group(1)}-01-01"
        filters.pop("end_date", None)

    # No automatic ball floor on named players' own breakdowns: it hid their small buckets (a 20-ball floor
    # on "Kusal Mendis wagon zones"). A floor the user asked for, or a comparison against others, stays.
    if (filters.get("min_balls") is not None and (filters.get("batters") or filters.get("bowlers"))
            and not _BALL_FLOOR_ASKED.search(q_lower) and not _COMPARES_OTHERS.search(q_lower)):
        filters.pop("min_balls", None)

    # "ODI" is a format, not a competition; the model sometimes added the T20I league to ODI questions.
    if re.search(r"\bodis?\b|\bone[-\s]day\b", q_lower) and not re.search(r"\bt20", q_lower):
        leagues = [lg for lg in (filters.get("leagues") or []) if lg != "T20I"]
        if leagues:
            filters["leagues"] = leagues
        else:
            filters.pop("leagues", None)

    # Format: the question's own wins over the page's. Phases and the over cap follow it, from format_config
    # (an ODI powerplay is overs 0-9, not T20's 0-5). result["format"] tells the page to switch format.
    question_format = _question_format(q_lower, filters)
    cup_years = {int(y) for y in re.findall(r"\b(?:19|20)\d\d\b", q_lower)}
    if question_format is None and cup_years and cup_years <= _ODI_CUPS and re.search(r"\b(?:world\s*cups?|wcs?)\b", q_lower):
        question_format = "ODI"
    result["format"] = question_format
    run_format = question_format or (page_format if page_format in _PAGE_FORMATS else None)
    if run_format == "ALL":  # one row a format, never added together
        run_format = None
        if "format" not in group_by:
            group_by = [*group_by, "format"]
    spec = get_format(run_format) if run_format else get_format("T20")
    phases_named = [key for key, pattern in _PHASE_PATTERNS.items() if pattern.search(q_lower)]
    if len(phases_named) == 1 and not _EXPLICIT_OVERS.search(q_lower) and "phase" not in group_by:
        phase = next((p for p in spec.phases if p.key == phases_named[0]), None)
        if phase is not None:  # Tests have no powerplay
            filters["over_min"] = phase.start_over
            if phase.end_over is None:
                filters.pop("over_max", None)
            else:
                filters["over_max"] = phase.end_over
    if run_format:
        cap = effective_over_max(spec)
        for key in ("over_min", "over_max"):
            if filters.get(key) is not None:
                filters[key] = min(int(filters[key]), cap)
        if "format" in group_by:  # one format pinned: grouping by it is a single row
            group_by = [g for g in group_by if g != "format"]

    unmet: List[str] = []
    group_by = _apply_conditions(q_lower, filters, group_by, "ALL" if question_format == "ALL" else run_format or page_format, unmet)
    group_by = _apply_countries(q_lower, filters, group_by)
    if unmet or filters.get("dimension_filters") or set(group_by) & {*MATCH_DIMENSIONS, "phase"}:
        # The model may still list what was just applied.
        result["warnings"] = [w for w in result.get("warnings") or []
                              if not (w.startswith("Couldn't apply:") and (_CONDITION_WORDS.search(w) or _PLAYED_IN.search(w.lower())
                                                                                           and any(f.startswith("country:") for f in filters.get("dimension_filters") or [])))] + unmet

    group_by, result["warnings"] = _apply_exact(query, filters, group_by, list(result.get("warnings") or []), run_format if run_format in ("T20", "ODI", "TEST") else None)

    # Catches: where they were taken is a map, who took them a list. With a fielder named and nothing to split by, his map.
    by_fielder = any(f.startswith("fielder:") for f in filters.get("dimension_filters") or [])
    if _WHERE_CAUGHT.search(q_lower) or (by_fielder and not set(group_by) - {"batter", "bowler", "fielder", "format"} and "catch" in q_lower
                                         and not re.search(r"\b(?:off|by)\s+(?:which|each)\b|\bhow\s+many\b", q_lower)):
        group_by, filters["dismissal"] = list(CATCH_MAP), ["caught"]
        filters.pop("min_balls", None)
        filters.pop("min_wickets", None)
    elif _WHO_CATCHES.search(q_lower) and "catch" in q_lower or ("fielder" in group_by):
        split = [g for g in group_by if g in ("year", "format", "bowl_kind", "phase", "innings")]
        group_by, filters["dismissal"] = ["fielder", *split], filters.get("dismissal") or ["caught"]
        filters.pop("min_balls", None)
        filters.pop("min_wickets", None)

    if question_format:  # the model has no filter for the format and may list it, though it's applied
        result["warnings"] = [w for w in result.get("warnings") or [] if not _FORMAT_ONLY.match(w)]

    # Relative windows ("last 3 years", "this year") from today's date, not the model's.
    if not _contains_explicit_end_bound(query):
        window = _relative_date_window(q_lower, _today())
        if window:
            filters["start_date"] = window["start_date"]
            if window["end_date"]:
                filters["end_date"] = window["end_date"]
            else:
                filters.pop("end_date", None)

    # Chase/win team queries: add match-level grouping and ensure filters
    chase_match = re.search(r"\bchas(e|ing)\b", q_lower)
    win_loss_match = re.search(r"\b(wins?|won|loss(?:es)?|lost)\b", q_lower)
    if chase_match and win_loss_match:
        if not filters.get("is_chase"):
            filters["is_chase"] = True
        # Set match_outcome if not already set
        if not filters.get("match_outcome"):
            wl = win_loss_match.group(1)
            if wl in ("win", "wins", "won"):
                filters["match_outcome"] = ["win"]
            elif wl in ("loss", "losses", "lost"):
                filters["match_outcome"] = ["loss"]
        if filters.get("batting_teams") or filters.get("teams"):
            group_by = _append_group_by(group_by, "match_id")
            group_by = _append_group_by(group_by, "batting_team")
            group_by = _append_group_by(group_by, "bowling_team")

    # batting_stats/bowling_stats are deprecated — always delivery mode now.
    filters["query_mode"] = "delivery"

    # Wicket filters require bowler grouping (delivery mode aggregates wickets
    # per group; without a bowler-level group they don't make sense).
    if filters.get("min_wickets") is not None or filters.get("max_wickets") is not None:
        if "bowler" not in group_by:
            filters.pop("min_wickets", None)
            filters.pop("max_wickets", None)

    summary = _build_explanation(filters, group_by)
    interpretation = result.get("interpretation") if isinstance(result.get("interpretation"), dict) else {}
    if not interpretation:
        interpretation = _sanitize_interpretation(
            parsed={},
            query=query,
            filters=filters,
            fallback_summary=summary,
            fallback_suggestions=_sanitize_suggestions(result.get("suggestions")),
        )
    interpretation["summary"] = summary
    if not isinstance(interpretation.get("parsed_entities"), list) or not interpretation.get("parsed_entities"):
        interpretation["parsed_entities"] = _derive_entities_from_filters(filters, query)
    if result.get("format"):
        interpretation["parsed_entities"].append({"type": "filter", "value": f"format: {result['format']}"})
    interpretation["suggestions"] = _sanitize_suggestions(
        interpretation.get("suggestions") or result.get("suggestions")
    )
    recommended_columns = _resolve_recommended_columns(
        raw_columns=result.get("recommended_columns"),
        query=query,
        filters=filters,
    )
    recommended_chart = _sanitize_recommended_chart(
        raw_chart=result.get("recommended_chart"),
        query=query,
        filters=filters,
        group_by=group_by,
        recommended_columns=recommended_columns,
    )

    result["filters"] = filters
    result["group_by"] = group_by
    result["explanation"] = summary
    result["suggestions"] = interpretation["suggestions"]
    result["recommended_columns"] = recommended_columns
    result["recommended_chart"] = recommended_chart
    result["interpretation"] = interpretation
    return result


_MOHAMMAD = {"mohd", "md", "mohammed", "muhammad", "mohamed", "mohammad", "muhammed"}


def _name_tokens(name: str) -> List[str]:
    tokens = [t for t in re.sub(r"[^a-z ]+", " ", (name or "").lower()).split() if t]
    return ["mohammad" if t in _MOHAMMAD else t for t in tokens]  # "Mohd Nabi" is Mohammad Nabi


def _similar(a: str, b: str) -> float:
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio()


def plausible_player_match(asked: str, found: str) -> bool:
    """Whether a nearby name the search found is plausibly the player asked about, not a namesake.

    "noor ahmda" ~ Noor Ahmad, "Cam Green" ~ Cameron Green and "Varun chakraborty" ~ Varun Chakaravarthy pass; "Sahil Parakh"
    -> Sahil Lotra, "Luvnith Sisodiya" -> Prem Sisodiya and "Siddharth Joon" -> S Siddharth (3 Dec 2026) don't, nor does
    "Rohit Sharma" -> Mohit Sharma or "Mohammad Nabi" -> Mohammad Naim.
    """
    a, f = _name_tokens(asked), _name_tokens(found)
    if not a or not f:
        return False
    if len(a) == 1:  # a surname or a known-as name: "Narine", "Raghuvanshi"
        return any(_similar(a[0], t) >= 0.8 for t in f)
    # A leading initial on the stored name the question didn't give: "Sai Sudharsan" ~ "B Sai Sudharsan".
    if len(f) > len(a) and len(f[0]) <= 2 and len(a[0]) > 2:
        f = f[1:]
    a_first, a_last, f_first, f_last = a[0], a[-1], f[0], f[-1]
    first_ok = (
        a_first == f_first
        or ((len(a_first) <= 2 or len(f_first) <= 2) and a_first[0] == f_first[0])  # initials: "JJ Bumrah"
        or a_first.startswith(f_first) or f_first.startswith(a_first)  # "Cam" / "Cameron"
        # A slip, same first letter: "Fin" / "Finn", "Gurjanpeet" / "Gurjapneet" (not Rohit / Mohit)
        or (a_first[0] == f_first[0] and _similar(a_first, f_first) >= 0.8)
    )
    if first_ok and _similar(a_last, f_last) >= 0.8:
        return True
    # Same first name, a long surname spelt several ways: "Chakraborty" / "Chakaravarthy" (not Nabi / Naim).
    return (a_first == f_first and len(a_first) > 2 and len(a_last) >= 6 and a_last[0] == f_last[0]
            and _similar(a_last, f_last) >= 0.7)


def stored_player_name(name: str, db: Session) -> Optional[str]:
    """The name as the data holds it, when it is there exactly (any case): the alias map, then the ball data.

    The fuzzy search reads the players table, which lacks many domestic players (Sahil Parakh, Vikalp Tiwari, Sarthak Ranjan
    in SMAT 2026), so they used to resolve to someone else.
    """
    clean = re.sub(r"\s+", " ", (name or "").strip())
    if len(clean) < 3:
        return None
    row = db.execute(text("SELECT canonical_name FROM player_alias_map WHERE name_key = :k"), {"k": clean.lower()}).first()
    if row and row[0]:
        return row[0]
    spellings = list(dict.fromkeys([clean, clean.title(), " ".join(w[:1].upper() + w[1:] for w in clean.split())]))
    for column in ("bat", "bowl"):
        row = db.execute(text(f"SELECT {column} FROM delivery_details WHERE {column} = ANY(:names) LIMIT 1"),
                         {"names": spellings}).first()
        if row and row[0]:
            return row[0]
    return None


def player_ball_counts(name: str, db: Session) -> Dict[str, int]:
    """Balls faced and bowled in the ball data (both indexed; no cap, so all-rounders don't tie)."""
    return {column: int(db.execute(text(f"SELECT COUNT(*) FROM delivery_details WHERE {column} = :n"), {"n": name}).scalar() or 0)
            for column in ("bat", "bowl")}


def _rollback(db: Session) -> None:
    try:
        db.rollback()  # a failed statement leaves the transaction aborted for every later lookup
    except Exception:
        pass


def resolve_player_name(name: str, db: Session, errors: Optional[List[str]] = None) -> Optional[str]:
    """One asked-for player as the data names him, or None when nobody plausible matches."""
    from services.player_aliases import search_players_with_aliases

    try:
        exact = stored_player_name(name, db)
        if exact:
            return exact
        found = [c["display_name"] for c in search_players_with_aliases(name, db, limit=20)]
        plausible = [c for c in dict.fromkeys(found) if plausible_player_match(name, c)]
        # Whole-word hits first ("Narine" is Sunil Narine, not Narsingh Deonarine); among several ("kohli": Taruwar and Virat,
        # "chahar", "pandya") the one with the most balls, as the search itself sorts alphabetically.
        asked = set(_name_tokens(name))
        pool = [c for c in plausible if asked <= set(_name_tokens(c))] or plausible
        if len(pool) > 1:
            pool.sort(key=lambda c: -sum(player_ball_counts(c, db).values()))
        return pool[0] if pool else None
    except Exception as e:
        logger.warning(f"Failed to resolve player name '{name}': {e}")
        _rollback(db)
        if errors is not None:
            errors.append(name)
        return name  # the database is unreachable: leave the name as asked, the run will say


def resolve_player_names(names: List[str], db: Session, unmatched: Optional[List[str]] = None,
                         errors: Optional[List[str]] = None) -> List[str]:
    """Resolve LLM-generated player names against the database.

    A name nobody plausible matches stays as asked (it finds no balls) and goes on `unmatched`, so the answer can say so
    instead of quietly showing another player. A name whose lookup failed goes on `errors` (the parse isn't cached).
    """
    resolved = []
    for name in names:
        found = resolve_player_name(name, db, errors)
        if found is None:
            resolved.append(name)
            if unmatched is not None:
                unmatched.append(name)
        else:
            resolved.append(found)
    return list(dict.fromkeys(resolved))


def _hash_ip(ip_address: Optional[str]) -> Optional[str]:
    if not ip_address:
        return None
    salt = os.getenv("NL_QUERY_IP_SALT", "")
    return hashlib.sha256(f"{salt}:{ip_address}".encode("utf-8")).hexdigest()


def persist_nl_query_log(
    query_text: str,
    parse_result: Dict[str, Any],
    ip_address: Optional[str],
    execution_time_ms: Optional[int],
    model_used: str = DEFAULT_NL2QUERY_MODEL,
    db: Optional[Session] = None,
    log_ref: Optional[str] = None,
) -> Optional[int]:
    """Persist one NL query parse log row. Never raises to caller.

    With a log_ref a run is expected to follow (record_nl_run), so a successful parse leaves
    execution_success NULL until that run says how it went.
    """
    owns_session = db is None
    session = db
    if session is None:
        try:
            from database import SessionLocal  # local import to avoid tight startup coupling
            session = SessionLocal()
        except Exception as exc:
            logger.warning("Unable to open DB session for NL query logging: %s", exc)
            return None

    filters = parse_result.get("filters") if isinstance(parse_result.get("filters"), dict) else {}
    group_by = parse_result.get("group_by") if isinstance(parse_result.get("group_by"), list) else []
    # Serialize JSON fields explicitly for raw text(...) SQL + psycopg2 compatibility.
    parsed_filters_json = json.dumps(filters, ensure_ascii=True)
    group_by_json = json.dumps(group_by, ensure_ascii=True)
    query_mode = parse_result.get("query_mode") or filters.get("query_mode")
    query_mode = str(query_mode).strip() if query_mode is not None else None
    if not query_mode:
        query_mode = None
    confidence = parse_result.get("confidence")
    confidence = str(confidence) if confidence is not None else None
    explanation = parse_result.get("explanation")
    explanation = str(explanation) if explanation is not None else None
    success = bool(parse_result.get("success"))
    execution_success: Optional[bool] = None if (log_ref and success) else success
    row_count = parse_result.get("result_row_count")
    row_count = int(row_count) if isinstance(row_count, int) else None

    # Token usage from _meta
    api_meta = parse_result.get("_meta") or {}
    actual_model = api_meta.get("model_used") or model_used
    prompt_tokens = api_meta.get("prompt_tokens")
    prompt_tokens = int(prompt_tokens) if prompt_tokens is not None else None
    completion_tokens = api_meta.get("completion_tokens")
    completion_tokens = int(completion_tokens) if completion_tokens is not None else None
    estimated_cost = api_meta.get("estimated_cost_usd")
    estimated_cost = float(estimated_cost) if estimated_cost is not None else None

    try:
        insert_result = session.execute(
            text(
                """
                INSERT INTO nl_query_log (
                    query_text,
                    parsed_filters,
                    query_mode,
                    group_by,
                    explanation,
                    confidence,
                    model_used,
                    execution_success,
                    result_row_count,
                    ip_hash,
                    execution_time_ms,
                    prompt_tokens,
                    completion_tokens,
                    estimated_cost_usd,
                    log_ref
                )
                VALUES (
                    :query_text,
                    CAST(:parsed_filters AS JSONB),
                    :query_mode,
                    CAST(:group_by AS JSONB),
                    :explanation,
                    :confidence,
                    :model_used,
                    :execution_success,
                    :result_row_count,
                    :ip_hash,
                    :execution_time_ms,
                    :prompt_tokens,
                    :completion_tokens,
                    :estimated_cost_usd,
                    :log_ref
                )
                RETURNING id
                """
            ),
            {
                "query_text": query_text.strip(),
                "parsed_filters": parsed_filters_json,
                "query_mode": query_mode,
                "group_by": group_by_json,
                "explanation": explanation,
                "confidence": confidence,
                "model_used": actual_model,
                "execution_success": execution_success,
                "result_row_count": row_count,
                "ip_hash": _hash_ip(ip_address),
                "execution_time_ms": int(execution_time_ms) if execution_time_ms is not None else None,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "estimated_cost_usd": estimated_cost,
                "log_ref": log_ref,
            },
        )
        new_row = insert_result.fetchone()
        session.commit()
        if new_row is None:
            return None
        return int(new_row[0])
    except Exception as exc:
        logger.warning("Skipping nl_query_log insert due to write error: %s", exc)
        try:
            session.rollback()
        except Exception:
            pass
        return None
    finally:
        if owns_session and session is not None:
            try:
                session.close()
            except Exception:
                pass


def log_nl_query_event_background(
    query_text: str,
    parse_result: Dict[str, Any],
    ip_address: Optional[str],
    execution_time_ms: Optional[int],
    log_ref: Optional[str] = None,
) -> Optional[int]:
    """Background task wrapper for non-blocking query logging."""
    return persist_nl_query_log(
        query_text=query_text,
        parse_result=parse_result,
        ip_address=ip_address,
        execution_time_ms=execution_time_ms,
        model_used=DEFAULT_NL2QUERY_MODEL,
        db=None,
        log_ref=log_ref,
    )


def new_log_ref() -> str:
    return uuid.uuid4().hex


RUN_STATUSES = {"ok", "empty", "error", "refused", "no_chart"}


def record_nl_run(log_ref: Optional[str], status: str, rows: Optional[int] = None, ms: Optional[int] = None,
                  error: Optional[str] = None) -> None:
    """What happened when a parsed question was run: the query builder's /query/deliveries call or a
    graphic attempt. Best effort and off the request path (services/usage_log); the first run's
    outcome is kept, later runs only bump run_count."""
    if not log_ref or status not in RUN_STATUSES:
        return
    from services.usage_log import enqueue

    enqueue("nl_run", {"log_ref": str(log_ref)[:32], "status": status, "ok": status in ("ok", "empty"),
                       "rows": rows, "ms": ms, "error": (error or None) and str(error)[:500]})


def update_nl_query_feedback(
    query_text: str,
    feedback: str,
    ip_address: Optional[str],
    db: Session,
    refined_query_text: Optional[str] = None,
    execution_success: Optional[bool] = None,
    result_row_count: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """Update feedback fields on the latest matching log row."""
    normalized_query = (query_text or "").strip()
    if not normalized_query:
        return None

    feedback_value = (feedback or "").strip().lower()
    if feedback_value not in {"good", "bad", "refined"}:
        return None

    ip_hash = _hash_ip(ip_address)
    target_row = None

    try:
        if ip_hash:
            target_row = db.execute(
                text(
                    """
                    SELECT id
                    FROM nl_query_log
                    WHERE query_text = :query_text
                      AND ip_hash = :ip_hash
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                ),
                {"query_text": normalized_query, "ip_hash": ip_hash},
            ).fetchone()

        if target_row is None:
            target_row = db.execute(
                text(
                    """
                    SELECT id
                    FROM nl_query_log
                    WHERE query_text = :query_text
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                ),
                {"query_text": normalized_query},
            ).fetchone()

        if target_row is None:
            return None

        query_log_id = int(target_row[0])
        db.execute(
            text(
                """
                UPDATE nl_query_log
                SET
                    user_feedback = :user_feedback,
                    refined_query_text = COALESCE(:refined_query_text, refined_query_text),
                    execution_success = COALESCE(:execution_success, execution_success),
                    result_row_count = COALESCE(:result_row_count, result_row_count)
                WHERE id = :id
                """
            ),
            {
                "id": query_log_id,
                "user_feedback": feedback_value,
                "refined_query_text": refined_query_text.strip() if refined_query_text else None,
                "execution_success": execution_success,
                "result_row_count": int(result_row_count) if isinstance(result_row_count, int) else None,
            },
        )
        db.commit()

        return {
            "query_log_id": query_log_id,
            "feedback": feedback_value,
        }
    except Exception as exc:
        logger.debug("Failed to update nl_query_log feedback: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        return None


_BARE_NAME = re.compile(r"^[a-z][a-z .'-]{1,40}$")
# Words that make a short question something other than a name ("ipl 2026", "India", "eden gardens" stay as they were).
_NOT_A_NAME = re.compile(
    r"\b(ipl|bbl|psl|cpl|smat|t20i?s?|odis?|world|cup|final|india|vs|v|team|teams|venue|stadium|ground|gardens|kings|"
    r"indians|royals|capitals|titans|giants|riders|challengers|sunrisers|batters?|bowlers?|overs?|death|powerplay|middle|"
    r"spin|spinners?|pace|pacers?|seam|sixes|fours|runs|wickets?|strike|economy|average|impact|wpa|raa|chase|chasing)\b"
)


def _bare_player_name(query: str, result: Dict[str, Any], db: Session, errors: Optional[List[str]] = None) -> None:
    """A question that is only a player's name ("Jasprit Bumrah", "kohli", "Narine") is his record, as a batter or a bowler
    by where most of his balls are. The model used to return nothing for these, and the page showed nothing (5 Dec 2026).
    """
    filters = result.get("filters") or {}
    if any(v not in (None, [], "", False) for k, v in filters.items() if k != "query_mode"):
        return  # the model read something: leave it
    q = re.sub(r"\s+", " ", (query or "").strip().lower())
    if not _BARE_NAME.match(q) or len(q.split()) > 4 or _NOT_A_NAME.search(q):
        return
    name = resolve_player_name(q, db, errors)
    if not name or (errors and q in errors):
        return
    try:
        counts = player_ball_counts(name, db)
    except Exception as e:
        logger.warning(f"Failed to count balls for '{name}': {e}")
        _rollback(db)
        if errors is not None:
            errors.append(name)
        return
    if not counts["bat"] and not counts["bowl"]:
        return
    key, group = ("bowlers", "bowler") if counts["bowl"] > counts["bat"] else ("batters", "batter")
    filters[key] = [name]
    result["filters"] = filters
    result["group_by"] = [group]
    result["confidence"] = "medium"


def parse_nl_query(query: str, db: Optional[Session] = None, fmt: Optional[str] = None) -> Dict[str, Any]:
    """Parse a natural language query into structured filters.

    Returns validated filters, group_by, explanation, confidence, suggestions,
    recommended columns, recommended chart, and a structured interpretation payload.
    """
    if not query or not query.strip():
        return {
            "success": False,
            "error": "Empty query",
            "filters": {},
            "group_by": [],
            "explanation": "",
            "confidence": "low",
            "suggestions": ["Try a query like 'Kohli vs spin in death overs'"],
            "recommended_columns": [],
            "recommended_chart": None,
            "interpretation": {
                "summary": "",
                "parsed_entities": [],
                "suggestions": ["Try a query like 'Kohli vs spin in death overs'"],
            },
        }

    no = unanswerable(query)
    if no:
        return {"success": False, "error": no, "filters": {}, "group_by": [], "explanation": "", "confidence": "low", "suggestions": [], "recommended_columns": [], "recommended_chart": None,
                "interpretation": {"summary": "", "parsed_entities": [], "suggestions": []}}
    page_format = fmt.upper() if isinstance(fmt, str) and fmt.upper() in _PAGE_FORMATS else None
    cache_query = f"{page_format or 'ALL'}|{query}"
    cached = _get_cached(cache_query)
    if cached:
        return cached

    try:
        few_shot_examples: List[Dict[str, Any]] = []
        if db is not None:
            few_shot_examples = get_few_shot_examples(query, db=db, limit=MAX_FEW_SHOT_EXAMPLES)

        try:
            raw = call_openai(query, few_shot_examples=few_shot_examples, model=MODEL_PRIMARY,
                              reasoning_effort=REASONING_EFFORT, service_tier=select_service_tier(db),
                              page_format=page_format, timeout_seconds=PRIMARY_TIMEOUT_SECONDS)
        except OpenAIError as exc:
            # An outage, timeout or rate limit on the primary: the fallback model, standard tier.
            logger.warning("NL parse on %s failed (%r); retrying on %s", MODEL_PRIMARY, exc, MODEL_FALLBACK)
            raw = call_openai(query, few_shot_examples=few_shot_examples, model=MODEL_FALLBACK,
                              reasoning_effort=REASONING_EFFORT, page_format=page_format)

        # Extract and preserve _meta from OpenAI response before validation strips it
        api_meta = raw.pop("_meta", None) or {}

        result = validate_filters(raw, query=query)

        # Attach _meta for logging downstream
        result["_meta"] = api_meta

        # Resolve player names against DB if session available
        unmatched: List[str] = []
        lookup_errors: List[str] = []
        if db is not None:
            filters = result["filters"]
            dims = filters.get("dimension_filters") or []
            for i, f in enumerate(dims):
                if f.startswith("fielder:in:"):
                    found = resolve_player_names(f.split(":", 2)[2].split("|"), db, unmatched, lookup_errors)
                    dims[i] = f"fielder:in:{'|'.join(found)}" if found else None
            if None in dims:
                filters["dimension_filters"] = [f for f in dims if f]
            for key in ["batters", "bowlers", "players"]:
                if key in filters and isinstance(filters[key], list):
                    filters[key] = resolve_player_names(filters[key], db, unmatched, lookup_errors)
            _bare_player_name(query, result, db, lookup_errors)

        result = _post_process_result(query, result, page_format=page_format)
        if unmatched:
            result["warnings"] = [*(result.get("warnings") or []),
                                  *(f"No player called {name} in our data" for name in unmatched)]
        result["success"] = True

        if not lookup_errors:  # a name the database couldn't look up this time shouldn't stick for the cache's life
            _set_cache(cache_query, result)
        return result

    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse LLM response: {e}")
        return {
            "success": False,
            "error": "Failed to parse LLM response",
            "filters": {},
            "group_by": [],
            "explanation": "",
            "confidence": "low",
            "suggestions": ["Try rephrasing your query"],
            "recommended_columns": [],
            "recommended_chart": None,
            "interpretation": {
                "summary": "",
                "parsed_entities": [],
                "suggestions": ["Try rephrasing your query"],
            },
        }
    except Exception as e:
        logger.error(f"NL query parsing error: {e}")
        return {
            "success": False,
            "error": str(e),
            "filters": {},
            "group_by": [],
            "explanation": "",
            "confidence": "low",
            "suggestions": ["Try rephrasing your query"],
            "recommended_columns": [],
            "recommended_chart": None,
            "interpretation": {
                "summary": "",
                "parsed_entities": [],
                "suggestions": ["Try rephrasing your query"],
            },
        }


def get_example_queries() -> List[Dict[str, str]]:
    """Return example queries for the UI."""
    return EXAMPLE_QUERIES
