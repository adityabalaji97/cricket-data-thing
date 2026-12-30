"""
What a grouped query is ranked by (`rank_by`, `rank_order` on /query/deliveries).

Without it the rows are the ones with the most balls, so a question about the best rate or the biggest innings could lose
its answer before the page sorted anything. With it the rows are the top of that ranking, over every group.

A rate (strike rate, economy...) needs a minimum, or a man who hit one ball for six leads it. When the query sets none, one
is worked out: a share of the balls of the tenth-busiest row, up to a cap, so it is small for a season and larger for a
career. A total (sixes, wickets, Impact) has no minimum.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# name: (SQL over the grouped totals, is it a rate?). {s} is the Primer metrics' sign (services/query_builder_v2).
RANKS: Dict[str, tuple] = {
    "balls": ("balls", False), "innings_count": ("innings_count", False), "runs": ("runs", False), "wickets": ("wickets", False),
    "dots": ("r_dots", False), "boundaries": ("r_boundaries", False), "fours": ("r_fours", False), "sixes": ("r_sixes", False),
    "highest": ("r_highest", False), "hundreds": ("r_hundreds", False), "fifties": ("r_fifties", False),
    "fifty_plus": ("r_fifty_plus", False), "five_fors": ("r_five_fors", False),
    "impact": ("{s} * r_impact", False), "raa": ("{s} * r_raa", False), "waa": ("{s} * r_waa", False), "wpa": ("{s} * r_wpa", False),
    "strike_rate": ("runs * 100.0 / NULLIF(balls, 0)", True), "economy": ("runs * 6.0 / NULLIF(balls, 0)", True),
    "average": ("runs * 1.0 / NULLIF(wickets, 0)", True), "balls_per_dismissal": ("balls * 1.0 / NULLIF(wickets, 0)", True),
    "dot_percentage": ("r_dots * 100.0 / NULLIF(balls, 0)", True), "boundary_percentage": ("r_boundaries * 100.0 / NULLIF(balls, 0)", True),
    "control_percentage": ("r_control_num * 100.0 / NULLIF(r_control_den, 0)", True),
    "runs_per_innings": ("runs * 1.0 / NULLIF(innings_count, 0)", True),
    "impact_per_100": ("{s} * r_impact * 100.0 / NULLIF(r_metric_balls, 0)", True),
    "raa_per_100": ("{s} * r_raa * 100.0 / NULLIF(r_metric_balls, 0)", True),
    "wpa_per_innings": ("{s} * r_wpa / NULLIF(innings_count, 0)", True),
    "impact_per_innings": ("{s} * r_impact / NULLIF(innings_count, 0)", True),
}
PRIMER = {k for k in RANKS if k.startswith(("impact", "raa", "waa", "wpa"))}
# Counted an innings at a time: (name in the row, SQL over one group's innings, how two halves of a career add up).
INNINGS = {
    "highest": ("MAX(runs)", max), "hundreds": ("COUNT(*) FILTER (WHERE runs >= 100)", sum),
    "fifties": ("COUNT(*) FILTER (WHERE runs BETWEEN 50 AND 99)", sum), "five_fors": ("COUNT(*) FILTER (WHERE wickets >= 5)", sum),
    "fifty_plus": ("COUNT(*) FILTER (WHERE runs >= 50)", sum),
}
PER_OUT = {"average", "balls_per_dismissal"}
MIN_OUTS = 5       # an average from fewer dismissals is mostly luck
STEPS = (6, 12, 20, 30, 50, 60, 100, 120, 150, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000)
FULL = {"T20": 120, "ODI": 300}  # balls in an innings that ran its course; a Test's only when all out
CAPS = {"T20": 400, "ODI": 1000, "TEST": 2000}


def _share(group_by: List[str]) -> float:
    return 0.5 if "match_id" in group_by else 0.25   # a match's innings are all short: half of a long one


NAMED = 30         # balls against one named player before a rate against him ranks anybody (fewer, where hardly anyone has them)


def named_kind(group_by: Optional[List[str]], batters: Any, bowlers: Any, others: bool = False) -> Any:
    """True where the players a query names are the ones listed; "met" where the list is of those they met (batters v Bumrah)."""
    g = group_by or []
    if others or (batters and ("batter" in g or not {"bowler", "bowling_team"} & set(g))) or (bowlers and ("bowler" in g or not {"batter", "batting_team"} & set(g))):
        return True
    return "met" if batters or bowlers else False


def needs_floor(rank_by: Optional[str], min_balls: Optional[int], named: Any) -> Any:
    """Only a rate over everyone, or over those a named player met ("met"): players the query names are all shown, and a
    minimum the query sets is kept."""
    return bool(rank_by) and RANKS[rank_by][1] and min_balls is None and named is not True and (named or True)


def order_sql(rank_by: str, order: str, sign: int, primer: bool) -> str:
    if rank_by in PRIMER and not primer:
        return "balls DESC"
    way = "ASC" if order == "asc" else "DESC"
    return f"{RANKS[rank_by][0].format(s=sign)} {way} NULLS LAST, balls DESC"


def counted(rank_by: Optional[str]) -> str:
    """The balls a floor counts: Impact and its kin only have them from 2015."""
    return "r_metric_balls" if rank_by in PRIMER else "balls"


def floor_sql(group_by: List[str], fmt: str, kind: Any = True, rank_by: Optional[str] = None) -> str:
    """The automatic minimum, over the CTE all_groups."""
    n = counted(rank_by)
    if kind == "met":
        have = lambda k: f"(SELECT COUNT(*) FROM all_groups WHERE {n} >= {k}) >= 3"  # noqa: E731
        return f"CASE WHEN {have(NAMED)} THEN {NAMED} WHEN {have(12)} THEN 12 ELSE 1 END"
    steps = ", ".join(f"({s})" for s in STEPS)
    tenth = ("(SELECT MIN(b) FROM (SELECT " + n + " AS b FROM all_groups ORDER BY 1 DESC NULLS LAST LIMIT 10) busiest)")
    return (f"COALESCE((SELECT MAX(v) FROM (VALUES {steps}) steps(v) "
            f"WHERE v <= LEAST({CAPS.get(fmt, 400)}, {_share(group_by)} * {tenth})), 1)")


def floor_of(rows: List[Dict[str, Any]], group_by: List[str], fmt: str, kind: Any = True, rank_by: Optional[str] = None) -> int:
    n = "metric_balls" if rank_by in PRIMER else "balls"
    if kind == "met":
        return next((k for k in (NAMED, 12) if sum((r.get(n) or 0) >= k for r in rows) >= 3), 1)
    busiest = sorted((r.get(n) or 0 for r in rows), reverse=True)[:10]
    most = min(CAPS.get(fmt, 400), _share(group_by) * busiest[-1]) if busiest else 0
    return max((s for s in STEPS if s <= most), default=1)


def value(row: Dict[str, Any], rank_by: str) -> Optional[float]:
    if rank_by == "economy":
        return 6 * (row.get("runs") or 0) / row["balls"] if row.get("balls") else None
    if rank_by == "runs_per_innings":
        return (row.get("runs") or 0) / row["innings_count"] if row.get("innings_count") else None
    if rank_by == "wpa_per_innings":
        return row["wpa"] / row["innings_count"] if row.get("wpa") is not None and row.get("innings_count") else None
    v = row.get(rank_by)
    return None if v is None else float(v)


def ranked(rows: List[Dict[str, Any]], rank_by: str, order: str) -> List[Dict[str, Any]]:
    """In order, best first; rows without a value last."""
    way = 1 if order == "asc" else -1

    def key(r):
        v = value(r, rank_by)
        return (v is None, way * v if v is not None else 0, -(r.get("balls") or 0))
    return sorted(rows, key=key)


def enough(rows: List[Dict[str, Any]], rank_by: str, floor: int, group_by: List[str]) -> List[Dict[str, Any]]:
    outs = MIN_OUTS if rank_by in PER_OUT and "match_id" not in group_by else 0
    n = "metric_balls" if rank_by in PRIMER else "balls"
    return [r for r in rows if (r.get(n) or 0) >= floor and (r.get("wickets") or 0) >= outs]


def finished_sql(fmt: str) -> str:
    return "(wickets >= 10" + (f" OR balls >= {FULL[fmt]})" if fmt in FULL else ")")


def finished(rows: List[Dict[str, Any]], fmt: str) -> List[Dict[str, Any]]:
    """Innings all out or with their overs used: a washout's 7 for none is nobody's lowest total."""
    return [r for r in rows if (r.get("wickets") or 0) >= 10 or (fmt in FULL and (r.get("balls") or 0) >= FULL[fmt])]


def name_matches(db, rows: List[Dict[str, Any]]) -> None:
    """`match`: who played and when, on rows that are about one match (an id says nothing to a reader)."""
    from sqlalchemy import text

    ids = list({str(r["match_id"]) for r in rows if r.get("match_id")})
    if not ids:
        return
    found = {str(m.id): {"date": str(m.date), "teams": [m.team1, m.team2], "competition": m.competition} for m in db.execute(
        text("SELECT id, date, team1, team2, competition FROM matches WHERE id = ANY(:ids)"), {"ids": ids})}
    for r in rows:
        if str(r.get("match_id")) in found:
            r["match"] = found[str(r["match_id"])]
