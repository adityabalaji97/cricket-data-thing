"""What a question asks is applied, or said not to be: never quietly dropped (services/nl2query.py)."""
from services.nl2query import _post_process_result, unanswerable


def read(q, filters, group_by=("batter",), warnings=(), fmt="T20"):
    r = _post_process_result(q, {"filters": dict(filters), "group_by": list(group_by), "warnings": list(warnings)}, page_format=fmt)
    return r["filters"], r["group_by"], r["warnings"]


def test_a_world_cup_is_a_filter():
    f, _, _ = read("Rohit sharma in T20 world cup", {"batters": ["Rohit Sharma"]})
    assert f["dimension_filters"] == ["series:eq:T20 World Cup"]
    assert read("Rohit sharma world cup", {"batters": ["Rohit Sharma"]})[0]["dimension_filters"] == ["series:eq:T20 World Cup"]
    assert read("Kohli in ODI World Cups", {"batters": ["Virat Kohli"]}, fmt="ODI")[0]["dimension_filters"] == ["series:eq:World Cup"]


def test_outside_a_ground_leaves_it_out():
    f, _, w = read("Rohit in pp outside wankhede", {"batters": ["Rohit Sharma"], "venue": "Wankhede Stadium, Mumbai"}, warnings=["Couldn't apply: outside wankhede"])
    assert "venue" not in f and f["dimension_filters"][0].startswith("venue:ne:Wankhede") and not w


def test_what_the_data_has_not_is_said():
    _, _, w = read("tilak Verma vs high pace in T20s", {"batters": ["Tilak Varma"], "bowl_kind": ["pace bowler"]})
    assert w == ["Couldn't apply: high pace. Our data doesn't have ball speeds"]
    assert "googlies" in unanswerable("Percentage of googlies bowled by Rashid Khan")
    assert unanswerable("who will win this game") and unanswerable("4+ centuries in an ODI match")
    assert not unanswerable("Kohli v spin in the IPL") and not unanswerable("4+ wickets in an innings") and not unanswerable("Most hundreds in ODIs")


def test_a_least_number_of_innings():
    f, _, w = read("average of batters in ODIs, min 15 innings", {}, warnings=["Couldn't apply: min 15 innings"], fmt="ODI")
    assert f["having"] == ["innings_count:gte:15"] and not w


def test_two_sides():
    f, g, _ = read("Eng vs ind 2024 T20 WC", {}, group_by=["match_id", "innings", "batting_team", "bowling_team"], warnings=["Couldn't apply: Eng vs ind"])
    assert f["batting_teams"] == f["bowling_teams"] == ["England", "India"] and g == ["match_id", "innings", "batting_team"]
    # The model set them itself, and still said it couldn't.
    assert not read("Eng vs ind 2024 T20 WC", {"batting_teams": ["England", "India"], "bowling_teams": ["England", "India"]}, warnings=["Couldn't apply: Eng vs ind"])[2]
    f, _, _ = read("Pakistan vs srilanka", {}, group_by=["match_id"])
    assert f["batting_teams"] == ["Pakistan", "Sri Lanka"]
    assert "batting_teams" not in read("Jurel vs Buttler strike rate", {"batters": ["Dhruv Jurel", "Jos Buttler"]})[0]


def test_leaving_a_thing_out_is_not_asking_for_it():
    assert read("Rohit excluding powerplay", {"batters": ["Rohit Sharma"], "over_min": 0, "over_max": 5})[0].get("over_min") == 6
    f, _, _ = read("Bumrah excluding death overs", {"bowlers": ["Jasprit Bumrah"], "over_min": 15, "over_max": 19})
    assert f["over_max"] == 14 and "over_min" not in f
    f, _, w = read("Most runs excluding IPL", {"leagues": ["IPL"]})
    assert "leagues" not in f and "leaving out IPL" in w[0]
    assert read("Kohli in the powerplay", {"batters": ["Virat Kohli"]})[0]["over_max"] == 5


def test_a_final_is_said_not_to_be_there():
    _, _, w = read("T20 wc final", {})
    assert any("stage of a tournament" in x for x in w)
    assert not read("Kohli in the final over", {"batters": ["Virat Kohli"]})[2]


def test_a_year_with_only_an_odi_world_cup():
    r = _post_process_result("Kohli in the 2011 world cup", {"filters": {"batters": ["Virat Kohli"]}, "group_by": ["batter"], "warnings": []}, page_format="T20")
    assert r["format"] == "ODI" and r["filters"]["dimension_filters"] == ["series:eq:World Cup"]
