"""Impact/WPA graphics: signed values, the Primer credit, and the diverging chart when the top rows cross zero."""
from services import pack_charts
from services.content_ideas import _footnote, _value_text


def test_signed_values_carry_the_sign_at_one_precision():
    assert _value_text("impact", 453.68) == "+453.7"
    assert _value_text("impact", 97.18) == "+97.2"
    assert _value_text("impact", -67.7) == "-67.7"
    assert _value_text("wpa", 9.031) == "+9.03"
    assert _value_text("strike_rate", 135.21) == "135.2"


def test_primer_credit_only_on_signed_metrics():
    assert "Himanish Ganjoo" in _footnote({}, {}, "AB", None, [], ["IPL"], metric="impact")
    assert "Himanish Ganjoo" not in _footnote({}, {}, "AB", None, [], ["IPL"], metric="strike_rate")


def test_mixed_sign_impact_leads_with_diverging():
    shape = {"group_by": ["batter"], "rows": 11, "metric": "impact", "mixed_signs": True}
    forms = pack_charts.valid_forms(shape)
    assert forms[0] == "diverging"
    assert pack_charts.rank_forms("idea", shape, forms)["order"][0] == "diverging"


def test_team_filters_read_in_the_headline_scope():
    from services.snapshots import title_parts
    from services.content_ideas import _scope
    own = title_parts({"leagues": ["IPL"], "group_by": ["batter"], "batting_teams": ["Royal Challengers Bengaluru"]})
    assert _scope(own) == "RCB batters"
    india = title_parts({"fmt": "T20", "group_by": ["batter"], "batting_teams": ["India"], "include_international": True})
    assert _scope(india) == "India batters in T20"
    other = title_parts({"leagues": ["IPL"], "group_by": ["bowler"], "batting_teams": ["Mumbai Indians"]})
    assert _scope(other) == "IPL bowlers against MI"
    either = title_parts({"leagues": ["IPL"], "group_by": ["batter"], "teams": ["Chennai Super Kings"]})
    assert _scope(either) == "IPL batters in CSK matches"
    pace = title_parts({"leagues": ["IPL"], "group_by": ["bowler"], "batting_teams": ["Mumbai Indians"],
                        "bowl_kind": ["pace bowler"]})
    assert _scope(pace) + pace["filters"] == "IPL pace bowlers against MI"
    plain = title_parts({"leagues": ["IPL"], "group_by": ["batter"]})
    assert _scope(plain) == "IPL batters"


def test_sample_floor_moves_to_the_footer():
    note = _footnote({"min_balls": 300}, {}, "AB", None, [], ["IPL"], metric="impact")
    assert note.startswith("300+ balls · Impact & WPA")


def test_nl_ref_is_dropped_from_graphic_queries():
    from services.snapshots import params_from_query_string
    params = params_from_query_string("leagues=IPL&group_by=batter&nl_ref=abc123")
    assert "nl_ref" not in params and params["group_by"] == ["batter"]


def test_long_rankings_split_into_two_pages_on_one_scale():
    from services.content_ideas import _ranking_pages
    rows = [{"batter": f"P{i}", "wpa": 3.0 - 0.3 * i} for i in range(17)]   # crosses zero at P10
    data = {"kicker": "T20 · batters", "title": "MI batters by WPA, since 2015", "scope_in_title": True,
            "footnote": "x", "rows": []}
    pages = _ranking_pages(rows, "batter", "wpa", data)
    assert [p["kicker"] for p in pages] == ["T20 · batters · 1/2", "T20 · batters · 2/2"]
    assert [r["rank"] for r in pages[1]["rows"]] == list(range(11, 18))
    assert {p["scale_max"] for p in pages} == {3.0}
    assert all(p["layout"] == "diverging" for p in pages)
    positive = [{"batter": f"P{i}", "impact": 100.0 - i} for i in range(25)]
    bars = _ranking_pages(positive, "batter", "impact", data)
    assert len(bars) == 2 and "layout" not in bars[0] and bars[1]["rows"][-1]["rank"] == 20
