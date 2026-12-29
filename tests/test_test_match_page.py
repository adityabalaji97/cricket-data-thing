"""A Test's page (services/test_match_page.py), without a database."""
import pytest

from services import test_match_page as tm


def ball(inns, over, n, bat, bowl, r=0, how=None, out=None, bye=0, wide=0, nb=0, day=1, s=1, team="A", **more):
    return {"inns": inns, "over": over, "ball": n, "day": day, "session": s, "team_bat": team, "team_bowl": "B" if team == "A" else "A", "p_bat": bat, "p_bowl": bowl, "p_out": out or bat, "bat": bat, "bowl": bowl, "out_name": out or bat,
            "r": r, "t": r + bye + wide + nb, "wide": wide, "noball": nb, "bye": bye, "legbye": 0, "out": bool(how), "how": how or "", "outcome": {4: "four", 6: "six"}.get(r, "run"), "bowl_kind": "pace bowler", "bat_hand": "RHB", "line": "ON_THE_STUMPS", "length": "FULL", "wagon_zone": 3, "daynight": "day match", **more}


def test_an_innings_as_a_scorecard_has_it():
    over = [ball(1, 0, i, "Opener", "Quick") for i in range(1, 7)]
    more = [ball(1, 1, 1, "Opener", "Slow", 4), ball(1, 1, 2, "Opener", "Slow", 5), ball(1, 1, 3, "Opener", "Slow", how="caught"), ball(1, 1, 4, "Three", "Slow", wide=1), ball(1, 1, 5, "Three", "Slow", bye=2), ball(1, 1, 6, "Three", "Slow", how="run out", out="Two")]
    i = tm.innings_of(over + more, {(1, "Opener"): "Keeper"})
    assert (i["runs"], i["wickets"], i["extras"]) == (12, 2, {"b": 2, "lb": 0, "w": 1, "nb": 0, "pen": 0, "all": 3})
    one, three, two = i["batting"]
    assert (one["r"], one["b"], one["f"]) == (9, 9, 1) and one["out"] == {"kind": "c", "helper": "Keeper", "bowler": "Slow"}  # five all run is no boundary
    assert two["n"] == "Two" and two["out"]["kind"] == "run out" and two["out"]["bowler"] is None and three["b"] == 2  # a wide isn't faced
    quick, slow = i["bowling"]
    assert (quick["m"], quick["o"]) == (1, "1") and (slow["r"], slow["w"], slow["m"]) == (10, 1, 0)  # byes and the run-out aren't his


@pytest.mark.parametrize("how,helper,kind", [("caught", "Bowler", "c&b"), ("caught", "Slip", "c"), ("leg before wicket", None, "lbw"), ("bowled", None, "b"), ("run out", "Cover", "run out")])
def test_dismissals(how, helper, kind):
    assert tm.written(how, "Bowler", helper)["kind"] == kind


def test_a_session_with_both_sides_batting_is_two_halves():
    balls = [ball(1, 0, 1, "Tail", "X", how="bowled"), ball(1, 0, 2, "Tail2", "X", 2), ball(2, 0, 1, "Opener", "Y", 4, team="B")]
    (s,) = tm.sessions_of(balls, lambda n, who: 10, "B")
    assert [(p["team"], p["r"], p["w"], p["worth"]) for p in s["parts"]] == [("A", 2, 1, -8), ("B", 4, 0, 4)] and (s["from"], s["to"]) == (0, 2) and s["balls"] == "w24"


def test_a_match_still_being_played():
    innings = [{"team": "A", "against": "B", "runs": 300, "wickets": 10, "batting": []}, {"team": "B", "against": "A", "runs": 250, "wickets": 10, "batting": []}, {"team": "A", "against": "B", "runs": 100, "wickets": 10, "batting": []},
               {"team": "B", "against": "A", "runs": 60, "wickets": 3, "batting": [{"n": "In", "out": None}, {"n": "Gone", "out": {}}]}]
    st = tm.state_of(innings, [{"day": 4, "s": 2}], 151)
    assert st["need"] == 91 and st["lead"] == -90 and st["day"] == 4 and tm.state_of(innings[:1], [], None)["first"]


def test_small_groups_of_tracked_balls_are_left_out():
    five = [ball(1, 0, i, "Few", "X", 1) for i in range(1, 6)]
    six = [ball(1, 1, i, "Enough", "X", 1) for i in range(1, 7)]
    sp = tm.splits_of(five + six)
    assert sp["Few"]["bat"]["zones"] == [] and sp["Few"]["bat"]["cells"] == [] and sp["Few"]["bat"]["kind"] == {"pace": [5, 5, 0]}
    assert sp["Enough"]["bat"]["cells"] == [["ON_THE_STUMPS", "FULL", 6, 6, 0]] and sp["X"]["bowl"]["zones"] == [[3, 11, 11]]


def test_penalty_runs_are_nobodys():
    x = ball(1, 0, 1, "In", "X", 1)
    x["t"] += 5
    i = tm.innings_of([x], {})
    assert i["runs"] == 6 and i["extras"]["pen"] == 5 and i["extras"]["all"] == 5 and i["bowling"][0]["r"] == 1


def test_retired_hurt_until_they_bat_again():
    hurt = ball(1, 0, 1, "In", "X", how="retired not out (hurt)")
    assert tm.innings_of([hurt], {})["batting"][0]["hurt"] and tm.innings_of([hurt], {})["wickets"] == 0
    assert "hurt" not in tm.innings_of([hurt, ball(1, 1, 1, "In", "X", 1)], {})["batting"][0]
