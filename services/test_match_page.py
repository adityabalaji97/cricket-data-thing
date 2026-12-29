"""
A Test's page (GET /matches/{id}/test-page): the match as one line of lead, session by session, then the innings.

Everything comes from one read of the match's balls. A session is worth what it did to the match: runs scored, less what its
wickets usually cost in this match. A player is worth the same way: a batter's runs less the match's runs a wicket for each time
out, a bowler's wickets at that price less what they conceded. It is not the T20 Primer's Impact, which has no Test model.
"""
from __future__ import annotations

from collections import OrderedDict, defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from services.metrics.sql_defs import BOWLER_WICKET_TYPES, NON_DISMISSALS

VERSION = "t1"
HOW = {"lbw": "lbw", "leg before wicket": "lbw", "caught and bowled": "caught and bowled"}

BALLS = """
    SELECT d.inns, d.over, d.ball, d.day, d.session, d.team_bat, d.team_bowl, d.p_bat, d.p_bowl, d.p_out,
           COALESCE(b.display_name, d.bat) AS bat, COALESCE(w.display_name, d.bowl) AS bowl, COALESCE(o.display_name, d.non_striker) AS out_name,
           COALESCE(d.batruns, 0) AS r, COALESCE(d.score, 0) AS t, COALESCE(d.wide, 0) AS wide, COALESCE(d.noball, 0) AS noball,
           COALESCE(d.byes, 0) + COALESCE(d.legbyes, 0) AS byes, LOWER(d."out") = 'true' AS out, LOWER(COALESCE(d.dismissal, '')) AS how, d.bowl_kind, d.bat_hand,
           d.line, d.length
    FROM tests.delivery_details d LEFT JOIN player_identity b ON b.pid = d.p_bat LEFT JOIN player_identity w ON w.pid = d.p_bowl LEFT JOIN player_identity o ON o.pid = d.p_out
    WHERE d.p_match = :m ORDER BY d.inns, d.over, d.ball"""


def _overs(balls: int) -> str:
    return f"{balls // 6}" + (f".{balls % 6}" if balls % 6 else "")


def innings_of(balls: List[Dict[str, Any]]) -> Dict[str, Any]:
    """One innings' card. ov: [over, runs, wickets] for each over a player had a part in."""
    bat: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    bowl: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    total = wickets = legal = 0
    falls = []
    for x in balls:
        real = x["out"] and x["how"] not in NON_DISMISSALS
        legal += not x["wide"] and not x["noball"]
        total += x["t"]
        p = bat.setdefault(x["bat"], {"n": x["bat"], "r": 0, "b": 0, "f": 0, "s": 0, "how": None, "by": None, "ov": {}})
        q = bowl.setdefault(x["bowl"], {"n": x["bowl"], "b": 0, "r": 0, "w": 0, "kind": x["bowl_kind"], "ov": {}})
        if not x["wide"]:
            p["b"] += 1
        p["r"] += x["r"]
        p["f"] += 4 <= x["r"] < 6
        p["s"] += x["r"] >= 6
        o = p["ov"].setdefault(x["over"], [0, 0])
        o[0] += x["r"]
        charged = x["t"] - x["byes"]
        q["b"] += not x["wide"] and not x["noball"]
        q["r"] += charged
        v = q["ov"].setdefault(x["over"], [0, 0])
        v[0] += charged
        if real:
            wickets += 1
            who = x["out_name"] or x["bat"]
            d = bat.setdefault(who, {"n": who, "r": 0, "b": 0, "f": 0, "s": 0, "how": None, "by": None, "ov": {}})
            his = x["how"] in BOWLER_WICKET_TYPES
            d["how"], d["by"] = HOW.get(x["how"], x["how"]), x["bowl"] if his else None
            d["ov"].setdefault(x["over"], [0, 0])[1] = 1
            if his:
                q["w"] += 1
                v[1] += 1
            falls.append([total, wickets, who, x["over"]])
    maidens = lambda q: sum(1 for k, v in q["ov"].items() if v[0] == 0 and len([1 for x in balls if x["over"] == k and x["bowl"] == q["n"]]) >= 6)  # noqa: E731
    flat = lambda ov: [[k, *v] for k, v in sorted(ov.items())]  # noqa: E731
    return {"team": balls[0]["team_bat"], "against": balls[0]["team_bowl"], "runs": total, "wickets": wickets, "overs": _overs(legal), "last": balls[-1]["over"] + 1, "falls": falls,
            "batting": [{**p, "ov": flat(p["ov"])} for p in bat.values()],
            "bowling": [{**q, "o": _overs(q["b"]), "m": maidens(q), "ov": flat(q["ov"])} for q in bowl.values()]}


def stands_of(balls: List[Dict[str, Any]], n: int) -> List[Dict[str, Any]]:
    out, runs, faced, pair, down = [], 0, 0, OrderedDict(), 0
    for x in balls:
        runs += x["t"]
        faced += not x["wide"]
        pair[x["bat"]] = pair.get(x["bat"], 0) + x["r"]
        if x["out"] and x["how"] not in NON_DISMISSALS:
            out.append({"inns": n, "wkt": down + 1, "r": runs, "b": faced, "who": list(pair.items())[:2]})
            down += 1
            gone = x["out_name"] or x["bat"]
            stays = next((k for k in reversed(pair) if k != gone), None)
            runs, faced, pair = 0, 0, OrderedDict([(stays, 0)] if stays else [])
    if faced:
        out.append({"inns": n, "wkt": down + 1, "r": runs, "b": faced, "who": list(pair.items())[:2], "unbroken": True})
    return out


def sessions_of(balls: List[Dict[str, Any]], price: float, side: str) -> List[Dict[str, Any]]:
    out: "OrderedDict[tuple, Dict[str, Any]]" = OrderedDict()
    lead = 0
    for i, x in enumerate(balls):
        s = out.setdefault((x["day"], x["session"]), {"day": x["day"], "s": x["session"], "a": i, "from": lead, "b": 0, "r": 0, "w": 0, "bat": defaultdict(lambda: [0, 0, 0]), "bowl": defaultdict(lambda: [0, 0]), "teams": OrderedDict(), "out": [], "balls": []})
        lead += x["t"] if x["team_bat"] == side else -x["t"]
        real = x["out"] and x["how"] not in NON_DISMISSALS
        s["b"] += 1
        s["r"] += x["t"]
        s["w"] += real
        t = s["teams"].setdefault((x["inns"], x["team_bat"]), [0, 0])
        t[0] += x["t"]
        t[1] += real
        s["bat"][x["bat"]][0] += x["r"]
        s["bat"][x["bat"]][1] += not x["wide"]
        s["bowl"][x["bowl"]][1] += x["t"] - x["byes"]
        if real:
            who = x["out_name"] or x["bat"]
            s["out"].append(who)
            s["bat"][who][2] = 1
            s["bowl"][x["bowl"]][0] += x["how"] in BOWLER_WICKET_TYPES
        s["balls"].append("w" if real else str(min(9, x["r"])) if x["r"] else ("e" if x["t"] else "0"))
        s["to"] = lead
    done = []
    for s in out.values():
        best = max(s["bat"].items(), key=lambda kv: (kv[1][0], -kv[1][1]))
        ball = max(s["bowl"].items(), key=lambda kv: (kv[1][0], -kv[1][1]))
        done.append({**{k: s[k] for k in ("day", "s", "a", "from", "to", "b", "r", "w", "out")}, "balls": "".join(s["balls"]), "teams": [[n, t, *v] for (n, t), v in s["teams"].items()],
                     "bat": [best[0], *best[1]], "bowl": [ball[0], *ball[1]] if ball[1][0] else None, "worth": round(s["r"] - s["w"] * price, 1)})
    return done


def build(db, match_id: str) -> Optional[Dict[str, Any]]:
    from services.test_matches import fourth_innings_target, innings_declared, followed_on, result_text

    m = db.execute(text("SELECT id, date, venue, city, team1, team2, winner, outcome, toss_winner, toss_decision, player_of_match, event_name FROM tests.matches WHERE id = :m"), {"m": str(match_id)}).mappings().first()
    balls = [dict(x) for x in db.execute(text(BALLS), {"m": str(match_id)}).mappings()] if m else []
    if not balls:
        return None
    outcome = m["outcome"] if isinstance(m["outcome"], dict) else {}
    over = bool(m["winner"] or outcome.get("result"))
    by: "OrderedDict[int, List[Dict[str, Any]]]" = OrderedDict()
    for x in balls:
        by.setdefault(x["inns"], []).append(x)
    innings = [{"n": n, **innings_of(b)} for n, b in by.items()]
    follow = followed_on([i["team"] for i in innings])
    for k, i in enumerate(innings):
        i["declared"] = innings_declared(i["n"], i["wickets"], k == len(innings) - 1, outcome.get("declared") if over else None)
        i["follow_on"] = follow and k == 2
    side = m["winner"] or innings[0]["team"]
    runs, wickets = sum(i["runs"] for i in innings), sum(i["wickets"] for i in innings)
    price = runs / max(1, wickets)
    scores = [{"team": i["team"], "runs": i["runs"], "wickets": i["wickets"], "declared": i["declared"], "innings": i["n"]} for i in innings]

    # What each player was worth, at the match's own price for a wicket.
    bat_price = sum(p["r"] for i in innings for p in i["batting"]) / max(1, wickets)
    worth: Dict[str, Dict[str, Any]] = {}
    duels: Dict[tuple, List[int]] = defaultdict(lambda: [0, 0, 0])
    for i in innings:
        for p in i["batting"]:
            w = worth.setdefault(p["n"], {"n": p["n"], "team": i["team"], "bat": 0.0, "bowl": 0.0, "scores": [], "figs": []})
            w["bat"] += p["r"] - bat_price * bool(p["how"])
            w["scores"].append(f"{p['r']}{'' if p['how'] else '*'}")
        for q in i["bowling"]:
            w = worth.setdefault(q["n"], {"n": q["n"], "team": i["against"], "bat": 0.0, "bowl": 0.0, "scores": [], "figs": []})
            w["bowl"] += bat_price * q["w"] - q["r"]
            w["figs"].append(f"{q['w']}/{q['r']}")
    for x in balls:
        d = duels[(x["bat"], x["bowl"])]
        d[0] += not x["wide"]
        d[1] += x["r"]
        d[2] += x["out"] and x["how"] in BOWLER_WICKET_TYPES
    ranked = sorted(({**w, "bat": round(w["bat"], 1), "bowl": round(w["bowl"], 1), "all": round(w["bat"] + w["bowl"], 1)} for w in worth.values()), key=lambda w: -w["all"])
    kinds: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0])
    for x in balls:
        k = kinds[f"{x['inns']}|{'pace' if (x['bowl_kind'] or '').startswith('pace') else 'spin'}"]
        k[0] += not x["wide"]
        k[1] += x["t"] - x["byes"]
        k[2] += x["out"] and x["how"] in BOWLER_WICKET_TYPES
    lead, line = 0, [0]
    drops = []
    for i, x in enumerate(balls):
        lead += x["t"] if x["team_bat"] == side else -x["t"]
        if x["out"] and x["how"] not in NON_DISMISSALS:
            drops.append([i + 1, lead])
        if (i + 1) % 6 == 0 or i == len(balls) - 1:
            line.append(lead)
    turns, at = [], 0
    for n, b in by.items():
        at += len(b)
        turns.append(at)
    timed = all(x["day"] and x["session"] for x in balls)
    return {"version": VERSION, "id": str(m["id"]), "date": str(m["date"]), "venue": m["venue"], "country": m["city"], "team1": m["team1"], "team2": m["team2"], "winner": m["winner"], "over": over,
            "result": result_text(m["winner"], outcome, scores), "target": fourth_innings_target(scores), "toss": [m["toss_winner"], m["toss_decision"]] if m["toss_winner"] else None, "event": m["event_name"],
            "best": (m["player_of_match"] or [None])[0] if isinstance(m["player_of_match"], list) else m["player_of_match"], "side": side, "balls": len(balls), "price": round(price, 1),
            "innings": innings, "lead": line, "drops": drops, "turns": turns, "sessions": sessions_of(balls, price, side) if timed else [],
            "worth": ranked, "stands": sorted((t for n, b in by.items() for t in stands_of(b, n)), key=lambda t: -t["r"])[:8],
            "duels": sorted(([b, w, *v] for (b, w), v in duels.items() if v[0] >= 6), key=lambda d: (-d[4], -d[2])), "kinds": {k: v for k, v in kinds.items()}}
