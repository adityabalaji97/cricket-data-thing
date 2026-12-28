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


def _asked(question, page="TEST", filters=None, group_by=("batter",)):
    got = nl2query._post_process_result(question, nl2query.validate_filters({"filters": filters or {}, "group_by": list(group_by)}, question), page_format=page)
    return got["group_by"], got["filters"].get("dismissal"), got["filters"].get("dimension_filters")


@pytest.mark.parametrize("question,filters,group_by,dims", [
    ("where does Kohli get caught?", {"batters": ["Virat Kohli"]}, ["wagon_x", "wagon_y"], None),
    ("catch map for Anderson in England", {"bowlers": ["James Anderson"]}, ["wagon_x", "wagon_y"], ["country:eq:England"]),
    ("Root's catches off spin", {"fielders": ["Joe Root"], "bowl_kind": ["spin bowler"]}, ["wagon_x", "wagon_y"], ["fielder:in:Joe Root"]),
    ("who takes the most catches off Ashwin", {"bowlers": ["Ravichandran Ashwin"]}, ["fielder"], None),
    ("most catches in Tests by year", {}, ["fielder"], None),
])
def test_questions_about_catches(question, filters, group_by, dims):
    assert _asked(question, filters=filters) == (group_by, ["caught"], dims)


def test_other_questions_keep_their_shape():
    assert _asked("Kohli dismissals by type", filters={"batters": ["Virat Kohli"]}, group_by=("dismissal",)) == (["dismissal"], None, None)
    # One map across formats: a format split would make it a table.
    assert _asked("where is Kohli caught", page="ALL", filters={"batters": ["Virat Kohli"]})[0] == ["wagon_x", "wagon_y"]


def test_a_keeper_is_one_by_stumpings_or_by_catches_a_match():
    assert fielding._kept(5, 10, 100) and fielding._kept(1, 153, 57) and not fielding._kept(0, 226, 129)


def test_cricsheet_wickets_go_by_who_was_out():
    from scripts.load_cricsheet import CricsheetMatch, wicket_rows
    ball = lambda out, kind, *f, bowler="B": {"batter": out, "bowler": bowler, "runs": {"total": 0, "batter": 0},  # noqa: E731
                                              "wickets": [{"player_out": out, "kind": kind, "fielders": [{"name": n} for n in f]}]}
    m = CricsheetMatch("1", {"info": {"players": {"X": ["A", "C", "D"], "Y": ["B", "F", "G"]}, "registry": {"people": {k: k for k in "ABCDFGS"}}},
                             "innings": [{"team": "X", "overs": [{"over": 0, "deliveries": [
                                 ball("A", "caught", "F"), ball("C", "caught and bowled"), ball("D", "run out", "G", "S")]}]}]})
    rows = wicket_rows(m, lambda n: n, {k: [i] for i, k in enumerate("ABCDFGS", 1)})
    assert [(r["out_pid"], r["n"], r["kind"], r["player"], r["substitute"]) for r in rows] == [
        (1, 1, "caught", "F", False), (3, 1, "caught", "B", False), (4, 1, "run out", "G", False), (4, 2, "run out", "S", True)]


def test_fielders_are_named_by_id_not_by_a_name_two_players_share():
    from scripts import load_cricsheet as lc

    info = {"dates": ["2024-01-01"], "teams": ["X", "Y"], "players": {"X": ["Rashid Khan"], "Y": ["Out"]},
            "registry": {"people": {"Rashid Khan": "afg", "Out": "o"}}}
    wicket = {"batter": "Out", "bowler": "Rashid Khan", "wickets": [{"kind": "caught", "player_out": "Out", "fielders": [{"name": "Rashid Khan"}]}]}
    match = lc.CricsheetMatch("1", {"info": info, "innings": [{"team": "Y", "overs": [{"over": 0, "deliveries": [wicket]}]}]})
    written = []

    class Rows(list):
        fetchall = lambda self: self  # noqa: E731

    class Db:
        def execute(self, sql, params=None):
            q = str(sql)
            if "INSERT" in q:
                written.append((q.split()[2], params["player"]))
            if "player_identity" in q:
                return Rows([(1, 900, "Rashid Khan"), (2, 90, "Out")])
            return Rows([("1",)] if "FROM matches" in q else [])

    lc.write_fielding(Db(), [match], lambda n: f"{n} (Nepal)", {"afg": [1], "o": [2]})
    assert written == [("wicket_fielders", ["Rashid Khan"]), ("match_fielding", ["Rashid Khan", "Out"])]
