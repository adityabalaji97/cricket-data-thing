"""
A side's page for Tests (/team?team=India&format=TEST): the same call as the T20 and ODI page (services/team_page.py), asking
what a Test side is asked: how it bats and bowls against pace and spin, home and away, who bats where, who has done it.

Ranked against the sides with enough Tests in the window. Runs a wicket is the measure throughout: runs off the bat for
each wicket lost, and runs charged to bowlers for each wicket they took. All queries run on the Test tables
(database.format_tables).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence

from services.team_page import LAST, _short, batting_order

PEER_MIN_TESTS = 5       # fewer Tests in the window than this: not ranked
PEER_MIN_WICKETS = 30    # a side needs this many wickets against (or by) pace or spin to be ranked on it
ORDER_TESTS = 10         # "who bats where" is the side now, not everyone since the window began
TOP_BAT_BALLS, TOP_BOWL_BALLS = 300, 400
# Where a side has hosted Tests outside its own country: home, unless the other side lives there.
ADOPTED = {"Afghanistan": {"United Arab Emirates", "India"}, "Pakistan": {"United Arab Emirates"}}
KINDS = {"pace bowler": "pace", "spin bowler": "spin"}


def record(games: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    return {"won": sum(g["result"] == "won" for g in games), "lost": sum(g["result"] == "lost" for g in games),
            "drew": sum(g["result"] == "drew" for g in games), "of": len(games)}


def games_of(tests: Sequence[Dict[str, Any]], names: Sequence[str]) -> List[Dict[str, Any]]:
    """Finished Tests, newest first (red_ball.matches_of), seen from the side."""
    from services.test_matches import innings_declared, side_line

    out = []
    adopted = set().union(*(ADOPTED.get(n, set()) for n in names))
    for m in tests:
        n = len(m["innings"])
        mine = [{**i, "declared": innings_declared(i["innings"], i["wickets"], k == n - 1, m["outcome"].get("declared"))}
                for k, i in enumerate(m["innings"]) if i["team"] in names]
        opp = m["team2"] if m["team1"] in names else m["team1"]
        out.append({"match_id": str(m["id"]), "date": str(m["date"]), "opp": opp, "opp_short": _short(opp), "country": m["city"],
                    "home": m["city"] in names or (m["city"] in adopted and m["city"] != opp), "first": m["innings"][0]["team"] in names, "score": side_line(mine),
                    "result": "won" if m["winner"] in names else "lost" if m["winner"] else "drew"})
    return out


def grouped(games: Sequence[Dict[str, Any]], key: str) -> List[Dict[str, Any]]:
    found = defaultdict(list)
    for g in games:
        found[g[key]].append(g)
    return sorted(({"name": k, "short": _short(k), **record(v)} for k, v in found.items() if k), key=lambda r: (-r["of"], r["name"]))


def ranked(rows: Sequence[Dict[str, Any]], side_key: str, names: Sequence[str], peers: Sequence[str], best: str) -> Dict[str, Any]:
    """{all, pace, spin: {value, rank, of}}: runs a wicket, ranked among `peers`. `best`: "high" for batting, "low" for bowling."""
    totals: Dict[str, Dict[str, List[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for r in rows:
        side = "me" if r[side_key] in names else r[side_key]
        if side != "me" and side not in peers:
            continue
        for kind in ("all", KINDS.get(r["bowl_kind"])):
            if kind:
                totals[kind][side][0] += r["runs"] or 0
                totals[kind][side][1] += r["wickets"] or 0
    out = {}
    for kind in ("all", "pace", "spin"):
        per = {s: runs / wickets for s, (runs, wickets) in totals[kind].items() if wickets >= PEER_MIN_WICKETS}
        if "me" in per and len(per) >= 3:
            mine = per["me"]
            ahead = sum(1 for v in per.values() if (v > mine if best == "high" else v < mine))
            out[kind] = {"value": round(mine, 1), "rank": 1 + ahead, "of": len(per)}
    return out


def ratings_after(rows: Sequence[Any], names: Sequence[str], peers: Sequence[str], start: date) -> Optional[Dict[str, Any]]:
    """The side's Elo after each Test and its place among the peers' latest. `rows`: finished Tests in order, with the
    ratings the two sides came in with."""
    from services.elo import elo_after

    latest, series = {}, []
    for r in rows:
        if r.team1_elo is None or r.team2_elo is None:
            continue
        for side, mine, other in ((r.team1, r.team1_elo, r.team2_elo), (r.team2, r.team2_elo, r.team1_elo)):
            score = 0.5 if not r.winner else float(r.winner == side)
            after = elo_after(mine, other, score)
            side = "me" if side in names else side
            latest[side] = after
            if side == "me" and r.date >= start:
                series.append({"date": str(r.date), "elo": after})
    if not series:
        return None
    others = [v for s, v in latest.items() if s != "me" and s in peers]
    return {"series": series, "now": latest["me"], "rank": 1 + sum(v > latest["me"] for v in others), "of": len(others) + 1}


def top(q, team: str) -> Dict[str, Any]:
    bat = sorted(q(batting_teams=[team], group_by=["batter"], metrics_perspective="batting", min_balls=TOP_BAT_BALLS), key=lambda r: -(r["runs"] or 0))
    bowl = sorted((r for r in q(bowling_teams=[team], group_by=["bowler"], metrics_perspective="bowling", min_balls=TOP_BOWL_BALLS) if r["wickets"]),
                  key=lambda r: (-r["wickets"], r["runs"]))
    return {"bat": [{"name": r["batter"], "runs": r["runs"], "average": round(r["average"], 1) if r.get("average") else None} for r in bat[:5]],
            "bowl": [{"name": r["bowler"], "wickets": r["wickets"], "average": round(r["runs"] / r["wickets"], 1)} for r in bowl[:5]],
            "min_balls": {"bat": TOP_BAT_BALLS, "bowl": TOP_BOWL_BALLS}}


def build(db, team: str, period: str, start: date, end: date) -> Dict[str, Any]:
    from sqlalchemy import text

    from database import format_tables
    from services.preview_cards.red_ball import matches_of
    from services.query_builder_v2 import run_deliveries_query
    from services.teams import get_all_team_name_variations

    names = list({team, *get_all_team_name_variations(team)})
    base = {"team": team, "short": _short(team), "format": "TEST", "period": period,
            "window": {"start_date": start.isoformat(), "end_date": end.isoformat()}}
    with format_tables(db, "TEST"):
        games = games_of(matches_of(SimpleNamespace(db=db, end=end), "(team1 = ANY(:n) OR team2 = ANY(:n)) AND date >= :s",
                                    {"n": names, "s": start}), names)
        if not games:
            return {**base, "played": 0}
        peers = list(db.execute(text("""
            SELECT side FROM (SELECT team1 AS side, date FROM matches UNION ALL SELECT team2, date FROM matches) x
            WHERE date >= :s AND date <= :e GROUP BY side HAVING COUNT(*) >= :n"""), {"s": start, "e": end, "n": PEER_MIN_TESTS}).scalars())

        finished = db.execute(text("""SELECT date, team1, team2, winner, team1_elo, team2_elo FROM matches
            WHERE date <= :e AND (winner IS NOT NULL OR outcome->>'result' IS NOT NULL) ORDER BY date, id"""), {"e": end}).all()

        def q(**kw):
            return run_deliveries_query(db, fmt="TEST", start_date=start, end_date=end, limit=10000, **kw)["data"]

        batting = q(group_by=["batting_team", "bowl_kind"], metrics_perspective="batting")
        bowling = q(group_by=["bowling_team", "bowl_kind"], metrics_perspective="bowling")
        total = record(games)
        order = batting_order(db, team, {"filters": {"fmt": "TEST", "match_ids": [g["match_id"] for g in games[:ORDER_TESTS]]}})
        return {
            **base, "scope": {"kind": "international", "label": "Test sides", "competition": "Tests"},
            "played": total["of"], "won": total["won"], "lost": total["lost"], "drawn": total["drew"],
            "rating": ratings_after(finished, names, peers, start),
            "wicket": {"bat": ranked(batting, "batting_team", names, peers, "high"), "bowl": ranked(bowling, "bowling_team", names, peers, "low")},
            "results": {
                "last": games[:LAST],
                "home": record([g for g in games if g["home"]]), "home_in": sorted({_short(g["country"]) for g in games if g["home"] and g["country"] not in names}),
                "away": record([g for g in games if not g["home"]]),
                "batting_first": record([g for g in games if g["first"]]), "batting_second": record([g for g in games if not g["first"]]),
                "abroad": grouped([g for g in games if not g["home"]], "country"), "against": grouped(games, "opp"),
            },
            "order": {"tests": min(ORDER_TESTS, len(games)), "rows": order},
            "top": top(q, team),
        }
