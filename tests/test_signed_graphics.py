"""Impact/WPA graphics: signed values, the Primer credit, and the players below zero kept on the diverging chart."""
from services import pack_charts
from services.content_ideas import _diverging_rows, _footnote, _value_text


def test_signed_values_carry_the_sign_at_one_precision():
    assert _value_text("impact", 453.68) == "+453.7"
    assert _value_text("impact", 97.18) == "+97.2"
    assert _value_text("impact", -67.7) == "-67.7"
    assert _value_text("wpa", 9.031) == "+9.03"
    assert _value_text("strike_rate", 135.21) == "135.2"


def test_primer_credit_only_on_signed_metrics():
    assert "Himanish Ganjoo" in _footnote({}, {}, "AB", None, [], ["IPL"], metric="impact")
    assert "Himanish Ganjoo" not in _footnote({}, {}, "AB", None, [], ["IPL"], metric="strike_rate")


def test_diverging_keeps_the_tail_below_zero_at_true_ranks():
    rows = [{"batter": f"P{i}", "impact": 100.0 - 15 * i} for i in range(11)]   # P7.. are negative
    out = _diverging_rows(rows, "batter", "impact", {"rows": []})
    assert [r["rank"] for r in out] == [1, 2, 3, 4, 5, 9, 10, 11]
    assert out[-1]["display"] == "-50.0"
    short = _diverging_rows(rows[:5], "batter", "impact", {"rows": []})
    assert len(short) == 5


def test_mixed_sign_impact_leads_with_diverging():
    shape = {"group_by": ["batter"], "rows": 11, "metric": "impact", "mixed_signs": True}
    forms = pack_charts.valid_forms(shape)
    assert forms[0] == "diverging"
    assert pack_charts.rank_forms("idea", shape, forms)["order"][0] == "diverging"
