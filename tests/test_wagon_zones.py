"""A left-hander's wagon zones are the mirror of a right-hander's (services/wagon_zones.py)."""
from services.ig_posts import deep_cut as D
from services.player_cards import LEG_SQUARE
from services.wagon_zones import NAMES, batter_zone, boundaries_by_zone


def test_a_left_handers_zone_is_nine_minus_a_right_handers():
    assert [NAMES[batter_zone(z, "LHB")] for z in (3, 6, 8, 1)] == ["Cover", "Midwicket", "Fine leg", "Third man"]
    assert [batter_zone(z, "RHB") for z in range(1, 9)] == list(range(1, 9))
    assert {batter_zone(z, "LHB") for z in LEG_SQUARE["LHB"]} == set(LEG_SQUARE["RHB"])


def test_boundaries_from_both_hands_add_up_on_the_batters_side():
    rows = [{"wagon_zone": 6, "bat_hand": "RHB", "fours": 3, "sixes": 1}, {"wagon_zone": 3, "bat_hand": "LHB", "fours": 2},
            {"wagon_zone": 0, "bat_hand": "LHB", "fours": 9}, {"wagon_zone": None, "bat_hand": "LHB", "fours": 9}]
    assert boundaries_by_zone(rows) == {6: 6}


def test_a_deep_cut_names_a_left_handers_area_correctly():
    field = [{"wagon_zone": z, "bat_hand": h, "runs": 1000, "balls": 800} for z in range(1, 9) for h in ("RHB", "LHB")]
    rows = [{"wagon_zone": 6, "bat_hand": "LHB", "runs": 150, "balls": 80}] + [{"wagon_zone": z, "bat_hand": "LHB", "runs": 30, "balls": 30} for z in (1, 2, 3, 4, 5, 7)]
    assert "through midwicket" in D.zones("Sherfane Rutherford", "batter", rows, field, "s").sentence
