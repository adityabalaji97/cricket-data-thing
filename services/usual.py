"""
What is usual, for a question about one batter, bowler, side or ground (GET /query/deliveries?...&usual=true).

The same question, every filter kept, asked of the others: for a player the POOL with the most balls in the same format, competitions and
dates; for a side the other sides; for a ground the other grounds. Two rules from the cricket review (31 Dec 2026):
* Averaged over their balls, not over players (a tailender's three balls are no player's norm).
* Matched to his years: each year's usual counts by the balls he had in it. T20 scoring has risen so much that Dhir against spin (157) is set
  against 136, not the 131 of all years.
There is no usual, and None says so, where the filter is the result itself (how out, in control, innings of so many), for fielding, single
matches or formats mixed, or when too few others have faced it.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

POOL = 150
SIDES = 12                      # the sides with most balls stand for the others
MIN_BALLS, MIN_PLAYERS = 300, 10
YEAR_BALLS = 60                 # a year needs this many of the others' balls to have a usual of its own
OWN = {"bat": ("batters", "batter", "batting_teams", "batting_team"), "bowl": ("bowlers", "bowler", "bowling_teams", "bowling_team")}
SCOPE = ("fmt", "gender", "start_date", "end_date", "leagues", "include_international", "top_teams")
RESULTS = ("dismissal", "control", "min_balls", "max_balls", "min_runs", "max_runs", "min_wickets", "max_wickets", "having", "match_ids", "players",
           "partnership_players", "exclude_batters", "exclude_bowlers")
NO_USUAL = {"match_id", "match_date", "innings_date", "fielder", "partnership", "non_striker", "wagon_x", "wagon_y", "format", "dismissal", "control", "competition"}
TIME = ("year", "season")
SUMS = ("balls", "runs", "wickets", "dots", "boundaries", "fours", "sixes", "control_tagged", "in_control", "metric_balls", "impact")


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
        s = out[tuple(str(r.get(g)) for g in groups)][str(r.get("year") or r.get("season"))]
        for i, k in enumerate(SUMS):
            s[i] += float(r.get(k) or 0)
    return out


def rates(s: List[float]) -> Dict[str, Optional[float]]:
    b, runs, wkts, dots, bd, fours, sixes, tagged, ok, mb, im = s
    per = lambda a, n: a / n if n else None  # noqa: E731
    return {"r": per(runs, b), "w": per(wkts, b), "d": per(dots, b), "bd": per(bd, b), "ok": per(ok, tagged), "im": per(im, mb)}


def matched(theirs: Dict[Any, List[float]], his: Dict[Any, List[float]]) -> Dict[str, Any]:
    """The others' rates, each year counted by the balls he had in it."""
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
            "control_percentage": pct(v["ok"]), "impact_per_100": pct(v["im"])}


def usual(db, q: Dict[str, Any], run=None) -> Dict[str, Any]:
    """{of: player|team|ground, others: how many, rows: [{group values, balls, strike_rate, ...}]}, or {of: None}."""
    if run is None:
        from services.query_builder_v2 import run_deliveries_query as run
    if q.get("fmt") != "ALL" and "format" in (q.get("group_by") or []):  # the page's way of asking for one total
        q = {**q, "group_by": [g for g in q["group_by"] if g != "format"]}
    found = subject(q)
    if not found:
        return {"of": None}
    kind, side, name = found
    names, group, teams, team_group = OWN[side]
    q = {k: v for k, v in q.items() if k not in ("rank_by", "rank_order", "finished", "show_summary_rows", "query_mode", "ball_aggregation")}
    groups = [g for g in q.get("group_by") or [] if g not in (group,)]
    timed = groups if set(groups) & set(TIME) else [*groups, "year"]
    q.update(limit=10000, offset=0)
    if kind == "player":  # a side's or a ground's rows are read as the page's own are
        q["metrics_perspective"] = "bowling" if side == "bowl" else "batting"
    his = run(db, **{**q, "group_by": timed})["data"]
    rest = {**q, "group_by": timed}
    if kind == "player":
        scope = {k: q[k] for k in SCOPE if k in q}
        pool = [r[group] for r in run(db, **{**scope, "group_by": [group], "limit": POOL + 1, "offset": 0, "metrics_perspective": q["metrics_perspective"]})["data"]]
        pool = [n for n in pool if n and n != name][:POOL]
        rest.update({names: pool, teams: []})
        theirs, others = run(db, **rest)["data"] if len(pool) >= MIN_PLAYERS else [], len(pool)
    else:  # everyone, less the one asked about
        by, drop = (team_group, {teams: []}) if kind == "team" else ("venue", {"venue": None})
        everyone = run(db, **{**rest, **drop, "group_by": [*timed, by]})["data"]
        balls: Dict[str, int] = defaultdict(int)
        for r in everyone:
            balls[r[by]] += r["balls"]
        mine = {r for r in balls if str(r) == str(name)} | {n for n in balls if kind == "ground" and str(name) in str(n)}
        keep = [n for n in sorted(balls, key=lambda n: -balls[n]) if n not in mine][:SIDES if kind == "team" else None]
        theirs, others = [r for r in everyone if r[by] in set(keep)], len(keep)
    them, him = tally(theirs, groups), tally(his, groups)
    rows = [{**dict(zip(groups, k)), **matched(v, him.get(k))} for k, v in them.items() if k in him and sum(s[0] for s in v.values()) >= MIN_BALLS]
    return {"of": kind if rows else None, "side": side, "others": others, "group_by": groups, "rows": rows}
