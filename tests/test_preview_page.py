"""The match preview page's rules (services/preview_page.py)."""
from datetime import date

from services import preview_page as pp


def game(i, y, m, d):
    return {"id": str(i), "date": date(y, m, d)}


def test_league_seasons_split_on_a_gap_and_take_both_years():
    got = pp.seasons([game(1, 2024, 12, 15), game(2, 2025, 1, 20), game(3, 2025, 12, 14)], True)
    assert got["1"] == got["2"] == "2024–25"
    assert got["3"] == "2025–26"            # a summer league still in December already has both years
    assert pp.seasons([game(1, 2026, 3, 29), game(2, 2026, 5, 24)], True) == {"1": "2026", "2": "2026"}
    assert pp.seasons([game(1, 2026, 3, 29)], False) == {"1": "2026"}


def test_a_young_season_borrows_the_one_before():
    assert pp.latest_level({"2025": [160] * 30, "2026": [200] * 5}) == ("2026", (160 * 30 + 200 * 5) / 35)
    assert pp.latest_level({"2025": [160] * 30, "2026": [200] * 20}) == ("2026", 200)
    assert pp.latest_level({}) == (None, None)


def test_a_league_side_is_never_more_than_slightly_stronger():
    ahead = [{"a": 5, "b": 1}] * 4 + [{"a": 0, "b": 3}] * 2
    assert pp.stronger("T20", True, [1650, 1400], ahead) == -1
    assert pp.stronger("T20", True, [1400, 1650], ahead) == 0        # the rating and the phases disagree
    assert pp.stronger("T20", True, [1500, 1420], ahead) == 0        # under 100 apart
    assert pp.stronger("T20", True, [1650, 1400], ahead[:3]) == 0


def test_internationals_go_by_rating():
    assert [pp.stronger("ODI", False, [1500 + g, 1500], []) for g in (30, 60, 149, 150)] == [0, -1, -1, -2]
    assert pp.stronger("T20", False, [1500, 1700], []) == 2
    assert pp.stronger("T20", False, [1500, None], []) is None


def test_band_and_range():
    b = pp.band(list(range(100, 201)))
    assert (b["lo"], b["mid"], b["hi"], b["p10"], b["p90"], b["n"]) == (125, 150, 175, 110, 190, 101)
    assert pp.band([150]) is None
    assert pp.wilson(35, 59) == (47, 71)


def test_a_first_innings_counts_when_it_had_its_overs_or_was_bowled_out():
    inns = lambda balls, wickets, most=120: {"balls": balls, "wickets": wickets, "most": most}  # noqa: E731
    assert pp._complete(inns(120, 4), "T20") and pp._complete(inns(88, 10), "T20") and pp._complete(inns(115, 6), "T20")
    assert not pp._complete(inns(90, 5), "T20")
    assert not pp._complete(inns(90, 10, most=96), "T20")            # a reduced game


def test_rates_compare_with_the_same_seasons():
    rows = [{"m": "a", "phase": p, "kind": k, "runs": 100, "balls": 60} for p in ("powerplay", "middle", "death") for k in ("spin bowler", "pace bowler")]
    rows += [{**r, "m": "b", "runs": 50} for r in rows]
    out = pp._rates(rows, "T20", {"a"}, {"a": "2026", "b": "2026"})
    assert [(p["here"], p["all"]) for p in out["phases"]] == [(10.0, 7.5)] * 3
    assert out["kinds"][0]["spin_pct"] == 50
    # Another season's scoring isn't this one's usual.
    assert pp._rates(rows, "T20", {"a"}, {"a": "2026", "b": "2025"})["phases"][0]["diff"] == 0


def test_short_codes_and_full_names_share_a_page():
    a = pp.page_key("Wankhede Stadium", "MI", "CSK", "T20", "recent", None, None, "comp", None)
    b = pp.page_key("Wankhede Stadium", "Mumbai Indians", "Chennai Super Kings", "T20", "recent", None, None, "comp", None)
    assert a == b


def test_a_smaller_side_is_set_against_its_own_games():
    from types import SimpleNamespace as N

    pair = lambda a, b: N(team_names={"a": [a], "b": [b]})  # noqa: E731
    assert not pp._smaller(pair("India", "Zimbabwe"))
    assert pp._smaller(pair("Nepal", "Oman")) and pp._smaller(pair("India", "Nepal"))


def test_short_codes():
    assert [pp.full_name(t) for t in ("MI", "DC", "PBKS", "aus", "Perth Scorchers")] == ["Mumbai Indians", "Delhi Capitals", "Punjab Kings", "Australia", "Perth Scorchers"]


def test_each_day_of_a_test_has_its_own_sample():
    row = lambda m, d, runs=250, w=8: {"match": m, "day": d, "runs": runs, "wickets": w, "spin": 2, "pace": 6}  # noqa: E731
    here = [f"h{i}" for i in range(8)]
    there = here + [f"c{i}" for i in range(4)]
    book = [row(m, d) for m in there for d in range(1, 4)] + [row(m, 4, 100, 4) for m in here[:4] + there[8:]] + [row("live", 1, 999)]
    games = {m: "India" for m in there}
    games["h0"] = None                                                      # drawn on its last day, the fourth
    out = {d["day"]: d for d in pp.days(book, games, set(here), set(there))}
    assert [out[d]["where"] for d in (1, 2, 3, 4)] == ["here", "here", "here", "country"] and 5 not in out
    assert out[1]["n"] == 8 and out[1]["runs"]["mid"] == 250 and out[1]["spin"] == 25     # the match still on isn't counted
    assert out[1]["each"] == [[250, 8]] * 8                                    # few enough to draw each one
    assert (out[1]["won"], out[3]["won"], out[4]["won"], out[4]["drawn"]) == (0, 4, 7, 1)
