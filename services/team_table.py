"""
The sides of one competition, best first (GET /team-table): the page behind /team with no side picked.

A side's rating is the team page's (services/team_page.rating): its Elo after its latest match, a renamed side counted as one. Beside it,
how it has moved, its last five, what its batting and its bowling are each worth, and who has beaten whom among them.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import text

VERSION = "a2"
INTERNATIONAL = {"T20I": "T20", "ODI": "ODI", "TEST": "TEST"}
LEAGUES = ("IPL", "BBL", "PSL", "CPL", "SA20", "T20 Blast", "Men's Hundred", "ILT20", "MLC", "Super Smash")
SEASON = 200      # days: a side with no match this near its competition's latest has folded or taken another name
LEAST = {"T20": 10, "ODI": 12, "TEST": 20}  # innings of batting, and of bowling, before a side is placed by them
MARKS = 40        # points a side's line is drawn with, at most


def _rows(db, comp: str, fmt: str, sides: Optional[List[str]]) -> List[Dict[str, Any]]:
    from database import format_tables
    from services.competition_aliases import variants_for
    from services.elo import elo_after_sql

    where, p = ("team1 = ANY(:s) AND team2 = ANY(:s)", {"s": sides}) if sides else ("competition = ANY(:c)", {"c": list({comp, *variants_for(comp)})})
    if sides:  # a rating moves with every match, not only those between the sides listed
        where = "(team1 = ANY(:s) OR team2 = ANY(:s)) AND match_type = 'international'" if fmt != "TEST" else "(team1 = ANY(:s) OR team2 = ANY(:s))"
    with format_tables(db, fmt):
        return [dict(r) for r in db.execute(text(f"""
            SELECT id, date, team1, team2, winner, outcome, {elo_after_sql(1)} AS e1, {elo_after_sql(2)} AS e2 FROM matches m
            WHERE {where} AND format = :f AND gender = 'male' AND date >= :from AND team1_elo IS NOT NULL AND team2_elo IS NOT NULL ORDER BY date, id"""),
            {**p, "f": fmt, "from": date.today() - timedelta(days=5 * 366)}).mappings()]


def _worth(db, comp: str, fmt: str, names: List[str], since: date) -> Dict[str, Dict[str, float]]:
    """{name: {bat_v, bat_n, bowl_v, bowl_n}} against the others listed, each side of the game summed for LEAST to be checked against:
    T20s, Impact over matches (runs, from the side's own point of view); ODIs, runs over balls, a side bowled out having used all of
    its innings; Tests, runs over wickets."""
    from database import format_tables
    from services.competition_aliases import variants_for

    t20 = fmt == "T20"
    comps, p = ("", {}) if comp in INTERNATIONAL else ("AND dd.competition = ANY(:c)", {"c": list({comp, *variants_for(comp)})})
    with format_tables(db, fmt):
        rows = db.execute(text(f"""
            SELECT dd.team_bat AS a, dd.team_bowl AS b, SUM(COALESCE(dd.score, 0)) AS r, SUM((COALESCE(dd.wide, 0) = 0 AND COALESCE(dd.noball, 0) = 0)::int) AS balls, MAX(dd.max_balls) AS whole,
                   SUM((LOWER(dd.out) = 'true' AND LOWER(COALESCE(dd.dismissal, '')) NOT IN ('retired not out (hurt)', 'retired hurt', 'not out'))::int) AS w
                   {', SUM(bm.impact::float8) AS im, COUNT(bm.impact) AS mb, COUNT(*) AS n' if t20 else ''}
            FROM delivery_details dd {'LEFT JOIN ball_metrics bm ON bm.delivery_id = dd.id' if t20 else ''}
            WHERE dd.gender = 'male' AND dd.format = :f AND dd.match_date >= :s AND dd.team_bat = ANY(:t) AND dd.team_bowl = ANY(:t) {comps} GROUP BY dd.p_match, dd.inns, 1, 2"""),
            {**p, "f": fmt, "s": since.isoformat(), "t": names}).mappings().all()
    out: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for q in rows:
        if t20 and (q["mb"] or 0) < 0.6 * q["n"]:
            continue
        balls, w = int(q["balls"]), int(q["w"])
        value, per = (float(q["im"]), 1) if t20 else (float(q["r"]), max(balls, int(q["whole"] or 0) or 300) if w >= 10 else balls) if fmt == "ODI" else (float(q["r"]), w)
        for side, k, way in ((q["a"], "bat", 1), (q["b"], "bowl", -1 if t20 else 1)):
            out[side][k + "_v"] += way * value
            out[side][k + "_per"] += per
            out[side][k + "_n"] += 1
    return out


def _thin(points: List[List[Any]]) -> List[List[Any]]:
    """Fewer points for a long line, its last always kept."""
    step = max(1, -(-len(points) // MARKS))
    return points[::-1][::step][::-1]


def build(db, comp: str) -> Dict[str, Any]:
    from models import INTERNATIONAL_TEAMS_RANKED
    from services.player_verdict import TOP_TEAMS
    from services.team_names import one_name
    from services.team_page import _short

    fmt = INTERNATIONAL.get(comp, "T20")
    top = list(INTERNATIONAL_TEAMS_RANKED[:TOP_TEAMS]) if comp in INTERNATIONAL else None
    plain = lambda n: n.replace(" (Men)", "")  # noqa: E731
    key = one_name
    today = date.today()
    since = date(today.year - 2, 1, 1)
    sides: Dict[str, Dict[str, Any]] = {}
    beat: Dict[str, Dict[str, List[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for m in _rows(db, comp, fmt, top):
        for mine, other, elo in ((m["team1"], m["team2"], m["e1"]), (m["team2"], m["team1"], m["e2"])):
            if top and mine not in top:
                continue
            s = sides.setdefault(key(mine), {"names": set(), "points": [], "games": []})
            s["names"].add(mine)
            s["name"], s["last"] = mine, m["date"]
            s["points"].append([m["date"], int(elo)])
            how = m["outcome"] if isinstance(m["outcome"], dict) else {}
            winner = m["winner"] or how.get("eliminator") or how.get("bowl_out")  # a tie settled by a super over
            end = "W" if winner == mine else "L" if winner == other else {"no result": "N", "tie": "T"}.get(how.get("result"), "D" if fmt == "TEST" else "N")
            s["games"].append([str(m["id"]), end, other, str(m["date"])])
            if end != "N" and m["date"] >= since:
                beat[key(mine)][key(other)]["WL".find(end) if end in "WL" else 2] += 1
    latest = max((s["last"] for s in sides.values()), default=today)
    live = {k: s for k, s in sides.items() if top or (latest - s["last"]).days < SEASON}
    worth = _worth(db, comp, fmt, sorted({n for s in live.values() for n in s["names"]}), since)
    out = []
    for k, s in live.items():
        now, year = s["points"][-1][1], today - timedelta(days=365)
        before = [e for d, e in s["points"] if d <= year]
        q: Dict[str, float] = defaultdict(float)
        for n in s["names"]:
            for x, v in worth.get(n, {}).items():
                q[x] += v
        rate = lambda x: round(q[f"{x}_v"] / q[f"{x}_per"] * (300 if fmt == "ODI" else 1), 2 if fmt == "T20" else 1) if q[f"{x}_n"] >= LEAST[fmt] and q[f"{x}_per"] else None  # noqa: E731
        won, lost = (sum(1 for g in s["games"] if g[1] == v and g[3] >= str(year)) for v in "WL")
        out.append({"key": k, "name": plain(s["name"]), "team": s["name"], "short": _short(plain(s["name"])), "now": now, "was": before[-1] if before else None, "last": str(s["last"]), "won": won, "lost": lost,
                    "five": [[g[0], g[1], _short(plain(g[2]))] for g in s["games"][-5:]], "line": [[str(d), e] for d, e in _thin([p for p in s["points"] if p[0] >= since])], "bat": rate("bat"), "bowl": rate("bowl")})
    out.sort(key=lambda s: (-s["now"], s["name"]))
    return {"version": VERSION, "in": comp, "format": fmt, "since": since.year, "sides": out, "beat": {a: {b: beat[a][b] for b in live if b != a and sum(beat[a][b])} for a in live}, "latest": str(latest)}


def get_table(db, comp: str) -> Dict[str, Any]:
    from services.query_cache import cached_run

    return cached_run(db, {"kind": "team_table", "v": VERSION, "in": comp, "day": date.today()}, lambda: build(db, comp))
