"""batting_position as a dimension filter ('batting_position:lte:2' = the openers), Dec 2026."""
import pytest

from services import query_dimensions as qd


def test_batting_position_parses_as_a_filter():
    assert qd.parse_filters(["batting_position:lte:2"], qd.FILTER_NAMES) == [("batting_position", "lte", ["2"])]
    assert qd.parse_filters(["batting_position:in:1|2"], qd.FILTER_NAMES) == [("batting_position", "in", ["1", "2"])]


def test_batting_position_is_not_a_group_by_dimension():
    # It groups through the query builder's own bat_pos join; a dimension entry would change that path.
    assert "batting_position" not in qd.DIMENSION_NAMES
    assert "batting_position" not in qd.dimensions("dd.competition")


def test_batting_position_filter_sql_reads_the_bat_pos_rank():
    params = {}
    sql = qd.filter_sql([("batting_position", "lte", ["2"])], {**qd.dimensions("x"), **qd.FILTER_ONLY}, params)
    assert sql == ["bp.pos <= :dimf_0"] and params == {"dimf_0": 2}


def test_batting_position_takes_numbers():
    with pytest.raises(qd.DimensionFilterError):
        qd.filter_sql([("batting_position", "eq", ["opener"])], qd.FILTER_ONLY, {})
