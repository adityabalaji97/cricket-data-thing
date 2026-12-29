"""Two players side by side (services/compare_page.py), without a database."""
import pytest

from services import compare_page as cp


def row(b, r, w, im=0.0, **more):
    return {"b": b, "seen": b, "r": r, "w": w, "dots": 0, "bounds": 0, "sixes": 0, "ctl": 0, "ctln": 0, "mb": b, "sd": 1.5, "im": im, "raa": 0.0, "waa": 0.0, "wpa": 0.0, "sdi": 2.0, "sda": 1.5, "sdw": 0.01, **more}


def person(pid, other, **more):
    f = cp.figures(row(**{"b": 1000, "r": 1500, "w": 40, "im": 80.0, **more}))
    return {"pids": [pid], "all": f, "e": cp.luck(f), "_other": other}


def test_a_bowlers_economy_is_over_fair_balls_and_impact_over_all_but_wides():
    f = cp.figures(row(100, 120, 5, im=40.0, mb=112, seen=102))  # ten wides and two no-balls
    assert f["im"] == 39.22 and f["ec"] == 7.2


def test_run_outs_count_in_an_average():
    assert cp.figures(row(100, 120, 5), outs=6)["av"] == 20.0


def test_shared_opponents_count_the_same_for_both():
    # X faced much of the easy bowler and a little of the hard one; Y the other way round. Against each they did alike.
    x, y = {}, {}
    for k in range(1, 6):
        x[k], y[k] = row(100 if k < 3 else 10, 200 if k < 3 else 5, 1), row(10 if k < 3 else 100, 20 if k < 3 else 50, 1)
    out = _shared("ODI", x, y)
    assert out["n"] == 5 and out["balls"] == 50 and out["a"]["v"] == out["b"]["v"]


def _shared(fmt, x, y):
    old = cp.names_of
    cp.names_of = lambda db, ids: {i: f"P{i}" for i in ids}
    try:
        return cp.shared(None, fmt, "bat", person(1, x), person(2, y))
    finally:
        cp.names_of = old


def test_luck_uses_the_players_own_spread_not_one_opponents():
    x = {k: row(50, 60, 1, sdi=9.0 if k == 1 else 2.0) for k in range(1, 7)}
    y = {k: row(50, 60, 1) for k in range(1, 7)}
    out = _shared("T20", x, y)
    assert out["a"]["e"] == out["b"]["e"] == pytest.approx(196 * 2.0 * (6 * 50) ** 0.5 / 300, abs=0.01)


def test_too_few_shared_opponents():
    assert _shared("T20", {1: row(50, 60, 1)}, {1: row(50, 60, 1)}) is None


def test_places_with_and_without_him_in_the_pool():
    pool = [{"pid": i, "im": float(i)} for i in range(1, 31)]
    inside = {**person(30, {}), "e": {k: 0 for k in ("im", "raa", "waa", "wpa", "sr", "ec", "av", "bw", "dot", "bd", "fs")}}
    inside["all"] = {**inside["all"], "im": 30.0}
    assert cp.ranks(pool, inside, "bat")["im"] == [1, 30, 1, 1]
    out = {**inside, "pids": [99], "all": {**inside["all"], "im": 0.5}}
    assert cp.ranks(pool, out, "bat")["im"] == [31, 31, 31, 31]


def test_impact_a_match_counts_a_match_once():
    bat = [{"m": 1, "im": 10.0}, {"m": 2, "im": -4.0}]
    ball = [{"m": 1, "im": -6.0}, {"m": 3, "im": 3.0}]  # what the batters gained: the bowler's with the sign turned
    b, w, both, n = cp.a_match(bat, ball)
    assert n == 3 and b[0] == 2.0 and w[0] == 1.0 and both[0] == 3.0 and both[1] > 0


@pytest.mark.parametrize("counts,role", [([(200, 3000), (90, 2500)], "bowl"), ([(5000, 300), (4000, 900)], "bat"), ([(5000, 300), (90, 2500)], "bat")])
def test_two_bowlers_open_on_bowling(counts, role):
    assert cp.role_of(counts) == role
