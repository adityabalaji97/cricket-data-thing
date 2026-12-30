"""A Test day by day (services/test_days.py): scores, whose score is used, and what a day is usually like. No database."""
from types import SimpleNamespace

import pytest

from services import fixture_scraper as fx
from services import test_days as td


def event(description="Stumps", day=1, state="in", kind="1"):
    side = lambda i, name, score: {"id": i, "displayName": name, "score": score, "homeAway": "home" if i == "3" else "away", "isNational": True}  # noqa: E731
    return {"id": "1525672", "class": {"internationalClassId": kind}, "eventType": "Test", "date": "2026-12-26T08:00Z",
            "location": "SuperSport Park, Centurion", "competitors": [side("3", "South Africa", "247"), side("1", "England", "8/0 (4 ov)")],
            "fullStatus": {"type": {"state": state, "description": description}, "dayNumber": day, "battingTeamId": 1, "summary": "England trail by 239 runs"}}


def test_a_test_fixture_carries_its_score_and_day():
    f = fx._extract_fixture(event())
    assert (f["team1_score"], f["team2_score"], f["day"], f["stumps"], f["batting"]) == ("247", "8/0 (4 ov)", 1, True, "England")
    assert not fx._extract_fixture(event("Lunch"))["stumps"]
    assert "team1_score" not in fx._extract_fixture(event("Scheduled", 0, "pre"))


def test_espn_scores_are_read():
    assert td.parse_score("363 & 273 (88.1 ov, target 351)") == [
        {"runs": 363, "wickets": 10, "declared": False}, {"runs": 273, "wickets": 10, "declared": False}]
    assert td.parse_score("384 & 329/8d")[1] == {"runs": 329, "wickets": 8, "declared": True}
    assert td.parse_score("") == [] and td.runs_of(None) == 0


@pytest.mark.parametrize("day,runs,source", [
    (1, 255, "hindsight"),  # the whole day is in our data
    (1, 200, "espn"),       # we hold only part of the day
    (0, 300, "espn"),       # we don't know which day ours runs to
])
def test_our_score_comes_first_when_it_is_complete(monkeypatch, day, runs, source):
    monkeypatch.setattr(td, "our_scores", lambda db, m: {"day": day, "runs": runs, "scores": {"South Africa": "247", "England": "8/0 (4 ov)"}})
    assert td.with_our_scores(None, [fx._extract_fixture(event())])[0]["score_source"] == source


def test_the_same_runs_keep_the_declaration():
    assert td.agreed("379 & 307/6 (135.1 ov)", "379 & 307/6d (135.1 ov)") == "379 & 307/6d (135.1 ov)"
    assert td.agreed("379 & 310/6", "379 & 307/6d") == "379 & 310/6"


def test_during_play_and_on_an_error_the_score_is_espns(monkeypatch):
    db = SimpleNamespace(rollback=lambda: None)
    monkeypatch.setattr(td, "our_scores", lambda db, m: 1 / 0)
    assert td.with_our_scores(db, [fx._extract_fixture(event())])[0]["team1_score"] == "247"
    assert td.with_our_scores(db, [fx._extract_fixture(event("Live"))])[0]["score_source"] == "espn"


def part(match, day, inns, team, runs, wickets, total, down, winner="A", ended=None):
    return SimpleNamespace(p_match=match, day=day, inns=inns, team=team, ground="G", country="India", year=2020, balls=540, runs=runs,
                           wickets=wickets, pace=wickets, spin=0, total=total, down=down, winner=winner, ended=ended)


def test_the_book_has_each_day_and_the_position_at_its_close():
    rows = td.book_rows([part("m", 1, 1, "A", 240, 10, 240, 10), part("m", 1, 2, "B", 20, 1, 20, 1), part("m", 2, 2, "B", 80, 9, 100, 10)])
    first, last = (dict(zip(td.COLS, r)) for r in rows)
    assert (first["runs"], first["wickets"], first["innings"], first["lead"], first["down"], first["result"]) == (260, 11, 2, -220, 1, "lost")
    assert last["result"] is None  # the match ended that day: no close to compare
    unfinished = td.book_rows([part("m", 1, 1, "A", 240, 3, 240, 3, None), part("m", 2, 1, "A", 100, 7, 340, 10, None)])
    assert dict(zip(td.COLS, unfinished[0]))["result"] is None


def book(n, ground="G", day=2, **kw):
    base = {"country": "India", "year": 2022, "runs": 250, "wickets": 8, "balls": 540, "pace": 2, "spin": 6,
            "innings": 2, "lead": -230, "down": 0, "result": "lost"}
    return [{**base, "match": f"{ground}{i}", "ground": ground, "day": d, **kw} for i in range(n) for d in (day - 1, day)]


def fixture(**kw):
    return {"venue": "G, Nagpur", "team1": "South Africa", "team2": "England", "is_live": True, "day": 1, "stumps": True, "batting": "England",
            "team1_score": "247", "team2_score": "8/0 (4 ov)", **kw}


def test_the_day_ahead():
    assert td.day_ahead({"is_live": False}) == 1
    assert td.day_ahead(fixture()) == 2 and td.day_ahead(fixture(stumps=False)) == 1
    assert td.day_ahead(fixture(day=5)) is None


def test_the_ground_speaks_when_it_has_enough_tests_else_the_country():
    here = td.expect(book(6), fixture(), ["G"])
    assert here["line"] == "Day 2 here: 250 runs and 8 wickets on average" and here["extra"] == "Spin takes 75% of the wickets"
    assert td.expect(book(2) + book(8, "H"), fixture(), ["G"])["line"].startswith("Day 2 in India: ")
    assert td.expect(book(8, "H"), fixture(), ["G"]) is None  # never seen this ground: no country to use


def test_a_position_needs_enough_matches_like_it():
    assert [c["id"] for c in td.expect(book(12), fixture(), ["G"])["cards"]] == ["test-day", "test-position"]
    assert "England are 239 behind with 10 wickets left: 0 of 12 sides won" in td.expect(book(12), fixture(), ["G"])["cards"][1]["title"]
    assert len(td.expect(book(6), fixture(), ["G"])["cards"]) == 1
    assert len(td.expect(book(12), fixture(stumps=False, day=2), ["G"])["cards"]) == 1  # play is on: the position is moving
    assert td.position(fixture(team2_score="150")) is None  # between innings


def test_last_nights_close_from_the_match_notes():
    notes = [{"dayNumber": d, "text": t, "type": "matchnote"} for d, t in (
        ("1", "End Of Day: Australia - 81/3 in 29.0 overs (SPD Smith 14, C Green 4)"),
        ("2", "Innings Break: Australia - 228/10 in 75.4 overs (JR Hazlewood 3)"), ("2", "End Of Day: New Zealand - 109/3 in 45.0 overs"),
        ("3", "Tea: New Zealand - 300/6 in 110.0 overs"), ("3", "End Of Day: New Zealand - 346/7 in 136.0 overs"),
        ("4", "Innings Break: New Zealand - 374/10 in 145.2 overs"), ("4", "End Of Day: Australia - 233/4 in 78.0 overs"))]
    sides = ("Australia", "New Zealand")
    assert td.close_of(notes, 1, sides) == {"innings": 1, "down": 3, "team": "Australia", "lead": 81}
    assert td.close_of(notes, 3, sides) == {"innings": 2, "down": 7, "team": "New Zealand", "lead": 118}
    assert td.close_of(notes, 4, sides) == {"innings": 3, "down": 4, "team": "Australia", "lead": 87}
    assert td.close_of(notes, 5, sides) is None                                  # no close that day
    ended = notes[:2] + [{"dayNumber": "2", "text": "End Of Day: Australia - 228/10 in 75.4 overs"}]
    assert td.close_of(ended, 2, sides) is None                                  # stumps between innings
