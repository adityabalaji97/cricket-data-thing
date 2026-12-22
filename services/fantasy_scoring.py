"""
Fantasy points (FANTASY_PLAN.md F2): Impact and Classic for each player in each counted match, with a breakdown that
adds up.

    score_matches(db, ids)      {match id: [row, ...]}: worked out from the balls, writes nothing
    matches_to_score(db, ...)   counted matches still open: played in the last RECHECK_DAYS, or missing something
    save(db, matches, scored)   into fantasy_points (migration 042); returns rows changed, 0 on a second run

Impact = his batting Impact (wides left out) plus his bowling Impact (wides included), from ball_metrics: the same rule as
query_cricket_data and the scorecard (services/metrics/sql_defs.impact_wpa_ball). NULL until every ball has its metrics.

Classic = fantasy_points_v2's T20 rules with a wicket worth 30 here only (stored stats keep 25), plus what the stored
points leave out: 4 for playing, bowled/lbw, maidens and fielding. A maiden is six legal balls by one bowler with nothing charged to him.
A run-out is 12 for the only fielder named, 6 each when shared. Fielding comes from Cricsheet, which can lag the feed:
until it has the match, classic_complete is false and the fielding part is missing.

Everyone in the XI gets a row once Cricsheet has the match, so "played and did nothing" (Impact 0) differs from "didn't play" (no
row). A match with no rows is pending, never 0.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import text

from fantasy_points_v2 import FantasyPointsCalculator
from models import INTERNATIONAL_TEAMS_RANKED
from services.competition_aliases import canonical_competition, variants_for
from services.metrics.sql_defs import BOWLER_WICKET_TYPES, NON_DISMISSALS

#: What the year game counts: these leagues, and T20Is between the top 12 sides. Canonical names.
COUNTED_LEAGUES = ("IPL", "BBL", "PSL", "CPL", "SA20", "ILT20", "MLC", "BPL", "LPL", "T20 Blast", "Super Smash")
COUNTED_T20I_SIDES = tuple(INTERNATIONAL_TEAMS_RANKED[:12])
FIRST_DAY = date(2026, 1, 1)  # 2026 is scored too: prices, the replay and the practice draft are built on it
RECHECK_DAYS = 7              # the feed corrects matches for about a week; after that a complete match is frozen
WICKET = 30
PLAYED = 4                    # for being in the XI, as in the plan's own example scores (docs/fantasy-ui/Today.dc.html)

CALC = FantasyPointsCalculator(wicket_point=WICKET)


def _true(value: Any) -> bool:
    return str(value).strip().lower() == "true"


def _parts(breakdown: Dict[str, Any]) -> Dict[str, float]:
    """{'run_points': 40, ..., 'sr_category': ...} -> {'run': 40, ...}: the numbers only, zeros left out."""
    return {k[:-len("_points")]: v for k, v in breakdown.items() if k.endswith("_points") and v}


def _batting(balls: List[Dict[str, Any]], out: bool) -> tuple:
    faced = [b for b in balls if not b["wide"]]
    runs = sum(b["batruns"] or 0 for b in balls)
    stats = SimpleNamespace(
        striker=None, runs=runs, balls_faced=len(faced), wickets=int(out), fours=sum(b["batruns"] == 4 for b in balls),
        sixes=sum(b["batruns"] == 6 for b in balls), strike_rate=runs * 100 / len(faced) if faced else 0)
    return stats, _parts(CALC.batting_breakdown(stats)[1])


def _bowling(balls: List[Dict[str, Any]]) -> tuple:
    def charged(b):  # wides and no-balls are his; byes and leg-byes aren't
        return (b["score"] or 0) - (b["byes"] or 0) - (b["legbyes"] or 0)

    def legal(b):
        return not b["wide"] and not b["noball"]

    wickets = [b["dismissal"].lower() for b in balls if _true(b["out"]) and (b["dismissal"] or "").lower() in BOWLER_WICKET_TYPES]
    n, conceded = sum(map(legal, balls)), sum(map(charged, balls))
    stats = SimpleNamespace(bowler=None, overs=n / 6, runs_conceded=conceded, wickets=len(wickets), balls=n,
                            dots=sum(legal(b) and not b["batruns"] for b in balls), economy=conceded * 6 / n if n else 0)
    parts = _parts(CALC.bowling_breakdown(stats)[1])
    overs = defaultdict(list)
    for b in balls:
        overs[(b["inns"], b["over"])].append(b)
    maidens = sum(sum(map(legal, o)) == 6 and sum(map(charged, o)) == 0 for o in overs.values())
    straight = sum(w in ("bowled", "lbw", "leg before wicket") for w in wickets)
    if straight:
        parts["lbw_bowled"] = straight * CALC.LBW_BOWLED_BONUS
    if maidens:
        parts["maiden"] = maidens * CALC.MAIDEN_OVER_POINT
    return stats, parts


def _fielding(f: Dict[str, Any]) -> Dict[str, float]:
    parts = {"catch": f["catches"] * CALC.CATCH_POINT, "catch_bonus": CALC.CATCHES_3_BONUS if f["catches"] >= 3 else 0,
             "stumping": f["stumpings"] * CALC.STUMPING_POINT, "run_out_direct": f["run_outs_direct"] * CALC.RUNOUT_DIRECT_POINT,
             "run_out_shared": f["run_outs_shared"] * CALC.RUNOUT_INDIRECT_POINT}
    return {k: v for k, v in parts.items() if v}


def score_match(balls: List[Dict[str, Any]], fielding: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One match's rows. `balls`: innings 1 and 2 of delivery_details with each ball's `impact` (None = no metrics yet);
    `fielding`: its match_fielding rows ([] = Cricsheet hasn't published it)."""
    if not balls:
        return []
    batted, bowled, teams, dismissed = defaultdict(list), defaultdict(list), defaultdict(Counter), set()
    for b in balls:
        if b["p_bat"]:
            batted[b["p_bat"]].append(b)
            teams[b["p_bat"]][b["team_bat"]] += 1
        if b["p_bowl"]:
            bowled[b["p_bowl"]].append(b)
            teams[b["p_bowl"]][b["team_bowl"]] += 1
        if _true(b["out"]) and (b["dismissal"] or "").lower() not in NON_DISMISSALS:
            dismissed.add(b["p_out"])  # at either end: a run-out can be the non-striker's
    fielded = {f["pid"]: f for f in fielding if f["pid"]}
    measured = all(b["impact"] is not None for b in balls)

    rows = []
    for pid in sorted(set(batted) | set(bowled) | set(fielded)):
        impact, classic, line = {}, {"played": {"xi": PLAYED}}, {}
        if pid in batted:
            stats, classic["batting"] = _batting(batted[pid], pid in dismissed)
            line.update(runs=stats.runs, balls=stats.balls_faced, out=bool(stats.wickets))
            if measured:
                impact["batting"] = round(sum(b["impact"] for b in batted[pid] if not b["wide"]), 2)
        if pid in bowled:
            stats, classic["bowling"] = _bowling(bowled[pid])
            line.update(wickets=stats.wickets, conceded=stats.runs_conceded, balls_bowled=stats.balls)
            if measured:
                impact["bowling"] = round(-sum(b["impact"] for b in bowled[pid]), 2)
        if pid in fielded:
            classic["fielding"] = _fielding(fielded[pid])
            line.update({k: fielded[pid][k] for k in ("catches", "stumpings", "run_outs_direct", "run_outs_shared") if fielded[pid][k]})
        rows.append({
            "pid": int(pid),
            "team": teams[pid].most_common(1)[0][0] if pid in teams else fielded[pid]["team"],
            "impact": round(sum(impact.values()), 2) if measured else None,
            "classic": float(sum(sum(p.values()) for p in classic.values())),
            "classic_complete": bool(fielding),
            "breakdown": {"impact": impact, "classic": {k: v for k, v in classic.items() if v}, "line": line},
        })
    return rows


def match_balls(db, ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    balls = defaultdict(list)
    for r in db.execute(text("""
        SELECT dd.p_match, dd.inns, dd.over, dd.p_bat, dd.p_bowl, dd.p_out, dd.team_bat, dd.team_bowl, dd.score, dd.batruns,
               COALESCE(dd.wide, 0) AS wide, COALESCE(dd.noball, 0) AS noball, dd.byes, dd.legbyes, dd.out, dd.dismissal,
               bm.impact::double precision AS impact
        FROM delivery_details dd LEFT JOIN ball_metrics bm ON bm.delivery_id = dd.id
        WHERE dd.p_match = ANY(:ids) AND dd.inns IN (1, 2) ORDER BY dd.p_match, dd.inns, dd.over, dd.ball
    """), {"ids": ids}).mappings():
        balls[r["p_match"]].append(dict(r))
    return balls


def score_matches(db, ids: Iterable[str]) -> Dict[str, List[Dict[str, Any]]]:
    ids = list(ids)
    balls, fielding = match_balls(db, ids), defaultdict(list)
    for r in db.execute(text("SELECT * FROM match_fielding WHERE match_id = ANY(:ids)"), {"ids": ids}).mappings():
        fielding[r["match_id"]].append(dict(r))
    return {m: score_match(balls[m], fielding[m]) for m in ids if balls[m]}


def matches_to_score(db, today: Optional[date] = None, since: date = FIRST_DAY, recheck_days: int = RECHECK_DAYS,
                     every: bool = False) -> List[Dict[str, Any]]:
    """Counted matches from `since` that are recent, not scored yet, or still short of Impact or fielding. `every`: all
    of them, frozen or not. Matches the ball-by-ball feed doesn't have yet are left pending."""
    raw = sorted({v for league in COUNTED_LEAGUES for v in variants_for(league)})
    return [{"id": r["id"], "date": r["date"], "competition": canonical_competition(r["competition"])} for r in db.execute(text("""
        SELECT m.id, m.date, m.competition FROM matches m
        LEFT JOIN (SELECT match_id, BOOL_AND(impact IS NOT NULL AND classic_complete) AS done FROM fantasy_points
                   GROUP BY 1) f ON f.match_id = m.id
        WHERE m.format = 'T20' AND m.gender = 'male' AND m.date >= :since AND m.date <= :today
          AND (m.competition = ANY(:leagues)
               OR (m.competition = 'T20I' AND m.team1 = ANY(:sides) AND m.team2 = ANY(:sides)))
          AND (:every OR m.date >= :recent OR f.done IS NOT TRUE)
          AND EXISTS (SELECT 1 FROM delivery_details dd WHERE dd.p_match = m.id)
        ORDER BY m.date, m.id
    """), {"leagues": raw, "sides": list(COUNTED_T20I_SIDES), "since": since, "today": today or date.today(), "every": every,
           "recent": (today or date.today()) - timedelta(days=recheck_days)}).mappings()]


def save(db, matches: List[Dict[str, Any]], scored: Dict[str, List[Dict[str, Any]]]) -> int:
    """Write the rows, touching only what differs. The caller commits."""
    info = {m["id"]: m for m in matches}
    rows = [{**r, "match_id": m, "match_date": info[m]["date"], "competition": info[m]["competition"],
             "breakdown": json.dumps(r["breakdown"], sort_keys=True)} for m, rs in scored.items() for r in rs]
    if not rows:
        return 0
    cols = {"match_id": "text", "pid": "bigint", "match_date": "date", "competition": "text", "team": "text", "impact": "numeric",
            "classic": "numeric", "classic_complete": "boolean", "breakdown": "text"}
    values = {c: [r[c] for r in rows] for c in cols}
    # A correction can take a player out of a match (a ball given to the wrong bowler).
    gone = db.execute(text("""
        DELETE FROM fantasy_points f WHERE f.match_id = ANY(:done) AND NOT EXISTS (
            SELECT 1 FROM unnest(CAST(:match_id AS text[]), CAST(:pid AS bigint[])) x(m, p) WHERE x.m = f.match_id AND x.p = f.pid)
    """), {"done": list(scored), "match_id": values["match_id"], "pid": values["pid"]}).rowcount
    data = [c for c in cols if c not in ("match_id", "pid")]
    changed = db.execute(text(f"""
        INSERT INTO fantasy_points AS f ({', '.join(cols)})
        SELECT {', '.join('CAST(breakdown AS jsonb)' if c == 'breakdown' else c for c in cols)}
        FROM unnest({', '.join(f'CAST(:{c} AS {t}[])' for c, t in cols.items())}) x({', '.join(cols)})
        ON CONFLICT (match_id, pid) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in data)}, updated_at = now()
        WHERE ({', '.join(f'f.{c}' for c in data)}) IS DISTINCT FROM ({', '.join(f'EXCLUDED.{c}' for c in data)})
    """), values).rowcount
    return gone + changed
