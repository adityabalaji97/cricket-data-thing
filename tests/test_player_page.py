"""The player page's rules (services/player_page.py)."""
from services import player_page as pp
from services.compare_page import scope_of


def me(phase=None, side=None):
    return {"phase": phase or {}, "side": side or {}}


def test_a_strength_is_only_said_when_far_beyond_luck():
    big = {"b": 510, "im": 63.4, "sdi": 2.5, "sd": 1.7, "w": 38}
    out = pp.says(me({"death": big, "middle": {**big, "b": 354, "im": 20.0}}), {"death": 6.5, "middle": 4.9}, "T20", "bowl")
    assert out == {"best": ["death", 63.4, 6.5], "weakest": None}
    assert pp.says(me({"death": {**big, "b": 100}}), {"death": 6.5}, "T20", "bowl")["best"] is None       # too few balls


def test_an_averages_luck_is_a_share_of_itself():
    side = {"pace bowler": {"b": 5000, "av": 53.0, "w": 66, "sd": 0.9}}
    assert pp.says(me(side=side), {"pace bowler": 31.6}, "TEST", "bat")["best"][0] == "pace bowler"
    # A bowler's 23 against a usual 32 off 45 wickets could be luck; low is good for him either way.
    lyon = {"LHB": {"b": 2400, "av": 23.3, "w": 45, "sd": 0.9}}
    assert pp.says(me(side=lyon), {"LHB": 32.4}, "TEST", "bowl") == {"best": None, "weakest": None}
    assert pp.says(me(side={"LHB": {**lyon["LHB"], "w": 90}}), {"LHB": 32.4}, "TEST", "bowl")["best"][0] == "LHB"


def test_ranked_only_on_as_many_balls_as_the_pool():
    assert not pp.ranked({"all": {"b": 303, "w": 11}}, "T20", 1079)
    assert pp.ranked({"all": {"b": 985, "w": 54}}, "T20", 814)
    assert not pp.ranked({"all": {"b": 900, "w": 6}}, "TEST", 600)


def test_too_few_balls_widens_the_games_then_the_years(monkeypatch):
    seen = []

    def balls(db, fmt, w, pids):
        seen.append(w)
        return {"bat": 10 if len(seen) < 3 else 500, "bowl": 0}
    monkeypatch.setattr(pp, "balls_of", balls)
    monkeypatch.setattr(pp, "scope_of", lambda fmt, scope, since, end=None: (scope, since))
    assert pp.settle(None, "ODI", [1], "strong", 2023)[:2] == ("strong", 2015)
    assert seen == [("strong", 2023), ("all", 2023), ("strong", 2015)]
    seen.clear()
    assert pp.settle(None, "T20", [1], "strong", "2025-03-01", "2025-06-30")[:2] == ("all", "2025-03-01")  # chosen dates are kept


def test_scope_takes_a_year_or_dates():
    assert scope_of("T20", "all", 2024).params["start"] == "2024-01-01"
    w = scope_of("T20", "all", "2025-03-01", "2025-06-30")
    assert (w.params["start"], w.params["end"]) == ("2025-03-01", "2025-06-30") and "match_date <= :end" in w.sql


def test_closest_on_the_opening_picture():
    rows = [{"pid": i, "n": f"P{i}", "sr": 100 + i, "av": 30} for i in range(30)]
    got = pp.nearest({"pids": [5], "all": {"sr": 105, "av": 30}}, rows, ("sr", "av"))
    assert {g["name"] for g in got} == {"P4", "P6", "P3", "P7"}
    assert pp.nearest({"pids": [5], "all": {"sr": 105, "av": None}}, rows, ("sr", "av")) == []


def test_the_headline_claims_no_more_than_the_numbers():
    def say(fmt, role, on=True, **a):
        p = {"all": {"b": 1000, "r": 1500, "w": 50, **a}, "e": {"wpa": 1.4}, "rank": {k: [142, 150, 104, 150] for k in ("wpa", "sr", "ec", "av")}}
        return pp.headline(p, fmt, role, on)
    assert say("T20", "bat", wpa=-1.6) == "Costs wins: 142nd of 150 batters"
    assert say("T20", "bowl", wpa=-0.7) == "Close to even: 142nd of 150 bowlers"      # luck could explain it
    assert say("T20", "bat", on=False, wpa=0.8, b=303) == "+0.8 wins from 303 balls"
    assert say("ODI", "bat", sr=111.3) == "Strikes at 111: 142nd of 150 batters"
    assert say("ODI", "bowl", ec=5.84) == "Goes at 5.8 an over: 142nd of 150 bowlers"
    assert say("TEST", "bat", av=52.84) == "Averages 52.8: 142nd of 150 batters"
    assert say("TEST", "bat", on=False, av=20.0, r=60, b=140) == "60 runs off 140 balls"
    assert [pp.ordinal(n) for n in (1, 2, 3, 11, 112, 23)] == ["1st", "2nd", "3rd", "11th", "112th", "23rd"]


def test_the_line_under_the_name():
    kohli = {"side": "India", "bat_hand": "RHB", "batting_position": 1, "bowling_style": None}
    assert pp.who(kohli, "bat") == "India, opener"
    assert pp.who({**kohli, "bat_hand": "LHB", "batting_position": 2}, "bat") == "India, left-hand opener"
    assert pp.who({**kohli, "batting_position": 4}, "bat") == "India, usually bats at 4"
    assert pp.who({**kohli, "bowling_style": "leg-spin"}, "bowl") == "India, leg-spin"
    assert pp.who({}, "bat") == ""
