"""
The fantasy squad rules (FANTASY_PLAN.md F1): who can be in an 11, and whether adding a player leaves a way to finish.

    rules_for(game, overseas_max=None)   the limits of one game ("year", "tournament", "match", "draft")
    can_add(player, picked, pool, rules) {"ok", "code", "message"}: the picker's answer for one player
    validate(picked, rules)              every problem with a finished 11 ([] = legal): what the server checks on save
    finish_cost(picked, pool, rules)     the least the open spots can cost and still make a legal 11 (None = can't)

src/utils/fantasyRules.js is the same code for the browser. The limits themselves are in src/utils/fantasyRules.json, read
by both, and both are tested on src/utils/__tests__/fantasy_rule_cases.json (scripts/fantasy_rule_cases.py writes it).
Change a rule in both files and re-run the script. The server decides; the browser explains.

A player is {"id", "name", "role", "price", "side", "overseas"}: `side` is his team, or his country in the year game;
`overseas` only matters where the league caps it. Prices are compared in tenths of a credit, so 0.1s never drift.
"""
from __future__ import annotations

import heapq
import json
from itertools import count
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_FILE = json.loads((Path(__file__).resolve().parents[1] / "src" / "utils" / "fantasyRules.json").read_text())
ROLES: Dict[str, Dict[str, Any]] = _FILE["roles"]
SIZE: int = _FILE["size"]

Player = Dict[str, Any]


def rules_for(game: str, overseas_max: Optional[int] = None) -> Dict[str, Any]:
    rules = {"size": SIZE, **_FILE["games"][game]}
    if overseas_max is not None:
        rules["overseas_max"] = overseas_max
    return rules


def _tenths(price: Any) -> int:
    return int(float(price or 0) * 10 + 0.5)


def _credits(tenths: int) -> str:
    return f"{tenths // 10}.{tenths % 10}"


def _group(p: Player, rules: Dict[str, Any]) -> Tuple[str, Any, bool]:
    """Players the rules can't tell apart except by price: role, side (if capped), overseas (if capped)."""
    return (p["role"], p.get("side") if rules["side_max"] else None, bool(p.get("overseas")) if rules["overseas_max"] is not None else False)


def _tally(players: List[Player]) -> Tuple[Dict[str, int], Dict[Any, int], int, int]:
    roles, sides, overseas, spent = {r: 0 for r in ROLES}, {}, 0, 0
    for p in players:
        if p.get("role") in roles:
            roles[p["role"]] += 1
        sides[p.get("side")] = sides.get(p.get("side"), 0) + 1
        overseas += 1 if p.get("overseas") else 0
        spent += _tenths(p.get("price"))
    return roles, sides, overseas, spent


def _cheapest(open_: int, roles: Dict[str, int], rest: List[Tuple[int, tuple]], caps: Dict[tuple, int]):
    """The cheapest way to fill the open spots on role limits and `caps` (most from a group) alone: (cost, group counts)."""
    n, used, taken, cost, left = dict(roles), {}, set(), 0, open_

    def take(i: int, g: tuple) -> bool:
        if used.get(g, 0) >= caps.get(g, SIZE):
            return False
        used[g] = used.get(g, 0) + 1
        n[g[0]] += 1
        taken.add(i)
        return True

    need = sum(max(0, ROLES[r]["min"] - n[r]) for r in ROLES)
    if need > open_:
        return None
    for i, (price, g) in enumerate(rest):  # the roles still short, cheapest first
        if need == 0:
            break
        if n[g[0]] < ROLES[g[0]]["min"] and take(i, g):
            need, left, cost = need - 1, left - 1, cost + price
    if need:
        return None
    for i, (price, g) in enumerate(rest):  # then the cheapest of anyone allowed
        if left == 0:
            break
        if i not in taken and n[g[0]] < ROLES[g[0]]["max"] and take(i, g):
            left, cost = left - 1, cost + price
    return None if left else (cost, used)


def _finish(picked: List[Player], pool: List[Player], rules: Dict[str, Any]) -> Optional[int]:
    roles, sides, overseas, _ = _tally(picked)
    open_ = SIZE - len(picked)
    if open_ < 0:
        return None
    have = {p["id"] for p in picked}
    rest = sorted(((_tenths(p["price"]), _group(p, rules)) for p in pool if p["id"] not in have and _known(p, rules)),
                  key=lambda x: x[0])
    first = _cheapest(open_, roles, rest, {})
    if first is None:
        return None
    # Cheapest first. A fill that breaks a side or overseas cap must lose somebody from one of the groups in the
    # broken cap, so try each. The first fill to come out unbroken is the cheapest legal one.
    order = count()
    queue, seen = [(first[0], next(order), first[1], {})], {()}
    while queue:
        cost, _, used, caps = heapq.heappop(queue)
        broken = None
        if rules["side_max"]:
            totals: Dict[Any, int] = {}
            for g, k in used.items():
                totals[g[1]] = totals.get(g[1], 0) + k
            over = [s for s, k in totals.items() if k + sides.get(s, 0) > rules["side_max"]]
            if over:
                broken = [g for g in used if g[1] == over[0]]
        if broken is None and rules["overseas_max"] is not None:
            if overseas + sum(k for g, k in used.items() if g[2]) > rules["overseas_max"]:
                broken = [g for g in used if g[2]]
        if broken is None:
            return cost
        for g in broken:
            tighter = {**caps, g: used[g] - 1}
            key = tuple(sorted(tighter.items(), key=repr))
            if key in seen:
                continue
            seen.add(key)
            nxt = _cheapest(open_, roles, rest, tighter)
            if nxt:
                heapq.heappush(queue, (nxt[0], next(order), nxt[1], tighter))
    return None


def finish_cost(picked: List[Player], pool: List[Player], rules: Dict[str, Any]) -> Optional[float]:
    cost = _finish(picked, pool, rules)
    return None if cost is None else cost / 10


def _known(p: Player, rules: Dict[str, Any]) -> bool:
    return (p.get("role") in ROLES and not (rules["side_max"] and not p.get("side"))
            and not (rules["credits"] is not None and p.get("price") is None))


def _missing(p: Player, rules: Dict[str, Any]) -> str:
    return "role" if p.get("role") not in ROLES else rules["side"] if rules["side_max"] and not p.get("side") else "price"


def _list(words: List[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def can_add(player: Player, picked: List[Player], pool: List[Player], rules: Dict[str, Any]) -> Dict[str, Any]:
    """Whether `player` can join `picked`. A refusal says why, and what would fix it, in one sentence."""
    def no(code: str, message: str) -> Dict[str, Any]:
        return {"ok": False, "code": code, "message": message}

    name = player["name"]
    if any(p["id"] == player["id"] for p in picked):
        return no("already", f"{name} is already in your 11.")
    if not _known(player, rules):
        return no("unknown", f"{name} has no {_missing(player, rules)} recorded yet, so pick someone else for now.")
    roles, sides, overseas, spent = _tally(picked)
    open_ = SIZE - len(picked)
    if open_ <= 0:
        return no("full", f"Your 11 is full, so drop a player before adding {name}.")
    role = ROLES[player["role"]]
    if roles[player["role"]] >= role["max"]:
        return no("role_max", f"You can have {role['max']} {role['many']} at most, so drop one before adding {name}.")
    short = {r: ROLES[r]["min"] - roles[r] for r in ROLES if roles[r] < ROLES[r]["min"]}
    if player["role"] not in short and sum(short.values()) >= open_:
        words = [ROLES[r]["one"] if k == 1 else f"{k} {ROLES[r]['many']}" for r, k in short.items()]
        return no("role_min", f"Your last {'spot has' if open_ == 1 else f'{open_} spots have'} to go to {_list(words)}.")
    if rules["side_max"] and sides.get(player["side"], 0) >= rules["side_max"]:
        return no("side_max", f"You can have {rules['side_max']} players from {player['side']} at most, so drop one before adding {name}.")
    if rules["overseas_max"] is not None and player.get("overseas") and overseas >= rules["overseas_max"]:
        return no("overseas_max", f"You can have {rules['overseas_max']} overseas players at most, so drop one before adding {name}.")
    left = None if rules["credits"] is None else rules["credits"] * 10 - spent - _tenths(player["price"])
    if left is not None and left < 0:
        return no("price", f"{name} costs {_credits(-left)} more than you have left, so drop someone or pick a cheaper player.")
    if open_ > 1:
        least = _finish(picked + [player], pool, rules)
        if least is None:
            return no("no_finish", f"Nobody left could complete a legal 11 with {name} in it, so pick someone else.")
        if left is not None and least > left:
            return no("credits", f"{name} would leave {_credits(left)} credits and finishing your 11 takes at least "
                                 f"{_credits(least)}, so pick someone cheaper.")
    return {"ok": True, "code": None, "message": ""}


def validate(picked: List[Player], rules: Dict[str, Any]) -> List[Dict[str, str]]:
    """Every rule a finished 11 breaks, in the order of the rules table."""
    out: List[Dict[str, str]] = []

    def bad(code: str, message: str) -> None:
        out.append({"code": code, "message": message})

    if len({p["id"] for p in picked}) != len(picked):
        bad("duplicate", "The same player is in your 11 twice.")
    unknown = [p for p in picked if not _known(p, rules)]
    for p in unknown:
        bad("unknown", f"{p['name']} has no {_missing(p, rules)} recorded yet, so pick someone else for now.")
    if len(picked) != SIZE:
        bad("size", f"Your team has {len(picked)} players and needs {SIZE}.")
    roles, sides, overseas, spent = _tally(picked)
    for r, rule in ROLES.items():
        if roles[r] < rule["min"]:
            bad("role_min", f"You have {roles[r]} {rule['many']} and need at least {rule['min']}.")
        elif roles[r] > rule["max"]:
            bad("role_max", f"You have {roles[r]} {rule['many']} and can have {rule['max']} at most.")
    if rules["side_max"]:
        for s, k in sides.items():
            if s and k > rules["side_max"]:
                bad("side_max", f"You have {k} players from {s} and can have {rules['side_max']} at most.")
    if rules["overseas_max"] is not None and overseas > rules["overseas_max"]:
        bad("overseas_max", f"You have {overseas} overseas players and can have {rules['overseas_max']} at most.")
    if rules["credits"] is not None and spent > rules["credits"] * 10:
        bad("credits", f"Your team costs {_credits(spent)} credits and you have {rules['credits']}.")
    return out
