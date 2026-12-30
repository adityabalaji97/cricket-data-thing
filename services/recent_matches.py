from sqlalchemy.sql import text
from fastapi import HTTPException
from typing import Any, Dict, List, Optional
from datetime import date, datetime, timedelta
from models import teams_mapping, leagues_mapping, INTERNATIONAL_TEAMS_RANKED
from services.competition_aliases import canonical_competition, canonical_sql, variants_for


DETAILS_START_DATE = date(2015, 1, 1)
IPL_COMPETITIONS = ("IPL", "Indian Premier League")


# `matches.match_type` distinguishes international from league cricket -- it says nothing about
# format. Labelling every international "T20I" is why ODIs showed up on the landing page as
# T20Is, scores of 183/10 (48.5) and all. The bucket has to come from m.format.
#
# Mirrors competition_normalizer.DEFAULT_BUCKET; kept as SQL here because the grouping and the
# label are both decided inside the query.
INTERNATIONAL_LABEL_SQL = """
                            CASE UPPER(COALESCE(m.format, 'T20'))
                                WHEN 'ODI' THEN 'ODI'
                                WHEN 'TEST' THEN 'Test'
                                ELSE 'T20I'
                            END"""

INTERNATIONAL_BUCKETS = ("T20I", "ODI", "Test")

#: Generated from services.competition_aliases so SQL grouping and Python labelling agree.
COMPETITION_CANONICAL_SQL = canonical_sql("m.competition")


def _international_label(fmt: Optional[str]) -> str:
    """Python-side twin of INTERNATIONAL_LABEL_SQL."""
    normalized = (fmt or "T20").upper()
    if normalized == "ODI":
        return "ODI"
    if normalized == "TEST":
        return "Test"
    return "T20I"


def _iso_date(value: Any) -> Optional[str]:
    return value.isoformat() if value else None


def _display_competition(competition: Optional[str], is_t20i: bool = False,
                         fmt: Optional[str] = None) -> Optional[str]:
    if is_t20i:
        return _international_label(fmt)
    competition = _canonical_competition_key(competition)
    return leagues_mapping.get(competition, competition)


def _canonical_competition_key(competition: Optional[str]) -> Optional[str]:
    """Collapse the feed's competition aliases to one key.

    Previously only IPL was special-cased, so "Big Bash League" and "BBL" were separate groups
    with separate filter entries, and each returned only its own share of the league's matches.
    """
    if not competition:
        return competition
    return canonical_competition(str(competition).strip())


def _competition_values_for_key(competition: str) -> List[str]:
    """Every raw competition value a canonical key should match in the WHERE clause."""
    key = _canonical_competition_key(competition)
    if key == "IPL":
        # IPL_COMPETITIONS additionally covers the franchise's historical names.
        return list(dict.fromkeys([*IPL_COMPETITIONS, *variants_for(key)]))
    return variants_for(key) or [competition]


def _balls_to_overs(balls: int) -> str:
    return f"{int(balls or 0) // 6}.{int(balls or 0) % 6}"


def _score_label(score: Optional[Dict[str, Any]]) -> Optional[str]:
    if score and score.get("line"):  # a Test: the side's innings together
        return score["line"]
    if not score:
        return None
    return f"{score['runs']}/{score['wickets']} ({score['overs']})"


def _winner_display(winner: Optional[str]) -> Optional[str]:
    return teams_mapping.get(winner, winner) if winner else None


def _same_team(left: Optional[str], right: Optional[str]) -> bool:
    if not left or not right:
        return False
    left_values = {str(left).lower(), str(teams_mapping.get(left, left)).lower()}
    right_values = {str(right).lower(), str(teams_mapping.get(right, right)).lower()}
    return bool(left_values & right_values)


def _result_text_from_summary(row: Any, innings_scores: List[Dict[str, Any]]) -> str:
    winner = getattr(row, "winner", None)
    winner_label = _winner_display(winner)
    outcome = getattr(row, "outcome", None) or {}
    if not winner_label:
        how = outcome if isinstance(outcome, dict) else {}
        if how.get("result") == "tie":
            over = _winner_display(how.get("eliminator") or how.get("bowl_out"))
            return f"Tied; {over} won the {'bowl-out' if how.get('bowl_out') else 'super over'}" if over else "Tied"
        return "No result" if how.get("result") == "no result" else "Result unavailable"

    by = outcome.get("by") if isinstance(outcome, dict) else None
    if isinstance(by, dict):
        if by.get("runs"):
            return f"{winner_label} won by {by['runs']} run{'' if int(by['runs']) == 1 else 's'}"
        if by.get("wickets"):
            return f"{winner_label} won by {by['wickets']} wicket{'' if int(by['wickets']) == 1 else 's'}"

    if len(innings_scores) >= 2:
        first, second = innings_scores[0], innings_scores[1]
        if _same_team(first.get("team"), winner):
            margin = int(first.get("runs") or 0) - int(second.get("runs") or 0)
            if margin > 0:
                return f"{winner_label} won by {margin} run{'' if margin == 1 else 's'}"
        if _same_team(second.get("team"), winner):
            wickets_left = 10 - int(second.get("wickets") or 0)
            if wickets_left > 0:
                return f"{winner_label} won by {wickets_left} wicket{'' if wickets_left == 1 else 's'}"

    return f"{winner_label} won"


def _format_match(row: Any, *, is_t20i: bool = False, score_summary: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    row_format = getattr(row, "format", None)
    competition_key = _international_label(row_format) if is_t20i else _canonical_competition_key(row.competition)
    competition_display = _display_competition(competition_key, is_t20i=is_t20i, fmt=row_format)
    innings_scores = (score_summary or {}).get("innings_scores") or []
    innings1_score = _score_label(innings_scores[0]) if len(innings_scores) >= 1 else None
    innings2_score = _score_label(innings_scores[1]) if len(innings_scores) >= 2 else None
    result_text = (score_summary or {}).get("result_text") or _result_text_from_summary(row, innings_scores)
    return {
        "match_id": row.id,
        "date": _iso_date(row.date),
        "venue": row.venue,
        "team1": teams_mapping.get(row.team1, row.team1),
        "team2": teams_mapping.get(row.team2, row.team2),
        "team1_full": row.team1,
        "team2_full": row.team2,
        "team1_score": innings1_score,
        "team2_score": innings2_score,
        "innings1_score": innings1_score,
        "innings2_score": innings2_score,
        "innings_scores": innings_scores,
        "result_text": result_text,
        "winner": teams_mapping.get(row.winner, row.winner) if row.winner else None,
        "competition": competition_key,
        "competition_key": competition_key,
        "competition_abbr": competition_display,
        "competition_display": competition_display,
        "match_type": row.match_type,
        "is_international": is_t20i,
        "scorecard_path": f"/scorecard/{row.id}",
    }


def _competition_stats_from_rows(rows: List[Any]) -> Dict[str, Dict[str, Any]]:
    stats: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        is_t20i = row.match_type == "international"
        # The stats query already emits the correct bucket ('T20I' / 'ODI' / 'Test') as
        # `competition`, so trust it rather than re-deriving from a format column this row
        # does not carry -- doing so would resolve every international back to T20I.
        key = row.competition if is_t20i else _canonical_competition_key(row.competition)
        if not key:
            continue
        current = stats.get(key)
        match_count = int(row.match_count or 0)
        earliest_date = row.earliest_date
        latest_date = row.latest_date
        if current:
            match_count += int(current.get("match_count") or 0)
            current_earliest = _parse_iso_date(current.get("earliest_date"))
            current_latest = _parse_iso_date(current.get("latest_date"))
            earliest_date = min([item for item in [earliest_date, current_earliest] if item], default=earliest_date)
            latest_date = max([item for item in [latest_date, current_latest] if item], default=latest_date)
        stats[key] = {
            "competition": key,
            "competition_key": key,
            "competition_display": key if is_t20i else _display_competition(key),
            "match_type": row.match_type,
            "match_count": match_count,
            "earliest_date": _iso_date(earliest_date),
            "latest_date": _iso_date(latest_date),
            "date_range": f"{earliest_date} to {latest_date}" if earliest_date and latest_date else None,
            "priority": 1 if is_t20i else 2,
        }
    return stats


#: Pinned to the top of the competition filter, in this order, ahead of everything else.
#: Internationals first, then the leagues people actually look for. Everything below these is
#: alphabetical -- the previous ordering was by match count, which buried a league the moment a
#: busier domestic competition appeared, and left an 80-entry list in no discoverable order.
PINNED_COMPETITIONS = ("T20I", "ODI", "Test", "IPL", "Big Bash League", "Pakistan Super League",
                       "Caribbean Premier League", "Vitality Blast")


def _discover_filters(competition_stats: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    filters = [{"key": "all", "label": "All", "match_count": sum(s["match_count"] for s in competition_stats.values())}]

    def _sort_key(item):
        key, stat = item
        label = stat.get("competition_display") or key
        if key in PINNED_COMPETITIONS:
            return (0, PINNED_COMPETITIONS.index(key), "")
        return (1, 0, str(label).casefold())

    for key, stat in sorted(competition_stats.items(), key=_sort_key):
        filters.append({
            "key": key,
            "label": stat["competition_display"],
            "match_count": stat["match_count"],
            "latest_date": stat["latest_date"],
        })
    return filters


def _parse_iso_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _date_filter_clause(window: str, date_from: Optional[str], date_to: Optional[str]) -> tuple[List[str], Dict[str, Any]]:
    clauses: List[str] = []
    params: Dict[str, Any] = {}
    parsed_from = _parse_iso_date(date_from)
    parsed_to = _parse_iso_date(date_to)

    if parsed_from or parsed_to:
        if parsed_from:
            clauses.append("m.date >= :date_from")
            params["date_from"] = parsed_from
        if parsed_to:
            clauses.append("m.date <= :date_to")
            params["date_to"] = parsed_to
        return clauses, params

    window_value = str(window or "all").strip().lower()
    if window_value in {"7", "30", "90"}:
        clauses.append("m.date >= :window_start")
        params["window_start"] = date.today() - timedelta(days=int(window_value))
    return clauses, params


def _team_candidates(value: Optional[str]) -> List[str]:
    if not value:
        return []
    raw = str(value).strip()
    if not raw:
        return []
    candidates = {raw, raw.upper()}
    mapped_abbr = teams_mapping.get(raw)
    if mapped_abbr:
        candidates.add(mapped_abbr)
    for full_name, abbr in teams_mapping.items():
        if raw.lower() in {full_name.lower(), str(abbr).lower()}:
            candidates.add(full_name)
            candidates.add(abbr)
    return sorted(candidates, key=lambda item: item.lower())


def _team_filter_clause(team: Optional[str]) -> tuple[List[str], Dict[str, Any]]:
    candidates = _team_candidates(team)
    if not candidates:
        return [], {}
    return [
        "(LOWER(m.team1) = ANY(:team_candidates) OR LOWER(m.team2) = ANY(:team_candidates))"
    ], {"team_candidates": [candidate.lower() for candidate in candidates]}


def _base_scope_clauses() -> str:
    return """
        (
            m.match_type = 'international'
            AND m.team1 = ANY(:international_teams)
            AND m.team2 = ANY(:international_teams)
        )
        OR (
            m.match_type = 'league'
            AND m.competition IS NOT NULL
        )
    """


def _score_row_payload(row: Dict[str, Any]) -> Dict[str, Any]:
    balls = int(row.get("legal_balls") or row.get("balls") or 0)
    return {
        "innings": int(row["innings"]),
        "team": row.get("batting_team"),
        "batting_team": row.get("batting_team"),
        "bowling_team": row.get("bowling_team"),
        "runs": int(row.get("runs") or 0),
        "wickets": int(row.get("wickets") or 0),
        "balls": balls,
        "overs": _balls_to_overs(balls),
    }


def _score_summaries_for_rows(db, rows: List[Any]) -> Dict[str, Dict[str, Any]]:
    if not rows:
        return {}

    tests = [row for row in rows if getattr(row, "format", None) == "TEST"]
    if tests:
        from services.test_matches import card_summaries

        others = [row for row in rows if getattr(row, "format", None) != "TEST"]
        return {**_score_summaries_for_rows(db, others), **card_summaries(db, tests)}

    details_ids = [row.id for row in rows if row.date and row.date >= DETAILS_START_DATE]
    legacy_ids = [row.id for row in rows if not row.date or row.date < DETAILS_START_DATE]
    by_match: Dict[str, List[Dict[str, Any]]] = {}

    if details_ids:
        details_rows = db.execute(text("""
            SELECT
                dd.p_match AS match_id,
                dd.inns AS innings,
                MIN(dd.team_bat) AS batting_team,
                MIN(dd.team_bowl) AS bowling_team,
                MAX(COALESCE(dd.inns_runs, 0)) AS runs,
                MAX(COALESCE(dd.inns_wkts, 0)) AS wickets,
                MAX(COALESCE(dd.inns_balls, 0)) AS legal_balls
            FROM delivery_details dd
            WHERE dd.p_match = ANY(:match_ids)
              AND dd.inns IN (1, 2)
            GROUP BY dd.p_match, dd.inns
            ORDER BY dd.p_match, dd.inns
        """), {"match_ids": details_ids}).mappings().all()
        for score_row in details_rows:
            by_match.setdefault(score_row["match_id"], []).append(_score_row_payload(dict(score_row)))

    # A recent match loaded from Cricsheet has no feed rows (delivery_details), and the feed never completes a
    # match it caught mid-game: try deliveries for any with fewer than two innings, and keep whichever is fuller.
    fallback_ids = [match_id for match_id in details_ids if len(by_match.get(match_id, [])) < 2]
    legacy_ids += fallback_ids

    if legacy_ids:
        legacy_rows = db.execute(text("""
            SELECT
                d.match_id AS match_id,
                d.innings AS innings,
                MIN(d.batting_team) AS batting_team,
                MIN(d.bowling_team) AS bowling_team,
                SUM(COALESCE(d.runs_off_bat, 0) + COALESCE(d.extras, 0)) AS runs,
                SUM(CASE WHEN d.wicket_type IS NOT NULL AND d.wicket_type != ''
                          AND d.wicket_type NOT IN ('retired hurt', 'retired not out') THEN 1 ELSE 0 END) AS wickets,
                SUM(CASE WHEN COALESCE(d.wides, 0) = 0 AND COALESCE(d.noballs, 0) = 0 THEN 1 ELSE 0 END) AS legal_balls
            FROM deliveries d
            WHERE d.match_id = ANY(:match_ids)
              AND d.innings IN (1, 2)
            GROUP BY d.match_id, d.innings
            ORDER BY d.match_id, d.innings
        """), {"match_ids": legacy_ids}).mappings().all()
        legacy: Dict[str, List[Dict[str, Any]]] = {}
        for score_row in legacy_rows:
            legacy.setdefault(score_row["match_id"], []).append(_score_row_payload(dict(score_row)))
        for match_id, scores in legacy.items():
            feed = by_match.get(match_id, [])
            if len(scores) > len(feed) or sum(x["balls"] for x in scores) > sum(x["balls"] for x in feed):
                by_match[match_id] = scores

    summaries: Dict[str, Dict[str, Any]] = {}
    row_by_id = {row.id: row for row in rows}
    from services.match_words import last_balls, said

    last = last_balls(db, details_ids)
    for match_id, scores in by_match.items():
        scores.sort(key=lambda item: item["innings"])
        row = row_by_id.get(match_id)
        told = said({"winner": next((x["team"] for x in scores if _same_team(x["team"], row.winner)), row.winner), "outcome": getattr(row, "outcome", None), "competition": row.competition,
                     "team1": getattr(row, "team1", None), "team2": getattr(row, "team2", None), "format": getattr(row, "format", None)}, scores, last.get(match_id)) if row else None
        won = told and told["winner"] and next((x["team"] for x in scores if x["team"] == told["winner"]), None)
        if won and told["result"].startswith(won):  # the list calls sides by its own names
            told["result"] = _winner_display(won) + told["result"][len(won):]
        summaries[match_id] = {
            "innings_scores": scores,
            "result_text": told["result"] if won or told and told["result"] in ("Result unclear", "Scores level") else _result_text_from_summary(row, scores) if row else "Result unavailable",
        }
    return summaries


def _team_filter_options(db, base_where: str, params: Dict[str, Any]) -> List[Dict[str, str]]:
    rows = db.execute(text(f"""
        SELECT DISTINCT team
        FROM (
            SELECT m.team1 AS team FROM every_match m WHERE {base_where}
            UNION
            SELECT m.team2 AS team FROM every_match m WHERE {base_where}
        ) teams
        WHERE team IS NOT NULL
        ORDER BY team
    """), params).fetchall()
    options = []
    for row in rows:
        team_name = row[0]
        options.append({
            "value": teams_mapping.get(team_name, team_name),
            "label": teams_mapping.get(team_name, team_name),
            "full_name": team_name,
        })
    return options


def _bounded_int(value: int, *, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = minimum
    return max(minimum, min(maximum, parsed))

def get_recent_matches_by_league_service(db) -> Dict:
    """
    Get the most recent match for each league and T20 internationals, 
    along with match counts for each competition
    Optimized version without expensive deliveries joins
    T20I matches prioritized at the top
    """
    try:
        # Simplified query for most recent match per league - no scores for speed
        recent_league_matches_query = text("""
            WITH recent_matches AS (
                SELECT DISTINCT ON (m.competition)
                    m.id,
                    m.date,
                    m.venue,
                    m.team1,
                    m.team2,
                    m.winner,
                    m.competition,
                    m.match_type
                FROM matches m
                WHERE m.match_type = 'league'
                ORDER BY m.competition, m.date DESC
            )
            SELECT * FROM recent_matches
            ORDER BY date DESC
        """)
        
        # Simplified query for most recent T20 international match
        recent_t20i_query = text("""
            SELECT 
                m.id,
                m.date,
                m.venue,
                m.team1,
                m.team2,
                m.winner,
                m.competition,
                m.match_type
            FROM matches m
            WHERE m.match_type = 'international'
            AND (m.team1 = ANY(:international_teams) AND m.team2 = ANY(:international_teams))
            ORDER BY m.date DESC
            LIMIT 1
        """)
        
        # Simple and fast match counts query
        match_counts_query = text("""
            SELECT 
                m.competition,
                m.match_type,
                COUNT(*) as match_count,
                MIN(m.date) as earliest_date,
                MAX(m.date) as latest_date
            FROM matches m
            WHERE m.match_type IN ('league', 'international')
            GROUP BY m.competition, m.match_type
            ORDER BY match_count DESC, m.competition
        """)
        
        # Execute queries
        league_results = db.execute(recent_league_matches_query).fetchall()
        t20i_result = db.execute(recent_t20i_query, {
            "international_teams": INTERNATIONAL_TEAMS_RANKED
        }).fetchone()
        count_results = db.execute(match_counts_query).fetchall()
        
        # Format matches - T20I first, then leagues
        recent_matches = []
        
        # Add T20I match first if exists
        if t20i_result:
            t20i_match = {
                "match_id": t20i_result.id,
                "date": t20i_result.date.isoformat() if t20i_result.date else None,
                "venue": t20i_result.venue,
                "team1": teams_mapping.get(t20i_result.team1, t20i_result.team1),
                "team2": teams_mapping.get(t20i_result.team2, t20i_result.team2),
                "team1_full": t20i_result.team1,
                "team2_full": t20i_result.team2,
                "team1_score": None,  # Skip scores for performance
                "team2_score": None,  # Skip scores for performance
                "winner": teams_mapping.get(t20i_result.winner, t20i_result.winner) if t20i_result.winner else None,
                "competition": t20i_result.competition,
                "competition_abbr": "T20I",
                "match_type": t20i_result.match_type,
                "is_international": True
            }
            recent_matches.append(t20i_match)
        
        # Then add league matches sorted by date (most recent first)
        league_matches = []
        for row in league_results:
            match_data = {
                "match_id": row.id,
                "date": row.date.isoformat() if row.date else None,
                "venue": row.venue,
                "team1": teams_mapping.get(row.team1, row.team1),
                "team2": teams_mapping.get(row.team2, row.team2),
                "team1_full": row.team1,
                "team2_full": row.team2,
                "team1_score": None,  # Skip scores for performance
                "team2_score": None,  # Skip scores for performance
                "winner": teams_mapping.get(row.winner, row.winner) if row.winner else None,
                "competition": row.competition,
                "competition_abbr": leagues_mapping.get(row.competition, row.competition),
                "match_type": row.match_type,
                "is_international": False
            }
            league_matches.append(match_data)
        
        # Sort league matches by date (most recent first) and add to recent_matches
        league_matches.sort(key=lambda x: x["date"] or "1900-01-01", reverse=True)
        recent_matches.extend(league_matches)
        
        # Format match counts with T20I prioritized
        competition_stats = {}
        
        # Process international matches first
        for row in count_results:
            if row.match_type == 'international':
                competition_key = "T20 Internationals"
                competition_stats[competition_key] = {
                    "competition": row.competition,
                    "competition_display": "T20I",
                    "match_type": row.match_type,
                    "match_count": row.match_count,
                    "earliest_date": row.earliest_date.isoformat() if row.earliest_date else None,
                    "latest_date": row.latest_date.isoformat() if row.latest_date else None,
                    "date_range": f"{row.earliest_date} to {row.latest_date}" if row.earliest_date and row.latest_date else None,
                    "priority": 1  # Highest priority for sorting
                }
        
        # Then process league matches
        for row in count_results:
            if row.match_type == 'league':
                competition_key = row.competition
                competition_stats[competition_key] = {
                    "competition": row.competition,
                    "competition_display": leagues_mapping.get(row.competition, row.competition),
                    "match_type": row.match_type,
                    "match_count": row.match_count,
                    "earliest_date": row.earliest_date.isoformat() if row.earliest_date else None,
                    "latest_date": row.latest_date.isoformat() if row.latest_date else None,
                    "date_range": f"{row.earliest_date} to {row.latest_date}" if row.earliest_date and row.latest_date else None,
                    "priority": 2  # Lower priority than T20I
                }
        
        return {
            "recent_matches": recent_matches,
            "competition_stats": competition_stats,
            "total_competitions": len(competition_stats),
            "total_recent_matches": len(recent_matches)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching recent matches by league: {str(e)}")


def get_recent_matches_discover_service(
    db,
    competition: str = "all",
    limit: int = 12,
    offset: int = 0,
    per_group: int = 3,
    team: Optional[str] = None,
    window: str = "all",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    flat: bool = False,
) -> Dict[str, Any]:
    """
    Discover recent scorecard-ready matches.

    competition=all returns grouped latest matches for T20I plus leagues.
    competition=T20I or a league name returns a flat paginated result set.
    """
    try:
        limit = _bounded_int(limit, minimum=1, maximum=48)
        offset = max(0, int(offset or 0))
        per_group = _bounded_int(per_group, minimum=1, maximum=6)
        requested_competition = (competition or "all").strip()
        date_clauses, date_params = _date_filter_clause(window, date_from, date_to)
        base_params = {
            "international_teams": INTERNATIONAL_TEAMS_RANKED,
            **date_params,
        }
        base_where = " AND ".join([f"({_base_scope_clauses()})", *date_clauses])
        team_options = _team_filter_options(db, base_where, base_params)
        team_clauses, team_params = _team_filter_clause(team)
        filtered_base_where = " AND ".join([base_where, *team_clauses])
        filtered_base_params = {**base_params, **team_params}

        # Internationals split by format rather than collapsing into one 'T20I' bucket, so the
        # competition filter offers ODI and Test alongside T20I with their own counts.
        stats_query = text(f"""
            SELECT
                {INTERNATIONAL_LABEL_SQL} AS competition,
                'international' AS match_type,
                COUNT(*) AS match_count,
                MIN(m.date) AS earliest_date,
                MAX(m.date) AS latest_date
            FROM every_match m
            WHERE m.match_type = 'international'
              AND m.team1 = ANY(:international_teams)
              AND m.team2 = ANY(:international_teams)
            GROUP BY 1
            UNION ALL
            SELECT
                CASE
                    WHEN m.competition = ANY(:ipl_competitions) THEN 'IPL'
                    ELSE {COMPETITION_CANONICAL_SQL}
                END AS competition,
                m.match_type,
                COUNT(*) AS match_count,
                MIN(m.date) AS earliest_date,
                MAX(m.date) AS latest_date
            FROM every_match m
            WHERE m.match_type = 'league'
              AND m.competition IS NOT NULL
            GROUP BY
                CASE
                    WHEN m.competition = ANY(:ipl_competitions) THEN 'IPL'
                    ELSE {COMPETITION_CANONICAL_SQL}
                END,
                m.match_type
        """)
        stats_rows = db.execute(stats_query, {
            "international_teams": INTERNATIONAL_TEAMS_RANKED,
            "ipl_competitions": list(IPL_COMPETITIONS),
        }).fetchall()
        competition_stats = _competition_stats_from_rows(stats_rows)
        filters = _discover_filters(competition_stats)
        filter_options = {
            "competitions": filters,
            "teams": team_options,
        }

        if requested_competition.lower() == "all":
            grouped_query = text(f"""
                WITH base AS (
                    SELECT
                        m.id,
                        m.date,
                        m.venue,
                        m.team1,
                        m.team2,
                        m.winner,
                        m.outcome,
                        CASE
                            WHEN m.match_type = 'international' THEN
                        {INTERNATIONAL_LABEL_SQL}
                            WHEN m.competition = ANY(:ipl_competitions) THEN 'IPL'
                            ELSE {COMPETITION_CANONICAL_SQL}
                        END AS competition_key,
                        CASE
                            WHEN m.match_type = 'international' THEN
                        {INTERNATIONAL_LABEL_SQL}
                            WHEN m.competition = ANY(:ipl_competitions) THEN 'IPL'
                            ELSE {COMPETITION_CANONICAL_SQL}
                        END AS competition,
                        m.match_type,
                        m.format,
                        CASE WHEN m.match_type = 'international' THEN 1 ELSE 2 END AS priority
                    FROM every_match m
                    WHERE {filtered_base_where}
                ),
                ranked AS (
                    SELECT
                        base.*,
                        ROW_NUMBER() OVER (
                            PARTITION BY competition_key
                            ORDER BY date DESC NULLS LAST, id DESC
                        ) AS rn
                    FROM base
                )
                SELECT *
                FROM ranked
                WHERE rn <= :per_group
                ORDER BY priority, date DESC NULLS LAST, competition_key, rn
            """)
            rows = db.execute(grouped_query, {
                **filtered_base_params,
                "ipl_competitions": list(IPL_COMPETITIONS),
                "per_group": per_group,
            }).fetchall()
            score_summaries = _score_summaries_for_rows(db, rows)

            grouped: Dict[str, Dict[str, Any]] = {}
            for row in rows:
                key = row.competition_key
                stat = competition_stats.get(key, {})
                group = grouped.setdefault(key, {
                    "key": key,
                    "label": key if key in INTERNATIONAL_BUCKETS else leagues_mapping.get(key, key),
                    "match_type": row.match_type,
                    "total": stat.get("match_count", 0),
                    "latest_date": stat.get("latest_date"),
                    "has_more": (stat.get("match_count") or 0) > per_group,
                    "matches": [],
                })
                group["matches"].append(_format_match(
                    row,
                    is_t20i=key in INTERNATIONAL_BUCKETS,
                    score_summary=score_summaries.get(row.id),
                ))

            def _group_order(group):
                """Most recently active competition first.

                Ordering by a fixed bucket sequence (T20I, then ODI, then leagues) meant the
                newest match was not necessarily the first card: splitting ODIs out of the
                T20I bucket pushed a 31 Jul ODI behind a 26 Jul T20I. Matches are already
                date-sorted within a group, so keying on each group's latest date makes the
                first card the most recent overall, which is what "Recent Matches" promises.
                """
                matches = group.get("matches") or []
                latest = matches[0].get("date") if matches else None
                # dates arrive as ISO strings, which sort correctly lexicographically; the
                # empty string keeps a group with no dated matches at the bottom.
                # Not negated: reverse=True below already gives descending on both, so a
                # negative here would flip the tie-break back to fewest-matches-first.
                return (
                    latest or "",
                    competition_stats.get(group["key"], {}).get("match_count") or 0,
                )

            groups = sorted(grouped.values(), key=_group_order, reverse=True)

            if flat:
                # A true recency carousel: one list across every competition and format, newest
                # first. Grouping is right for browsing a league but wrong for "Recent Matches",
                # where per-competition groups produced a run of ODIs, then a run of Hundred
                # matches, rather than what actually happened most recently.
                #
                # Still sourced from the per-group query, so each competition contributes at
                # most per_group matches. That caps how deep a single busy competition can
                # dominate the carousel, which is the desired behaviour here.
                flat_matches = [m for group in groups for m in (group.get("matches") or [])]
                flat_matches.sort(key=lambda m: (m.get("date") or ""), reverse=True)
            else:
                flat_matches = None

            return {
                # flattenRecentMatches on the client prefers `matches` when present, so the
                # carousel picks up the flat list without further changes; `groups` stays for
                # the browse view.
                **({"matches": flat_matches[:limit]} if flat_matches is not None else {}),
                "mode": "flat_recent" if flat_matches is not None else "grouped",
                "competition": "all",
                "per_group": per_group,
                "groups": groups,
                "competition_stats": competition_stats,
                "filters": filters,
                "filter_options": filter_options,
                "team_filters": team_options,
                "total_competitions": len(competition_stats),
                "total_matches": sum(stat["match_count"] for stat in competition_stats.values()),
            }

        is_t20i = requested_competition.upper() in {b.upper() for b in INTERNATIONAL_BUCKETS}
        if is_t20i:
            key = next(b for b in INTERNATIONAL_BUCKETS if b.upper() == requested_competition.upper())
            label = key
            # Restricted by format as well as match_type: without this, asking for ODI would
            # return every international ever played, T20Is included.
            comp_clause = """
                m.match_type = 'international'
                AND UPPER(COALESCE(m.format, 'T20')) = :international_format
                AND m.team1 = ANY(:international_teams)
                AND m.team2 = ANY(:international_teams)
            """
            params = {
                "international_teams": INTERNATIONAL_TEAMS_RANKED,
                "international_format": {"T20I": "T20", "ODI": "ODI", "Test": "TEST"}[key],
            }
        else:
            key = _canonical_competition_key(requested_competition)
            comp_clause = "m.match_type = 'league' AND m.competition = ANY(:competition_values)"
            params = {"competition_values": _competition_values_for_key(requested_competition)}
            label = _display_competition(key)

        where_clause = " AND ".join([f"({comp_clause})", *date_clauses, *team_clauses])
        params = {**params, **date_params, **team_params}
        total_query = text(f"SELECT COUNT(*) FROM every_match m WHERE {where_clause}")
        total = db.execute(total_query, params).scalar() or 0

        flat_query = text(f"""
            SELECT
                m.id,
                m.date,
                m.venue,
                m.team1,
                m.team2,
                m.winner,
                m.outcome,
                CASE
                    WHEN m.match_type = 'international' THEN 'T20I'
                    WHEN m.competition = ANY(:ipl_competitions) THEN 'IPL'
                    ELSE m.competition
                END AS competition,
                m.match_type,
                m.format
            FROM every_match m
            WHERE {where_clause}
            ORDER BY m.date DESC NULLS LAST, m.id DESC
            LIMIT :limit OFFSET :offset
        """)
        flat_params = {**params, "ipl_competitions": list(IPL_COMPETITIONS), "limit": limit, "offset": offset}
        rows = db.execute(flat_query, flat_params).fetchall()
        score_summaries = _score_summaries_for_rows(db, rows)
        matches = [
            _format_match(row, is_t20i=is_t20i, score_summary=score_summaries.get(row.id))
            for row in rows
        ]
        next_offset = offset + len(matches)

        return {
            "mode": "filtered",
            "competition": key,
            "label": label,
            "matches": matches,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": next_offset < total,
            "next_offset": next_offset if next_offset < total else None,
            "competition_stats": competition_stats,
            "filters": filters,
            "filter_options": filter_options,
            "team_filters": team_options,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error discovering recent matches: {str(e)}")
