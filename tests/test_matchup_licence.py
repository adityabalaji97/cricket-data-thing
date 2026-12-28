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
