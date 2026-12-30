"""
The player page (GET /player-page): how good is this player, and what makes them good or beatable?

One role at a time, in one format, on the Compare page's figures and pool (services/compare_page.py), so a player's rank is the
same on both pages. Agreed with the cricket review (30 Dec 2026):
* The opening picture places the player among those with the most balls in the same scope: in T20s by runs and wickets above
  average per 100 balls, in ODIs and Tests by scoring and survival (or economy and balls a wicket).
* Every "usual" is the pool's, those with the most balls in the scope, not the player's own average: a good-length ball is
  hard for anybody, and tailenders would flatter every batter.
* Wins added is a total, so in T20s only a player with as many balls as the pool is ranked.
* "Best at" and "weakest at" are said only when a gap is far beyond luck (CLEAR standard errors on SAY_BALLS balls), from a few
  situations named beforehand. Most players have neither.
* A player with too few balls in the scope asked for is shown in a wider one, and the page says so.
"""
from __future__ import annotations

import logging
import math
import statistics
from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import text

from services.compare_page import _NOT, _OUT, _r, figures, innings, main_of, player, pool, ranks, scan, scope_of
from services.matchup_page import Where, by_type, names_of

logger = logging.getLogger(__name__)

VERSION = "p3"
SINCE = {"T20": 2, "ODI": 3, "TEST": 4}        # years back: the profile's windows
FIRST = {"T20": 2015, "ODI": 2015, "TEST": 1999}
ENOUGH = 60                                     # balls before a role is worth a page
SECOND = 120                                    # balls of the other skill before it gets a switch
CLEAR, SAY_BALLS = 2.8, 120
RANK_OUTS = 10
CELL = {"T20": 20, "ODI": 30, "TEST": 60}       # balls on a spot of the pitch
AREA_BALLS = 100                                # balls with an area before a wheel is drawn
TWINS = 4
RECENT = 8
HOW = {"lbw": "LBW", "leg before wicket": "LBW", "run out": "Run out", "caught": "Caught", "bowled": "Bowled", "stumped": "Stumped"}


def _q(db, tables: str, sql: str, /, **p) -> List[Dict[str, Any]]:
    from database import format_tables

    with format_tables(db, tables):
        return [dict(r) for r in db.execute(text(sql), p).mappings()]


def everyone(db, fmt: str, scope: str, since, role: str, pids: Sequence[int], end: Optional[str] = None) -> Dict[str, Any]:
    """What is usual for the pool (pids): by spot on the pitch, area, shot, type of bowling, stage of an innings and way of getting out."""
    from services.query_cache import cached_run

    def run():
        whole = scope_of(fmt, scope, since, end)
        w = whole.add(f"dd.{'p_bat' if role == 'bat' else 'p_bowl'} = ANY(:pool)", pool=list(pids))
        x = scan(db, fmt, w, role, {"style": ["style"], "cell": ["kind", "line", "length"], "zone": ["hand", "kind", "zone"], "shot": ["kind", "shot"], "kind": ["kind"], "hand": ["hand"]})
        cut = lambda q: [q["b"], q["r"], q["w"]]  # noqa: E731
        return {"cells": {f"{q['kind']}|{q['line']}|{q['length']}": cut(q) for q in x["cell"]},
                "zones": {f"{q['hand']}|{q['kind']}|{int(q['zone'])}": cut(q) for q in x["zone"]},
                "shots": {f"{q['kind']}|{q['shot']}": cut(q) for q in x["shot"]},
                "types": {k: [v["b"], v["r"], v["w"], _r(v["im"])] for k, v in by_type(x["style"], x["kind"]).items()} if role == "bat" else {},
                "stages": stages(db, fmt, w) if role == "bat" and fmt != "TEST" else {}, "outs": ways(db, fmt, whole.add("dd.p_out = ANY(:pool)", pool=list(pids)) if role == "bat" else w)}
    return cached_run(db, {"kind": "player_page_everyone", "v": VERSION, "fmt": fmt, "scope": scope, "since": since, "role": role, **({"end": end} if end else {})}, run)


def stages(db, fmt: str, w: Where) -> Dict[str, List[Any]]:
    """{stage of a batter's innings: [balls, runs, outs, Impact, its spread]}."""
    t20 = fmt == "T20"
    rows = _q(db, fmt, f"""SELECT CASE WHEN dd.cur_bat_bf <= 10 THEN '1-10' WHEN dd.cur_bat_bf <= 20 THEN '11-20' WHEN dd.cur_bat_bf <= 30 THEN '21-30' ELSE '31+' END AS s,
            COUNT(*) AS b, SUM(COALESCE(dd.batruns, 0)) AS r, SUM(({_OUT})::int) AS w{', SUM(bm.impact::float8) AS im, STDDEV_SAMP(bm.impact::float8) AS sd' if t20 else ''}
        FROM delivery_details dd {'LEFT JOIN ball_metrics bm ON bm.delivery_id = dd.id' if t20 else ''}
        WHERE {w.sql} AND COALESCE(dd.wide, 0) = 0 AND dd.cur_bat_bf > 0 GROUP BY 1""", **w.params)
    return {r["s"]: [int(r["b"]), int(r["r"]), int(r["w"]), _r(100 * float(r["im"] or 0) / r["b"], 2) if t20 else None, _r(float(r["sd"] or 0), 2) if t20 else None] for r in rows}


def ways(db, fmt: str, w: Where) -> Dict[str, int]:
    """Ways of getting out, run-outs and all."""
    out: Dict[str, int] = defaultdict(int)
    for r in _q(db, fmt, f"SELECT LOWER(dd.dismissal) AS how, COUNT(*) AS n FROM delivery_details dd WHERE {w.sql} AND {_OUT} GROUP BY 1", **w.params):
        out[HOW.get(r["how"], "Other")] += int(r["n"])
    return dict(out)


def recent(db, fmt: str, role: str, pids: Sequence[int]) -> List[Dict[str, Any]]:
    """The last RECENT matches in the format, whoever they were against, oldest first. A Test's innings are one line."""
    me, own = ("p_bat", "team_bat") if role == "bat" else ("p_bowl", "team_bowl")
    other = "team_bowl" if role == "bat" else "team_bat"
    runs = "COALESCE(dd.batruns, 0)" if role == "bat" else "COALESCE(dd.batruns, 0) + COALESCE(dd.wide, 0) + COALESCE(dd.noball, 0)"
    from services.compare_page import _WK

    t20 = fmt == "T20"
    rows = _q(db, fmt, f"""SELECT dd.p_match AS m, MAX(dd.match_date) AS d, MIN(dd.{own}) AS team, MIN(dd.{other}) AS opp, SUM({runs}) AS r, SUM((COALESCE(dd.wide, 0) = 0)::int) AS b,
            SUM({_WK}::int) AS w{', SUM(bm.wpa::float8) AS wpa' if t20 else ''}
        FROM delivery_details dd {'LEFT JOIN ball_metrics bm ON bm.delivery_id = dd.id' if t20 else ''}
        WHERE dd.gender = 'male' AND dd.format = :f AND dd.{me} = ANY(:me) GROUP BY 1 ORDER BY 2 DESC, 1 DESC LIMIT {RECENT}""", f=fmt, me=list(pids))
    outs = {r["m"]: int(r["n"]) for r in _q(db, fmt, f"SELECT dd.p_match AS m, COUNT(*) AS n FROM delivery_details dd WHERE dd.p_match = ANY(:m) AND dd.p_out = ANY(:me) AND {_OUT} GROUP BY 1", m=[r["m"] for r in rows], me=list(pids))} if role == "bat" else {}
    sign = 1 if role == "bat" else -1
    return [{"id": r["m"], "date": str(r["d"]), "team": r["team"], "v": r["opp"], "r": int(r["r"]), "b": int(r["b"]), "w": int(r["w"] or 0) if role == "bowl" else outs.get(r["m"], 0),
             "wpa": _r(sign * float(r["wpa"]), 3) if t20 and r["wpa"] is not None else None} for r in reversed(rows)]


def cells(db, fmt: str, w: Where, role: str, pids: Sequence[int]) -> Dict[str, List[List[Any]]]:
    """{pace|spin: [[line, length, balls, runs, wickets]]}, spots with enough balls."""
    x = scan(db, fmt, w.add(f"dd.{'p_bat' if role == 'bat' else 'p_bowl'} = ANY(:me)", me=list(pids)), role, {"cell": ["kind", "line", "length"]})
    out: Dict[str, List[List[Any]]] = defaultdict(list)
    for q in x["cell"]:
        if q["b"] >= CELL[fmt] and q["kind"] in ("pace bowler", "spin bowler"):
            out[q["kind"].split()[0]].append([q["line"], q["length"], q["b"], q["r"], q["w"]])
    return dict(out)


def zones_of(db, fmt: str, w: Where, role: str, pids: Sequence[int]) -> Dict[str, List[List[Any]]]:
    """{batter's hand: [[area, pace or spin, balls, runs]]}, for a hand with enough balls."""
    x = scan(db, fmt, w.add(f"dd.{'p_bat' if role == 'bat' else 'p_bowl'} = ANY(:me)", me=list(pids)), role, {"zone": ["hand", "kind", "zone"]})
    out: Dict[str, List[List[Any]]] = defaultdict(list)
    for q in x["zone"]:
        if q["hand"] in ("RHB", "LHB") and q["kind"] in ("pace bowler", "spin bowler") and 1 <= int(q["zone"]) <= 8:
            out[q["hand"]].append([int(q["zone"]), q["kind"].split()[0], q["b"], q["r"]])
    return {h: v for h, v in out.items() if sum(q[2] for q in v) >= AREA_BALLS}


def caught(db, fmt: str, w: Where) -> Dict[str, Any]:
    """Where the catches were taken, by the batter's hand, off pace or spin, on the feed's plan of the ground; some have no place."""
    out: Dict[str, Any] = {}
    for r in _q(db, fmt, f"""SELECT dd.bat_hand AS hand, dd.wagon_x::int AS x, dd.wagon_y::int AS y, SPLIT_PART(dd.bowl_kind, ' ', 1) AS kind, COUNT(*) AS n FROM delivery_details dd
            WHERE {w.sql} AND LOWER(dd.out) = 'true' AND LOWER(dd.dismissal) = 'caught' AND dd.bat_hand IN ('RHB', 'LHB') GROUP BY 1, 2, 3, 4""", **w.params):
        h = out.setdefault(r["hand"], {"all": 0, "at": []})
        h["all"] += int(r["n"])
        if r["x"] or r["y"]:
            h["at"] += [[r["x"], r["y"], r["kind"]]] * int(r["n"])
    return out


def says(p: Dict[str, Any], mid: Dict[str, float], fmt: str, role: str) -> Dict[str, Optional[List[Any]]]:
    """{best, weakest}: [situation, figure, the usual]: a phase, pace or spin, or a hand, and only when it is far beyond luck."""
    key, seen = main_of(fmt, role), []
    for part in ("phase", "side"):
        for name, f in p[part].items():
            v, usual = f.get(key), mid.get(name)
            if v is None or usual is None or f["b"] < SAY_BALLS or name == "mixture/unknown":
                continue
            se = {"im": lambda: 100 * (f.get("sdi") or 0) / math.sqrt(f["b"]), "sr": lambda: 100 * f["sd"] / math.sqrt(f["b"]),
                  "ec": lambda: 6 * f["sd"] / math.sqrt(f["b"]), "av": lambda: abs(v - usual) / (abs(math.log(v / usual)) * math.sqrt(f["w"])) if f["w"] and v != usual else 0}[key]()  # an average's luck is a share of itself
            better = (usual - v) if key == "ec" or (key == "av" and role == "bowl") else (v - usual)
            if se and abs(better) / se >= CLEAR:
                seen.append((better / se, [name, v, usual]))
    seen.sort(key=lambda s: s[0])
    return {"best": seen[-1][1] if seen and seen[-1][0] > 0 else None, "weakest": seen[0][1] if seen and seen[0][0] < 0 else None}


def ranked(p: Dict[str, Any], fmt: str, floor: int) -> bool:
    return p["all"]["b"] >= floor if fmt == "T20" else p["all"]["w"] >= RANK_OUTS


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def wins(v: float, e: float) -> str:
    """Only what luck wouldn't explain is said to add or cost."""
    return "Close to even" if abs(v) < e else "Adds wins" if v > 0 else "Costs wins"


def headline(p: Dict[str, Any], fmt: str, role: str, on: bool) -> str:
    """The page's answer in a line, also its link preview's: "Adds wins: 23rd of 150 batters". on: ranked()."""
    a, bat = p["all"], role == "bat"
    who = "batters" if bat else "bowlers"
    key = "wpa" if fmt == "T20" else ("sr" if bat else "ec") if fmt == "ODI" else "av"
    r = p["rank"].get(key) if on else None
    if not r or a.get(key) is None:
        return f"{a['wpa']:+.1f} wins from {a['b']:,} balls".replace("-", "\u2212") if a.get("wpa") is not None else f"{a['r']:,} runs {'off' if bat else 'from'} {a['b']:,} balls"
    say = {"wpa": lambda: wins(a["wpa"], p["e"]["wpa"]), "sr": lambda: f"Strikes at {a['sr']:.0f}", "ec": lambda: f"Goes at {a['ec']:.1f} an over",
           "av": lambda: f"Averages {a['av']:.1f}"}[key]()
    return f"{say}: {ordinal(r[0])} of {r[1]} {who}"


def balls_of(db, fmt: str, w: Where, pids: Sequence[int]) -> Dict[str, int]:
    r = _q(db, fmt, f"""SELECT COUNT(*) FILTER (WHERE dd.p_bat = ANY(:me)) AS bat, COUNT(*) FILTER (WHERE dd.p_bowl = ANY(:me)) AS bowl
        FROM delivery_details dd WHERE {w.sql} AND (dd.p_bat = ANY(:me) OR dd.p_bowl = ANY(:me))""", **{**w.params, "me": list(pids)})[0]
    return {k: int(v or 0) for k, v in r.items()}


def settle(db, fmt: str, pids: Sequence[int], scope: str, since, end: Optional[str] = None) -> Tuple[str, Any, Dict[str, int]]:
    """The scope and years to use: those asked for, or the first wider ones with enough balls. Chosen dates are kept."""
    tries = [(scope, since)] + ([("all", since)] if fmt != "TEST" else []) + ([] if "-" in str(since) else [(scope, FIRST[fmt]), ("all", FIRST[fmt])])
    got: Dict[str, int] = {"bat": 0, "bowl": 0}
    for s, y in dict.fromkeys(tries):
        got = balls_of(db, fmt, scope_of(fmt, s, y, end), pids)
        if max(got.values()) >= ENOUGH:
            return s, y, got
    return (*tries[-1], got)


def alike(db, name: str, period: str) -> List[Dict[str, Any]]:
    """Who plays most like this player (T20s, services/twins.py): [{name, traits}], or none."""
    from services.twins import twins_for

    try:
        out = twins_for(db, name, "career" if period == "career" else "window", None, None, TWINS)
    except Exception as exc:
        logger.warning("player page: twins failed: %r", exc)
        db.rollback()
        return []
    return [{"name": t["player"]} for t in (out.get("twins") or [])[:TWINS]] if out.get("qualified") else []


def nearest(p: Dict[str, Any], rows: List[Dict[str, Any]], keep: Sequence[str]) -> List[Dict[str, Any]]:
    """Those closest on the opening picture, for formats without twins."""
    x, y = keep[:2]
    pts = [q for q in rows if q["n"] and q["pid"] not in p["pids"] and q.get(x) is not None and q.get(y) is not None]
    if len(pts) < 20 or p["all"].get(x) is None or p["all"].get(y) is None:
        return []
    sd = {k: max(1e-9, statistics.pstdev([q[k] for q in pts])) for k in (x, y)}
    pts.sort(key=lambda q: math.hypot(*((q[k] - p["all"][k]) / sd[k] for k in (x, y))))
    return [{"name": q["n"]} for q in pts[:TWINS]]


def fielding_of(db, name: str, fmt: str) -> Optional[Dict[str, Any]]:
    from database import format_tables
    from services.fielding import player as fielder

    try:
        with format_tables(db, fmt):
            return fielder(db, name, fmt)
    except Exception as exc:
        logger.warning("player page: fielding failed: %r", exc)
        db.rollback()
        return None


def who(known: Dict[str, Any], role: str) -> str:
    """The line under the name: "India, left-hand opener", "India, usually bats at 4", "India, right-arm fast"."""
    at, left = known.get("batting_position"), known.get("bat_hand") == "LHB"
    if role == "bowl":
        does = known.get("bowling_style")
    elif at and at <= 2:  # 1 and 2 both open
        does = "left-hand opener" if left else "opener"
    else:
        does = f"{'left-hander, ' if left else ''}usually bats at {at}" if at else "left-hander" if left else None
    return ", ".join(p for p in (known.get("side"), does) if p)


def who_of(db, asked: str, name: str, fmt: str, role: str, since) -> str:
    from database import format_tables
    from services.player_verdict import _identity

    with format_tables(db, fmt):
        return who(_identity(db, fmt, asked, name, {role: 1}, {"start_date": since if "-" in str(since) else f"{since}-01-01"}), role)


def build(db, name: str, fmt: str = "T20", role: Optional[str] = None, scope: str = "strong", period: str = "recent",
          start: Optional[str] = None, end: Optional[str] = None) -> Dict[str, Any]:
    from services.query_builder_v2 import _player_ids

    since: Any = start or (FIRST[fmt] if period == "career" else date.today().year - SINCE[fmt])
    end = end if start else None
    pids = _player_ids([name], db) or [-1]
    known = names_of(db, pids[:1]).get(pids[0]) or name
    asked = {"scope": "all" if fmt == "TEST" else scope, "since": since}
    used, years, balls = settle(db, fmt, pids, asked["scope"], since, end)
    main = max(balls, key=lambda k: balls[k])
    roles = [main] + [r for r in ("bat", "bowl") if r != main and balls[r] >= SECOND]
    role = role if role in roles else main
    out: Dict[str, Any] = {"version": VERSION, "name": known, "format": fmt, "role": role, "roles": roles, "scope": used, "since": years, "end": end, "asked": asked, "main": main_of(fmt, role), "balls": balls}
    w = scope_of(fmt, used, years, end)
    out["field"] = fielding_of(db, known, fmt)
    out["who"] = who_of(db, name, known, fmt, role, years) if balls[role] else ""
    p = player(db, fmt, w, role, known, pids) if balls[role] >= ENOUGH else None
    if not p:
        return {**out, "me": None, "recent": recent(db, fmt, role, pids)}
    ref = pool(db, fmt, used, years, role, end)
    usual = everyone(db, fmt, used, years, role, [q["pid"] for q in ref["rows"]], end)
    floor = min((q["b"] for q in ref["rows"]), default=0)
    p["rank"] = ranks(ref["rows"], p, role)
    p.pop("_other"), p.pop("innings")
    keep = ("raa", "waa", "wpa", "im") if fmt == "T20" else ("sr", "av") if role == "bat" else ("ec", "bw")
    mine = w.add(f"dd.{'p_bat' if role == 'bat' else 'p_bowl'} = ANY(:me)", me=list(pids))
    on = ranked(p, fmt, floor)
    out.update(me=p, ranked=on, headline=headline(p, fmt, role, on), pool=len(ref["rows"]), floor=floor, caught=caught(db, fmt, mine), mid=ref["mid"],
               peers=[[q["n"], *[q.get(k) for k in keep]] for q in ref["rows"] if q["pid"] not in pids], axes=list(keep),
               says=says(p, ref["mid"], fmt, role), usual=usual, cells=cells(db, fmt, w, role, pids), zones=zones_of(db, fmt, w, role, pids),
               stages=stages(db, fmt, mine) if role == "bat" and fmt != "TEST" else {},
               outs=ways(db, fmt, w.add("dd.p_out = ANY(:me)", me=list(pids)) if role == "bat" else mine), recent=recent(db, fmt, role, pids))
    twins = alike(db, known, period) if fmt == "T20" and used == "strong" and not start else []
    out.update(like=twins or ([] if start else nearest(p, ref["rows"], keep)), twins=bool(twins))
    other = next((r for r in roles if r != role), None)
    if other:
        o = player(db, fmt, w, other, known, pids)
        if o:
            rows = pool(db, fmt, used, years, other, end)["rows"]
            out["other"] = {"role": other, "all": o["all"], "rank": ranks(rows, o, other), "ranked": ranked(o, fmt, min((q["b"] for q in rows), default=0))}
    return out


def get_page(db, name: str, fmt: str = "T20", role: Optional[str] = None, scope: str = "strong", period: str = "recent",
             start: Optional[str] = None, end: Optional[str] = None, wait: bool = False) -> Dict[str, Any]:
    """The cached page, or PageBuilding while it's built in the background (services/page_builds.py)."""
    from services.page_builds import get_or_build

    key = {"kind": "player_page", "v": VERSION, "name": name.strip(), "fmt": fmt, "role": role, "scope": "all" if fmt == "TEST" else scope,
           "period": "custom" if start else period, "start": start, "end": end if start else None, "year": date.today().year}
    return get_or_build(db, key, lambda s: build(s, key["name"], fmt, role, scope, period, start, end), wait=wait, patience=8)


def warm(db) -> int:
    """What is usual, behind the page's defaults, after the nightly load (the pools: compare_page.warm)."""
    n = 0
    for fmt, scope in (("T20", "strong"), ("T20", "all"), ("ODI", "strong"), ("TEST", "all")):
        for since in (date.today().year - SINCE[fmt], FIRST[fmt]):
            for role in ("bat", "bowl"):
                try:
                    everyone(db, fmt, scope, since, role, [q["pid"] for q in pool(db, fmt, scope, since, role)["rows"]])
                    n += 1
                except Exception as exc:  # one slow scan never stops the rest
                    db.rollback()
                    logger.warning("player page warm-up %s %s %s %s failed: %r", fmt, scope, since, role, exc)
    return n
