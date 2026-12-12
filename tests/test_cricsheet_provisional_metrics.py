import pandas as pd

from services.metrics.cricsheet_balls import compare_match, cricsheet_frame, match_keys


def _raw(rows):
    cols = ["id", "p_match", "inns", "over", "ball", "bat", "bowl", "team_bat", "score", "out", "wide", "noball",
            "date", "venue", "cs_competition", "winner"]
    return pd.DataFrame([dict(zip(cols, r)) for r in rows])


def test_cricsheet_frame_builds_feed_state():
    base = ("1", 1, 0)
    raw = _raw([
        (12, *base, 2, "A", "X", "T1", 4, False, 0, 0, "2026-12-10", "Diamond Oval", "T20I", "T1"),
        (11, *base, 1, "A", "X", "T1", 1, False, 1, 0, "2026-12-10", "Diamond Oval", "T20I", "T1"),   # wide
        (13, *base, 3, "B", "X", "T1", 0, True, 0, 0, "2026-12-10", "Diamond Oval", "T20I", "T1"),    # retired hurt counts
    ])
    df = cricsheet_frame(raw, {"1": ("Diamond Oval, Kimberley", "South Africa", "T20I")})
    assert list(df["id"]) == [11, 12, 13]                  # delivery order, not row order
    assert list(df["seq"]) == [1, 2, 3]
    assert list(df["inns_runs"]) == [1, 5, 5]
    assert list(df["inns_balls"]) == [0, 1, 2]             # the wide is not a legal ball
    assert list(df["inns_wkts"]) == [0, 0, 1]
    assert df["ground"].iloc[0] == "Diamond Oval, Kimberley" and df["country"].iloc[0] == "South Africa"
    assert df["year"].iloc[0] == 2026 and df["target"].isna().all()
    assert (df["max_balls"] == 0).all()                    # no chase: nothing to infer


def test_cricsheet_frame_infers_a_shortened_game():
    rows = []
    for i in range(42):                                    # 7 overs, 2 down: cut by the weather
        rows.append((i + 1, "9", 1, i // 6, i % 6 + 1, "A", "X", "T1", 1, i < 2, 0, 0, "2024-08-01", "V", "CPL", "T2"))
    rows.append((100, "9", 2, 0, 1, "C", "Y", "T2", 4, False, 0, 0, "2024-08-01", "V", "CPL", "T2"))
    df = cricsheet_frame(_raw(rows), {})
    assert (df["max_balls"] == 42).all()
    assert df["ground"].iloc[0] == "V" and df["competition"].iloc[0] == "CPL"   # unknown keys fall back


def test_match_keys_take_the_nearest_season_name():
    history = pd.DataFrame({
        "p_match": ["1", "2", "3", "4"], "ground": ["G A", "G A", "G A", "G B"], "country": "C",
        "competition": ["CPL", "CPL", "CPL 2024", "CPL"],
    })
    matches = pd.DataFrame({"id": ["1", "2", "3", "4", "9"], "venue": ["V", "V", "V", "W", "V"],
                            "competition": ["Caribbean Premier League"] * 5,
                            "date": ["2023-08-01", "2023-08-05", "2024-08-01", "2023-08-02", "2024-08-03"]})
    keys = match_keys(history, matches, matches[matches["id"] == "9"])
    assert keys["9"] == ("G A", "C", "CPL 2024")             # the 2024 season's name, not the most common
    old = match_keys(history, matches, pd.DataFrame({"id": ["5"], "venue": ["V"], "competition": ["Caribbean Premier League"], "date": ["2012-08-01"]}))
    assert old["5"] == ("G A", "C", "CPL")                    # far from any feed match: the most common


def _balls(impacts, bats, inns=1):
    return pd.DataFrame({"p_match": "1", "inns": inns, "seq": range(1, len(impacts) + 1), "bat": bats,
                         "bowl": "X", "wide": 0, "impact": impacts, "wpa": [i / 100 for i in impacts]})


def test_compare_match_agrees_within_tolerance():
    prov = _balls([1.0, 2.0, -1.0], ["A", "A", "B"])
    feed = _balls([1.01, 2.0, -1.02], ["A", "A", "B"])
    r = compare_match(prov, feed, 160.0, 161.0)
    assert r["status"] == "match"
    assert abs(r["max_batter_impact_diff"] - 0.02) < 1e-9
    assert r["detail"]["innings"]["1"]["max_ball_impact_diff"] == 0.02


def test_compare_match_flags_differences_and_ball_counts():
    prov = _balls([1.0, 2.0, -1.0], ["A", "A", "B"])
    assert compare_match(prov, _balls([1.0, 4.0, -1.0], ["A", "A", "B"]))["status"] == "differs"
    assert compare_match(prov, _balls([1.0, 2.0], ["A", "A"]))["status"] == "balls_differ"
    # A wicket's cost on the next ball: the innings total agrees, the balls do not.
    assert compare_match(prov, _balls([1.0, -1.0, 2.0], ["A", "A", "B"]))["status"] == "differs"


def test_compare_match_judges_by_ball_not_by_name():
    prov = _balls([1.0, 2.0, -1.0], ["A", "A", "B"])
    renamed = compare_match(prov, _balls([1.0, 2.0, -1.0], ["A", "A", "B Smith"]))
    assert renamed["status"] == "match" and renamed["detail"]["unmatched"]["batter"] == ["B", "B Smith"]


def test_cricsheet_frame_uses_a_revised_chase():
    rows = [(i + 1, "7", 1, i // 6, i % 6 + 1, "A", "X", "T1", 1, False, 0, 0, "2025-01-01", "V", "SA20", "T2")
            for i in range(120)]                           # a full first innings
    rows.append((500, "7", 2, 0, 1, "C", "Y", "T2", 4, False, 0, 0, "2025-01-01", "V", "SA20", "T2"))
    targets = pd.DataFrame({"match_id": ["7"], "innings": [2], "target_runs": [147], "target_balls": [96]})
    df = cricsheet_frame(_raw(rows), {}, targets)
    first, chase = df[df["inns"] == 1], df[df["inns"] == 2]
    assert (first["max_balls"] == 0).all() and first["target"].isna().all()
    assert (chase["max_balls"] == 96).all() and (chase["target"] == 147).all()


def test_overs_to_balls():
    from scripts.load_cricsheet import overs_to_balls
    assert overs_to_balls(20) == 120 and overs_to_balls(13) == 78 and overs_to_balls(9.4) == 58


def test_compare_match_marks_rain_games():
    prov = _balls([1.0, 2.0, -1.0], ["A", "A", "B"])
    assert compare_match(prov, _balls([1.0, 9.0, -1.0], ["A", "A", "B"]), rain=True)["status"] == "rain"


def _short_first_innings(match="8"):
    """102 legal balls (17 overs), 9 down (a batter absent hurt), then a chase."""
    rows = [(i + 1, match, 1, i // 6, i % 6 + 1, "A", "X", "T1", 1, i < 9, 0, 0, "2012-04-10", "V", "IPL", "T2")
            for i in range(102)]
    rows.append((900, match, 2, 0, 1, "C", "Y", "T2", 4, False, 0, 0, "2012-04-10", "V", "IPL", "T2"))
    return _raw(rows)


def test_a_full_chase_overrides_the_guessed_cut():
    targets = pd.DataFrame({"match_id": ["8"], "innings": [2], "target_runs": [101], "target_balls": [120]})
    df = cricsheet_frame(_short_first_innings(), {}, targets)
    assert (df["max_balls"] == 0).all()                      # not a rain game: 120 a side
    assert (df.loc[df["inns"] == 2, "target"] == 101).all()
    guessed = cricsheet_frame(_short_first_innings(), {})   # no file target: the guess stands
    assert (guessed["max_balls"] == 102).all()


def test_duplicate_targets_do_not_break_scoring():
    targets = pd.DataFrame({"match_id": ["8", "8"], "innings": [2, 2], "target_runs": [101, 101],
                            "target_balls": [120, 120]})
    assert (cricsheet_frame(_short_first_innings(), {}, targets)["max_balls"] == 0).all()


def test_a_retirement_not_out_is_out_but_not_a_wicket():
    raw = _raw([
        (1, "4", 1, 0, 1, "A", "X", "T1", 1, True, 0, 0, "2024-01-01", "V", "BBL", "T1"),   # retired hurt
        (2, "4", 1, 0, 2, "B", "X", "T1", 0, True, 0, 0, "2024-01-01", "V", "BBL", "T1"),   # caught
    ]).assign(wkt=[False, True])
    df = cricsheet_frame(raw, {})
    assert list(df["out"]) == [True, True]
    assert list(df["inns_wkts"]) == [0, 1]                 # as the feed counts them


def test_final_primer_hides_provisional_numbers():
    from services.match_scorecard import final_primer
    assert final_primer({"summary": {"primer": {"innings": []}}}) == {"innings": []}
    assert final_primer({"summary": {"primer": {"innings": [], "provisional": True}}}) is None
    assert final_primer({"summary": {}}) is None


def test_ball_counts_are_compared_per_innings():
    prov = pd.concat([_balls([1.0, 2.0], ["A", "A"]), _balls([1.0], ["C"], inns=2)])
    feed = pd.concat([_balls([1.0], ["A"]), _balls([1.0, 2.0], ["C", "C"], inns=2)])
    assert compare_match(prov, feed)["status"] == "balls_differ"   # 3 balls each, but not per innings


class _NoTable:
    def execute(self, *a, **k):
        class R:
            def first(self):
                return (None,)
        return R()


def test_scorecard_reads_no_metrics_before_the_migration():
    import services.match_scorecard as ms
    ms._CRICSHEET_METRICS_READY = False
    assert "ON FALSE" in ms._cricsheet_join(_NoTable())
    assert ms._details_primer_series("1", [], _NoTable(), source="cricsheet") is None


def test_comeback_compares_standardised_team_names():
    from team_standardization import TEAM_RAW_TO_CANONICAL as canon
    assert canon.get("Delhi Daredevils", "Delhi Daredevils") == canon.get("Delhi Capitals", "Delhi Capitals")


def test_a_mid_over_finish_is_not_a_weather_cut():
    rows = [(i + 1, "6", 1, i // 6, i % 6 + 1, "A", "X", "T1", 1, False, 0, 0, "2012-04-10", "V", "IPL", "T2")
            for i in range(100)]                             # 100 legal balls = 16.4 overs, not out
    rows.append((900, "6", 2, 0, 1, "C", "Y", "T2", 4, False, 0, 0, "2012-04-10", "V", "IPL", "T2"))
    assert (cricsheet_frame(_raw(rows), {})["max_balls"] == 0).all()


def test_canonical_team_is_shared():
    from team_standardization import canonical_team
    from scripts.load_cricsheet import canonical_team as loader
    assert canonical_team(None) is None and loader("Delhi Daredevils") == canonical_team("Delhi Daredevils")
