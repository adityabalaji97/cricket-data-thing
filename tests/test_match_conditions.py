"""Home/away, SENA and a Test's new and old ball: the query dimensions and how a question reaches them."""
import pytest

from services import nl2query
from services import nonstriker_outs as N
from services import query_dimensions as QD


@pytest.mark.parametrize("group_by,filters,view,side", [
    (["home_away"], {"batters": ["Virat Kohli"]}, None, "bat"),
    (["home_away"], {"bowlers": ["Jasprit Bumrah"]}, None, "bowl"),
    (["bowler"], {}, None, "bowl"),
    (["batter"], {"bowlers": ["Jasprit Bumrah"]}, None, "bat"),   # batters v Bumrah
    (["home_away"], {"batting_teams": ["India"]}, None, "bat"),
    (["home_away"], {"bowling_teams": ["India"]}, None, "bowl"),
    (["home_away"], {"teams": ["India"]}, None, "teams"),
    (["home_away"], {}, "bowling", "bowl"),
    (["home_away"], {}, None, "bat"),
])
def test_home_is_the_measured_sides(group_by, filters, view, side):
    assert QD.measured_side(group_by, filters, view) == side


def test_side_dimensions_follow_the_side():
    bat, bowl = QD.side_dimensions("bat")["home_away"].expr, QD.side_dimensions("bowl")["home_away"].expr
    assert "WHEN dd.team_bat = dd.country THEN 'home'" in bat and "WHEN dd.team_bowl = dd.country THEN 'home'" in bowl
    assert "'neutral'" in bat and "dd.competition = 'T20I'" in bat and "Stadium Australia" in QD.side_dimensions("bat", legacy=True)["in_sena"].expr
    assert "dd.team_bowl IN ('South Africa'" in QD.side_dimensions("bat")["against_sena"].expr


def test_run_outs_at_the_other_end_count_under_match_conditions_only():
    from services.metrics import sql_defs as D

    def on(filters):
        return N.applies(["batter"], D.BATTER, ball_filters={}, dimension_filters=filters, partnership=False, cumulative=False)

    assert on([("home_away", "eq", ["home"]), ("test_phase", "eq", ["new_ball"])])
    assert not on([("batter_ball_number", "lte", ["10"])])


def _run(question, page="TEST", filters=None, group_by=("batter",), **extra):
    checked = nl2query.validate_filters({"filters": filters or {}, "group_by": list(group_by), **extra}, question)
    return nl2query._post_process_result(question, checked, page_format=page)


@pytest.mark.parametrize("question,want", [
    ("Kohli at home", ["home_away:eq:home"]),
    ("Kohli away from home", ["home_away:eq:away"]),
    ("Pant overseas", ["home_away:eq:away"]),
    ("Pujara in SENA countries", ["in_sena:eq:in SENA"]),
    ("Pujara outside SENA", ["in_sena:eq:outside SENA"]),
    ("Ashwin against SENA", ["against_sena:eq:v SENA"]),
    ("Bumrah with the second new ball", ["test_phase:eq:second_new_ball"]),
    ("Ashwin with the old ball at home", ["home_away:eq:home", "test_phase:eq:old_ball"]),
    ("Broad away swing", None),
    ("Kohli by year", None),
])
def test_conditions_in_a_question_become_filters(question, want):
    assert _run(question)["filters"].get("dimension_filters") == want


@pytest.mark.parametrize("question,split", [("Kohli home v away", "home_away"), ("Bumrah new ball v old ball", "phase"),
                                            ("Pujara SENA v non-SENA", "in_sena")])
def test_comparisons_split_instead(question, split):
    got = _run(question)
    assert split in got["group_by"] and "dimension_filters" not in got["filters"]


def test_the_models_own_keys_work_for_a_follow_up_and_new_ball_drops_its_overs():
    got = _run("only since 2024", filters={"in_sena": "in", "home_away": None})
    assert got["filters"]["dimension_filters"] == ["in_sena:eq:in SENA"]
    got = _run("Starc with the new ball", filters={"over_min": 0, "over_max": 19})
    assert "over_max" not in got["filters"] and got["filters"]["dimension_filters"] == ["test_phase:eq:new_ball"]


def test_sena_is_not_spelled_out_as_teams_and_applied_conditions_are_not_reported_missing():
    got = _run("India batters against SENA", filters={"batting_teams": ["India"], "bowling_teams": ["England", "Australia"]},
               not_applied=["against SENA", "who bat left"])
    assert got["filters"]["batting_teams"] == ["India"] and "bowling_teams" not in got["filters"]
    assert got["warnings"] == ["Couldn't apply: who bat left"]


def test_a_franchise_is_at_home_too_but_not_in_a_league_at_shared_grounds():
    got = _run("Mumbai Indians at home", page="T20", filters={"batting_teams": ["Mumbai Indians"], "leagues": ["IPL"]})
    assert got["filters"]["dimension_filters"] == ["home_away:eq:home"] and got["warnings"] == []
    got = _run("Dhaka at home in the BPL", page="T20", filters={"leagues": ["BPL"]})
    assert "dimension_filters" not in got["filters"] and "shared grounds" in got["warnings"][0]
    # "overseas batters" are players, not a place
    assert "dimension_filters" not in _run("overseas batters in the IPL", page="T20")["filters"]


def test_home_side_sql_and_renamed_sides():
    sql = QD.home_side_join("dd.p_match", "m.competition")
    assert "'Men''s Hundred'" in sql and "('IPL', 2020)" in sql and "hs.id = dd.p_match" in sql
    assert "WHEN 'Kings XI Punjab' THEN 'Punjab Kings'" in QD.side_dimensions("bat", legacy=True)["home_away"].expr
    ctes, joins = QD.build_ctes(["home_side"], "FROM x", False)
    assert ctes == [] and joins == []  # its join needs no scope: the callers add it


def test_the_second_new_ball_means_tests_and_odis_have_no_old_ball_filter():
    assert _run("best bowlers with the second new ball", page="T20")["format"] == "TEST"
    assert "dimension_filters" not in _run("Starc with the new ball", page="ODI")["filters"]


def test_the_format_is_not_reported_as_missing_when_it_was_applied():
    got = _run("Kohli home v away in Tests", page="T20", not_applied=["in Tests"])
    assert got["format"] == "TEST" and got["warnings"] == []
    assert _run("Kohli in Tests on grassy pitches", not_applied=["on grassy pitches"])["warnings"] == ["Couldn't apply: on grassy pitches"]


@pytest.mark.parametrize("question,want", [
    ("Pujara batting in tests in Australia by line and length", ["country:eq:Australia"]),
    ("Kohli in the UAE", ["country:eq:United Arab Emirates"]),
    ("Root in Asia", ["country:in:India|Pakistan|Sri Lanka|Bangladesh|United Arab Emirates"]),
    ("Bumrah in Australia and England", ["country:in:Australia|England"]),
    ("Ashwin outside India", ["country:ne:India"]),
    ("Kohli away in England", ["home_away:eq:away", "country:eq:England"]),
    ("Kohli in India v Australia tests", None),
    ("Kohli against Australia", None),
    ("best batters in India's wins", None),
])
def test_a_country_is_where_it_was_played(question, want):
    assert _run(question)["filters"].get("dimension_filters") == want


def test_in_a_country_is_not_away_nor_the_opponent_nor_missing():
    got = _run("Pujara in Australia", filters={"batters": ["Cheteshwar Pujara"], "home_away": "away", "bowling_teams": ["Australia"]},
               not_applied=["in Australia"])
    assert got["filters"]["dimension_filters"] == ["country:eq:Australia"] and "bowling_teams" not in got["filters"] and got["warnings"] == []
    got = _run("Pujara against Australia in India", filters={"bowling_teams": ["Australia"]})
    assert got["filters"]["bowling_teams"] == ["Australia"] and got["filters"]["dimension_filters"] == ["country:eq:India"]
    # the model's own key, for words the pattern doesn't know
    assert _run("Pujara down under", filters={"country": ["Australia"]})["filters"]["dimension_filters"] == ["country:eq:Australia"]


def test_two_countries_set_against_each_other_are_a_split_too():
    got = _run("Kohli in Australia v in England")
    assert "country" in got["group_by"] and got["filters"]["dimension_filters"] == ["country:in:Australia|England"]


def test_country_works_on_every_table():
    new, old = QD.side_dimensions("bat")["country"].expr, QD.side_dimensions("bat", legacy=True)["country"].expr
    assert "dd.country" in new and "'SMAT' THEN 'India'" in new
    assert "= 2009 THEN 'South Africa' ELSE 'India'" in old and "dd." not in old
    assert QD.parse_filters(["country:in:England|Australia"], QD.FILTER_NAMES) == [("country", "in", ["England", "Australia"])]
