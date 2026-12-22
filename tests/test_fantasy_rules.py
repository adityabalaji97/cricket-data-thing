"""The fantasy squad rules (services/fantasy_rules.py). The browser's copy is checked on the same cases by
src/utils/__tests__/fantasyRules.test.js."""
import json
import random
from itertools import combinations
from pathlib import Path

import pytest

from scripts.fantasy_rule_cases import OUT, build, make_pool
from services.fantasy_rules import ROLES, SIZE, can_add, finish_cost, rules_for, validate

GAMES = [("year", None), ("tournament", 4), ("match", 4), ("match", None), ("draft", 4)]


def test_shared_cases_are_current():
    """The file the browser is tested on is what the server says today."""
    assert json.loads(OUT.read_text()) == json.loads(json.dumps(build())), "run scripts/fantasy_rule_cases.py"


def test_shared_cases_cover_every_answer():
    cases = json.loads(OUT.read_text())["cases"]
    added = {a[0] for c in cases for a in c.get("add", {}).values()}
    broken = {v[0] for c in cases for v in c.get("validate", [])}
    assert added >= {None, "already", "unknown", "full", "role_max", "role_min", "side_max", "overseas_max", "price", "credits"}
    assert broken >= {"duplicate", "unknown", "size", "role_min", "role_max", "side_max", "overseas_max", "credits"}


def _brute(picked, pool, rules):
    """The cheapest legal finish by trying every one."""
    have = {p["id"] for p in picked}
    priced = rules["credits"] is not None  # a draft has no prices, so a player without one is fine there
    rest = [p for p in pool if p["id"] not in have and p["role"] and p["side"] and (p["price"] or not priced)]
    free = {**rules, "credits": None}
    costs = [sum(p["price"] or 0 for p in more) for more in combinations(rest, SIZE - len(picked)) if not validate(picked + list(more), free)]
    return round(min(costs), 1) if costs else None


@pytest.mark.parametrize("game,overseas", GAMES)
def test_finish_cost_is_exact(game, overseas):
    """Small pools, tight caps, every finish tried: the search must find the same cheapest one (or none)."""
    rng = random.Random(f"{game}{overseas}")
    seen = {"some": 0, "none": 0, "caps mattered": 0}
    for _ in range(25):
        rules = {**rules_for(game, overseas), "side_max": rng.choice([4, 5, 6])}
        if overseas is not None:
            rules["overseas_max"] = rng.choice([2, 3, 4])
        pool = make_pool(rng, ["A", "B", "C"][: rng.choice([2, 3])], 8)
        picked = []
        for p in rng.sample(pool, len(pool)):
            if len(picked) < 6 and not {v["code"] for v in validate(picked + [p], {**rules, "credits": None})} & {
                    "unknown", "role_max", "side_max", "overseas_max"}:
                picked.append(p)
        want = _brute(picked, pool, rules)
        assert finish_cost(picked, pool, rules) == want
        seen["none" if want is None else "some"] += 1
        loose = finish_cost(picked, pool, {**rules, "side_max": 11, "overseas_max": None})
        seen["caps mattered"] += loose != want
    assert seen["some"] and seen["caps mattered"], seen


@pytest.mark.parametrize("game,overseas", GAMES)
def test_the_picker_never_leads_to_a_dead_end(game, overseas):
    """Tap allowed players at random, dearest favoured, until 11: every squad must finish, legally."""
    rng = random.Random(f"dead end {game}{overseas}")
    rules = rules_for(game, overseas)
    for _ in range(20):
        pool = make_pool(rng, ["A", "B", "C", "D"][: 2 if game == "match" else 4], 13)
        if finish_cost([], pool, rules) is None or finish_cost([], pool, rules) > (rules["credits"] or 999):
            continue
        picked = []
        while len(picked) < SIZE:
            ok = [p for p in pool if can_add(p, picked, pool, rules)["ok"]]
            assert ok, (len(picked), [p["role"] for p in picked])
            picked.append(max(ok, key=lambda p: (p["price"] or 0) * rng.random() ** 0.3))
        assert validate(picked, rules) == []


def _player(i, role="BAT", price=5.0, side="India", overseas=False, name=None):
    return {"id": i, "name": name or f"P{i}", "role": role, "price": price, "side": side, "overseas": overseas}


def test_limits_match_the_plan():
    assert {r: (v["min"], v["max"]) for r, v in ROLES.items()} == {"WK": (1, 4), "BAT": (3, 6), "AR": (1, 4), "BOWL": (3, 6)}
    assert SIZE == 11 and rules_for("year")["side_max"] == 5 and rules_for("year")["side"] == "country"
    assert rules_for("tournament", 4)["overseas_max"] == 4 and rules_for("match")["side_max"] == 7
    assert rules_for("draft")["credits"] is None and rules_for("tournament")["credits"] == 100


def test_country_limit_can_be_the_thing_that_strands_you():
    """Every bowler left is Indian and five Indians are the most: the role-and-credits check alone would allow this."""
    rules = rules_for("year")
    picked = [_player(i, side="India") for i in range(1, 3)] + [_player(3, "WK", side="England")]
    pool = picked + [_player(20 + i, "BOWL") for i in range(5)] + [_player(30 + i, "AR", side="England") for i in range(3)]
    pool += [_player(40 + i, side="Australia") for i in range(5)]
    another = _player(50, side="India", name="Third Indian")
    answer = can_add(another, picked, pool + [another], rules)
    assert not answer["ok"] and answer["code"] == "no_finish"


def test_messages_say_what_to_do():
    rules = rules_for("year")
    eleven = ([_player(1, "WK", 9)] + [_player(i, "BAT", 9, "England") for i in range(2, 6)]
              + [_player(6, "AR", 9)] + [_player(i, "BOWL", 9, "Australia") for i in range(7, 12)])
    assert validate(eleven, rules) == []
    assert can_add(_player(99, name="X"), eleven, eleven, rules)["message"] == "Your 11 is full, so drop a player before adding X."
    dear = _player(98, "AR", 12.5, name="Rashid Khan")
    assert can_add(dear, eleven[:10], eleven + [dear], rules)["message"] == (
        "Rashid Khan costs 2.5 more than you have left, so drop someone or pick a cheaper player.")
