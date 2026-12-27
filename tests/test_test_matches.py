"""Test matches (services/test_matches.py): results, draws, declarations, follow-ons, targets."""
import pytest

from services.match_results import parse_result
from services.test_matches import (declared_from_cricsheet, followed_on, fourth_innings_target, innings_declared,
                                   margin, result_text)


def inns(*scores):
    return [{"team": t, "runs": r, "wickets": w} for t, r, w in scores]


# Real matches.
HEADINGLEY_2019 = inns(("Australia", 179, 10), ("England", 67, 10), ("Australia", 246, 10), ("England", 362, 9))
KOLKATA_2001 = inns(("Australia", 445, 10), ("India", 171, 10), ("India", 657, 7), ("Australia", 212, 10))
ADELAIDE_2020 = inns(("India", 244, 10), ("Australia", 191, 10), ("India", 36, 9), ("Australia", 93, 2))
PERTH_2024 = inns(("India", 150, 10), ("Australia", 104, 10), ("India", 487, 6), ("Australia", 238, 10))
NAGPUR_2023 = inns(("Australia", 177, 10), ("India", 400, 10), ("Australia", 91, 10))


@pytest.mark.parametrize("winner,innings,expected", [
    ("England", HEADINGLEY_2019, "England won by 1 wicket"),
    ("India", KOLKATA_2001, "India won by 171 runs"),
    ("Australia", ADELAIDE_2020, "Australia won by 8 wickets"),
    ("India", PERTH_2024, "India won by 295 runs"),
    ("India", NAGPUR_2023, "India won by an innings and 132 runs"),
])
def test_results_read_as_they_did(winner, innings, expected):
    assert result_text(winner, None, innings) == expected


def test_a_follow_on_side_that_wins_wins_by_runs():
    assert followed_on([i["team"] for i in KOLKATA_2001])
    assert not followed_on([i["team"] for i in PERTH_2024])
    assert not followed_on(["India", "Australia"])


def test_no_winner_is_a_draw_only_once_recorded():
    two = inns(("India", 300, 10), ("Australia", 120, 3))
    assert result_text(None, {"result": "draw"}, two) == "Match drawn"
    assert result_text(None, {"declared": [1]}, two) == "In progress"
    assert result_text(None, None, two) == "In progress"


def test_a_margin_the_scores_cannot_show_is_left_out():
    assert margin("India", inns(("India", 100, 10), ("Australia", 200, 5))) is None
    assert result_text("India", None, inns(("India", 100, 10), ("Australia", 200, 5))) == "India won"


def test_declared():
    assert innings_declared(3, 6, False, None)
    assert not innings_declared(3, 9, False, None)       # Adelaide 2020: all out for 36 with a man hurt
    assert innings_declared(1, 9, False, [1])            # Cricsheet knows
    assert not innings_declared(3, 6, False, [])
    assert not innings_declared(4, 6, True, None)        # the last innings just ended


def test_target():
    assert fourth_innings_target(HEADINGLEY_2019) == 359
    assert fourth_innings_target(KOLKATA_2001) == 384
    assert fourth_innings_target(NAGPUR_2023) is None


def test_cricsheet_declarations_skip_an_innings_nobody_batted_in():
    match = {"innings": [{"overs": [1], "declared": True}, {"forfeited": True}, {"overs": [1], "declared": True}, {"overs": [1]}]}
    assert declared_from_cricsheet(match) == [1, 2]


def test_espn_draw_and_unfinished():
    page = lambda s: {"header": {"competitions": [{"status": {"summary": s}, "competitors": []}]}}  # noqa: E731
    assert parse_result(page("Match drawn"), "India", "Australia")["result"] == "draw"
    assert parse_result(page("Day 3: Stumps - India lead by 120 runs"), "India", "Australia") is None


def test_the_loader_works_out_who_was_out():
    import pandas as pd

    from scripts.load_delivery_details_full import striker_out

    df = pd.DataFrame([
        # out, p_out, p_bat, dismissal, the feed's bat_out -> right answer
        (True, 7, 7, "caught", False),               # the feed's mistake
        (True, 8, 7, "run out", False),              # the non-striker
        (True, 7, 7, "run out", False),
        (True, 9, 7, "caught", False),               # a wrong id: only the striker can be caught
        (True, None, 7, "retired not out (hurt)", False),
        (False, None, 7, None, True),                # not a wicket: left as the feed has it
    ], columns=["out", "p_out", "p_bat", "dismissal", "bat_out"])
    assert list(striker_out(df)) == [True, False, True, True, False, True]


def test_a_card_shows_a_sides_innings_together():
    from services.test_matches import side_line
    assert side_line([{"runs": 395, "wickets": 10}, {"runs": 231, "wickets": 4, "declared": True}]) == "395 & 231/4d"


def test_the_scorecard_keeps_each_sides_best_of_the_match():
    from services.match_scorecard import _best_per_side
    cards = [{"kind": "top_bat", "team": "India", "label": "120"}, {"kind": "top_bowl", "team": "Australia", "label": "4/80"},
             {"kind": "top_bat", "team": "Australia", "label": "61"}, {"kind": "top_bowl", "team": "India", "label": "5/30"},
             {"kind": "top_bat", "team": "India", "label": "161*"}, {"kind": "top_bowl", "team": "Australia", "label": "4/62"}]
    assert [c["label"] for c in _best_per_side(cards)] == ["161*", "5/30", "61", "4/62"]


def test_the_query_builder_knows_a_tests_shape():
    from services.query_builder_v2 import chase_innings, get_grouping_columns_map

    assert (chase_innings("TEST"), chase_innings("T20"), chase_innings(None)) == ("4", "2", "2")
    assert chase_innings("ALL", "bs") == "(CASE WHEN bs.format = 'TEST' THEN 4 ELSE 2 END)"
    assert "'powerplay'" in get_grouping_columns_map("ALL")["phase"] and "'new_ball'" in get_grouping_columns_map("ALL")["phase"]
    test, t20 = get_grouping_columns_map("TEST"), get_grouping_columns_map("T20")
    assert "'second_new_ball'" in test["phase"] and "death" not in test["phase"]
    assert "'death'" in t20["phase"] and "inns = 4" in test["chase_outcome"] and "inns = 2" in t20["chase_outcome"]


class _Session:
    """Records what format_tables runs."""
    def __init__(self):
        self.info, self.ran = {}, []

    def execute(self, statement, *_):
        self.ran.append(str(statement))

    def rollback(self):
        self.ran.append("ROLLBACK")


def test_only_a_test_request_reads_the_test_tables():
    from database import format_tables

    for fmt in ("T20", "ODI", None):
        db = _Session()
        with format_tables(db, fmt):
            assert not db.info
        assert db.ran == []
    db = _Session()
    with format_tables(db, "TEST"):
        assert db.info["format_path"] == "tests, public"
    assert db.ran == ["SET LOCAL search_path TO tests, public", "SET LOCAL search_path TO DEFAULT"] and not db.info
    db = _Session()
    with pytest.raises(ValueError):
        with format_tables(db, "TEST"):
            raise ValueError
    assert db.ran[-1] == "ROLLBACK" and not db.info


def test_every_format_reads_all_the_tables():
    from database import format_tables

    db = _Session()
    with format_tables(db, "ALL"):
        pass
    assert db.ran[0] == "SET LOCAL search_path TO every_format, public"


@pytest.mark.parametrize("question,expected", [
    ("kohli by format", "ALL"), ("kohli average across formats", "ALL"), ("bumrah in t20s v tests", "ALL"),
    ("kohli in tests", "TEST"), ("kohli in odis", "ODI"), ("kohli since 2023", None)])
def test_a_question_that_compares_formats_gets_them_all(question, expected):
    from services.nl2query import _question_format

    assert _question_format(question, {}) == expected


def test_the_second_new_ball_gets_old():
    """Overs 101-160 play like the old ball, not the new one (the feed doesn't say when a new ball is taken)."""
    from services.analytics_common import phase_case_sql

    import sqlite3
    sql = phase_case_sql("TEST", "male", over_column="o")
    run = lambda o: sqlite3.connect(":memory:").execute(f"SELECT {sql} FROM (SELECT {o} AS o)").fetchone()[0]  # noqa: E731
    assert [run(o) for o in (0, 19, 20, 79, 80, 99, 100, 159, 160, 179, 180)] == [
        "new_ball", "new_ball", "middle", "middle", "death", "death", "middle", "middle", "death", "death", "middle"]


def test_a_caller_that_names_no_format_never_gets_tests(monkeypatch):
    import services.query_builder_v2 as qb
    import services.query_cache as qc

    keys = []
    monkeypatch.setattr(qc, "cached_run", lambda db, key, run, later=None: (keys.append(key), run())[1])
    monkeypatch.setattr(qb, "_run_deliveries_query_uncached", lambda db, **k: db.info.get("format_path"))
    assert qb.run_deliveries_query(_Session(), batters=["X"]) is None
    assert qb.run_deliveries_query(_Session(), batters=["X"], fmt="ALL") == "every_format, public"
    assert qb.run_deliveries_query(_Session(), batters=["X"], fmt="TEST") == "tests, public"
    assert keys[0] != keys[1] and "tests_in_all" not in keys[0] and "tests_in_all" not in keys[2]
