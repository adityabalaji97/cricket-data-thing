"""The state-of-the-game dimensions, and fielding."""
import pytest

from services import fielding
from services import nl2query
from services import query_dimensions as QD
from services.query_builder_v2 import ADVANCED_COLUMNS, GROUP_BY_COLUMNS


def test_every_state_dimension_is_offered_and_has_a_pre_2015_twin():
    new, old = QD.dimensions("dd.competition"), QD.legacy_dimensions("m.competition")
    for name in QD.MATCH_DIMENSIONS:
        assert name in GROUP_BY_COLUMNS and name in new and name in old
        assert "dd." not in old[name].expr
    # The state of the game isn't on the old table; a tournament, a rating and a home are.
    assert set(QD.STATE_FROM_2015) <= ADVANCED_COLUMNS
    assert not {"series", "opponent_strength", "home_away", "in_sena"} & ADVANCED_COLUMNS


def test_the_ball_itself_is_taken_off_the_running_totals():
    dims = QD.state_dimensions()
    assert "- dd.inns_runs + COALESCE(dd.score, 0)" in dims["required_rate"].expr
    assert "- COALESCE(dd.score, 0)" in dims["lead"].expr and "dd.inns_wkts - (CASE" in dims["wickets_down"].expr


def test_joins_only_when_needed():
    assert QD.context_joins([], "m.competition") == []
    joins = " ".join(QD.context_joins(["match", "test_days", "home_side"], "m.competition"))
    assert "matches mx" in joins and "td ON" in joins and "hs ON" in joins
    legacy = " ".join(QD.context_joins(["match", "test_days", "home_side"], "m.competition", legacy=True))
    assert "mx" not in legacy and "td ON" not in legacy and "hs.id = d.match_id" in legacy


def _dims(question, page, filters=None):
    got = nl2query._post_process_result(question, nl2query.validate_filters({"filters": filters or {}, "group_by": ["batter"]}, question), page_format=page)
    return got.get("format"), got["filters"].get("dimension_filters")


@pytest.mark.parametrize("question,page,filters,fmt,want", [
    ("best bowlers in pink ball tests", "T20", None, "TEST", ["ball_colour:eq:pink ball"]),
    ("Root on day 5", "T20", None, "TEST", ["test_day:eq:5"]),
    ("Pujara on the fourth day of Tests", "TEST", None, "TEST", ["test_day:eq:4"]),
    ("Smith in the Ashes", "ALL", None, "TEST", ["series:eq:The Ashes"]),
    ("Kohli in T20 world cups", "T20", {"series": "World Cup"}, "T20", ["series:eq:T20 World Cup"]),
    ("Kohli in run chases needing 12 an over", "T20", {"required_rate": "12+"}, None, ["required_rate:eq:12+"]),
    ("Kohli needing 12 an over", "TEST", {"required_rate": "12+"}, None, None),   # no target rate in a Test
    ("Dhoni in ODIs when 4 down", "ODI", {"wickets_down_bucket": "4-5"}, "ODI", ["wickets_down_bucket:eq:4-5"]),
    ("best batters in day/night ODIs", "ODI", None, "ODI", None),
])
def test_questions_reach_the_new_filters(question, page, filters, fmt, want):
    assert _dims(question, page, filters) == (fmt, want)


def test_catch_bands_are_measured_from_the_bat():
    assert "dd.wagon_y <= 164" in fielding.BAND_SQL and "<= 75" in fielding.BAND_SQL and "< 110" in fielding.BAND_SQL
    assert [k for k, _ in fielding.BANDS] == ["behind", "infield", "deep"]
