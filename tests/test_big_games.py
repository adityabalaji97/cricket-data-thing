"""Which recent games the landing page leads with (services/big_games.py)."""
from datetime import date

from services.big_games import board_game, drama, pick, stature

TODAY = date(2026, 12, 28)


def _g(mid, t1, t2, ended, league=None, fmt="T20", said="won by 30 runs", **kw):
    return {"match_id": mid, "team1": t1, "team2": t2, "ended": ended, "league": league, "format": fmt, "result_text": said, **kw}


def test_sides_decide_not_the_competitions_name():
    assert stature("T20", "Blue Star", "Walton", None) == 0          # Bangladesh's D3 Trophy
    assert stature("ODI", "Kuwait", "Uganda", None) == 0             # filed under "ICC World Cup"
    assert stature("T20", "India", "Sri Lanka", None) > stature("T20", "Australia", "England", None) > stature("T20", "a", "b", "BBL")
    assert stature("T20", "a", "b", "IPL") > stature("T20", "Australia", "England", None)


def test_last_nights_india_game_leads_and_one_series_does_not_fill_the_list():
    games = [_g("d3", "Blue Star", "Walton", "2026-12-27"), _g("bbl", "Thunder", "Renegades", "2026-12-27", "BBL"),
             _g("t20", "India", "Sri Lanka", "2026-12-27"), _g("t20b", "Sri Lanka", "India", "2026-12-24"),
             _g("t20c", "India", "Sri Lanka", "2026-12-22"), _g("test", "New Zealand", "Australia", "2026-12-21", fmt="TEST")]
    ids = [g["match_id"] for g in pick(games, 4, TODAY)]
    assert ids[0] == "t20" and "d3" not in ids and {"bbl", "test"} <= set(ids)


def test_a_close_game_beats_a_dull_one_on_the_same_day():
    dull, close = _g("a", "Heat", "Stars", "2026-12-27", "BBL"), _g("z", "Sixers", "Hurricanes", "2026-12-27", "BBL", said="won by 2 wickets")
    assert pick([dull, close], 1, TODAY) == [close]
    assert drama(_g("x", "a", "b", "2026-12-27", said="won by an innings and 5 runs", fmt="TEST")) == 0
    assert drama(_g("x", "a", "b", "2026-12-27", said="won by 8 wickets")) == 0


def _event(**kw):
    return {"id": "1529240", "date": "2026-12-27T13:30:00Z", "location": "Pune", "class": {"internationalClassId": "3"},
            "fullStatus": {"type": {"state": "post"}, "summary": "India won by 17 runs", "dayNumber": 1},
            "competitors": [{"displayName": "Sri Lanka", "score": "242 (19.4/20 ov, target 260)", "winner": False},
                            {"displayName": "India", "score": "259/6", "winner": True}], **kw}


def test_a_scoreboard_result_reads_as_ours_with_the_side_batting_first_first():
    g = board_game(_event(), "Sri Lanka tour of India 2026/27")
    assert (g["team1"], g["team1_score"], g["team2"], g["team2_score"], g["winner"]) == ("India", "259/6", "Sri Lanka", "242 (19.4)", "India")
    assert (g["date"], g["format"], g["loaded"], g["result_text"]) == ("2026-12-27", "T20", False, "India won by 17 runs")
    test = _event(**{"class": {"internationalClassId": "1"}})
    test["competitors"][0]["score"], test["competitors"][1]["score"] = "247 & 83/2 (22 ov)", "267"
    assert board_game(test, "x")["team1_score"] == "247 & 83/2 (22)"


def test_womens_domestic_and_unfinished_games_are_left_out():
    assert board_game(_event(**{"class": {"internationalClassId": "10"}}), "India Women tour") is None
    assert board_game(_event(**{"class": {"internationalClassId": "0"}}), "Vijay Hazare Trophy") is None
    assert board_game(_event(**{"class": {"internationalClassId": "0"}}), "Big Bash League")["league"] == "BBL"
    live = _event()
    live["fullStatus"]["type"]["state"] = "in"
    assert board_game(live, "x") is None
