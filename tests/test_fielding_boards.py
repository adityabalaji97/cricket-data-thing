"""The Fielding page's boards (services/fielding.py)."""
from services import fielding as f


def test_part_time_keepers_are_not_fielders():
    assert f._part_keeper("T20", 0, 15, 20)        # Salt: no stumping in the IPL, but a keeper
    assert f._part_keeper("T20", 4, 51, 88)        # Buttler
    assert not f._part_keeper("T20", 0, 13, 60)    # Dhawan, at slip now and then
    assert not f._part_keeper("ODI", 0, 62, 140)   # Jayawardene, a slip
    assert f._part_keeper("ODI", 4, 57, 78)        # Tucker


def test_a_competition_is_its_own_matches():
    p = {}
    assert ":comp" in f._scope("IPL", p) and p == {"comp": "IPL"}
    assert f._scope("TEST", {}) == "m.format = 'TEST'" and f._scope("ODI", {}) == "m.format = 'ODI'"
