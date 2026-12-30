"""What a grouped query is ranked by (services/query_rank.py)."""
import pytest

from services import query_rank as qr


def test_a_total_has_no_minimum_and_a_rate_has():
    assert not qr.needs_floor("sixes", None, False)
    assert qr.needs_floor("strike_rate", None, False)
    assert not qr.needs_floor("strike_rate", 100, False)   # the query's own is kept
    assert not qr.needs_floor("strike_rate", None, True)   # named players are all shown


def test_the_minimum_grows_with_the_scope():
    career = [{"balls": 4000}] * 20
    season = [{"balls": 330}] * 20 + [{"balls": 3}] * 50
    innings = [{"balls": 66}] * 20
    assert qr.floor_of(career, ["batter"], "T20") == 400
    assert qr.floor_of(career, ["batter"], "TEST") == 1000
    assert qr.floor_of(season, ["batter"], "T20") == 60
    assert qr.floor_of(innings, ["match_id", "innings", "batter"], "T20") == 30
    assert qr.floor_of([], ["batter"], "T20") == 1


def test_ranked_puts_no_value_last_either_way():
    rows = [{"batter": "a", "average": None, "balls": 9}, {"batter": "b", "average": 20, "balls": 5}, {"batter": "c", "average": 40, "balls": 5}]
    assert [r["batter"] for r in qr.ranked(rows, "average", "desc")] == ["c", "b", "a"]
    assert [r["batter"] for r in qr.ranked(rows, "average", "asc")] == ["b", "c", "a"]


def test_an_average_needs_five_outs_but_not_within_a_match():
    rows = [{"balls": 400, "wickets": 2}, {"balls": 400, "wickets": 9}]
    assert len(qr.enough(rows, "average", 300, ["batter"])) == 1
    assert len(qr.enough(rows, "strike_rate", 300, ["batter"])) == 2


def test_impact_falls_back_to_balls_where_there_is_none():
    assert qr.order_sql("impact", "desc", 1, False) == "balls DESC"
    assert qr.order_sql("impact", "desc", -1, True).startswith("-1 * r_impact DESC NULLS LAST")


def test_two_halves_of_a_career_add_up():
    from services.query_builder_v2 import merge_grouped_results

    new = [{"batter": "V Kohli", "balls": 100, "innings_count": 5, "runs": 150, "wickets": 3, "highest": 113, "hundreds": 1, "fifties": 2, "five_fors": 0}]
    old = [{"batter": "V Kohli", "balls": 50, "innings_count": 3, "runs": 60, "wickets": 2, "highest": 99, "hundreds": 0, "fifties": 1, "five_fors": 0}]
    r = merge_grouped_results(new, old, ["batter"], {}, 150)[0]
    assert (r["highest"], r["hundreds"], r["fifties"], r["runs"]) == (113, 1, 3, 210)


def test_unknown_measure_is_refused():
    from services.query_builder_v2 import QueryValidationError, _run_deliveries_query_uncached

    with pytest.raises(QueryValidationError):
        _run_deliveries_query_uncached(None, group_by=["batter"], rank_by="swagger", fmt="T20")


def test_a_washout_is_nobodys_lowest_total():
    rows = [{"runs": 7, "wickets": 0, "balls": 9}, {"runs": 49, "wickets": 10, "balls": 58}, {"runs": 90, "wickets": 8, "balls": 120}]
    assert [r["runs"] for r in qr.finished(rows, "T20")] == [49, 90]
    assert [r["runs"] for r in qr.finished(rows, "TEST")] == [49]
    assert qr.finished_sql("TEST") == "(wickets >= 10)"


def test_a_ranking_against_one_named_player_has_a_floor():
    assert qr.named_kind(["batter"], [], ["Jasprit Bumrah"]) == "met"
    assert qr.named_kind(["batter"], ["Virat Kohli", "Rohit Sharma"], []) is True
    assert qr.named_kind(["batter", "bowler"], [], ["Jasprit Bumrah"]) is True
    assert qr.named_kind(["batter"], [], []) is False
    assert qr.needs_floor("impact_per_100", None, "met") == "met" and qr.needs_floor("strike_rate", None, False) is True
    rows = [{"balls": 90, "metric_balls": 90}] * 3 + [{"balls": 40, "metric_balls": 4}] * 5
    assert qr.floor_of(rows, ["batter"], "T20", "met", "impact_per_100") == 30
    assert len(qr.enough(rows, "impact_per_100", 30, ["batter"])) == 3       # Impact only counts balls that have it
    assert qr.floor_of([{"balls": 14}] * 3, ["batter"], "T20", "met") == 12 and qr.floor_of([{"balls": 5}], ["batter"], "T20", "met") == 1
