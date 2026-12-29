"""
Two players side by side (GET /compare-page, not wired in yet): the same balls counted the same way for both, and everyone else's for scale.

One role at a time, batting or bowling, in one format, since a year, against strong sides (the profile's: major leagues and
T20Is and ODIs between the top 12) or in one competition or in everything. For each of the two: his figures, situations, innings
by innings, years, areas, shots, lengths and times out. For scale: the pool, those with the most balls in the same scope.
And the bowlers (or batters) both have faced, each counted by the balls both had of him: the smaller of the two.

An average counts every time out, run-outs too. A bowler's runs are the ones charged to him.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import text

from services.matchup_page import COLUMNS, TYPES, Where, _r, by_type, names_of
from services.metrics.sql_defs import BOWLER_WICKET_TYPES, NON_DISMISSALS
from services.tracking_guard import MIN_GROUP_BALLS

VERSION = "c1"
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
NUMBERS = ("b", "r", "w", "dots", "bounds", "sixes", "ctl", "ctln", "mb")


def scope_of(fmt: str, scope: str, since: int) -> Where:
    """scope: 'strong', 'all' or a competition."""
    from models import INTERNATIONAL_TEAMS_RANKED
    from services.player_verdict import STRONG_T20_LEAGUES, TOP_TEAMS

    w = Where(["dd.gender = 'male'", "dd.format = :fmt", "dd.match_date >= :start"], {"fmt": fmt, "start": f"{since}-01-01"})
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
    where = {**COLUMNS, "phase": PHASE[fmt], "inn": "dd.inns"}
    cols = list(dict.fromkeys(c for s in splits.values() for c in s))
    runs = "COALESCE(dd.batruns, 0)" if bat else "COALESCE(dd.batruns, 0) + COALESCE(dd.wide, 0) + COALESCE(dd.noball, 0)"
    fair = "1" if bat else "(COALESCE(dd.wide, 0) = 0 AND COALESCE(dd.noball, 0) = 0)::int"
    t20 = fmt == "T20"
    more = ", SUM(bm.impact::float8) AS im, SUM(bm.raa::float8) AS raa, SUM(bm.waa::float8) AS waa, SUM(bm.wpa::float8) AS wpa, COUNT(bm.impact) AS mb, STDDEV_SAMP(bm.impact::float8) AS sdi" if t20 else ""
    sql = f"""
        WITH x AS (SELECT {''.join(f'{where[c]} AS {c}, ' for c in cols)} dd.id, {runs} AS runs, COALESCE(dd.batruns, 0) AS off_bat, {fair} AS fair, {_WK} AS wk, dd.control AS ctl FROM delivery_details dd WHERE {w.sql})
        SELECT {f"GROUPING({', '.join(cols)}) AS g, {', '.join(cols)}," if cols else '0 AS g,'} SUM(fair) AS b, SUM(runs) AS r, SUM(wk::int) AS w, SUM((runs = 0)::int) AS dots,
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
                row.update({n: sign * float(q[n] or 0) for n in ("im", "raa", "waa", "wpa")}, sdi=float(q["sdi"] or 0))
            out[k].append(row)
    return out


def figures(x: Dict[str, Any], outs: Optional[int] = None, fmt: str = "T20") -> Dict[str, Any]:
    """outs: every time out, for a batter's average."""
    b, r, w = x["b"], x["r"], x["w"] if outs is None else outs
    out = {"b": b, "r": r, "w": w, "sr": _r(100 * r / b, 2), "ec": _r(6 * r / b, 2), "av": _r(r / w, 2) if w else None, "bw": _r(b / w, 1) if w else None, "dot": _r(100 * x["dots"] / b), "bd": _r(100 * x["bounds"] / b),
           "sd": _r(x["sd"], 2), "fs": _r(100 * (1 - x["ctl"] / x["ctln"])) if x["ctln"] >= 60 and x["ctln"] > 0.5 * b else None}
    if x.get("mb") and x["mb"] > 0.6 * b:
        m = x["mb"]
        out.update(im=_r(100 * x["im"] / m, 2), raa=_r(100 * x["raa"] / m, 2), waa=_r(100 * x["waa"] / m, 2), wpa=_r(x["wpa"], 2), tot=_r(x["im"]), sdi=_r(x["sdi"], 2))
    return out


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


def pool(db, fmt: str, scope: str, since: int, role: str) -> Dict[str, Any]:
    """Those with the most balls in this scope, with what each did in every situation: one scan for every pair of players."""
    from services.query_cache import cached_run

    who = "bat" if role == "bat" else "bowl"

    def run():
        w = scope_of(fmt, scope, since)
        x = scan(db, fmt, w, role, {"who": [who], "phase": [who, "phase"], "side": [who, "kind" if role == "bat" else "hand"], "inn": [who, "inn"]})
        top = sorted((q for q in x["who"] if q["b"] >= POOL_MIN), key=lambda q: -q["b"])[:POOL]
        outs = {q["pid"]: q["n"] for q in times_out(db, fmt, w)} if role == "bat" else {}
        keep, names = {q[who] for q in top}, names_of(db, [q[who] for q in top])
        rows = [{"pid": q[who], "n": names.get(q[who]), **figures(q, outs.get(q[who], q["w"]) if role == "bat" else None)} for q in top]
        parts: Dict[str, List[float]] = defaultdict(list)
        key = main_of(fmt, role)
        for split, col in (("phase", "phase"), ("side", "kind" if role == "bat" else "hand"), ("inn", "inn")):
            for q in x[split]:
                if q[who] in keep and q["b"] >= SITUATION_MIN[fmt]:
                    v = figures(q).get(key)
                    if v is not None:
                        parts[str(q[col])].append(v)
        return {"rows": rows, "mid": {k: _r(sorted(v)[len(v) // 2], 2) for k, v in parts.items() if len(v) > 9}}
    return cached_run(db, {"kind": "compare_page_pool", "v": VERSION, "fmt": fmt, "scope": scope, "since": since, "role": role}, run)


def main_of(fmt: str, role: str) -> str:
    """The one figure a situation or a year is read by."""
    return "im" if fmt == "T20" else ("sr" if role == "bat" else "ec") if fmt == "ODI" else "av"


def player(db, fmt: str, w: Where, role: str, name: str, pids: Sequence[int]) -> Optional[Dict[str, Any]]:
    bat = role == "bat"
    mine = w.add(f"dd.{'p_bat' if bat else 'p_bowl'} = ANY(:me)", me=list(pids))
    x = scan(db, fmt, mine, role, {"all": [], "phase": ["phase"], "kind": ["kind"], "style": ["style"], "hand": ["hand"], "inn": ["inn"], "year": ["year"], "zone": ["zone"], "shot": ["shot"], "length": ["length"], "line": ["line"], "other": ["bowl" if bat else "bat"]})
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
    return {"n": name, "pids": list(pids), "all": figures(x["all"][0], len(outs) if bat else None), "hand": max(x["hand"], key=lambda q: q["b"])["hand"] if bat and x["hand"] else None,
            "phase": fig(x["phase"], "phase"), "side": fig(x["kind"] if bat else x["hand"], "kind" if bat else "hand"), "inn": fig(x["inn"], "inn"), "types": {k: [v["b"], v["r"], v["w"], _r(v["im"])] for k, v in types.items()},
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

    def side(X):
        rate = lambda f: sum(wt[k] * (X[k].get(f) or 0) / X[k]["b"] for k in both)  # noqa: E731
        r, w = rate("r"), rate("w")
        out = {"b": sum(X[k]["b"] for k in both), "sr": _r(100 * r / total), "ec": _r(6 * r / total, 2), "bw": _r(total / w, 1) if w else None, "av": _r(r / w, 1) if w else None}
        if fmt == "T20":
            out["im"] = _r(100 * rate("im") / total, 2)
            out["e"] = _r(196 * math.sqrt(sum(wt[k] ** 2 / X[k]["b"] for k in both)) * (X[both[0]].get("sdi") or 2.3) / total, 2)
        return out
    top = sorted(both, key=lambda k: -wt[k])[:12]
    names = names_of(db, top)
    cut = lambda q: [q["b"], q["r"], q["w"], _r(q["im"]) if "im" in q else None]  # noqa: E731
    return {"n": len(both), "balls": total, "a": side(A), "b": side(B), "rows": [[names[k], cut(A[k]), cut(B[k])] for k in top if k in names]}


def ranks(rows: List[Dict[str, Any]], p: Dict[str, Any], role: str) -> Dict[str, Any]:
    """{measure: [place, of]} among the pool; low is good for a batter's dots and false shots and a bowler's economy, average, balls a wicket and boundaries."""
    low = {"dot", "fs"} if role == "bat" else {"ec", "av", "bw", "bd"}
    out = {}
    for k in ("im", "raa", "waa", "wpa", "sr", "ec", "av", "bw", "dot", "bd", "fs"):
        v = p["all"].get(k)
        rest = [q[k] for q in rows if q.get(k) is not None and q["pid"] not in p["pids"]]
        if v is not None and len(rest) > 19:
            out[k] = [1 + sum((q < v) if k in low else (q > v) for q in rest), len(rest) + 1]
    return out


def build(db, a: str, b: str, fmt: str = "T20", role: str = "bat", scope: str = "strong", since: int = 2024) -> Dict[str, Any]:
    from services.query_builder_v2 import _player_ids

    w = scope_of(fmt, scope, since)
    ids = {n: _player_ids([n], db) or [-1] for n in (a, b)}
    pa, pb = (player(db, fmt, w, role, n, ids[n]) for n in (a, b))
    out: Dict[str, Any] = {"version": VERSION, "format": fmt, "role": role, "scope": scope, "since": since, "names": [a, b], "main": main_of(fmt, role)}
    other = "bowl" if role == "bat" else "bat"
    if fmt == "T20":  # what each is worth a match with the other skill too
        rest = {}
        for n in (a, b):
            q = innings(db, fmt, w, other, ids[n])
            rest[n] = [len(q), sum(int(i["b"]) for i in q), _r((1 if other == "bat" else -1) * sum(i["im"] or 0 for i in q)), sorted({i["m"] for i in q})]
        mine = {n: innings(db, fmt, w, role, ids[n]) for n in (a, b)}
        if all(rest[n][1] >= 120 for n in (a, b)) and all(mine[n] for n in (a, b)):
            out["both"] = []
            for n in (a, b):
                m = len({i["m"] for i in mine[n]} | set(rest[n][3]))
                one = (1 if role == "bat" else -1) * sum(i["im"] or 0 for i in mine[n])
                bat_, bowl_ = (one, rest[n][2]) if role == "bat" else (rest[n][2], one)
                out["both"].append([_r(bat_ / m, 2), _r(bowl_ / m, 2), _r((bat_ + bowl_) / m, 2), m])
    if not pa or not pb:
        return {**out, "missing": [n for n, p in ((a, pa), (b, pb)) if not p]}
    ref = pool(db, fmt, scope, since, role)
    out["shared"] = shared(db, fmt, role, pa, pb)
    for p in (pa, pb):
        p["rank"] = ranks(ref["rows"], p, role)
        p.pop("_other")
    out.update(a=pa, b=pb, mid=ref["mid"], pool=len(ref["rows"]), floor=min((q["b"] for q in ref["rows"]), default=0), least=SITUATION_MIN[fmt],
               near=[q["n"] for q in sorted(ref["rows"], key=lambda q: abs((q.get("im") if q.get("im") is not None else q["sr"]) - (pa["all"].get("im") if pa["all"].get("im") is not None else pa["all"]["sr"])))[:12] if q["n"] and q["n"] not in (a, b)])
    return out
