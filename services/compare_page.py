"""
Two players side by side (GET /compare-page): the same balls counted the same way for both, and everyone else's for scale.

One role at a time, batting or bowling, in one format, since a year, against strong sides (the profile's: major leagues and
T20Is and ODIs between the top 12) or in one competition or in everything. For each of the two: his figures, situations, innings
by innings, years, areas, shots, lengths and times out. For scale: the pool, those with the most balls in the same scope.
And the bowlers (or batters) both have faced, each counted by the balls both had of him: the smaller of the two.

An average counts every time out, run-outs too. A bowler's runs are the ones charged to him.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import text

from services.matchup_page import COLUMNS, TYPES, Where, _r, by_type, names_of
from services.query_dimensions import COUNTRY
from services.metrics.sql_defs import BOWLER_WICKET_TYPES, NON_DISMISSALS
from services.tracking_guard import MIN_GROUP_BALLS

VERSION = "c5"
POOL, POOL_MIN = 150, 150
SITUATION_MIN = {"T20": 30, "ODI": 60, "TEST": 120}   # balls each needs for a situation to be drawn
SHARED_MIN = 6
PHASE = {"T20": "CASE WHEN dd.over < 6 THEN 'powerplay' WHEN dd.over < 15 THEN 'middle' ELSE 'death' END",
         "ODI": "CASE WHEN dd.over < 10 THEN 'powerplay' WHEN dd.over < 40 THEN 'middle' ELSE 'death' END",
         "TEST": "CASE WHEN dd.over % 80 < 20 THEN 'new' ELSE 'old' END"}
_LIST = ", ".join(f"'{t}'" for t in BOWLER_WICKET_TYPES)
_NOT = ", ".join(f"'{t}'" for t in NON_DISMISSALS)
_WK = f"(LOWER(dd.out) = 'true' AND LOWER(dd.dismissal) IN ({_LIST}))"
_OUT = f"(LOWER(dd.out) = 'true' AND LOWER(COALESCE(dd.dismissal, '')) NOT IN ({_NOT}))"
NUMBERS = ("b", "seen", "r", "w", "dots", "bounds", "sixes", "ctl", "ctln", "mb")


def scope_of(fmt: str, scope: str, since, end: Optional[str] = None) -> Where:
    """scope: 'strong', 'all' or a competition. since: a year, or a first day ("2025-03-01"); end: a last day."""
    from models import INTERNATIONAL_TEAMS_RANKED
    from services.player_verdict import STRONG_T20_LEAGUES, TOP_TEAMS

    w = Where(["dd.gender = 'male'", "dd.format = :fmt", "dd.match_date >= :start"], {"fmt": fmt, "start": str(since) if "-" in str(since) else f"{since}-01-01"})
    if end:
        w = w.add("dd.match_date <= :end", end=str(end))
    if scope == "all" or fmt == "TEST":
        return w
    if scope != "strong":
        return w.add("dd.competition = :league", league=scope)
    top = "(dd.team_bat = ANY(:top) AND dd.team_bowl = ANY(:top))"
    sides = list(INTERNATIONAL_TEAMS_RANKED[:TOP_TEAMS])
    return w.add(f"(dd.competition = ANY(:leagues) OR {top})", leagues=list(STRONG_T20_LEAGUES), top=sides) if fmt == "T20" else w.add(top, top=sides)


def scan(db, fmt: str, w: Where, role: str, splits: Dict[str, Sequence[str]]) -> Dict[str, List[Dict[str, Any]]]:
    """{split: rows}. Balls are the ones faced, or the fair ones bowled; runs are off the bat, or charged to the bowler."""
    from database import format_tables

    bat = role == "bat"
    if bat:
        w = w.add("COALESCE(dd.wide, 0) = 0")
    where = {**COLUMNS, "phase": PHASE[fmt], "inn": "dd.inns", "home": f"CASE WHEN {COUNTRY} = dd.team_{role} THEN 'home' WHEN {COUNTRY} = dd.team_{'bowl' if role == 'bat' else 'bat'} THEN 'away' END"}
    cols = list(dict.fromkeys(c for s in splits.values() for c in s))
    runs = "COALESCE(dd.batruns, 0)" if bat else "COALESCE(dd.batruns, 0) + COALESCE(dd.wide, 0) + COALESCE(dd.noball, 0)"
    fair = "1" if bat else "(COALESCE(dd.wide, 0) = 0 AND COALESCE(dd.noball, 0) = 0)::int"
    t20 = fmt == "T20"
    more = ", SUM(bm.impact::float8) AS im, SUM(bm.raa::float8) AS raa, SUM(bm.waa::float8) AS waa, SUM(bm.wpa::float8) AS wpa, COUNT(bm.impact) AS mb, STDDEV_SAMP(bm.impact::float8) AS sdi, STDDEV_SAMP(bm.raa::float8) AS sda, STDDEV_SAMP(bm.wpa::float8) AS sdw" if t20 else ""
    sql = f"""
        WITH x AS (SELECT {''.join(f'{where[c]} AS {c}, ' for c in cols)} dd.id, {runs} AS runs, COALESCE(dd.batruns, 0) AS off_bat, {fair} AS fair, (COALESCE(dd.wide, 0) = 0)::int AS seen, {_WK} AS wk, dd.control AS ctl FROM delivery_details dd WHERE {w.sql})
        SELECT {f"GROUPING({', '.join(cols)}) AS g, {', '.join(cols)}," if cols else '0 AS g,'} SUM(fair) AS b, SUM(seen) AS seen, SUM(runs) AS r, SUM(wk::int) AS w, SUM((runs = 0)::int) AS dots,
               SUM((off_bat >= 4)::int) AS bounds, SUM((off_bat >= 6)::int) AS sixes, SUM(ctl) AS ctl, COUNT(ctl) AS ctln, STDDEV_SAMP(runs::float8) AS sd{more}
        FROM x {'LEFT JOIN ball_metrics bm ON bm.delivery_id = x.id' if t20 else ''} GROUP BY GROUPING SETS ({', '.join('(' + ', '.join(s) + ')' for s in splits.values())})"""
    with format_tables(db, fmt):
        rows = [dict(q) for q in db.execute(text(sql), w.params).mappings()]
    of = {sum(1 << (len(cols) - 1 - i) for i, c in enumerate(cols) if c not in s): k for k, s in splits.items()}
    out: Dict[str, List[Dict[str, Any]]] = {k: [] for k in splits}
    sign = 1 if bat else -1   # everything from the player's own side: a bowler's Impact is what the batters lost
    for q in rows:
        k = of[int(q.pop("g"))]
        if all(q[c] is not None for c in splits[k]) and q["b"]:
            row = {c: q[c] for c in splits[k]}
            row.update({n: int(q[n] or 0) for n in NUMBERS if n in q}, sd=float(q["sd"] or 0))
            if t20:
                row.update({n: sign * float(q[n] or 0) for n in ("im", "raa", "waa", "wpa")}, **{n: float(q[n] or 0) for n in ("sdi", "sda", "sdw")})
            out[k].append(row)
    return out


def figures(x: Dict[str, Any], outs: Optional[int] = None, fmt: str = "T20") -> Dict[str, Any]:
    """outs: every time out, for a batter's average."""
    b, r, w = x["b"], x["r"], x["w"] if outs is None else outs
    out = {"b": b, "r": r, "w": w, "sr": _r(100 * r / b, 2), "ec": _r(6 * r / b, 2), "av": _r(r / w, 2) if w else None, "bw": _r(b / w, 1) if w else None, "dot": _r(100 * x["dots"] / b), "bd": _r(100 * x["bounds"] / b),
           "sd": _r(x["sd"], 2), "fs": _r(100 * (1 - x["ctl"] / x["ctln"])) if x["ctln"] >= 60 and x["ctln"] > 0.5 * b else None}
    if x.get("mb") and x["mb"] > 0.6 * b:
        n = x["seen"]  # every ball but wides, as the query builder has it
        out.update(im=_r(100 * x["im"] / n, 2), raa=_r(100 * x["raa"] / n, 2), waa=_r(100 * x["waa"] / n, 2), wpa=_r(x["wpa"], 2), sdi=_r(x["sdi"], 2), sda=_r(x["sda"], 2), sdw=_r(x["sdw"], 4))
    return out


def luck(f: Dict[str, Any]) -> Dict[str, float]:
    """How far luck could move each figure, either way (95%)."""
    b, w, n = f["b"], f["w"], 1.96 / math.sqrt(f["b"])
    part = lambda k: None if f.get(k) is None else 100 * n * math.sqrt(max(f[k] / 100 * (1 - f[k] / 100), 0))  # noqa: E731
    out = {"sr": 100 * n * f["sd"], "ec": 6 * n * f["sd"], "dot": part("dot"), "bd": part("bd"), "fs": part("fs")}
    if w:
        out.update(av=f["av"] * 1.96 / math.sqrt(w), bw=f["bw"] * 1.96 / math.sqrt(w))
    if f.get("im") is not None:
        out.update(im=100 * n * f["sdi"], raa=100 * n * f["sda"], waa=196 * math.sqrt(w + 0.5) / b, wpa=1.96 * f["sdw"] * math.sqrt(b))
    return {k: _r(v, 3) for k, v in out.items() if v is not None}


def times_out(db, fmt: str, w: Where, pids: Optional[Sequence[int]] = None) -> List[Dict[str, Any]]:
    """Every time out by batter: with pids, one row each; without, counts for everyone."""
    from database import format_tables

    w = w.add(_OUT)
    if pids:
        sql, p = f"SELECT dd.p_out AS pid, dd.p_match AS m, dd.inns, dd.year::int AS year, LOWER(dd.dismissal) AS how FROM delivery_details dd WHERE {w.sql} AND dd.p_out = ANY(:outs)", {**w.params, "outs": list(pids)}
    else:
        sql, p = f"SELECT dd.p_out AS pid, COUNT(*) AS n FROM delivery_details dd WHERE {w.sql} AND dd.p_out IS NOT NULL GROUP BY 1", w.params
    with format_tables(db, fmt):
        return [dict(q) for q in db.execute(text(sql), p).mappings()]


def innings(db, fmt: str, w: Where, role: str, pids: Sequence[int]) -> List[Dict[str, Any]]:
    from database import format_tables

    me, runs = ("p_bat", "dd.batruns") if role == "bat" else ("p_bowl", "COALESCE(dd.batruns, 0) + COALESCE(dd.wide, 0) + COALESCE(dd.noball, 0)")
    sql = f"""SELECT dd.p_match AS m, dd.inns, SUM(COALESCE({runs}, 0)) AS r, SUM((COALESCE(dd.wide, 0) = 0)::int) AS b, SUM({_WK}::int) AS w{', SUM(bm.impact::float8) AS im' if fmt == 'T20' else ''}
              FROM delivery_details dd {'LEFT JOIN ball_metrics bm ON bm.delivery_id = dd.id' if fmt == 'T20' else ''} WHERE {w.sql} AND dd.{me} = ANY(:me) GROUP BY 1, 2"""
    with format_tables(db, fmt):
        return [dict(q) for q in db.execute(text(sql), {**w.params, "me": list(pids)}).mappings()]


def pool(db, fmt: str, scope: str, since, role: str, end: Optional[str] = None) -> Dict[str, Any]:
    """Those with the most balls in this scope, with what each did in every situation: one scan for every pair of players."""
    from services.query_cache import cached_run

    who = "bat" if role == "bat" else "bowl"

    def run():
        w = scope_of(fmt, scope, since, end)
        x = scan(db, fmt, w, role, {"who": [who], "phase": [who, "phase"], "side": [who, "kind" if role == "bat" else "hand"], "inn": [who, "home" if fmt == "TEST" else "inn"]})
        top = sorted((q for q in x["who"] if q["b"] >= POOL_MIN), key=lambda q: -q["b"])[:POOL]
        outs = {q["pid"]: q["n"] for q in times_out(db, fmt, w)} if role == "bat" else {}
        keep, names = {q[who] for q in top}, names_of(db, [q[who] for q in top])
        rows = [{"pid": q[who], "n": names.get(q[who]), **figures(q, outs.get(q[who], q["w"]) if role == "bat" else None)} for q in top]
        parts: Dict[str, List[float]] = defaultdict(list)
        key = main_of(fmt, role)
        for split, col in (("phase", "phase"), ("side", "kind" if role == "bat" else "hand"), ("inn", "home" if fmt == "TEST" else "inn")):
            for q in x[split]:
                if q[who] in keep and q["b"] >= SITUATION_MIN[fmt]:
                    v = figures(q).get(key)
                    if v is not None:
                        parts[str(q[col])].append(v)
        return {"rows": rows, "mid": {k: _r(sorted(v)[len(v) // 2], 2) for k, v in parts.items() if len(v) > 9}}
    return cached_run(db, {"kind": "compare_page_pool", "v": VERSION, "fmt": fmt, "scope": scope, "since": since, "role": role, **({"end": end} if end else {})}, run)


def main_of(fmt: str, role: str) -> str:
    """The one figure a situation or a year is read by."""
    return "im" if fmt == "T20" else ("sr" if role == "bat" else "ec") if fmt == "ODI" else "av"


def player(db, fmt: str, w: Where, role: str, name: str, pids: Sequence[int]) -> Optional[Dict[str, Any]]:
    bat = role == "bat"
    mine = w.add(f"dd.{'p_bat' if bat else 'p_bowl'} = ANY(:me)", me=list(pids))
    x = scan(db, fmt, mine, role, {"all": [], "phase": ["phase"], "kind": ["kind"], "style": ["style"], "hand": ["hand"], "inn": ["home" if fmt == "TEST" else "inn"], "year": ["year"], "zone": ["zone"], "shot": ["shot"], "length": ["length"], "line": ["line"], "other": ["bowl" if bat else "bat"]})
    if not x["all"] or x["all"][0]["b"] < 12:
        return None
    outs = times_out(db, fmt, w, pids) if bat else []
    inn = innings(db, fmt, w, role, pids)
    year_outs = Counter(q["year"] for q in outs)
    gone = {(q["m"], q["inns"]) for q in outs}
    fig = lambda rows, k: {str(q[k]): figures(q) for q in rows}  # noqa: E731
    types = by_type(x["style"], x["kind"]) if bat else {}
    tagged = lambda rows, k: [[q[k], q["b"], q["r"], q["w"]] for q in rows if q[k] and q["b"] >= MIN_GROUP_BALLS]  # noqa: E731
    how = Counter({"lbw": "LBW", "leg before wicket": "LBW", "run out": "Run out"}.get(q["how"], (q["how"] or "").capitalize()) for q in outs) if bat else {}
    whole = figures(x["all"][0], len(outs) if bat else None)
    return {"n": name, "pids": list(pids), "all": whole, "e": luck(whole), "hand": max(x["hand"], key=lambda q: q["b"])["hand"] if bat and x["hand"] else None,
            "phase": fig(x["phase"], "phase"), "side": fig(x["kind"] if bat else x["hand"], "kind" if bat else "hand"), "inn": fig(x["inn"], "home" if fmt == "TEST" else "inn"), "types": {k: [v["b"], v["r"], v["w"], _r(v["im"])] for k, v in types.items()},
            "years": [[q["year"], *(lambda f: [f["b"], f["r"], f["w"], f.get("im")])(figures(q, year_outs[q["year"]] if bat else None))] for q in sorted(x["year"], key=lambda q: q["year"])],
            "innings": [[int(q["r"]), int(q["b"]), int(q["w"]), int((q["m"], q["inns"]) in gone)] for q in inn], "matches": len({q["m"] for q in inn}),
            "zones": [[int(q["zone"]), q["b"], q["r"]] for q in x["zone"] if 1 <= int(q["zone"]) <= 8 and q["b"] >= MIN_GROUP_BALLS], "shots": tagged(x["shot"], "shot"), "lengths": tagged(x["length"], "length"), "lines": tagged(x["line"], "line"),
            "how": sorted(how.items(), key=lambda q: -q[1]) if bat else [], "_other": {q["bowl" if bat else "bat"]: q for q in x["other"]}}


def shared(db, fmt: str, role: str, a: Dict[str, Any], b: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Those both have faced, each counted by the balls both had of him (the smaller of the two), so neither is flattered by easier opponents."""
    A, B = a["_other"], b["_other"]
    both = [k for k in A if k in B and min(A[k]["b"], B[k]["b"]) >= SHARED_MIN]
    if len(both) < 5:
        return None
    wt = {k: min(A[k]["b"], B[k]["b"]) for k in both}
    total = sum(wt.values())

    main = main_of(fmt, role)

    def side(p):
        X = p["_other"]
        rate = lambda f: sum(wt[k] * (X[k].get(f) or 0) / X[k]["b"] for k in both)  # noqa: E731
        r, w = rate("r"), rate("w")
        v = {"im": lambda: 100 * rate("im") / total, "sr": lambda: 100 * r / total, "ec": lambda: 6 * r / total, "av": lambda: r / w if w else None}[main]()
        # A player's own spread of outcomes, over balls counted unequally; for an average, over outs counted unequally.
        wide = math.sqrt(sum(wt[k] ** 2 / X[k]["b"] for k in both)) / total
        e = v * 1.96 * math.sqrt(sum(wt[k] ** 2 * X[k]["w"] / X[k]["b"] ** 2 for k in both)) / w if main == "av" and w else {"im": 196 * (p["all"].get("sdi") or 0), "sr": 196 * p["all"]["sd"], "ec": 11.76 * p["all"]["sd"], "av": 0}[main] * wide
        return {"b": sum(X[k]["b"] for k in both), "v": _r(v, 2), "e": _r(e, 2)}
    top = sorted(both, key=lambda k: -wt[k])[:12]
    names = names_of(db, top)
    cut = lambda q: [q["b"], q["r"], q["w"], _r(q["im"]) if "im" in q else None]  # noqa: E731
    return {"n": len(both), "balls": total, "a": side(a), "b": side(b), "rows": [[names[k], cut(A[k]), cut(B[k])] for k in top if k in names]}


def ranks(rows: List[Dict[str, Any]], p: Dict[str, Any], role: str) -> Dict[str, Any]:
    """{measure: [place, of, best, worst]} among the pool and him: best and worst are the places luck could give him. Low is good for a
    batter's dots and false shots and a bowler's economy, average, balls a wicket and boundaries."""
    low = {"dot", "fs"} if role == "bat" else {"ec", "av", "bw", "bd"}
    out, e = {}, p["e"]
    for k in ("im", "raa", "waa", "wpa", "sr", "ec", "av", "bw", "dot", "bd", "fs"):
        v = p["all"].get(k)
        rest = [q[k] for q in rows if q.get(k) is not None and q["pid"] not in p["pids"]]
        if v is not None and len(rest) > 19:
            at = lambda x: 1 + sum((q < x) if k in low else (q > x) for q in rest)  # noqa: E731,B023
            out[k] = [at(v), len(rest) + 1, *sorted((at(v - e[k]), at(v + e[k])))]
    return out


def a_match(one: Sequence[Dict[str, Any]], two: Sequence[Dict[str, Any]]) -> List[Any]:
    """Impact a match with bat, with ball and together, each with how far luck could move it: [[bat, e], [ball, e], [both, e], matches]."""
    by: Dict[Any, List[float]] = defaultdict(lambda: [0.0, 0.0])
    for i, rows, way in ((0, one, 1), (1, two, -1)):
        for q in rows:
            by[q["m"]][i] += way * float(q["im"] or 0)
    n = len(by)
    out: List[Any] = []
    for V in ([v[0] for v in by.values()], [v[1] for v in by.values()], [sum(v) for v in by.values()]):
        mean = sum(V) / n
        out.append([_r(mean, 2), _r(1.96 * math.sqrt(sum((v - mean) ** 2 for v in V) / max(1, n - 1) / n), 2)])
    return [*out, n]


def build(db, a: str, b: str, fmt: str = "T20", role: str = "bat", scope: str = "strong", since: int = 2024) -> Dict[str, Any]:
    from services.query_builder_v2 import _player_ids

    w = scope_of(fmt, scope, since)
    ids = {n: _player_ids([n], db) or [-1] for n in (a, b)}
    pa, pb = (player(db, fmt, w, role, n, ids[n]) for n in (a, b))
    known = {n: names_of(db, ids[n][:1]).get(ids[n][0]) or n for n in (a, b)}  # "JJ Bumrah" in an old link is Jasprit Bumrah here
    out: Dict[str, Any] = {"version": VERSION, "format": fmt, "role": role, "scope": scope, "since": since, "names": [known[a], known[b]], "main": main_of(fmt, role)}
    if fmt == "T20":  # what each is worth a match with the other skill too
        inn = {n: [innings(db, fmt, w, r, ids[n]) for r in ("bat", "bowl")] for n in (a, b)}
        if all(sum(int(q["b"]) for q in x) >= 120 for pair in inn.values() for x in pair):
            out["both"] = [a_match(*inn[n]) for n in (a, b)]
    if not pa or not pb:
        return {**out, "missing": [known[n] for n, p in ((a, pa), (b, pb)) if not p]}
    ref = pool(db, fmt, scope, since, role)
    out["shared"] = shared(db, fmt, role, pa, pb)
    for p in (pa, pb):
        p["rank"] = ranks(ref["rows"], p, role)
        p["in"] = any(q["pid"] in p["pids"] for q in ref["rows"])
        p.pop("_other")
    key = out["main"]
    alike = lambda p: [[q["n"], q[key]] for q in sorted((q for q in ref["rows"] if q["n"] and q.get(key) is not None and q["n"] not in known.values()), key=lambda q: abs(q[key] - p["all"][key]))[:12]] if p["all"].get(key) is not None else []  # noqa: E731
    out.update(a=pa, b=pb, mid=ref["mid"], pool=len(ref["rows"]), floor=min((q["b"] for q in ref["rows"]), default=0), least=SITUATION_MIN[fmt], like={"a": alike(pa), "b": alike(pb)})
    return out


def role_of(counts: Sequence[Sequence[int]]) -> str:
    """What two players are compared at when nobody says: bowling when both have bowled more balls than they have faced. counts: [(faced, bowled)] each."""
    return "bowl" if all(bowled > faced for faced, bowled in counts) else "bat"


def settle(db, a: str, b: str, fmt: str) -> str:
    """The role for two players, by their careers' balls: only the player indexes are read, so it adds little to a first visit."""
    from database import format_tables
    from services.query_builder_v2 import _player_ids
    from services.query_cache import cached_run

    def run():
        ids = [_player_ids([n], db) or [-1] for n in (a, b)]
        sql = "SELECT " + ", ".join(f"(SELECT COUNT(*) FROM delivery_details WHERE {me} = ANY(:i{k}))" for k in (0, 1) for me in ("p_bat", "p_bowl"))
        with format_tables(db, fmt):
            n = [int(v or 0) for v in db.execute(text(sql), {"i0": ids[0], "i1": ids[1]}).one()]
        return {"role": role_of([n[:2], n[2:]])}
    return cached_run(db, {"kind": "compare_page_role", "a": a, "b": b, "fmt": fmt}, run)["role"]


def get_page(db, a: str, b: str, fmt: str = "T20", role: Optional[str] = None, scope: str = "strong", since: int = 2024) -> Dict[str, Any]:
    from services.page_builds import get_or_build

    role = role or settle(db, a.strip(), b.strip(), fmt)
    key = {"kind": "compare_page", "v": VERSION, "a": a.strip(), "b": b.strip(), "fmt": fmt, "role": role, "scope": "all" if fmt == "TEST" else scope, "since": since}
    return get_or_build(db, key, lambda s: build(s, key["a"], key["b"], fmt, role, key["scope"], since), patience=9)


def default_since(fmt: str) -> int:
    """The profile's window in T20s: this year and the two before. The page's own default is the same (ComparePage.jsx)."""
    return date.today().year - 2 if fmt == "T20" else 2015


def warm(db) -> int:
    """The pools behind the page's defaults, and the IPL's, after the nightly load."""
    n = 0
    for fmt, scope, since in (("T20", "strong", default_since("T20")), ("T20", "IPL", default_since("T20")), ("T20", "IPL", 2015), ("T20", "strong", 2015), ("ODI", "strong", 2015), ("TEST", "all", 2015)):
        for role in ("bat", "bowl"):
            pool(db, fmt, scope, since, role)
            n += 1
    return n
