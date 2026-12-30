"""What a T20's or an ODI's page may say and add up (services/match_words.py, services/match_page.py). The cases are real matches."""
import pytest

from services import match_page as mp
from services.match_words import one_name, settle, target_words, words


def say(fmt, first, chase, winner=None, outcome=None, comp=None, running=(0, 0)):
    m = {"format": fmt, "winner": winner, "outcome": outcome or {}, "competition": comp}
    a = dict(zip(("runs", "wickets", "balls"), first), team="A", running=running[0])
    b = dict(zip(("runs", "wickets", "balls", "target", "allowed"), chase), team="B", running=running[1])
    settle(m, a, b)
    out = words(m, a, b)
    return out["result"], target_words(out["target"], comp is not None and "undred" in comp), out["note"]


@pytest.mark.parametrize("case, expected", [
    (("T20", (191, 8, 120), (161, 7, 120, "192", 120), "A"), ("A won by 30 runs", "Target 192", None)),
    # rain: the target on the chase's last ball
    (("T20", (153, 8, 120), (134, 4, 87, "131.0", 96), "B"), ("B won by 6 wickets (DLS)", "Target 131 from 16 overs (revised)", "with 9 balls to spare")),
    (("ODI", (348, 6, 300), (162, 8, 186, "262.0", 186), "A"), ("A won by 99 runs (DLS)", "Target 262 from 31 overs (revised)", None)),
    # a shorter match, and the Hundred
    (("ODI", (231, 8, 240), (235, 9, 239, "232", 240), "B"), ("B won by 1 wicket", "Target 232 from 40 overs", "with 1 ball to spare")),
    (("T20", (158, 8, 100), (162, 5, 98, "159", 100), "B", None, "Men's Hundred"), ("B won by 5 wickets", "Target 159", "with 2 balls to spare")),
    # rain stopped the chase: the feed's last target is the par (England v Australia, Sep 2024)
    (("ODI", (309, 10, 296), (165, 2, 124, "117", 125), "B"), ("B won by 49 runs (DLS)", None, None)),
    # full length, no rain: the target proves five runs are missing (South Africa v Bangladesh, 2022)
    (("T20", (200, 5, 120), (101, 10, 99, "206", 120), "A"), ("A won by 104 runs", "Target 206", None)),
    # an older rain game: nobody kept the target
    (("T20", (103, 6, 96), (108, 5, 81, None, None), "B", {"by": {"wickets": 5}, "method": "D/L"}), ("B won by 5 wickets (DLS)", None, None)),
    (("T20", (186, 4, 120), (186, 8, 120, "187", 120), None, {"result": "tie", "eliminator": "A"}), ("Match tied, A won the Super Over", "Target 187", None)),
    (("T20", (160, 10, 118), (75, 4, 54, "76", 54), None, {"result": "tie", "method": "D/L"}), ("Match tied (DLS)", "Target 76 from 9 overs (revised)", None)),
    (("T20", (180, 3, 120), (22, 3, 19, "181", 120), None, {"result": "no result"}), ("No result", None, None)),
    # nobody recorded the result
    (("T20", (179, 5, 120), (179, 9, 120, "180", 120)), ("Scores level", "Target 180", None)),
    (("T20", (150, 5, 120), (120, 10, 100, "151", 120)), ("A won by 30 runs", "Target 151", None)),
    (("T20", (150, 5, 120), (90, 3, 60, "151", 120), "A"), ("A won", "Target 151", None)),
])
def test_result_lines(case, expected):
    assert say(*case) == expected


def test_a_stored_margin_wins():
    assert say("T20", (237, 3, 120), (116, 2, 75, "139", 75), "A", {"by": {"runs": 22}, "method": "D/L"})[0] == "A won by 22 runs (DLS)"


def test_the_scores_say_who_won_when_the_name_cannot():
    assert one_name("Sri Lanka Army Sports Club", ["Sri Lanka Navy Sports Club", "Ragama"], ["x", "Ragama Cricket Club"]) is None
    assert say("T20", (119, 9, 120), (123, 5, 74, "120", 120), None)[0] == "B won by 5 wickets"
    assert say("T20", (167, 5, 120), (129, 9, 120, "168", 120), "B")[0] == "Result unclear"


def ball(inns, over, n, bat, bowl, r=0, out=False, wide=0, wpa=0.0, before=0.5):
    return {"inns": inns, "over": over, "ball": n, "at": n, "bat": bat, "bowl": bowl, "team_bat": "AB"[inns - 1], "team_bowl": "BA"[inns - 1], "r": r, "t": r + wide, "wide": wide, "noball": 0, "bye": 0, "legbye": 0,
            "out": out, "out_name": bat, "how": "bowled" if out else "", "wpa": wpa, "wp_before": before, "wp_after": before + wpa, "impact": 0}


def test_runs_above_the_match_add_up_to_nothing():
    balls = [ball(1, 0, i, "x" if i % 2 else "y", "p", r=i % 5, out=i == 6) for i in range(1, 7)] + [ball(2, 0, i, "p", "x", r=i % 3, out=i == 2) for i in range(1, 7)]
    got = mp.above_match(balls, True)
    price = got.pop("")[0]
    assert 0 < price <= 30
    assert abs(sum(v[0] for v in got.values())) < 1e-6 and abs(sum(v[1] for v in got.values())) < 1e-6


def test_a_swing_is_named_after_who_gained_and_a_wide_is_the_bowlers():
    balls = [ball(1, 0, 1, "x", "p", r=6, wpa=0.1), ball(1, 0, 2, "x", "p", wide=1, wpa=0.02, before=0.6), ball(1, 1, 1, "y", "q", out=True, wpa=-0.2, before=0.62)]
    line = mp.chance(balls, "A", False)
    assert [(s["who"], s["own"]) for s in line["swings"]] == [("q", -0.2), ("x", 0.1)]


def test_phases_shrink_with_the_innings():
    assert mp.phases_for(120, False) == [["Powerplay", 1, 36], ["Middle", 37, 90], ["Last 5", 91, 120]]
    assert mp.phases_for(300, False)[2] == ["Last 10", 241, 300]
    assert mp.phases_for(96, False) == [["Powerplay", 1, 30], ["Middle", 31, 72], ["Last 4", 73, 96]]
    assert mp.phases_for(90, True)[2] == ["Last 15", 76, 90]


def test_sides_by_the_name_their_balls_use():
    sides = ["Kolkata Knight Riders", "Royal Challengers Bangalore"]
    assert one_name("Royal Challengers Bengaluru", sides, ["Royal Challengers Bengaluru", "Kolkata Knight Riders"]) == sides[1]
    assert one_name("Chittagong Vikings", ["Chattogram Challengers", "Rangpur Rangers"], ["Chattogram Challengers", "Rangpur Rangers"]) is None
