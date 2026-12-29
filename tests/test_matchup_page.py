"""The Matchups page (services/matchup_page.py), without a database."""
import pytest

from services import matchup_page as mp


def sides(monkeypatch, **kw):
    import services.query_builder_v2 as qb
    import services.teams as teams

    monkeypatch.setattr(qb, "_player_ids", lambda names, db: [len(names[0])])
    monkeypatch.setattr(teams, "get_all_team_name_variations", lambda t: [t, t.upper()])
    return mp.Sides(None, mp.Ask(**kw))


def test_chance_is_the_exact_poisson_tail():
    assert [round(mp.chance(w, x), 3) for w, x in ((2, .5), (4, 1.5), (3, .8), (0, 3.7))] == [.09, .066, .047, .025]
    assert mp.chance(3, 0) == 1.0


@pytest.mark.parametrize("ask,year", [(dict(bat="a", bowl="b"), 2005), (dict(bat="a", bowl_type="pace"), 2015), (dict(bat="a", bowl_type="pace", since=1990), 2015),
                                      (dict(fmt="TEST", bat="a", bowl_type="pace", since=1990), 1999), (dict(fmt="ODI", bat="a", bowl="b", since=2020), 2020)])
def test_the_first_year(ask, year):
    assert mp.Ask(**ask).first == year  # T20s before 2015 only for a batter against a bowler


def test_a_side_is_a_player_a_team_a_hand_or_a_kind(monkeypatch):
    s = sides(monkeypatch, fmt="TEST", bat="Smith", bat_team="Australia", bowl_team="India", bowl_type="lap", country="India", length="SHORT")
    w = s.bowling(s.batting(s.scope()))
    assert w.params["bat_ids"] == [5] and set(w.params["bat_teams"]) == {"Australia", "AUSTRALIA"} and set(w.params["styles"]) == {"LF", "LFM", "LMF", "LM"}
    assert w.params["country"] == "India" and w.params["length"] == "SHORT" and "COALESCE(dd.wide, 0) = 0" in w.sql
    assert "team_bat" not in s.batting(s.scope(), team=False).sql and "length" not in s.scope(length=False).params


def test_types_add_up_from_the_feeds_styles():
    t = mp.by_type([{"style": "RF", "b": 10, "r": 5, "w": 1, "im": 1.5}, {"style": "RM", "b": 5, "r": 5, "w": 0, "im": None}, {"style": "SLA", "b": 7, "r": 1, "w": 1, "im": -2}],
                   [{"kind": "pace bowler", "b": 16, "r": 11, "w": 1, "im": 1}, {"kind": "spin bowler", "b": 7, "r": 1, "w": 1, "im": -2}])
    assert t["rap"] == {"b": 15, "r": 10, "w": 1, "im": 1.5} and t["pace"]["b"] == 16 and t["sla"]["w"] == 1 and "lap" not in t


def test_the_edge_list_keeps_the_surest_each_way_and_says_how_many_there_are():
    rows = [{"bat": f"b{i}", "bowl": "x", "b": 1000 if i == 9 else 20, "r": 1, "w": 1, "im": float(20 - i)} for i in range(20)] + [{"bat": "low", "bowl": "x", "b": 20, "r": 1, "w": 1, "im": -90.0}]
    out = mp.edge_list(rows, True, 0.02)
    assert out["n"] == 21 and len(out["rows"]) == 14 and out["rows"][-1]["bat"] == "low" and out["rows"] == sorted(out["rows"], key=lambda r: -r["v"])
    tests = mp.edge_list([{"bat": "a", "bowl": "m", "b": 207, "r": 89, "w": 4, "x": 1.58}, {"bat": "b", "bowl": "m", "b": 90, "r": 80, "w": 0, "x": 2.0}], False, 0)["rows"]
    assert [(r["bat"], r["v"], r["p"]) for r in tests] == [("b", 2.0, 0.1353), ("a", -2.42, pytest.approx(0.076, abs=.002))]


def test_run_outs_count_only_when_asked():
    x = {"b": 100, "r": 50, "w": 1, "dots": 60, "bounds": 5, "fours": 5, "sixes": 0, "ctl": 80.0, "ctln": 100, "sd": 1.0}
    assert mp.line(x)["av"] == 50 and mp.line(x, 1)["av"] == 25 and mp.line(x)["fs"] == 20 and "im" not in mp.line(x)


def test_small_squares_and_areas_are_left_out():
    assert mp.cells([{"line": "a", "length": "b", "b": 5, "r": 1, "w": 0}, {"line": "a", "length": "c", "b": 6, "r": 1, "w": 0}], mp.MIN_GROUP_BALLS) == [["a", "c", 6, 1, 0]]
    assert mp.areas([{"zone": 0, "b": 50, "r": 1}, {"zone": 3, "b": 5, "r": 1}, {"zone": 4, "b": 6, "r": 2}], mp.MIN_GROUP_BALLS) == [[4, 6, 2]]


def test_the_nightly_frames_are_the_ones_the_page_asks_for(monkeypatch):
    sides(monkeypatch, bat="Kohli")  # the name lookups, stubbed
    asked = []
    monkeypatch.setattr(mp, "shared_scan", lambda db, fmt, w, splits: asked.append((w.sql, repr(sorted(w.params.items())), tuple(splits))) or {s: [] for s in splits})
    assert mp.warm(None) == 32
    warmed = set(asked)
    asked.clear()
    row = {"b": 660, "r": 763, "w": 10, "dots": 200, "bounds": 70, "fours": 47, "sixes": 27, "ctl": 500.0, "ctln": 600, "placed": 0, "placed4": 0, "mb": 660, "sd": 1.4, "im": -94.0, "raa": -168.0, "waa": 20.0, "wpa": -.8, "sdi": 2.2, "sda": 1.4}
    monkeypatch.setattr(mp, "scan", lambda db, fmt, w, splits, metrics=True: {**{s: [] for s in splits}, "all": [row], "hand": [{**row, "hand": "RHB"}], "kind": [{**row, "kind": "spin bowler"}], "year": [{**row, "year": 2020}]})
    monkeypatch.setattr(mp, "spots", lambda *a: {})
    monkeypatch.setattr(mp, "names_of", lambda *a: {})
    page = mp.build(None, mp.Ask("T20", bat="Kohli", bowl_type="sla", league="IPL"))
    assert page["bl"] == "fieldRHB" and [a for a in asked if a[2] == mp.EVERYONE] and all(a in warmed for a in asked if a[2] == mp.EVERYONE)
