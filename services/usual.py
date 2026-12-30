"""
What is usual, for a question about one batter, bowler, side or ground (GET /query/deliveries?...&usual=true).

The same question, every filter kept, asked of the others: for a player the POOL with the most balls in the same format, competitions and
dates; for a side the other sides, and for a ground the other grounds, in the same competitions and years (a full member against the other
full members: India's others aren't Indonesia). Two rules from the cricket review (31 Dec 2026):
* Averaged over their balls, not over players (a tailender's three balls are no player's norm).
* Matched to his years: each year's usual counts by the balls he had in it. T20 scoring has risen so much that Dhir against spin (157) is set
  against 136, not the 131 of all years.
There is no usual, and None says so, where the filter is the result itself (how out, in control, innings of so many), for fielding, single
matches or formats mixed, or when too few others have faced it.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

VERSION = "u1"
POOL = 150
FULL = {"India", "Australia", "England", "West Indies", "New Zealand", "South Africa", "Pakistan", "Sri Lanka", "Bangladesh", "Afghanistan", "Ireland", "Zimbabwe"}
MIN_BALLS, MIN_PLAYERS = 300, 10
YEAR_BALLS = 60                 # a year needs this many of the others' balls to have a usual of its own
OWN = {"bat": ("batters", "batter", "batting_teams", "batting_team"), "bowl": ("bowlers", "bowler", "bowling_teams", "bowling_team")}
SCOPE = ("fmt", "gender", "start_date", "end_date", "leagues", "include_international", "top_teams")
RESULTS = ("dismissal", "control", "min_balls", "max_balls", "min_runs", "max_runs", "min_wickets", "max_wickets", "having", "match_ids", "players",
           "partnership_players", "exclude_batters", "exclude_bowlers")
NO_USUAL = {"match_id", "match_date", "innings_date", "fielder", "partnership", "non_striker", "wagon_x", "wagon_y", "format", "dismissal", "control", "competition"}
TIME = ("year", "season")
SUMS = ("balls", "runs", "wickets", "dots", "boundaries", "fours", "sixes", "control_tagged", "in_control", "metric_balls", "impact", "innings_count")


def subject(q: Dict[str, Any]) -> Optional[Tuple[str, str, str]]:
    """(kind, side, name) of the one thing asked about: a named player, else a side, else a ground."""
    groups = q.get("group_by") or []
    if q.get("fmt") == "ALL" or q.get("query_mode", "delivery") != "delivery" or q.get("ball_aggregation") == "cumulative" or set(groups) & NO_USUAL:
        return None
    if any(q.get(k) not in (None, [], "") for k in RESULTS) or any(str(f).startswith("fielder:") for f in q.get("dimension_filters") or []):
        return None
    bat, bowl = q.get("batters") or [], q.get("bowlers") or []
    if len(bat) == 1 and "bowler" not in groups:
        return "player", "bat", bat[0]
    if len(bowl) == 1 and not bat and "batter" not in groups:
        return "player", "bowl", bowl[0]
    if bat or bowl or {"batter", "bowler", "batting_team", "bowling_team", "venue"} & set(groups):
        return None
    if len(q.get("batting_teams") or []) == 1 and not q.get("bowling_teams"):
        return "team", "bat", q["batting_teams"][0]
    if len(q.get("bowling_teams") or []) == 1 and not q.get("batting_teams"):
        return "team", "bowl", q["bowling_teams"][0]
    if q.get("venue") and not (q.get("teams") or q.get("batting_teams") or q.get("bowling_teams")):
        return "ground", "bat", q["venue"]
    return None


def tally(rows: List[Dict[str, Any]], groups: List[str]) -> Dict[tuple, Dict[Any, List[float]]]:
    """{group values: {year: sums}}."""
    out: Dict[tuple, Dict[Any, List[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0] * len(SUMS)))
    for r in rows:
        r = {**r, "in_control": (r.get("control_percentage") or 0) * (r.get("control_tagged") or 0) / 100}
        s = out[tuple(str(r.get(g)) for g in groups)][f"{r.get('year') or r.get('season')} {r.get('competition') or ''}".strip()]
        for i, k in enumerate(SUMS):
            s[i] += float(r.get(k) or 0)
    return out


def rates(s: List[float]) -> Dict[str, Optional[float]]:
    b, runs, wkts, dots, bd, _, _, tagged, ok, mb, im, inns = s
    per = lambda a, n: a / n if n else None  # noqa: E731
    return {"r": per(runs, b), "w": per(wkts, b), "d": per(dots, b), "bd": per(bd, b), "ok": per(ok, tagged), "im": per(im, mb), "in": per(runs, inns)}


def matched(theirs: Dict[Any, List[float]], his: Dict[Any, List[float]], strict: bool = False) -> Optional[Dict[str, Any]]:
    """The others' rates, each year counted by the balls he had in it. strict: only years (and competitions) the others played too, and None
    when those hold under half his balls."""
    if strict:
        shared = {y: v for y, v in his.items() if theirs.get(y) and theirs[y][0] >= YEAR_BALLS}
        if not shared or sum(v[0] for v in shared.values()) < 0.5 * sum(v[0] for v in his.values()):
            return None
        theirs, his = {y: theirs[y] for y in shared}, shared
    whole = [sum(v) for v in zip(*theirs.values())]
    all_years = rates(whole)
    got: Dict[str, List[float]] = defaultdict(lambda: [0.0, 0.0])
    for year, mine in (his or {}).items():
        t = theirs.get(year)
        r = rates(t) if t and t[0] >= YEAR_BALLS else all_years
        for k in all_years:
            weight = mine[SUMS.index("metric_balls")] if k == "im" else mine[0]
            v = r[k] if r[k] is not None else all_years[k]
            if v is not None and weight:
                got[k][0] += v * weight
                got[k][1] += weight
    v = {k: (got[k][0] / got[k][1] if got[k][1] else all_years[k]) for k in all_years}
    pct = lambda x: None if x is None else round(100 * x, 2)  # noqa: E731
    return {"balls": int(whole[0]), "strike_rate": pct(v["r"]), "economy": None if v["r"] is None else round(6 * v["r"], 3), "average": round(v["r"] / v["w"], 2) if v["w"] else None,
            "balls_per_dismissal": round(1 / v["w"], 2) if v["w"] else None, "dot_percentage": pct(v["d"]), "boundary_percentage": pct(v["bd"]),
            "control_percentage": pct(v["ok"]), "impact_per_100": pct(v["im"]), "runs_per_innings": None if v["in"] is None else round(v["in"], 1)}


def pool_of(db, run, scope: Dict[str, Any], side: str) -> List[str]:
    """The POOL + 1 names with most balls in a scope. The slow part (5-20 s over every ball), so warm() keeps the common ones ready."""
    group = OWN[side][1]
    rows = run(db, **{**scope, "group_by": [group], "limit": POOL + 1, "offset": 0, "metrics_perspective": "bowling" if side == "bowl" else "batting"})["data"]
    return [r[group] for r in rows if r[group]]


def warm(db) -> int:
    """The pools behind the common questions, after the nightly load: every format and the IPL, over all years and the last few."""
    from datetime import date

    from services.query_builder_v2 import run_deliveries_query as run

    n, year = 0, date.today().year
    for fmt, leagues in (("T20", []), ("T20", ["IPL"]), ("T20", ["T20I"]), ("ODI", []), ("TEST", [])):
        for since in (None, *(date(y, 1, 1) for y in range(year - 3, year))):
            for side in OWN:
                try:
                    pool_of(db, run, {"fmt": fmt, "gender": "male", **({"start_date": since} if since else {}), **({"leagues": leagues} if leagues else {}), "include_international": False}, side)
                    n += 1
                except Exception:  # one slow scan never stops the rest
                    db.rollback()
    return n


def asked(q: Dict[str, Any]) -> Dict[str, Any]:
    """The question without what doesn't change its usual: the page's one total (grouped by format), the ranking and the paging."""
    if q.get("fmt") != "ALL" and "format" in (q.get("group_by") or []):
        q = {**q, "group_by": [g for g in q["group_by"] if g != "format"]}
    return {k: v for k, v in q.items() if k not in ("rank_by", "rank_order", "finished", "show_summary_rows", "limit", "offset") and v not in (None, [], "")}


def get(db, q: Dict[str, Any]) -> Dict[str, Any]:
    """usual(), cached, and worked out one at a time in the background (services/page_builds.py): several scans at once would hold every
    database connection this process has. PageBuilding until it is ready."""
    from services.page_builds import get_or_build

    q = asked(q)
    if not subject(q):
        return {"of": None}
    key = {"kind": "query_usual", "v": VERSION, **{k: str(v) if hasattr(v, "isoformat") else v for k, v in q.items()}}
    return get_or_build(db, key, lambda s: usual(s, q), patience=4)


def usual(db, q: Dict[str, Any], run=None) -> Dict[str, Any]:
    """{of: player|team|ground, others: how many, rows: [{group values, balls, strike_rate, ...}]}, or {of: None}."""
    if run is None:
        from services.query_builder_v2 import run_deliveries_query as run
    q = asked(q)
    found = subject(q)
    if not found:
        return {"of": None}
    kind, side, name = found
    names, group, teams, team_group = OWN[side]
    q = {k: v for k, v in q.items() if k not in ("query_mode", "ball_aggregation")}
    groups = [g for g in q.get("group_by") or [] if g not in (group,)]
    timed = groups if set(groups) & set(TIME) else [*groups, "year"]
    q.update(limit=10000, offset=0)
    if kind == "player":  # a side's or a ground's rows are read as the page's own are
        q["metrics_perspective"] = "bowling" if side == "bowl" else "batting"
    his = run(db, **{**q, "group_by": timed})["data"]
    rest = {**q, "group_by": timed}
    if kind == "player":
        scope = {k: q[k] for k in SCOPE if k in q}
        pool = [n for n in pool_of(db, run, scope, side) if n != name][:POOL]
        rest.update({names: pool, teams: []})
        theirs, others = run(db, **rest)["data"] if len(pool) >= MIN_PLAYERS else [], len(pool)
    else:  # everyone, less the one asked about
        by, drop = (team_group, {teams: []}) if kind == "team" else ("venue", {"venue": None})
        his = run(db, **{**q, "group_by": [*timed, "competition"]})["data"]
        everyone = run(db, **{**rest, **drop, "group_by": [*timed, "competition", by], "limit": 60000})["data"]
        played = {(str(r.get("year") or r.get("season")), r["competition"]) for r in his}
        near = [r for r in everyone if (str(r.get("year") or r.get("season")), r["competition"]) in played]
        nation = kind == "team" and name in FULL
        if kind == "team" and not nation and any(r[by] in FULL for r in near):
            return {"of": None}  # an associate's games are against whoever is in reach
        own = {str(name)} | {str(r[by]) for r in near if kind == "ground" and str(name).split(",")[0] == str(r[by]).split(",")[0]}
        theirs = [r for r in near if str(r[by]) not in own and (not nation or r[by] in FULL)]
        others = len({r[by] for r in theirs})
    them, him = tally(theirs, groups), tally(his, groups)
    found_rows = [(k, matched(v, him[k], strict=kind != "player")) for k, v in them.items() if k in him and sum(s[0] for s in v.values()) >= MIN_BALLS]
    rows = [{**dict(zip(groups, k)), **m} for k, m in found_rows if m]
    return {"of": kind if rows else None, "side": side, "others": others, "group_by": groups, "rows": rows}
