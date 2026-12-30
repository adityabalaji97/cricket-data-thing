"""What the query builder compares an answer with (services/usual.py)."""
from services import usual as u

Q = {"fmt": "T20", "gender": "male"}


def test_what_has_a_usual():
    assert u.subject({**Q, "batters": ["Virat Kohli"], "bowl_kind": ["spin bowler"]}) == ("player", "bat", "Virat Kohli")
    assert u.subject({**Q, "bowlers": ["Jasprit Bumrah"], "group_by": ["phase"]}) == ("player", "bowl", "Jasprit Bumrah")
    assert u.subject({**Q, "venue": "Adelaide Oval", "group_by": ["bowl_kind"]}) == ("ground", "bat", "Adelaide Oval")
    assert u.subject({**Q, "bowling_teams": ["Adelaide Strikers"]}) == ("team", "bowl", "Adelaide Strikers")
    for no in ({"batters": ["A", "B"]}, {"batters": ["A"], "dismissal": ["caught"]}, {"batters": ["A"], "min_runs": 50}, {"fmt": "ALL", "batters": ["A"]}, {"batters": ["A"], "group_by": ["match_id"]},
               {"bowlers": ["A"], "group_by": ["batter"]}, {"query_mode": "team_innings", "batting_teams": ["A"]}, {}):
        assert u.subject({**Q, **no}) is None


def row(name, year, balls, runs, wickets, comp="IPL", **more):
    return {"batter": name, "batting_team": name, "venue": name, "year": year, "balls": balls, "runs": runs, "wickets": wickets, "competition": comp, "innings_count": 1, **more}


def test_each_year_counts_by_the_balls_he_had_in_it():
    def run(db, **q):
        if q.get("limit") == u.POOL + 1:
            return {"data": [row(f"P{i}", 0, 1, 0, 0) for i in range(12)] + [row("Him", 0, 1, 0, 0)]}
        if q["batters"] == ["Him"]:
            return {"data": [row("Him", 2015, 100, 100, 1), row("Him", 2025, 300, 450, 9)]}
        assert "Him" not in q["batters"] and len(q["batters"]) == 12
        return {"data": [row("", 2015, 1000, 1200, 50), row("", 2025, 1000, 1600, 40)]}
    out = u.usual(None, {**Q, "batters": ["Him"], "group_by": ["format"]}, run=run)
    assert out["of"] == "player" and out["others"] == 12
    r = out["rows"][0]
    assert r["strike_rate"] == 150.0                                   # (120 x 100 + 160 x 300) / 400
    assert r["average"] == round(1.5 / ((0.05 * 100 + 0.04 * 300) / 400), 2)


def test_a_full_member_is_set_against_full_members():
    def run(db, **q):
        if q.get("batting_teams"):
            return {"data": [row("India", 2025, 400, 640, 20, "T20I")]}
        return {"data": [row("India", 2025, 400, 640, 20, "T20I"), row("Australia", 2025, 500, 700, 25, "T20I"), row("Indonesia", 2025, 5000, 4000, 400, "T20I")]}
    out = u.usual(None, {**Q, "batting_teams": ["India"]}, run=run)
    assert out["rows"][0]["strike_rate"] == 140.0 and out["others"] == 1
    assert u.usual(None, {**Q, "batting_teams": ["Indonesia"]}, run=lambda db, **q: {"data": [row("Indonesia", 2025, 400, 300, 20, "T20I"), row("India", 2025, 400, 300, 20, "T20I")]})["of"] is None


def test_the_same_question_is_worked_out_once(monkeypatch):
    seen = []
    monkeypatch.setattr("services.page_builds.get_or_build", lambda db, key, build, patience=0: seen.append(key) or {"of": "player"})
    base = {**Q, "batters": ["Virat Kohli"], "group_by": ["format"], "leagues": [], "end_date": None}
    u.get(None, {**base, "limit": 1000, "rank_by": "impact"})
    u.get(None, {**base, "limit": 50, "offset": 0, "group_by": []})
    assert seen[0] == seen[1]
    assert u.get(None, {**Q, "group_by": ["batter"]}) == {"of": None} and len(seen) == 2   # nobody named: nothing to build
