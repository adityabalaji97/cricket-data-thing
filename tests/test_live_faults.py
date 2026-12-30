"""Four faults seen on the live site, December 2026."""
import inspect

import pytest

from services import query_dimensions as qd


def _sql(name, op, value):
    params = {}
    return qd.filter_sql([(name, op, [value])], qd.state_dimensions(), params)[0], params


def test_a_required_rate_compares_numbers_not_words():
    # "gte:8" used to compare labels in alphabetical order: 'under 4' came back and '10-11.9' and '12+' didn't.
    sql, params = _sql("required_rate", "gte", "8")
    assert "'under 4'" not in sql and sql.endswith(">= :dimf_0") and params == {"dimf_0": 8}
    sql, params = _sql("required_rate", "eq", "12+")
    assert "'under 4'" in sql and params == {"dimf_0": "12+"}


def test_more_or_less_than_words_is_refused():
    with pytest.raises(qd.DimensionFilterError):
        _sql("ball_colour", "gt", "red ball")
    with pytest.raises(qd.DimensionFilterError):
        _sql("required_rate", "gte", "lots")


def test_similar_venues_binds_its_leagues():
    from services.venue_similarity import _build_delivery_details_filters

    where, params = _build_delivery_details_filters(None, None, ["IPL"], None, None)
    assert ":leagues" in where and "IPL" in params["leagues"]


def test_ratings_are_one_format_and_a_league_is_only_its_sides():
    from routers.teams import get_teams_elo_history, get_teams_elo_rankings
    from services.competition_aliases import variants_for
    from services.elo import get_teams_elo_history_service

    assert inspect.signature(get_teams_elo_history_service).parameters["fmt"].default == "T20"
    assert get_teams_elo_history.__name__ and inspect.getsource(get_teams_elo_history_service).count("m.format = :fmt") == 2
    assert {"IPL", "Indian Premier League"} <= set(variants_for("IPL"))
    assert "include_international = not league" in inspect.getsource(get_teams_elo_rankings)
