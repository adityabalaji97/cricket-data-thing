"""
A Test's page (GET /matches/{id}/test-page): the match as one line of lead, session by session, then the innings.

Everything comes from one read of the match's balls, and Cricsheet's catchers. Two figures are ours:

* A wicket's price depends on who was out: what a batter at that position has averaged in Tests since 2015 (POSITION), scaled
  to the match. So a tailender's duck costs little, and bowling one out earns little.
* Runs above par: a batter's runs less the price of each time out; a bowler's wickets at their prices less the runs conceded.
  Batting and bowling are scaled apart, so each adds up to nothing over the match: extras and run-outs are nobody's. It doesn't
  count time. It is not the T20 Primer's Impact, which has no Test model.

Before EARLY wickets have fallen a match has no scale of its own: the positions' averages stand, and nobody is ranked.
"""
from __future__ import annotations

from collections import OrderedDict, defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from services.metrics.sql_defs import BOWLER_WICKET_TYPES, NON_DISMISSALS
from services.tracking_guard import MIN_GROUP_BALLS

VERSION = "t3"
POSITION = (34.3, 32.7, 36.6, 39.0, 38.2, 33.1, 30.7, 21.5, 15.1, 11.8, 8.2)  # Tests from 2015 to 28 Dec 2026, runs for each time out
EARLY = 15
CLOSE = 15   # runs either way within which neither side had a session

BALLS = """
    SELECT d.inns, d.over, d.ball, d.day, d.session, d.team_bat, d.team_bowl, d.p_bat, d.p_bowl, d.p_out,
           COALESCE(b.display_name, d.bat) AS bat, COALESCE(w.display_name, d.bowl) AS bowl, COALESCE(o.display_name, d.non_striker) AS out_name,
           COALESCE(d.batruns, 0) AS r, COALESCE(d.score, 0) AS t, COALESCE(d.wide, 0) AS wide, COALESCE(d.noball, 0) AS noball, COALESCE(d.byes, 0) AS bye, COALESCE(d.legbyes, 0) AS legbye,
           LOWER(d."out") = 'true' AS out, LOWER(COALESCE(d.dismissal, '')) AS how, d.outcome, d.bowl_kind, d.bat_hand, d.line, d.length, d.wagon_zone, d.daynight
    FROM tests.delivery_details d LEFT JOIN player_identity b ON b.pid = d.p_bat LEFT JOIN player_identity w ON w.pid = d.p_bowl LEFT JOIN player_identity o ON o.pid = d.p_out
    WHERE d.p_match = :m ORDER BY d.inns, d.over, d.ball"""
CATCHERS = """SELECT f.inns, f.out_pid, COALESCE(i.display_name, f.player) AS name FROM wicket_fielders f LEFT JOIN player_identity i ON i.pid = f.pid WHERE f.match_id = :m"""


def _overs(balls: int) -> str:
    return f"{balls // 6}" + (f".{balls % 6}" if balls % 6 else "")


def real_out(x: Dict[str, Any]) -> bool:
    return x["out"] and x["how"] not in NON_DISMISSALS


def penalty(x: Dict[str, Any]) -> int:
    """Runs on a ball that are nobody's: in the feed they carry no kind, and they have always been fives."""
    return x["t"] - x["r"] - x["wide"] - x["noball"] - x["bye"] - x["legbye"]


def charged_to(x: Dict[str, Any]) -> int:
    """What a ball cost its bowler."""
    return x["t"] - x["bye"] - x["legbye"] - penalty(x)


def his(x: Dict[str, Any]) -> bool:
    return real_out(x) and x["how"] in BOWLER_WICKET_TYPES


def gone(x: Dict[str, Any]) -> str:
    return x["out_name"] or x["bat"]


def price(position: int) -> float:
    return POSITION[min(max(position, 1), len(POSITION)) - 1]


def written(how: str, bowler: str, helper: Optional[str]) -> Dict[str, Optional[str]]:
    """A dismissal in its scorecard parts: {kind, helper, bowler}. The page shortens the names."""
    kind = {"caught": "c", "caught and bowled": "c&b", "bowled": "b", "lbw": "lbw", "leg before wicket": "lbw", "stumped": "st", "hit wicket": "hit wicket", "run out": "run out"}.get(how, how)
    if kind == "c" and helper == bowler:
        kind = "c&b"
    return {"kind": kind, "helper": helper if kind in ("c", "st", "run out") else None, "bowler": bowler if how in BOWLER_WICKET_TYPES else None}


def innings_of(balls: List[Dict[str, Any]], helpers: Dict[Any, str]) -> Dict[str, Any]:
    """One innings' card. ov: [over, runs, wickets] for each over a player had a part in."""
    bat: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    bowl: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    new = lambda n: {"n": n, "at": len(bat) + 1, "r": 0, "b": 0, "f": 0, "s": 0, "out": None, "ov": {}}  # noqa: E731
    total = wickets = legal = 0
    extras = {"b": 0, "lb": 0, "w": 0, "nb": 0, "pen": 0}
    falls = []
    for x in balls:
        legal += not x["wide"] and not x["noball"]
        total += x["t"]
        for k, v in (("b", x["bye"]), ("lb", x["legbye"]), ("w", x["wide"]), ("nb", x["noball"]), ("pen", penalty(x))):
            extras[k] += v
        if x["bat"] not in bat:
            bat[x["bat"]] = new(x["bat"])
        p = bat[x["bat"]]
        q = bowl.setdefault(x["bowl"], {"n": x["bowl"], "b": 0, "r": 0, "w": 0, "wd": 0, "nb": 0, "kind": x["bowl_kind"], "ov": {}, "full": defaultdict(int)})
        p.pop("hurt", None)
        p["b"] += not x["wide"]
        p["r"] += x["r"]
        p["f"] += x["outcome"] == "four"  # five all run isn't one
        p["s"] += x["outcome"] == "six"
        p["ov"].setdefault(x["over"], [0, 0])[0] += x["r"]
        charged = charged_to(x)
        fair = not x["wide"] and not x["noball"]
        q["b"] += fair
        q["full"][x["over"]] += fair
        q["r"] += charged
        q["wd"] += x["wide"] > 0
        q["nb"] += x["noball"] > 0
        v = q["ov"].setdefault(x["over"], [0, 0])
        v[0] += charged
        if x["out"] and "hurt" in x["how"]:
            bat.setdefault(gone(x), new(gone(x)))["hurt"] = True  # until they bat again
        if real_out(x):
            wickets += 1
            who = gone(x)
            if who not in bat:
                bat[who] = new(who)
            d = bat[who]
            d["out"] = written(x["how"], x["bowl"], helpers.get((x["inns"], x["p_out"])))
            d["ov"].setdefault(x["over"], [0, 0])[1] = 1
            if his(x):
                q["w"] += 1
                v[1] += 1
            falls.append([total, wickets, who, _overs(legal)])
    flat = lambda ov: [[k, *v] for k, v in sorted(ov.items())]  # noqa: E731
    bowling = []
    for q in bowl.values():
        full = q.pop("full")
        bowling.append({**q, "o": _overs(q["b"]), "m": sum(1 for k, v in q["ov"].items() if v[0] == 0 and full[k] >= 6), "ov": flat(q["ov"])})
    return {"team": balls[0]["team_bat"], "against": balls[0]["team_bowl"], "runs": total, "wickets": wickets, "overs": _overs(legal), "last": balls[-1]["over"] + 1, "falls": falls,
            "extras": {**extras, "all": total - sum(p["r"] for p in bat.values())}, "batting": [{**p, "ov": flat(p["ov"])} for p in bat.values()], "bowling": bowling}


def stands_of(balls: List[Dict[str, Any]], n: int) -> List[Dict[str, Any]]:
    out, runs, faced, pair, down = [], 0, 0, OrderedDict(), 0
    for x in balls:
        runs += x["t"]
        faced += not x["wide"]
        pair[x["bat"]] = pair.get(x["bat"], 0) + x["r"]
        if real_out(x):
            out.append({"inns": n, "wkt": down + 1, "r": runs, "b": faced, "who": list(pair.items())[:2]})
            down += 1
            stays = next((k for k in reversed(pair) if k != gone(x)), None)
            runs, faced, pair = 0, 0, OrderedDict([(stays, 0)] if stays else [])
    if faced:
        out.append({"inns": n, "wkt": down + 1, "r": runs, "b": faced, "who": list(pair.items())[:2], "unbroken": True})
    return out


def sessions_of(balls: List[Dict[str, Any]], cost, side: str) -> List[Dict[str, Any]]:
    """Each session, in the halves of the sides that batted in it: a morning of 52/9 and 14/1 is not 66/10."""
    out: "OrderedDict[tuple, Dict[str, Any]]" = OrderedDict()
    lead = 0
    for i, x in enumerate(balls):
        s = out.setdefault((x["day"], x["session"]), {"day": x["day"], "s": x["session"], "a": i, "from": lead, "b": 0, "bat": defaultdict(lambda: [0, 0, 0]), "bowl": defaultdict(lambda: [0, 0]), "parts": OrderedDict(), "out": [], "balls": []})
        lead += x["t"] if x["team_bat"] == side else -x["t"]
        s["to"] = lead
        s["b"] += 1
        t = s["parts"].setdefault(x["inns"], {"inns": x["inns"], "team": x["team_bat"], "r": 0, "w": 0, "b": 0, "worth": 0.0})
        t["r"] += x["t"]
        t["b"] += 1
        t["worth"] += x["t"]
        s["bat"][x["bat"]][0] += x["r"]
        s["bat"][x["bat"]][1] += not x["wide"]
        s["bowl"][x["bowl"]][1] += charged_to(x)
        if real_out(x):
            t["w"] += 1
            t["worth"] -= cost(x["inns"], gone(x))
            s["out"].append(gone(x))
            s["bat"][gone(x)][2] = 1
            s["bowl"][x["bowl"]][0] += his(x)
        s["balls"].append("w" if real_out(x) else str(min(9, x["r"])) if x["r"] else ("e" if x["t"] else "0"))
    done = []
    for s in out.values():
        best = max(s["bat"].items(), key=lambda kv: (kv[1][0], -kv[1][1]))
        ball = max(s["bowl"].items(), key=lambda kv: (kv[1][0], -kv[1][1]))
        done.append({**{k: s[k] for k in ("day", "s", "a", "from", "to", "b", "out")}, "balls": "".join(s["balls"]), "parts": [{**p, "worth": round(p["worth"], 1)} for p in s["parts"].values()],
                     "bat": [best[0], *best[1]], "bowl": [ball[0], *ball[1]] if ball[1][0] else None})
    return done


def splits_of(balls: List[Dict[str, Any]], part=lambda x: "new" if x["over"] % 80 < 20 else "old") -> Dict[str, Dict[str, Any]]:
    """Each player's match split the ways the old scorecard did: pace and spin (hands, for a bowler), the ball's age (or a one-day match's
    phases: services/match_page.py), areas, line and length. The feed's areas, lines and lengths only for MIN_GROUP_BALLS balls or more."""
    out: Dict[str, Dict[str, Any]] = {}
    empty = lambda: {"kind": defaultdict(lambda: [0, 0, 0]), "age": defaultdict(lambda: [0, 0, 0]), "zone": defaultdict(lambda: [0, 0]), "cell": defaultdict(lambda: [0, 0, 0]), "hand": defaultdict(int)}  # noqa: E731
    for x in balls:
        if x["wide"]:
            continue
        age = part(x)
        kind = "pace" if (x["bowl_kind"] or "").startswith("pace") else "spin" if (x["bowl_kind"] or "").startswith("spin") else None
        zone = int(x["wagon_zone"] or 0)
        zone = 9 - zone if x["bat_hand"] == "LHB" and 1 <= zone <= 8 else zone
        for who, role, split in ((x["bat"], "bat", kind), (x["bowl"], "bowl", x["bat_hand"])):
            d = out.setdefault(who, {}).setdefault(role, empty())
            d["hand"][x["bat_hand"]] += 1
            for name, key in (("kind", split), ("age", age), ("cell", f"{x['line']}|{x['length']}" if x["line"] and x["length"] else None)):
                if key:
                    v = d[name][key]
                    v[0] += 1
                    v[1] += x["r"]
                    v[2] += his(x)
            if 1 <= zone <= 8:
                d["zone"][zone][0] += 1
                d["zone"][zone][1] += x["r"]
    return {who: {role: {"hand": max(d["hand"], key=d["hand"].get) if d["hand"] else None, "kind": {k: v for k, v in d["kind"].items()}, "age": {k: v for k, v in d["age"].items()},
                         "zones": [[z, *v] for z, v in sorted(d["zone"].items()) if v[0] >= MIN_GROUP_BALLS], "cells": [[*k.split("|"), *v] for k, v in d["cell"].items() if v[0] >= MIN_GROUP_BALLS]}
                  for role, d in roles.items()} for who, roles in out.items()}


def state_of(innings: List[Dict[str, Any]], sessions: List[Dict[str, Any]], target: Optional[int]) -> Dict[str, Any]:
    """Where a match still being played stands, as far as our balls go."""
    now, sums = innings[-1], defaultdict(int)
    for i in innings:
        sums[i["team"]] += i["runs"]
    lead = sums[now["team"]] - sums[now["against"]]
    last = sessions[-1] if sessions else {}
    return {"team": now["team"], "runs": now["runs"], "wickets": now["wickets"], "day": last.get("day"), "s": last.get("s"), "first": len(innings) == 1, "lead": lead,
            "need": target - now["runs"] if target else None, "in": [p["n"] for p in now["batting"] if not p["out"] and not p.get("hurt")]}


def build(db, match_id: str) -> Optional[Dict[str, Any]]:
    from services.test_matches import fourth_innings_target, followed_on, innings_declared, result_text

    m = db.execute(text("SELECT id, date, venue, city, team1, team2, winner, outcome, toss_winner, toss_decision, player_of_match, event_name FROM tests.matches WHERE id = :m"), {"m": str(match_id)}).mappings().first()
    balls = [dict(x) for x in db.execute(text(BALLS), {"m": str(match_id)}).mappings()] if m else []
    if not balls:
        return None
    helpers: Dict[Any, str] = {}
    for f in db.execute(text(CATCHERS), {"m": str(match_id)}).mappings():
        helpers.setdefault((f["inns"], f["out_pid"]), f["name"])
    outcome = m["outcome"] if isinstance(m["outcome"], dict) else {}
    over = bool(m["winner"] or outcome.get("result"))
    by: "OrderedDict[int, List[Dict[str, Any]]]" = OrderedDict()
    for x in balls:
        by.setdefault(x["inns"], []).append(x)
    innings = [{"n": n, **innings_of(b, helpers)} for n, b in by.items()]
    follow = followed_on([i["team"] for i in innings])
    for k, i in enumerate(innings):
        i["declared"] = innings_declared(i["n"], i["wickets"], k == len(innings) - 1, outcome.get("declared") if over else None)
        i["follow_on"] = follow and k == 2
    side = m["winner"] or innings[0]["team"]
    scores = [{"team": i["team"], "runs": i["runs"], "wickets": i["wickets"], "declared": i["declared"], "innings": i["n"]} for i in innings]
    target = fourth_innings_target(scores)

    at = {(i["n"], p["n"]): p["at"] for i in innings for p in i["batting"]}
    base = lambda n, who: price(at.get((n, who), 11))  # noqa: E731
    fallen = [(x["inns"], gone(x), x["bowl"] if his(x) else None) for x in balls if real_out(x)]
    settled = len(fallen) >= EARLY
    off_bat, conceded = sum(x["r"] for x in balls), sum(charged_to(x) for x in balls)
    scale = lambda total, prices: total / prices if settled and prices else 1.0  # noqa: E731
    bat_scale = scale(off_bat, sum(base(n, w) for n, w, _ in fallen))
    bowl_scale = scale(conceded, sum(base(n, w) for n, w, b in fallen if b))
    all_scale = scale(sum(x["t"] for x in balls), sum(base(n, w) for n, w, _ in fallen))

    par: Dict[str, Dict[str, Any]] = {}
    row = lambda n, team: par.setdefault(n, {"n": n, "team": team, "bat": 0.0, "bowl": 0.0, "scores": [], "figs": []})  # noqa: E731
    for i in innings:
        for p in i["batting"]:
            w = row(p["n"], i["team"])
            w["bat"] += p["r"] - (bat_scale * price(p["at"]) if p["out"] else 0)
            w["scores"].append(f"{p['r']}{'' if p['out'] else '*'}")
        for q in i["bowling"]:
            w = row(q["n"], i["against"])
            w["bowl"] += sum(bowl_scale * base(n, who) for n, who, b in fallen if n == i["n"] and b == q["n"]) - q["r"]
            w["figs"].append(f"{q['w']}/{q['r']}")
    ranked = sorted(({**w, "bat": round(w["bat"], 1), "bowl": round(w["bowl"], 1), "all": round(w["bat"] + w["bowl"], 1)} for w in par.values()), key=lambda w: -w["all"])

    duels: Dict[tuple, List[int]] = defaultdict(lambda: [0, 0, 0])
    for x in balls:
        d = duels[(x["bat"], x["bowl"])]
        d[0] += not x["wide"]
        d[1] += x["r"]
        d[2] += his(x)
    spot = {n: min(k for (_, w), k in at.items() if w == n) for n in {w for _, w in at}}
    worth_bat = {w["n"]: w["bat"] for w in ranked} if settled else {}
    lead, points, drops = 0, [[0, 0]], []
    ends, seen = [], 0
    for b in by.values():
        seen += len(b)
        ends.append(seen)
    for i, x in enumerate(balls):
        lead += x["t"] if x["team_bat"] == side else -x["t"]
        if real_out(x):
            drops.append([i + 1, lead])
        if (i + 1) % 6 == 0 or i + 1 in ends:
            points.append([i + 1, lead])
    timed = all(x["day"] and x["session"] for x in balls)
    sessions = sessions_of(balls, lambda n, who: all_scale * base(n, who), side) if timed else []
    return {"version": VERSION, "id": str(m["id"]), "date": str(m["date"]), "venue": m["venue"], "country": m["city"], "team1": m["team1"], "team2": m["team2"], "winner": m["winner"], "over": over,
            "result": result_text(m["winner"], outcome, scores) if over else None, "state": None if over else state_of(innings, sessions, target), "target": target,
            "toss": [m["toss_winner"], m["toss_decision"]] if m["toss_winner"] else None, "event": m["event_name"], "night": balls[0]["daynight"] == "day/night match",
            "best": (m["player_of_match"] or [None])[0] if isinstance(m["player_of_match"], list) else m["player_of_match"], "side": side, "balls": len(balls), "settled": settled,
            "prices": [round(all_scale * p) for p in (POSITION[3], POSITION[10])], "innings": innings, "lead": points, "drops": drops, "turns": [[b, next(v for k, v in points if k == b)] for b in ends], "sessions": sessions,
            "par": ranked if settled else [], "stands": sorted((t for n, b in by.items() for t in stands_of(b, n)), key=lambda t: -t["r"])[:8],
            # Those who fell to the same bowler twice first, then the top order's wickets, the best batters of the match before the rest.
            "duels": sorted(([b, w, *v, spot.get(b, 11)] for (b, w), v in duels.items() if v[0] >= MIN_GROUP_BALLS), key=lambda d: (-min(d[4], 2), -(d[4] > 0), d[5] > 7, -d[4], -worth_bat.get(d[0], 0), d[5])), "splits": splits_of(balls)}


def get_page(db, match_id: str) -> Optional[Dict[str, Any]]:
    """The page, kept until the next load of balls. None for a match that isn't a Test we hold."""
    from services.query_cache import cached_run

    if not str(match_id).isdigit():
        return None
    return cached_run(db, {"kind": "test_match_page", "v": VERSION, "match": str(match_id)}, lambda: build(db, match_id) or {}) or None
