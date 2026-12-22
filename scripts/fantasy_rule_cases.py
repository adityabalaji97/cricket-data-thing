#!/usr/bin/env python3
"""Write the squad rules' shared cases (src/utils/__tests__/fantasy_rule_cases.json): part-built and finished squads
with services/fantasy_rules' answers, so the browser's copy (src/utils/fantasyRules.js) is checked against the server's
on the same inputs. Players are made up and the draw is seeded, so re-running changes nothing unless a rule changed.
tests/test_fantasy_rules.py checks the server's answers themselves.

    python scripts/fantasy_rule_cases.py
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.fantasy_rules import ROLES, SIZE, can_add, finish_cost, rules_for, validate  # noqa: E402

OUT = ROOT / "src/utils/__tests__/fantasy_rule_cases.json"
GAMES = {  # label: (game, overseas cap, sides, players a side)
    "year": ("year", None, ["India", "Australia", "England", "South Africa", "Pakistan"], 12),
    "tournament": ("tournament", 4, ["Mumbai", "Chennai", "Delhi", "Punjab"], 14),
    "match": ("match", 4, ["Mumbai", "Chennai"], 14),
    "match, no overseas rule": ("match", None, ["India", "Australia"], 14),
    "draft": ("draft", 4, ["Durban", "Paarl", "Joburg"], 13),
}


def make_pool(rng, sides, per_side):
    pool = []
    for side in sides:
        for _ in range(per_side):
            role = rng.choices(list(ROLES), weights=[2, 5, 3, 5])[0]
            pool.append({"id": len(pool) + 1, "name": f"Player {len(pool) + 1}", "role": role,
                         "price": round(5 + 0.5 * int(15 * rng.random() ** 2.2), 1), "side": side,
                         "overseas": rng.random() < 0.4})
    # One player the data doesn't fully know, of each kind.
    pool.append({"id": 901, "name": "No Role", "role": None, "price": 5, "side": sides[0], "overseas": False})
    pool.append({"id": 902, "name": "No Side", "role": "BAT", "price": 5, "side": None, "overseas": False})
    pool.append({"id": 903, "name": "No Price", "role": "BOWL", "price": None, "side": sides[0], "overseas": False})
    return pool


def part_squad(rng, pool, rules, n):
    """n picks, each allowed by the rules; dear players are preferred, which is what runs a squad into trouble."""
    picked = []
    order = sorted(pool, key=lambda p: -(p["price"] or 0) * rng.random() ** 0.35)
    for p in order:
        if len(picked) == n:
            break
        if can_add(p, picked, pool, rules)["ok"]:
            picked.append(p)
    return picked


def build():
    rng = random.Random(20270101)
    pools, cases = [], []
    for label, (game, overseas, sides, per_side) in GAMES.items():
        rules = rules_for(game, overseas)
        for _ in range(3):
            pool = make_pool(rng, sides, per_side)
            pools.append(pool)
            for n in range(0, SIZE + 1):
                picked = part_squad(rng, pool, rules, n)
                case = {"label": f"{label}, {len(picked)} picked", "game": game, "overseas_max": overseas, "pool": len(pools) - 1,
                        "picked": [p["id"] for p in picked], "finish": finish_cost(picked, pool, rules),
                        "add": {str(p["id"]): (lambda a: [a["code"], a["message"]])(can_add(p, picked, pool, rules)) for p in pool}}
                cases.append(case)
            dearest = sorted(pool, key=lambda p: -(p["price"] or 0))[:SIZE]
            for i in range(7):  # any 10-12 players at all: what someone calling the API directly might send
                picked = dearest if i == 6 else rng.sample(pool, rng.choice([10, 11, 11, 11, 12]))
                if i < 6 and rng.random() < 0.2:
                    picked[1] = picked[0]
                cases.append({"label": f"{label}, any {len(picked)}", "game": game, "overseas_max": overseas,
                              "pool": len(pools) - 1, "picked": [p["id"] for p in picked],
                              "validate": [[v["code"], v["message"]] for v in validate(picked, rules)]})
    return {"pools": pools, "cases": cases}


if __name__ == "__main__":
    data = build()
    OUT.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    codes = {}
    for c in data["cases"]:
        for code, _ in [*c.get("add", {}).values(), *c.get("validate", [])]:
            codes[code or "ok"] = codes.get(code or "ok", 0) + 1
    print(f"{len(data['cases'])} cases, {OUT.stat().st_size:,} bytes -> {OUT.relative_to(ROOT)}\n{codes}")
