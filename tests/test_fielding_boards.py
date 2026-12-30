"""The Fielding page's boards (services/fielding.py)."""
from services import fielding as f


def test_part_time_keepers_are_not_fielders():
    k = f.is_keeper  # (format, matches, catches, stumpings, catches behind the bat, catches with a spot)
    assert k("T20", 40, 25, 0, 15, 20)            # Salt: no stumping in the IPL, but a keeper
    assert k("T20", 138, 88, 4, 51, 88)           # Buttler
    assert not k("T20", 183, 118, 8, 20, 100)     # De Villiers: kept now and then, mostly a fielder
    assert k("T20", 75, 60, 7, 5, 40) and k("T20", 109, 37, 6, 0, 0)  # his T20Is; McCullum in the IPL
    assert not k("T20", 222, 99, 0, 13, 60)       # Dhawan
    assert not k("ODI", 283, 140, 0, 62, 140)     # Jayawardene, a slip
    assert k("ODI", 58, 78, 4, 57, 78)            # Tucker
    assert k("T20", 81, 53, 3, 0, 0) and not k("T20", 200, 53, 3, 0, 0)  # no spots: a stumping every 30 matches
    assert not k("TEST", 170, 220, 0, 177, 220) and k("TEST", 40, 50, 2, 30, 45)


def test_a_board_starts_where_the_records_are_nearly_complete():
    from types import SimpleNamespace as N

    rows = [N(y=2001, held=40, named=4), N(y=2005, held=40, named=38), N(y=2006, held=40, named=20), N(y=2008, held=40, named=39), N(y=2009, held=40, named=40)]
    db = N(execute=lambda *_: N(all=lambda: rows))
    assert f.start_year(db, "TEST") == 2008  # not 2005: the year after is half empty


def test_a_competition_is_its_own_matches():
    p = {}
    assert ":comp" in f._scope("IPL", p) and p == {"comp": "IPL"}
    assert f._scope("TEST", {}) == "m.format = 'TEST'" and f._scope("ODI", {}) == "m.format = 'ODI'"
