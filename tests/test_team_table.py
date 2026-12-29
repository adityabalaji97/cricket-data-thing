"""The sides of a competition (services/team_table.py), and one rating for a side that has changed its name. No database."""
from datetime import date, timedelta

import pytest

from elo_calculator import ELOCalculator
from services import team_table as tt
from services.team_names import one_name, other_names
from services.teams import get_all_team_name_variations

DAY = date.today() - timedelta(days=20)


def match(n, a, b, winner=None, outcome=None, e=(1500, 1500), day=DAY):
    return {"id": str(n), "date": day + timedelta(days=n), "team1": a, "team2": b, "winner": winner, "outcome": outcome or {}, "e1": e[0], "e2": e[1]}


@pytest.fixture
def table(monkeypatch):
    def make(rows, comp="Men's Hundred", worth=None):
        monkeypatch.setattr(tt, "_rows", lambda *a: rows)
        monkeypatch.setattr(tt, "_worth", lambda *a: worth or {})
        return tt.build(None, comp)
    return make


def test_a_renamed_side_is_one_side_under_its_latest_name(table):
    old, new = "Oval Invincibles (Men)", "MI London (Men)"
    d = table([match(1, old, "Trent Rockets (Men)", old, e=(1516, 1484), day=DAY - timedelta(days=360)), match(2, new, "Trent Rockets (Men)", new, e=(1530, 1470))])
    top = d["sides"][0]
    assert (len(d["sides"]), top["name"], top["team"], len(top["five"]), top["now"]) == (2, "MI London", new, 2, 1530)
    assert d["beat"][top["key"]]["Trent Rockets (Men)"][0] == 2


def test_a_rating_carries_over_a_change_of_name():
    c = ELOCalculator()
    c.update_ratings("Birmingham Bears", "Surrey", "Birmingham Bears")
    before, *_ = c.update_ratings("Warwickshire", "Kent", None)
    assert before == 1516


def test_names():
    assert one_name("Barbados Tridents") == one_name("Barbados Royals")
    assert set(other_names("St Lucia Stars")) == {"St Lucia Stars", "St Lucia Kings", "St Lucia Zouks"} and other_names("Kent") == ["Kent"]
    assert set(get_all_team_name_variations("Warwickshire")) == {"Warwickshire", "Birmingham Bears"}
    assert set(get_all_team_name_variations("Royal Challengers Bengaluru")) == {"Royal Challengers Bangalore", "Royal Challengers Bengaluru"}


def test_ties_super_overs_and_no_results(table):
    a, b = "Kent", "Essex"
    d = table([match(1, a, b, outcome={"result": "tie"}), match(2, a, b, outcome={"result": "tie", "eliminator": b}), match(3, a, b, outcome={"result": "no result"}), match(4, a, b, a)], "T20 Blast")
    kent = next(s for s in d["sides"] if s["name"] == a)
    assert [g[1] for g in kent["five"]] == ["T", "L", "N", "W"] and d["beat"][a][b] == [1, 1, 1]


def test_a_side_gone_from_the_latest_season_is_left_out(table):
    d = table([match(1, "Gone", "Kent", "Kent", day=DAY - timedelta(days=700)), match(2, "Essex", "Kent", "Kent")], "T20 Blast")
    assert {s["name"] for s in d["sides"]} == {"Kent", "Essex"}


def test_few_innings_are_not_placed(table):
    w = {"Kent": {"bat_v": 50.0, "bat_per": 9, "bat_n": 9, "bowl_v": 20.0, "bowl_per": 12, "bowl_n": 12}}
    kent = next(s for s in table([match(1, "Essex", "Kent", "Kent")], "T20 Blast", w)["sides"] if s["name"] == "Kent")
    assert kent["bat"] is None and kent["bowl"] == 1.67
