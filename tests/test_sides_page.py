"""One batter then and now, or two (services/sides_page.py): the rules the cricket review settled, without a database."""
import pytest

from services import sides_page as sp


def ball(y=2024, place="India", phase="old", kind="pace", type="rap", length="GOOD_LENGTH", line="OFF", shot="DRIVE", zone=6, b=10, r=5, w=0, ss=9, f=0, n=0):
    return (y, place, phase, kind, type, length, line, shot, zone, b, r, w, ss, f, n)


class Nothing:
    """A database with nobody in the field."""
    def __init__(self, pool=()):
        self.pool = pool

    def execute(self, *_):
        return list(self.pool)


def sides(monkeypatch, mine, field, hands=("RHB", "RHB"), who=((1,), (1,)), spans=((2020, 2022), (2023, 2025)), pool=(), fmt="TEST"):
    """mine: {pids: rows}; field: {hand: rows}, both by COLS."""
    def faced(db, f, scope, pids, a, z, path=None, by=sp.COLS):
        rows = [q for q in mine[tuple(pids)] if a <= q[0] <= z and all(str(q[sp.COLS.index(k)]) == v for k, v in (path or {}).items())]
        return rows if by == sp.COLS else [(*q[:5], *q[-6:]) for q in rows]

    def raw(self, sets, whole, hand):
        out = {}
        for s in sets:
            cells = {}
            for q in field[hand]:
                if whole or all(str(q[sp.COLS.index(k)]) == v for k, v in self.path.items()):
                    at = cells.setdefault((*q[:5], *(q[sp.COLS.index(c)] for c in s)), [0] * 6)
                    for i in range(6):
                        at[i] += q[-6 + i]
            out[tuple(s)] = {k: tuple(v) for k, v in cells.items()}
        return out
    monkeypatch.setattr(sp, "faced", faced)
    monkeypatch.setattr(sp.Sides, "_field", raw)
    return sp.Sides(Nothing(pool), fmt, "all", [(p, *q) for p, q in zip(who, spans)], list(hands))


def test_a_result_is_set_against_the_same_country_that_year(monkeypatch):
    mine = {(1,): [ball(y=2021, b=100, r=60, w=2), ball(y=2024, place="Australia", b=100, r=60, w=2)]}
    field = {"RHB": [ball(y=2021, b=1000, r=300, w=30), ball(y=2021, place="England", b=1000, r=900, w=5), ball(y=2024, place="Australia", b=1000, r=700, w=10)]}
    then, now = sides(monkeypatch, mine, field).nodes([()])[""]
    assert then[:4] == [100, 60, 2, 9] and then[4:6] == [30.0, 3.0]   # India's 2021, not England's
    assert now[4:6] == [70.0, 1.0]


def test_where_the_field_is_thin_the_whole_year_stands_in(monkeypatch):
    mine = {(1,): [ball(y=2021, place="Ireland", b=100, r=50), ball(y=2024, b=100, r=50)]}
    field = {"RHB": [ball(y=2021, place="Ireland", b=40, r=40), ball(y=2021, place="England", b=960, r=460), ball(y=2024, b=1000, r=500)]}
    assert sides(monkeypatch, mine, field).nodes([()])[""][0][4] == 50.0  # 500 off 1000 over the year, not 40 off 40


def test_pace_is_never_set_against_spin(monkeypatch):
    mine = {(1,): [ball(y=2021, b=100, r=50), ball(y=2024, b=100, r=50)]}
    field = {"RHB": [ball(y=y, b=1000, r=300) for y in (2021, 2024)] + [ball(y=y, kind="spin", type="off", b=1000, r=900) for y in (2021, 2024)]}
    assert sides(monkeypatch, mine, field).nodes([("phase",)])["phase=old"][0][4] == 30.0


def test_a_batter_is_taken_out_of_his_own_field_and_nobody_elses(monkeypatch):
    mine = {(1,): [ball(y=2024, b=400, r=400)], (2,): [ball(y=2024, b=400, r=100)]}
    field = {"RHB": [ball(y=2024, b=1000, r=800)]}   # both men are in it
    a, b = sides(monkeypatch, mine, field, who=((1,), (2,)), spans=((2024, 2024),) * 2, pool=[(2024, 1), (2024, 2)]).nodes([()])[""]
    assert a[4] == round(400 * 400 / 600, 1) and b[4] == round(400 * 700 / 600, 1)


def test_each_batter_is_set_against_his_own_hand(monkeypatch):
    mine = {(1,): [ball(y=2024, b=100, r=50)], (2,): [ball(y=2024, b=100, r=50)]}
    field = {"RHB": [ball(y=2024, b=1000, r=400)], "LHB": [ball(y=2024, b=1000, r=600)]}
    a, b = sides(monkeypatch, mine, field, hands=("RHB", "LHB"), who=((1,), (2,)), spans=((2024, 2024),) * 2).nodes([()])[""]
    assert (a[4], b[4]) == (40.0, 60.0)


def test_under_six_balls_nothing_is_told(monkeypatch):
    mine = {(1,): [ball(y=2021, b=5, r=20), ball(y=2024, b=6, r=20)]}
    then, now = sides(monkeypatch, mine, {"RHB": [ball(y=y, b=1000, r=400) for y in (2021, 2024)]}).nodes([()])[""]
    assert then[0] == 1 and len(then) == 2   # some balls, not how many, nor what came of them
    assert now[0] == 6 and len(now) == 8


def test_a_share_follows_the_bowlers_met(monkeypatch):
    # He met only off spin. The field's share of full balls is off spin's, not what everyone bowled to everyone.
    mine = {(1,): [ball(y=y, kind="spin", type="off", length="FULL", b=100) for y in (2021, 2024)]}
    field = {"RHB": [ball(y=y, kind="spin", type="off", length="FULL", b=500) for y in (2021, 2024)] + [ball(y=y, kind="spin", type="off", b=500) for y in (2021, 2024)] + [ball(y=y, kind="spin", type="sla", length="FULL", b=9000) for y in (2021, 2024)]}
    nodes = sides(monkeypatch, mine, field).nodes([("kind", "length")])
    assert nodes["kind=spin|length=FULL"][0][6] == 50.0


@pytest.mark.parametrize("bad", ["", "kind=pace|kind=spin", "length=NOPE", "zone=9", "p_bat=1", "kind=pace;drop", "kind"])
def test_a_path_is_only_ever_the_cuts(bad):
    with pytest.raises(ValueError):
        sp.parse_path(bad)


def test_a_trail_goes_three_deep_and_one_more_for_a_bowler_a_length_and_a_line():
    at = lambda p: {s[0] for s in sp.behind_sets(sp.parse_path(p)) if s}  # noqa: E731
    assert at("kind=pace") == {"type", "length", "line", "shot", "zone"}
    assert at("type=rap|length=FULL") == {"line", "shot", "zone"}      # no kind under a type
    assert at("type=rap|length=FULL|line=OFF") == {"shot", "zone"}
    assert at("type=rap|length=FULL|shot=DRIVE") == set()
    assert at("type=rap|length=FULL|line=OFF|shot=DRIVE") == set()
    assert at("kind=pace|phase=powerplay") == {"type", "length", "line", "shot", "zone"}


def test_t20_internationals_are_kept_with_everyone():
    assert sp.kept("T20I") == ("all", "T20I") and sp.kept("IPL") == ("strong", "IPL") and sp.kept("all") == ("all", None)


def test_the_split_is_the_last_three_years():
    assert sp.default_split([2014, 2020, 2026]) == 2024
    assert sp.default_split([2024, 2026]) is None   # nothing before


def test_only_a_tests_country_is_matched_on_not_a_t20s_competition(monkeypatch):
    # The reviewed rule: a T20's competition is for choosing what is counted, never for who he is set against.
    asked = []
    monkeypatch.setattr(sp, "_q", lambda db, fmt, sql, /, **p: asked.append(sql) or [])
    for fmt in ("T20", "TEST"):
        sp.faced(None, fmt, "all", [1], 2020, 2026)
    assert "'' AS place" in asked[0] and "competition, '') AS place" not in asked[0]
    assert "'' AS place" not in asked[1].replace("'') AS place", "")
    assert "competition" in sp.columns("T20")["place"]   # but it is kept with the field's counts


def test_then_starts_where_it_is_asked_to():
    years = [2014, 2015, 2019, 2021, 2024, 2026]
    assert sp.then_from(years, 2024, 2020) == 2021   # he didn't play in 2020
    assert sp.then_from(years, 2024, None) == 2014
    assert sp.then_from(years, 2024, 2025) == 2014   # after the cut: no such "then"


def test_the_asked_for_years_are_part_of_what_is_kept(monkeypatch):
    from services import page_builds
    keys = []
    monkeypatch.setattr(page_builds, "get_or_build", lambda db, key, build, **_: keys.append(key))
    sp.get_page(None, "A", None, "TEST", "all", 2020, 2024)
    sp.get_page(None, "A", None, "TEST", "all", None, 2024)
    assert keys[0] != keys[1] and keys[0]["since"] == 2020


def test_false_shots_are_set_against_the_same_shots(monkeypatch):
    # He leaves half of what he gets, and nobody misses a leave. Against everyone's every ball he would look safer than he is.
    mine = {(1,): [q for y in (2021, 2024) for q in (ball(y=y, shot="LEAVE", b=100, f=0, n=100), ball(y=y, b=100, f=20, n=100))]}
    field = {"RHB": [q for y in (2021, 2024) for q in (ball(y=y, shot="LEAVE", b=100, f=0, n=100), ball(y=y, b=900, f=180, n=900))]}
    nodes = sides(monkeypatch, mine, field).nodes([()], control=True)
    assert nodes[""][0][8] == [10.0, 10.0]
    assert nodes["phase=old"][1][8] == [10.0, 10.0]


def test_false_shots_need_enough_balls(monkeypatch):
    mine = {(1,): [ball(y=2021, b=20, f=5, n=20), ball(y=2024, b=40, f=8, n=40)]}
    nodes = sides(monkeypatch, mine, {"RHB": [ball(y=y, b=1000, f=100, n=1000) for y in (2021, 2024)]}).nodes([()], control=True)
    assert nodes[""][0][8] is None and nodes[""][1][8] == [20.0, 10.0]
