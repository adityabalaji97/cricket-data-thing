"""services/auction_page.py: the list CSV is sound and the per-player lines follow the sample rules."""
from services import auction_page as ap


def row(**kw):
    base = dict(sr="1", set="UFA1", name="A B", db_name="A B", country="India", assoc="ACA", age="24", role="BOWLER",
                bat="LHB", bowl="Left Arm Fast", status="Uncapped", reserve_lakh="30", ipl2026="")
    base.update(kw)
    return base


def r(comp, year, **m):
    return dict(competition=comp, year=year, **m)


def test_list_csv_is_complete_and_ordered():
    rows = ap.read_list()
    assert len(rows) == 282
    assert [int(x["sr"]) for x in rows] == list(range(1, 283))
    assert all(x["assoc"] in ap.ASSOC for x in rows if x["assoc"]), "an association code has no state side"
    assert sum(1 for x in rows if x["pid"]) >= 210


def test_set_label():
    assert ap.set_label("BA1") == "Capped batters 1"
    assert ap.set_label("UFA2") == "Uncapped fast bowlers 2"


def test_rates_need_min_balls():
    small = ap.bat_line([r("IPL", 2025, balls=20, runs=30, wickets=1, dots=5, boundaries=4, impact=3, innings_count=2)])
    assert small["balls"] == 20 and "sr" not in small and "avg" not in small
    big = ap.bowl_line([r("IPL", 2025, balls=240, runs=300, wickets=7, dots=100, boundaries=0, impact=10, innings_count=10)])
    assert big["econ"] == 7.5 and big["dot_pct"] == 41.7 and "bpw" not in big  # bpw needs 8 wickets


def test_uncapped_lead_with_smat_and_dot_trait():
    bowl = [r(ap.SMAT, 2026, balls=120, runs=130, wickets=9, dots=55, boundaries=0, impact=40, innings_count=6),
            r("IPL", 2025, balls=150, runs=200, wickets=6, dots=60, boundaries=0, impact=-5, innings_count=6)]
    p = ap.player_entry(row(), [], bowl, [])
    assert p["lead"] == "smat" and p["smat"]["bowl"]["wkts"] == 9
    assert p["trait"] == "dot40"  # a pacer, 270 balls since 2024, 115 dots = 42.6%
    bowl[1]["dots"] = 50
    assert ap.player_entry(row(), [], bowl, [])["trait"] is None  # 105 dots = 38.9%: below the line
    assert p["recent"]["label"] == "T20s since 2024"


def test_widen_window_when_nothing_since_2024():
    bat = [r("IPL", 2023, balls=100, runs=120, wickets=4, dots=30, boundaries=15, impact=2, innings_count=5)]
    p = ap.player_entry(row(status="Capped", role="BATTER", bowl=""), bat, [], [])
    assert p["recent"]["label"] == "T20s since 2022" and p["lead"] == "recent"


def test_no_data_player():
    p = ap.player_entry(row(db_name="", name="New Guy"), [], [], [])
    assert not p["has_data"] and p["lead"] is None and p["smat"] is None
