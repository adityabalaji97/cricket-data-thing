"""One name for each ground, on load and in lookups."""
from ground_names import BY_CITY, MERGED, ground_name, same_ground
from venue_standardization import CITY_TO_VENUE, RESOLVED_VENUE_CANONICAL, VENUE_STANDARDIZATION


def test_every_old_name_ends_at_its_grounds_one_name():
    for old, name in MERGED.items():
        assert name not in MERGED, name  # one hop
        assert RESOLVED_VENUE_CANONICAL[old] == name and VENUE_STANDARDIZATION[old] == name
        assert name not in VENUE_STANDARDIZATION
    assert all(v not in VENUE_STANDARDIZATION for v in CITY_TO_VENUE.values())


def test_a_name_that_hides_several_grounds_goes_by_city_and_is_never_renamed_blindly():
    assert ground_name("County Ground", "Derby") == ground_name("County Ground, Bristol", "Derby") == "County Ground, Derby"
    assert ground_name("County Ground, Bristol", "Bristol") == ground_name("County Ground, Bristol", None) == "County Ground, Bristol"
    assert ground_name("National Stadium", "Karachi") == "National Stadium, Karachi"
    assert not set(BY_CITY) & set(VENUE_STANDARDIZATION)


def test_two_different_grounds_are_not_merged():
    assert same_ground("County Ground, Derby", "County Ground, Bristol", "Derby")
    assert same_ground("Nevill Ground", "Nevill Ground, Tunbridge Wells")
    assert not same_ground("Tafawa Balewa Square Cricket Oval, Lagos", "Nigeria Cricket Federation Oval 1, Abuja")
    # Nagpur's old and new grounds, and Southampton's, are different places.
    assert "Vidarbha Cricket Association Ground, Nagpur" not in MERGED and "County Ground, Southampton" not in MERGED
