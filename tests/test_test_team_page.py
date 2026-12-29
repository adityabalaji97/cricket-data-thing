"""A side's Test page (services/test_team_page.py), without a database."""
from datetime import date
from types import SimpleNamespace

from services import test_team_page as tt


def match(i, winner, city, scores, **outcome):
    teams = list(dict.fromkeys(t for t, _, _ in scores))
    return {"id": i, "date": date(2026, 1, i), "city": city, "team1": teams[0], "team2": teams[1], "winner": winner, "outcome": outcome,
            "innings": [{"innings": n, "team": t, "runs": r, "wickets": w} for n, (t, r, w) in enumerate(scores, 1)]}


def test_results_home_away_and_draws():
    games = tt.games_of([
        match(3, "India", "India", [("India", 500, 7), ("Australia", 200, 10), ("Australia", 210, 10)], declared=[1]),
        match(2, None, "Australia", [("Australia", 400, 10), ("India", 350, 5)], result="draw"),
        match(1, "Australia", "Australia", [("Australia", 400, 10), ("India", 150, 10), ("India", 200, 10)]),
    ], ["India"])
    assert [g["result"] for g in games] == ["won", "drew", "lost"] and games[0]["score"] == "500/7d"
    assert tt.record([g for g in games if not g["home"]]) == {"won": 0, "lost": 1, "drew": 1, "of": 2}
    assert [(r["name"], r["of"]) for r in tt.grouped(games, "country")] == [("Australia", 2), ("India", 1)]
    assert [g["first"] for g in games] == [True, False, False]


def rows(**per_side):
    return [{"side": s, "bowl_kind": k, "runs": runs, "wickets": w} for s, kinds in per_side.items() for k, (runs, w) in kinds.items()]


def test_runs_a_wicket_ranks_batting_high_and_bowling_low():
    data = rows(India={"pace bowler": (3000, 100), "spin bowler": (900, 20)}, Australia={"pace bowler": (2500, 100), "spin bowler": (4000, 100)},
                England={"pace bowler": (3500, 100), "spin bowler": (3000, 100)}, Kenya={"pace bowler": (9000, 100)})
    peers = ["India", "Australia", "England"]
    bat = tt.ranked(data, "side", ["India"], peers, "high")
    assert bat["pace"] == {"value": 30.0, "rank": 2, "of": 3}  # Kenya isn't a peer
    assert "spin" not in bat                                    # 20 wickets is too few to rank
    assert bat["all"]["value"] == 32.5
    assert tt.ranked(data, "side", ["Australia"], peers, "low")["pace"]["rank"] == 1


def test_the_rating_includes_the_latest_result():
    m = lambda y, a, b, winner, ea, eb: SimpleNamespace(date=date(y, 1, 1), team1=a, team2=b, winner=winner, team1_elo=ea, team2_elo=eb)  # noqa: E731
    r = tt.ratings_after([m(2020, "India", "England", "India", 1500, 1500), m(2025, "Australia", "India", "Australia", 1500, 1516)],
                         ["India"], ["India", "England", "Australia"], date(2022, 1, 1))
    assert r["series"] == [{"date": "2025-01-01", "elo": 1499}]  # 1516, less 17 for the loss
    assert (r["now"], r["rank"], r["of"]) == (1499, 2, 3)        # behind Australia, now 1517
    assert tt.ratings_after([], ["India"], [], date(2022, 1, 1)) is None


def test_an_adopted_home_is_home_but_not_in_the_hosts_own_country():
    games = tt.games_of([
        match(3, "Zimbabwe", "United Arab Emirates", [("Zimbabwe", 300, 10), ("Afghanistan", 200, 10)]),
        match(2, "India", "India", [("India", 474, 10), ("Afghanistan", 109, 10)]),
        match(1, "Afghanistan", "India", [("Ireland", 172, 10), ("Afghanistan", 314, 10)]),
    ], ["Afghanistan"])
    assert [g["home"] for g in games] == [True, False, True]


def test_totals_are_written_as_cricket_writes_them():
    from services.team_page import total

    assert [total(191, 7), total(140, 10), total(180, None)] == ["191/7", "140", "180"]
