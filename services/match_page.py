"""
A T20's or an ODI's page (GET /matches/{id}/page): how it went, who won it, then the scorecard. The Test page's sibling (test_match_page.py).

* T20s with our win model (since 2015, not the Hundred) are drawn as the winner's chance after every ball, and players are ranked by the
  win chance they added with bat and ball. Against 5,545 official awards that names the winner 52% of the time (Impact: 49%), and puts a
  loser on top far less often (12% of matches, against 30%). Impact is the second number.
* ODIs, the Hundred and older T20s have no such model. Both scores are drawn at the same ball, and players are ranked by runs above the
  match (above_match). The feed's own ODI win chance isn't used: 94% of balls have none, and its even chases were won 65% of the time.
* What the result line may say: match_words.py.
"""
from __future__ import annotations

import json
from collections import OrderedDict, defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from services.match_words import full_length, is_hundred, settle, target_words, words
from services.test_match_page import CATCHERS, _overs, charged_to, gone, his, innings_of, real_out, splits_of, stands_of

VERSION = "m1"
WICKET = {"ODI": (0.6, 30), "other": (0.4, 14)}  # a wicket's price: this share of the match's runs a wicket, at most so many runs
SWINGS = 3

BALLS = """
    SELECT d.inns, d.over, d.ball, d.team_bat, d.team_bowl, d.p_bat, d.p_bowl, d.p_out,
           COALESCE(b.display_name, d.bat) AS bat, COALESCE(w.display_name, d.bowl) AS bowl, COALESCE(o.display_name, d.bat) AS out_name,
           COALESCE(d.batruns, 0) AS r, COALESCE(d.score, 0) AS t, COALESCE(d.wide, 0) AS wide, COALESCE(d.noball, 0) AS noball, COALESCE(d.byes, 0) AS bye, COALESCE(d.legbyes, 0) AS legbye,
           LOWER(COALESCE(d."out", '')) = 'true' AS out, LOWER(COALESCE(d.dismissal, '')) AS how, d.outcome, d.bowl_kind, d.bat_hand, d.line, d.length, d.wagon_zone, d.daynight,
           d.target, d.max_balls, d.inns_runs, d.inns_wkts, d.inns_balls, m.impact, m.wpa, m.wp_before, m.wp_after
    FROM delivery_details d LEFT JOIN ball_metrics m ON m.delivery_id = d.id
         LEFT JOIN player_identity b ON b.pid = d.p_bat LEFT JOIN player_identity w ON w.pid = d.p_bowl
         LEFT JOIN player_identity o ON o.pid = NULLIF(d.p_out, 0) AND LOWER(d."out") = 'true'
    WHERE d.p_match = :m AND d.inns IN (1, 2) ORDER BY d.inns, d.over, d.ball, d.id"""

# T20s before 2015: Cricsheet's balls, without areas, lengths or a win model.
OLD_BALLS = """
    SELECT d.innings AS inns, d.over, d.ball, d.batting_team AS team_bat, d.bowling_team AS team_bowl, NULL AS p_bat, NULL AS p_bowl, NULL AS p_out,
           COALESCE(b.alias_name, d.batter) AS bat, COALESCE(w.alias_name, d.bowler) AS bowl, COALESCE(o.alias_name, NULLIF(d.player_dismissed, ''), d.batter) AS out_name,
           COALESCE(d.runs_off_bat, 0) AS r, COALESCE(d.runs_off_bat, 0) + COALESCE(d.extras, 0) AS t, COALESCE(d.wides, 0) AS wide, COALESCE(d.noballs, 0) AS noball,
           COALESCE(d.byes, 0) AS bye, COALESCE(d.legbyes, 0) AS legbye, COALESCE(d.wicket_type, '') <> '' AS out, LOWER(COALESCE(d.wicket_type, '')) AS how,
           CASE d.runs_off_bat WHEN 4 THEN 'four' WHEN 6 THEN 'six' END AS outcome, NULL AS bowl_kind, NULL AS bat_hand, NULL AS line, NULL AS length, NULL AS wagon_zone, NULL AS daynight,
           NULL AS target, NULL AS max_balls, NULL AS inns_runs, NULL AS inns_wkts, NULL AS inns_balls, NULL AS impact, NULL AS wpa, NULL AS wp_before, NULL AS wp_after, d.fielder
    FROM deliveries d LEFT JOIN player_aliases b ON b.player_name = d.batter LEFT JOIN player_aliases w ON w.player_name = d.bowler
         LEFT JOIN player_aliases o ON o.player_name = d.player_dismissed
    WHERE d.match_id = :m AND d.innings IN (1, 2) ORDER BY d.innings, d.over, d.ball"""


def fair(x: Dict[str, Any]) -> bool:
    return not x["wide"] and not x["noball"]


def phases_for(length: int, hundred: bool) -> List[List[Any]]:
    """[[name, first ball, last ball]] of an innings that long: a cut innings' powerplay and last overs shrink with it."""
    if hundred and length > 75:
        return [["Powerplay", 1, 25], ["Middle", 26, 75], [f"Last {length - 75}", 76, length]]
    overs = length / 6
    first, last = (max(1, round(overs * 0.2)), max(1, round(overs * 0.2))) if length > 120 else (max(1, round(overs * 0.3)), max(1, round(overs * 0.25)))
    return [["Powerplay", 1, first * 6], ["Middle", first * 6 + 1, length - last * 6], [f"Last {last}", length - last * 6 + 1, length]]


def number(balls: List[Dict[str, Any]]) -> None:
    """at: which fair ball of the innings each one is, or is waiting for."""
    done = 0
    for x in balls:
        x["at"] = done + 1
        done += fair(x)


def above_match(balls: List[Dict[str, Any]], odi: bool) -> Dict[str, List[float]]:
    """{player: [bat, ball]}: runs more than the match's own average player would have made (or let through) off the same balls, a wicket
    worth `price` either way. Both add up to nothing over the match. A run-out counts against the batter only. It ignores pressure."""
    share, most = WICKET["ODI" if odi else "other"]
    bat_runs, faced = sum(x["r"] for x in balls), sum(not x["wide"] for x in balls)
    given, bowled = sum(charged_to(x) for x in balls), sum(fair(x) for x in balls)
    fell, taken = sum(real_out(x) for x in balls), sum(his(x) for x in balls)
    price = min(most, share * bat_runs / max(1, fell))
    each_bat = (bat_runs - price * fell) / max(1, faced)
    each_ball = (given - price * taken) / max(1, bowled)
    out: Dict[str, List[float]] = defaultdict(lambda: [0.0, 0.0])
    for x in balls:
        out[x["bat"]][0] += x["r"] - each_bat * (not x["wide"])
        out[x["bowl"]][1] += price * his(x) + each_ball * fair(x) - charged_to(x)
        if real_out(x):
            out[gone(x)][0] -= price
    return {**out, "": [price, 0.0]}


def overs_of(balls: List[Dict[str, Any]], model: bool) -> List[Dict[str, Any]]:
    """Each over (five balls or more in the Hundred's feed too): who bowled it, its balls, and what it did to the batting side's chance."""
    out: "OrderedDict[tuple, Dict[str, Any]]" = OrderedDict()
    for i, x in enumerate(balls):
        o = out.setdefault((x["inns"], x["over"]), {"inns": x["inns"], "o": x["over"] + 1, "a": i, "r": 0, "w": 0, "d": 0.0, "bowl": [], "balls": []})
        o["r"] += x["t"]
        o["w"] += real_out(x)
        o["d"] += float(x["wpa"] or 0)
        if x["bowl"] not in o["bowl"]:
            o["bowl"].append(x["bowl"])
        extra = x["t"] - x["r"]
        kind = "wd" if x["wide"] else "nb" if x["noball"] else "b" if x["bye"] else "lb" if x["legbye"] else ""
        o["balls"].append([x["bat"], "W" if real_out(x) else f"{x['t'] if kind == 'nb' else extra}{kind}" if extra and kind else str(x["r"]), gone(x) if real_out(x) else None])
    return [{**o, "d": round(o["d"], 3) if model else None, "n": len(o["balls"])} for o in out.values()]


def chance(balls: List[Dict[str, Any]], side: str, tied: bool) -> Dict[str, Any]:
    """The side's chance after every ball, and the overs that moved it most, each in the name of whoever did most to it."""
    own = lambda x, p: float(p) if x["team_bat"] == side else 1 - float(p)  # noqa: E731
    points = [round(own(balls[0], balls[0]["wp_before"]), 3)] + [round(own(x, x["wp_after"]), 3) for x in balls]
    if tied:
        points[-1] = 0.5
    moves: Dict[tuple, Dict[str, Any]] = {}
    for i, x in enumerate(balls):
        m = moves.setdefault((x["inns"], x["over"]), {"a": i, "d": 0.0, "who": defaultdict(float)})
        d = float(x["wpa"] or 0) * (1 if x["team_bat"] == side else -1)
        m["d"] += d
        m["b"] = i + 1
        for who, ours in ((x["bat"], x["team_bat"] == side), (x["bowl"], x["team_bat"] != side)):
            if who == x["bat"] and x["wide"]:
                continue  # a wide is the bowler's alone
            m["who"][(who, ours)] += d
    found = []
    for (n, o), m in moves.items():
        d = m["d"]  # not the line's own step, which can hold a change of target too
        theirs = [(who, v) for (who, ours), v in m["who"].items() if ours == (d > 0)]  # whoever gained by it
        who, own_d = max(theirs, key=lambda kv: abs(kv[1])) if theirs else ("", 0.0)
        found.append({"inns": n, "o": o + 1, "a": m["a"], "b": m["b"], "d": round(d, 3), "own": round(own_d, 3), "who": who})
    joined: List[Dict[str, Any]] = []
    for s in sorted(found, key=lambda s: s["a"]):  # one player's run of overs is one swing
        was = joined[-1] if joined else None
        if was and was["who"] == s["who"] and was["inns"] == s["inns"] and s["o"] - was["to"] <= 2 and was["d"] * s["d"] > 0 and min(abs(was["d"]), abs(s["d"])) >= 0.05:
            was.update(b=s["b"], to=s["o"], d=round(was["d"] + s["d"], 3), own=round(was["own"] + s["own"], 3))
        else:
            joined.append({**s, "to": s["o"]})
    found = sorted(joined, key=lambda s: -abs(s["d"]))
    return {"points": points, "swings": [s for s in found[:SWINGS] if abs(s["own"]) >= 0.05 and s["own"] * s["d"] > 0]}


def cut_at(balls: List[Dict[str, Any]]) -> Optional[int]:
    """The ball of the chase after which rain last changed its target or length."""
    last, at = None, None
    for i, x in enumerate(balls):
        now = (x["target"], x["max_balls"])
        if x["inns"] == 2 and x["target"] not in (None, "", "0"):
            if last and now != last:
                at = i
            last = now
    return at


def one_name(team: Optional[str], sides: List[str], pair: List[str]) -> Optional[str]:
    """A side as its balls name it: the match may carry the name it has now (Royal Challengers Bengaluru, in 2008)."""
    if not team or team in sides:
        return team
    if team in pair:
        other = next((t for t in pair if t != team), None)
        if other in sides:
            return next((t for t in sides if t != other), team)
    alike = {t: len(set(t.split()) & set(team.split())) for t in sides}
    return max(alike, key=lambda t: alike[t]) if len(set(alike.values())) > 1 else None  # not known: the scores then say who won


def build(db, match_id: str) -> Optional[Dict[str, Any]]:
    m = db.execute(text("""SELECT id, date, venue, city, team1, team2, winner, outcome, toss_winner, toss_decision, player_of_match, competition, event_name, format
                           FROM matches WHERE id = :m AND format <> 'TEST'"""), {"m": match_id}).mappings().first()
    if not m:
        return None
    balls = [dict(x) for x in db.execute(text(BALLS), {"m": match_id}).mappings()]
    old = not balls
    if old:
        balls = [dict(x) for x in db.execute(text(OLD_BALLS), {"m": match_id}).mappings()]
    if not balls:
        return None
    fmt, comp = m["format"], m["competition"]
    hundred, full = is_hundred(comp), full_length(fmt, comp)
    gone_once = set()
    for x in reversed(balls):  # the feed has a few players out twice: the later one stands
        if real_out(x):
            if (x["inns"], gone(x)) in gone_once:
                x["out"] = False
            gone_once.add((x["inns"], gone(x)))
    helpers: Dict[Any, str] = {}
    if old:
        for x in balls:
            if x["out"] and x["fielder"]:
                x["p_out"] = x["out_name"]
                helpers[(x["inns"], x["p_out"])] = x["fielder"].split(",")[0]
    else:
        for f in db.execute(text(CATCHERS), {"m": match_id}).mappings():
            helpers.setdefault((f["inns"], f["out_pid"]), f["name"])
    by: "OrderedDict[int, List[Dict[str, Any]]]" = OrderedDict()
    for x in balls:
        by.setdefault(x["inns"], []).append(x)
    innings = []
    for n, b in by.items():
        number(b)
        i = {"n": n, **innings_of(b, helpers), "balls": sum(fair(x) for x in b)}
        dots: Dict[str, int] = defaultdict(int)
        for x in b:
            dots[x["bowl"]] += fair(x) and x["t"] == 0
        for q in i["bowling"]:
            q["dots"] = dots[q["n"]]
        i["running"] = max((x["inns_runs"] or 0 for x in b), default=0)
        faced = max((x["inns_balls"] or 0 for x in b), default=0)
        if faced > i["balls"]:  # balls are missing: the feed's own count of balls and wickets stands
            i.update(balls=faced, overs=_overs(faced), wickets=max(i["wickets"], *(x["inns_wkts"] or 0 for x in b)))
        i["target"], i["allowed"] = b[-1]["target"], b[-1]["max_balls"]
        innings.append(i)
    outcome = m["outcome"]
    if isinstance(outcome, str):
        outcome = json.loads(outcome)
    outcome = outcome if isinstance(outcome, dict) else {}
    sides, pair = [balls[0]["team_bat"], balls[0]["team_bowl"]], [m["team1"], m["team2"]]
    m = {**m, **{k: one_name(m[k], sides, pair) for k in ("winner", "toss_winner")}, "team1": sides[0], "team2": sides[1]}
    if outcome.get("eliminator"):
        outcome = {**outcome, "eliminator": one_name(outcome["eliminator"], sides, pair)}
    match = {**m, "outcome": outcome}
    first, chase = innings[0], innings[1] if len(innings) > 1 else None
    counted = [i["runs"] for i in innings]
    settle(match, first, chase)
    say = words(match, first, chase)
    m["winner"] = say["winner"]
    nothing = outcome.get("result") == "no result"
    tied = outcome.get("result") == "tie"
    for i, c in zip(innings, counted):
        i["missing"] = i["runs"] - c
        i["short"] = max(0, i["runs"] - c, i["running"] - c)
        for k in ("running", "target", "allowed"):
            i.pop(k)

    broken = any(len(i["batting"]) > 12 or len(i["bowling"]) > 11 for i in innings)
    model = not old and fmt == "T20" and not hundred and all(x["wp_after"] is not None for x in balls) and not nothing
    side = m["winner"] or first["team"]
    line = {**chance(balls, side, tied), "drops": [i + 1 for i, x in enumerate(balls) if real_out(x)], "turn": len(by[1])} if model else None
    if line and m["winner"] and line["points"][-1] < 0.9:  # balls are missing: a line that doesn't end in the win isn't its story
        line, model = None, False
    asked = min(full, int(float(by[2][-1]["max_balls"] or 0)) or full) if chase else full
    if first["balls"] < full and first["wickets"] < 10 and not nothing:
        opened = -(-first["balls"] // 6) * 6 if not hundred else first["balls"]
    else:
        opened = full
    lengths = {1: opened, 2: asked}
    spans = {n: phases_for(v, hundred) for n, v in lengths.items()}
    phase = lambda x: next((k for k, (_, a, z) in enumerate(spans[x["inns"]]) if x["at"] <= z), 2)  # noqa: E731

    parts = None
    if chase and say["target"] and not nothing and min(lengths.values()) >= 60 and all(i["short"] <= 6 for i in innings):
        parts = []
        for k in range(3):
            row = {"n": [spans[1][k][0], spans[2][k][0]], "sides": []}
            for n in (1, 2):
                own = [x for x in by[n] if phase(x) == k]
                row["sides"].append([sum(x["t"] for x in own), sum(real_out(x) for x in own), sum(fair(x) for x in own), round(sum(float(x["impact"] or 0) for x in own), 1) if model else None])
            parts.append(row)

    best: Dict[str, Dict[str, Any]] = {}
    row = lambda n, team: best.setdefault(n, {"n": n, "team": team, "bat": None, "bowl": None, "v": [0.0, 0.0], "im": 0.0})  # noqa: E731
    for i in innings:
        for p in i["batting"]:
            row(p["n"], i["team"])["bat"] = [p["r"], p["b"], bool(p["out"])]
        for q in i["bowling"]:
            row(q["n"], i["against"])["bowl"] = [q["w"], q["r"]]
    price = None
    if model:
        for x in balls:
            for who, k, s in ((x["bat"], 0, 1), (x["bowl"], 1, -1)):
                if k == 0 and x["wide"]:
                    continue  # as everywhere on the site: a wide is the bowler's alone
                best[who]["v"][k] += s * float(x["wpa"] or 0)
                best[who]["im"] += s * float(x["impact"] or 0)
    elif chase and not nothing:
        worth = above_match(balls, fmt == "ODI")
        price = round(worth.pop("")[0])
        for who, v in worth.items():
            if who in best:
                best[who]["v"] = v
    d = 3 if model else 1
    ranked = sorted(({**{k: b[k] for k in ("n", "team", "bat", "bowl")}, "v": round(sum(b["v"]), d), "of": [round(v, d) for v in b["v"]], "im": round(b["im"], 1) if model else None} for b in best.values()), key=lambda b: -b["v"]) if (model or price is not None) else []

    duels: Dict[tuple, List[int]] = defaultdict(lambda: [0, 0, 0])
    for x in balls:
        q = duels[(x["bat"], x["bowl"])]
        q[0] += not x["wide"]
        q[1] += x["r"]
        q[2] += his(x)
    paths = []
    for b in by.values():
        run, path, falls = 0, [0], []
        for x in b:
            run += x["t"]
            if fair(x):
                path.append(run)
            else:
                path[-1] = run
            if real_out(x):
                falls.append([len(path) - 1, run])
        paths.append({"runs": path, "falls": falls})
    cut = cut_at(balls)
    best_named = m["player_of_match"]
    return {"version": VERSION, "id": str(m["id"]), "format": fmt, "hundred": hundred, "date": str(m["date"]), "venue": m["venue"], "country": m["city"], "team1": m["team1"], "team2": m["team2"], "winner": m["winner"],
            "competition": comp, "event": m["event_name"], "result": say["result"], "note": say["note"], "target": say["target"], "target_words": target_words(say["target"], hundred), "nothing": nothing, "tied": tied, "broken": broken,
            "through": outcome.get("eliminator") if tied else None, "toss": [m["toss_winner"], m["toss_decision"]] if m["toss_winner"] else None, "best": best_named or None, "side": side,
            "innings": innings, "balls": len(balls), "lengths": [lengths[n] for n in by], "line": line, "paths": paths, "cut": cut, "phases": parts, "ranked": ranked, "price": price, "overs": overs_of(balls, model),
            "stands": sorted((t for n, b in by.items() for t in stands_of(b, n)), key=lambda t: -t["r"])[:8],
            "duels": sorted(([b, w, *v] for (b, w), v in duels.items()), key=lambda q: (-q[4], -q[2])),
            "splits": splits_of(balls, lambda x: str(phase(x))), "phase_names": {str(k): spans[1][k][0] for k in range(3)}, "tracked": not old}


def get_page(db, match_id: str) -> Optional[Dict[str, Any]]:
    """The page, kept until the next load of balls. None for a Test, or a match we don't hold."""
    from services.query_cache import cached_run

    if not str(match_id).isdigit():
        return None
    return cached_run(db, {"kind": "match_page", "v": VERSION, "match": str(match_id)}, lambda: build(db, str(match_id)) or {}) or None
