"""The question parser's name matching, few-shot examples and bowling-style codes (fixes from the Dec 2026 usage review)."""
from services import nl2query
from services.query_builder_v2 import build_where_clause


class _Result:
    def __init__(self, rows=None, scalar=None):
        self._rows = rows or []
        self._scalar = scalar

    def first(self):
        return self._rows[0] if self._rows else None

    def scalar(self):
        return self._scalar

    def mappings(self):
        return self

    def all(self):
        return self._rows


class FakeDB:
    """Alias map, ball data and good-feedback log rows, answered by the SQL's shape."""

    def __init__(self, alias=None, bat=(), bowl=(), balls=None, good=()):
        self.alias, self.bat, self.bowl, self.balls, self.good = alias or {}, set(bat), set(bowl), balls or {}, list(good)
        self.fail_on, self.rollbacks = None, 0

    def rollback(self):
        self.rollbacks += 1

    def execute(self, sql, params=None):
        q, params = str(sql), params or {}
        if self.fail_on and self.fail_on in q:
            raise RuntimeError("statement timeout")
        if "FROM player_alias_map" in q:
            hit = self.alias.get(params["k"])
            return _Result([(hit,)] if hit else [])
        if "COUNT(*)" in q:
            assert "LIMIT" not in q, "ball counts must not be capped"
            column = "bowl" if "WHERE bowl" in q else "bat"
            return _Result(scalar=self.balls.get((column, params["n"]), 0))
        if "FROM delivery_details WHERE bat" in q or "FROM delivery_details WHERE bowl" in q:
            pool = self.bowl if "WHERE bowl" in q else self.bat
            hit = next((n for n in params["names"] if n in pool), None)
            return _Result([(hit,)] if hit else [])
        if "FROM nl_query_log" in q:
            return _Result(self.good)
        raise AssertionError(f"unexpected SQL: {q[:80]}")


def _no_fuzzy(monkeypatch, results=()):
    import services.player_aliases as pa

    monkeypatch.setattr(pa, "search_players_with_aliases",
                        lambda name, db, limit=10: [{"display_name": r, "name": r} for r in results])


# ---- plausible matches


def test_plausible_match_accepts_spelling_slips():
    for asked, found in [("noor ahmda", "Noor Ahmad"), ("Cam Green", "Cameron Green"), ("Fin allen", "Finn Allen"),
                         ("Varun chakraborty", "Varun Chakaravarthy"), ("Vaibhav suryanvanshi", "Vaibhav Sooryavanshi"),
                         ("Gurjanpeet singh", "Gurjapneet Singh"), ("Raghuvanshi", "Angkrish Raghuvanshi"),
                         ("JJ Bumrah", "Jasprit Bumrah"), ("Mohd Nabi", "Mohammad Nabi"),
                         ("Sai Sudharsan", "B Sai Sudharsan"), ("Mahendra Singh Dhoni", "MS Dhoni")]:
        assert nl2query.plausible_player_match(asked, found), (asked, found)


def test_plausible_match_rejects_other_players():
    for asked, found in [("Sahil Parakh", "Sahil Lotra"), ("Luvnith Sisodiya", "Prem Sisodiya"),
                         ("Siddharth Joon", "S Siddharth"), ("Sarthak Ranjan", "Sai Sarthak"),
                         ("Rohit Sharma", "Mohit Sharma"), ("Mohammad Nabi", "Mohammad Naim"),
                         ("Rahul Chahar", "Deepak Chahar"), ("Tom Curran", "Sam Curran")]:
        assert not nl2query.plausible_player_match(asked, found), (asked, found)


# ---- resolution


def test_exact_name_in_the_ball_data_wins_over_the_fuzzy_search(monkeypatch):
    _no_fuzzy(monkeypatch, ["Sahil Lotra"])
    db = FakeDB(bat={"Sahil Parakh", "Vikalp Tiwari"})
    assert nl2query.resolve_player_names(["Sahil Parakh", "vikalp tiwari"], db) == ["Sahil Parakh", "Vikalp Tiwari"]


def test_alias_map_gives_the_canonical_name(monkeypatch):
    _no_fuzzy(monkeypatch)
    db = FakeDB(alias={"yv dhull": "Yash Dhull"})
    assert nl2query.resolve_player_names(["YV Dhull"], db) == ["Yash Dhull"]


def test_unmatched_name_stays_as_asked_and_is_reported(monkeypatch):
    _no_fuzzy(monkeypatch, ["Prem Sisodiya"])
    unmatched = []
    out = nl2query.resolve_player_names(["Luvnith Sisodiya"], FakeDB(), unmatched)
    assert out == ["Luvnith Sisodiya"] and unmatched == ["Luvnith Sisodiya"]


def test_plausible_fuzzy_match_is_used(monkeypatch):
    _no_fuzzy(monkeypatch, ["Noor Ahmad"])
    assert nl2query.resolve_player_names(["noor ahmda"], FakeDB()) == ["Noor Ahmad"]


# ---- a question that is only a name


def _parse(monkeypatch, question, db, llm_filters=None):
    nl2query._cache.clear()
    monkeypatch.setattr(nl2query, "get_few_shot_examples", lambda query, db, limit=5: [])
    monkeypatch.setattr(nl2query, "call_openai", lambda query, **kw: {
        "filters": {"query_mode": "delivery", **(llm_filters or {})}, "group_by": [], "confidence": "low"})
    return nl2query.parse_nl_query(question, db=db)


def test_bare_bowler_name_becomes_his_bowling_record(monkeypatch):
    _no_fuzzy(monkeypatch)
    db = FakeDB(alias={"jasprit bumrah": "Jasprit Bumrah"},
                balls={("bat", "Jasprit Bumrah"): 300, ("bowl", "Jasprit Bumrah"): 3000})
    result = _parse(monkeypatch, "Jasprit Bumrah", db)
    assert result["filters"]["bowlers"] == ["Jasprit Bumrah"] and result["group_by"] == ["bowler"]
    assert "batters" not in result["filters"]


def test_bare_surname_resolves_through_the_search(monkeypatch):
    _no_fuzzy(monkeypatch, ["Sunil Narine"])
    db = FakeDB(balls={("bat", "Sunil Narine"): 2000, ("bowl", "Sunil Narine"): 3000})
    result = _parse(monkeypatch, "Narine", db)
    assert result["filters"]["bowlers"] == ["Sunil Narine"]


def test_short_non_name_questions_are_left_alone(monkeypatch):
    _no_fuzzy(monkeypatch, ["Ishan Kishan"])
    for question in ("ipl 2026", "India", "t20 world cup final"):
        result = _parse(monkeypatch, question, FakeDB())
        assert not result["filters"].get("batters") and not result["filters"].get("bowlers"), question


def test_unknown_names_come_back_as_warnings(monkeypatch):
    _no_fuzzy(monkeypatch, ["Sahil Lotra"])
    db = FakeDB(bat={"Atharva Taide"})
    result = _parse(monkeypatch, "Atharva Taide vs Sahil Parakh against left arm orthodox", db,
                    {"batters": ["Atharva Taide", "Sahil Parakh"], "bowl_style": ["LO"]})
    assert result["filters"]["batters"] == ["Atharva Taide", "Sahil Parakh"]
    assert result["warnings"] == ["No player called Sahil Parakh in our data"]


# ---- few-shot examples


def _good(query_text, filters, group_by):
    return {"query_text": query_text, "parsed_filters": filters, "query_mode": "delivery", "group_by": group_by,
            "explanation": "", "confidence": "high", "created_at": None}


GOOD = [
    _good("batters to score 150+ runs and lose the game", {"min_runs": 150, "match_outcome": ["loss"]},
          ["match_id", "innings", "batter"]),
    _good("sanju samson t20I innings by year", {"leagues": ["T20I"], "players": ["Sanju Samson"]}, ["year"]),
    _good("noor ahmda bowling in the powerplay since 2025 by competition", {"players": ["Noor Ahmad"]}, ["competition"]),
]


def test_unrelated_examples_are_not_attached():
    db = FakeDB(good=GOOD)
    follow_up = "Ben Stokes, by phase. Follow-up, keeping everything above unless it says otherwise: Since 2016"
    assert nl2query.get_few_shot_examples(follow_up, db) == []
    assert nl2query.get_few_shot_examples("Atharva taide the batter", db) == []


def test_a_similar_example_is_still_attached():
    db = FakeDB(good=GOOD)
    examples = nl2query.get_few_shot_examples("Noor Ahmad bowling in the powerplay", db)
    assert [e["query_text"] for e in examples] == [GOOD[2]["query_text"]]


# ---- bowling-style codes on the ball data


def _where(bowl_style):
    _, params = build_where_clause(
        venue=None, start_date=None, end_date=None, leagues=[], teams=[], batting_teams=[], bowling_teams=[],
        players=[], batters=[], bowlers=[], bat_hand=None, bowl_style=bowl_style, bowl_kind=[], crease_combo=[],
        line=[], length=[], shot=[], control=None, wagon_zone=[], dismissal=[], innings=None, over_min=None,
        over_max=None, match_outcome=[], is_chase=None, chase_outcome=[], toss_decision=[],
        include_international=True, top_teams=None, group_by=["batter"], base_params={})
    return params


def test_legacy_style_codes_also_match_the_modern_ones():
    assert _where(["LO"])["bowl_style"] == ["LO", "SLA"]
    assert _where(["RO", "RL", "LC"])["bowl_style"] == sorted(["RO", "RL", "LC", "OB", "LB", "LWS"])


def test_other_style_codes_are_unchanged():
    assert _where(["RFM"])["bowl_style"] == ["RFM"]


def test_whole_word_hit_beats_a_near_one(monkeypatch):
    _no_fuzzy(monkeypatch, ["Narsingh Deonarine", "Shivnarine Chanderpaul", "Sunil Narine"])
    assert nl2query.resolve_player_names(["Narine"], FakeDB()) == ["Sunil Narine"]


def test_several_whole_word_hits_pick_the_player_with_most_balls(monkeypatch):
    _no_fuzzy(monkeypatch, ["Taruwar Kohli", "Virat Kohli"])
    db = FakeDB(balls={("bat", "Taruwar Kohli"): 400, ("bat", "Virat Kohli"): 9000, ("bowl", "Virat Kohli"): 50})
    assert nl2query.resolve_player_names(["kohli"], db) == ["Virat Kohli"]


def test_all_rounder_with_thousands_of_balls_each_way_goes_by_the_larger(monkeypatch):
    _no_fuzzy(monkeypatch)
    db = FakeDB(alias={"hardik pandya": "Hardik Pandya"},
                balls={("bat", "Hardik Pandya"): 4200, ("bowl", "Hardik Pandya"): 4900})
    result = _parse(monkeypatch, "Hardik Pandya", db)
    assert result["filters"]["bowlers"] == ["Hardik Pandya"]


def test_a_failed_lookup_rolls_back_and_is_not_cached(monkeypatch):
    _no_fuzzy(monkeypatch)
    db = FakeDB(bat={"Atharva Taide"})
    db.fail_on = "player_alias_map"
    result = _parse(monkeypatch, "Atharva Taide v spin", db, {"batters": ["Atharva Taide"]})
    assert result["filters"]["batters"] == ["Atharva Taide"] and db.rollbacks >= 1
    assert not result.get("warnings")
    assert nl2query._get_cached("ALL|Atharva Taide v spin") is None


def test_bare_name_rescue_leaves_questions_the_model_read(monkeypatch):
    _no_fuzzy(monkeypatch, ["Jasprit Bumrah"])
    db = FakeDB(alias={"spin": "Should Not Be Used"})
    result = _parse(monkeypatch, "spin", db, {"bowl_kind": ["spin bowler"]})
    assert result["filters"].get("bowl_kind") == ["spin bowler"] and not result["filters"].get("bowlers")
    for question in ("eden gardens", "death overs", "chennai super kings"):
        result = _parse(monkeypatch, question, FakeDB())
        assert not result["filters"].get("batters") and not result["filters"].get("bowlers"), question


def test_modern_codes_also_match_older_rows_with_legacy_codes():
    assert _where(["SLA"])["bowl_style"] == ["LO", "SLA"]
