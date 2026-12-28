"""Batter v bowler shares line, length, zone and control only for groups of six or more balls (services/tracking_guard.py)."""
from services import matchup


def _fake(rows):
    def query(db, fmt, group_by, **params):
        return [dict(r) for r in rows.get(tuple(group_by), [])]
    return query


def _rows(balls):
    return {
        ("batter", "bowler"): [{"batter": "A", "bowler": "B", "balls": balls, "runs": 9, "wickets": 1, "control_percentage": 50}],
        ("bowl_kind", "bat_hand"): [{"bowl_kind": "pace bowler", "bat_hand": "RHB", "balls": balls}],
        ("line", "length"): [{"line": "OUTSIDE_OFFSTUMP", "length": "FULL", "balls": 6, "runs": 5},
                             {"line": "OUTSIDE_OFFSTUMP", "length": "SHORT", "balls": 5, "runs": 4}],
        ("wagon_zone",): [{"wagon_zone": 3, "balls": 5, "runs": 5}, {"wagon_zone": 4, "balls": 7, "runs": 4}],
        ("year",): [{"year": 2024, "balls": 3, "runs": 2}],
    }


def test_small_tracked_groups_are_left_out(monkeypatch):
    monkeypatch.setattr(matchup, "_query", _fake(_rows(12)))
    page = matchup.build_matchup(None, "A", "B")
    assert [c["length"] for c in page["cells"]] == ["FULL"]
    assert [z["zone"] for z in page["zones"]] == [4]
    assert page["overall"]["false_shot_percentage"] == 50
    assert page["years"][0]["balls"] == 3  # scorecard facts are not tracking data


def test_control_is_hidden_for_a_pair_with_few_balls(monkeypatch):
    monkeypatch.setattr(matchup, "_query", _fake(_rows(5)))
    assert matchup.build_matchup(None, "A", "B")["overall"]["false_shot_percentage"] is None


def test_shots_that_share_a_spot_keep_their_runs():
    rows = [{"wagon_x": 10, "wagon_y": 20, "balls": 3, "runs": 7, "fours": 1, "sixes": 0},
            {"wagon_x": 0, "wagon_y": 0, "balls": 9, "runs": 9}, {"wagon_x": 5, "wagon_y": 5, "balls": 2, "runs": 0}]
    assert matchup._spots(rows) == [[10, 20, 4], [10, 20, 2], [10, 20, 1]]


def test_a_shot_played_to_few_balls_has_no_share():
    rows = lambda **n: [{"shot_family": k, "balls": v} for k, v in n.items()]
    mix = matchup._shot_mix(rows(SWEEP=30, CUT=5, DRIVE=48), rows(SWEEP=330, CUT=230, DRIVE=1500), rows(SWEEP=700, CUT=400, DRIVE=5000))
    by = {r["shot"]: r for r in mix["rows"]}
    assert all(by["CUT"][k] is None for k in ("share", "balls", "runs", "wickets")) and by["SWEEP"]["balls"] == 30
    assert by["SWEEP"]["share"] == 36.1 and by["SWEEP"]["more"] == [1, 1]
    assert matchup._shot_mix(rows(SWEEP=29), rows(SWEEP=900), rows(SWEEP=900)) is None
