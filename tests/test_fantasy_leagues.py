"""Leagues (services/fantasy_leagues.py), against the local database inside a transaction that is rolled back."""
from datetime import date

import pytest
from sqlalchemy import text

from services import fantasy_leagues as svc
from services import fantasy_teams
from tests.test_accounts import OURS, browser, db, google, sign_in  # noqa: F401  (fixtures)
from tests.test_fantasy_teams import BEFORE, pool  # noqa: F401


@pytest.fixture(autouse=True)
def late_in_the_year(monkeypatch):
    """These tests put points in January 2027; totals only count days up to today."""
    monkeypatch.setattr(svc, "today", lambda: date(2027, 6, 1))


@pytest.fixture
def people(db, pool):  # noqa: F811
    if db.execute(text("SELECT to_regclass('fantasy_members')")).scalar() is None:
        pytest.skip("needs migration 046")
    return [db.execute(text("INSERT INTO users (email, name) VALUES (:e, 'Real Name') RETURNING id"), {"e": f"p{i}@example.com"}).scalar()
            for i in range(4)]

YEAR = {"game": "year", "started": False, "tournament": None, "most": 100}


def _code(db, league):  # noqa: F811
    return db.execute(text("SELECT code FROM fantasy_leagues WHERE id = :l"), {"l": league}).scalar()


def _points(db, pid, day, impact, classic):  # noqa: F811
    db.execute(text("""INSERT INTO fantasy_points (match_id, pid, match_date, competition, team, impact, classic, classic_complete, breakdown)
        VALUES (:m, :p, :d, 'BBL', 'T', :i, :c, TRUE, '{}')"""), {"m": f"test-{day}", "p": pid, "d": day, "i": impact, "c": classic})


def test_table_counts_only_from_the_day_a_team_counts(db, pool, people):  # noqa: F811
    a, b, c, _ = people
    league = svc.create(db, a, "Sunday Sloggers", "Asha XI")
    for user, name in ((b, "Bilal XI"), (c, "No Team Yet")):
        assert svc.join(db, user, _code(db, league), name) == league
    fantasy_teams.save(db, a, pool[0], BEFORE)
    fantasy_teams.save(db, b, pool[1], date(2027, 1, 9))  # late: counts from the 10th
    assert {r["rank"] for r in svc.table(db, a, league)["table"]} == {None} and svc.mine(db, a)[0]["rank"] is None  # no scores yet
    _points(db, 1, date(2026, 12, 31), 500, 500)  # before the game
    _points(db, 1, date(2027, 1, 1), 10.5, 30)
    _points(db, 21, date(2027, 1, 9), 99, 99)     # the day this team was saved: too early
    _points(db, 21, date(2027, 1, 10), 12.5, 20)
    _points(db, 2, date(2027, 1, 10), None, 7)    # no Impact yet
    t = svc.table(db, a, league)  # one scorer a day, so each is his team's stand-in captain and counts double
    assert [(r["team_name"], r["rank"], r["impact"], r["classic"]) for r in t["table"]] == [
        ("Bilal XI", 1, 25.0, 40.0), ("Asha XI", 2, 21.0, 74.0), ("No Team Yet", None, 0.0, 0.0)]
    assert [r["you"] for r in t["table"]] == [False, True, False]
    assert t["runs"] and not svc.table(db, b, league)["runs"]
    assert svc.mine(db, b)[0].pop("gap") == {"team_name": "Asha XI", "impact": 4.0, "ahead": False}
    assert svc.mine(db, a)[0]["gap"] == {"team_name": "Bilal XI", "impact": 4.0, "ahead": True}
    assert [r["recent"] for r in t["table"]] == [{"day": "2027-01-10", "impact": x} for x in (25.0, 0, 0)]
    assert {k: v for k, v in svc.mine(db, b)[0].items() if k != "gap"} == {"id": league, "name": "Sunday Sloggers", "members": 3, "team_name": "Bilal XI", "rank": 1,
                                  "impact": 25.0, "classic": 40.0, "game": "year"}


def test_the_table_and_the_scores_page_always_agree(db, pool, people):  # noqa: F811
    """Both stop at today: a day still to come is in neither."""
    a, b, *_ = people
    league = svc.create(db, a, "L", "A")
    svc.join(db, b, _code(db, league), "B")
    for user, team in ((a, pool[0]), (b, pool[1])):
        fantasy_teams.save(db, user, team, BEFORE)
    for day in (3, 9, 20):
        _points(db, 1, date(2027, 1, day), 7.5, 10)
        _points(db, 22, date(2027, 1, day), -4.25, 3)
    on = date(2027, 1, 9)
    rows = svc.table(db, a, league, on)["table"]
    assert [r["impact"] for r in rows] == [30.0, -17.0]
    for r in rows:
        page = svc.member(db, a, league, r["member"], on)
        assert (round(page["impact"], 1), page["classic"]) == (r["impact"], r["classic"])


def test_level_teams_share_a_place(db, pool, people):  # noqa: F811
    a, b, c, _ = people
    league = svc.create(db, a, "L", "A")
    svc.join(db, b, _code(db, league), "B")
    svc.join(db, c, _code(db, league), "C")
    for user, team in ((a, pool[0]), (b, pool[0]), (c, pool[1])):
        fantasy_teams.save(db, user, team, BEFORE)
    _points(db, 1, date(2027, 1, 2), 5, 5)
    assert [r["rank"] for r in svc.table(db, a, league)["table"]] == [1, 1, 3]


def test_being_in_two_leagues_never_doubles_a_score(db, pool, people):  # noqa: F811
    a, b, *_ = people
    svc.create(db, a, "One", "A")
    two = svc.create(db, a, "Two", "A")
    svc.join(db, b, _code(db, two), "B")
    fantasy_teams.save(db, a, pool[0], BEFORE)
    _points(db, 1, date(2027, 1, 2), 5, 5)
    assert [(x["name"], x["impact"], x["members"]) for x in svc.mine(db, a)] == [("One", 10.0, 1), ("Two", 10.0, 2)]


def test_nothing_personal_is_shown(db, people):  # noqa: F811
    a, b, *_ = people
    league = svc.create(db, a, "L", "A")
    svc.join(db, b, _code(db, league), "B")
    shown = str(svc.table(db, a, league)) + str(svc.invite(db, _code(db, league), None))
    assert "example.com" not in shown and "Real Name" not in shown and "user_id" not in shown


def test_seeing_a_friends_eleven_only_once_the_game_is_on(db, pool, people):  # noqa: F811
    a, b, c, _ = people
    league = svc.create(db, a, "L", "A")
    svc.join(db, b, _code(db, league), "B")
    fantasy_teams.save(db, a, pool[0], BEFORE)
    who = {r["team_name"]: r["member"] for r in svc.table(db, a, league)["table"]}
    with pytest.raises(svc.LeagueError, match="once the game starts") as e:
        svc.member(db, b, league, who["A"], BEFORE)
    assert e.value.status == 403
    assert svc.member(db, a, league, who["A"], BEFORE)["you"]
    seen = svc.member(db, b, league, who["A"], date(2027, 1, 2))
    assert seen["team_name"] == "A" and len(seen["players"]) == 11 and "example.com" not in str(seen)
    assert svc.member(db, a, league, who["B"], date(2027, 1, 2))["players"] == []  # no 11 picked
    for person, where, member in ((c, league, who["A"]), (a, league, 0), (c, svc.create(db, c, "Mine", "C"), who["A"])):
        with pytest.raises(svc.LeagueError) as e:
            svc.member(db, person, where, member, date(2027, 1, 2))
        assert e.value.status == 404


def test_names(db, people):  # noqa: F811
    a, b, c, _ = people
    league = svc.create(db, a, "  Sunday \n Sloggers ", "The  Yorkers​")
    code = _code(db, league)
    assert svc.table(db, a, league)["name"] == "Sunday Sloggers"
    with pytest.raises(svc.LeagueError, match="already called the yorkers"):
        svc.join(db, b, code, "the yorkers")
    for bad in ("", "   ", "​", "x" * 31):
        with pytest.raises(svc.LeagueError, match="up to 30"):
            svc.join(db, b, code, bad)
    svc.join(db, b, code, "Bouncers")
    with pytest.raises(svc.LeagueError, match="already called"):
        svc.rename(db, b, league, "THE YORKERS")
    svc.rename(db, b, league, "bouncers")  # your own name in another case is fine
    with pytest.raises(svc.LeagueError):
        svc.rename(db, c, league, "Outsider")


def test_joining_again_changes_nothing_and_bad_links_fail(db, people):  # noqa: F811
    a, b, *_ = people
    league = svc.create(db, a, "L", "A")
    code = _code(db, league)
    svc.join(db, b, code, "B")
    assert svc.join(db, b, code, "Something else") == league
    assert len(svc.table(db, a, league)["table"]) == 2
    assert svc.invite(db, code, None) == {"name": "L", "members": 2, "id": None, "run_by": "A", **YEAR}
    assert svc.invite(db, code, b)["id"] == league
    for bad in ("", "aaaaaaaaaa", "'; DROP TABLE users", code + "a"):
        assert svc.invite(db, bad, b) is None
        with pytest.raises(svc.LeagueError):
            svc.join(db, b, bad, "B")


def test_who_runs_it(db, people):  # noqa: F811
    a, b, c, d = people
    league = svc.create(db, a, "L", "A")
    code = _code(db, league)
    svc.join(db, b, code, "B")
    svc.join(db, c, code, "C")
    member = {r["team_name"]: r["member"] for r in svc.table(db, a, league)["table"]}
    for action in (lambda: svc.remove(db, b, league, member["C"]), lambda: svc.new_link(db, b, league)):
        with pytest.raises(svc.LeagueError) as e:
            action()
        assert e.value.status == 403
    with pytest.raises(svc.LeagueError, match="Leave the league"):
        svc.remove(db, a, league, member["A"])
    svc.remove(db, a, league, member["C"])
    with pytest.raises(svc.LeagueError):  # and the old link no longer lets them back
        svc.join(db, c, code, "C")
    for outsider in (c, d):
        with pytest.raises(svc.LeagueError) as e:
            svc.table(db, outsider, league)
        assert e.value.status == 404
    svc.leave(db, a, league)
    assert svc.table(db, b, league)["runs"]  # the next to have joined takes over
    svc.leave(db, b, league)
    assert db.execute(text("SELECT COUNT(*) FROM fantasy_leagues WHERE id = :l"), {"l": league}).scalar() == 0


def test_a_member_of_one_league_cannot_be_removed_through_another(db, people):  # noqa: F811
    a, b, *_ = people
    one, two = svc.create(db, a, "One", "A"), svc.create(db, b, "Two", "B")
    victim = svc.table(db, b, two)["table"][0]["member"]
    with pytest.raises(svc.LeagueError, match="aren't in this league"):
        svc.remove(db, a, one, victim)
    assert svc.table(db, b, two)["table"][0]["member"] == victim


def test_limits(db, people, monkeypatch):  # noqa: F811
    a, b, c, _ = people
    monkeypatch.setattr(svc, "MOST_MEMBERS", 2)
    monkeypatch.setattr(svc, "MOST_LEAGUES", 1)
    league = svc.create(db, a, "L", "A")
    svc.join(db, b, _code(db, league), "B")
    with pytest.raises(svc.LeagueError, match="full"):
        svc.join(db, c, _code(db, league), "C")
    with pytest.raises(svc.LeagueError, match="leave one"):
        svc.create(db, a, "Another", "A")


def test_over_the_api(browser, google, db, people):  # noqa: F811
    host, friend = browser(), browser()
    sign_in(host, google)
    assert host.post("/fantasy/leagues", json={"name": "L", "team_name": "A"}).status_code == 403  # not from our page
    league = host.post("/fantasy/leagues", json={"name": "L", "team_name": "A"}, headers=OURS).json()["id"]
    code = host.get(f"/fantasy/leagues/{league}").json()["code"]
    r = friend.get(f"/fantasy/invite/{code}")  # no sign-in yet
    assert r.json() == {"name": "L", "members": 1, "id": None, "run_by": "A", **YEAR} and r.headers["cache-control"] == "private, no-store"
    assert friend.get("/fantasy/invite/aaaaaaaaaa").status_code == 404
    assert friend.post("/fantasy/join", json={"code": code, "team_name": "B"}, headers=OURS).status_code == 401
    google.person = {"sub": "g-2", "email": "b@example.com", "name": "Bilal"}
    sign_in(friend, google)
    assert friend.get(f"/fantasy/leagues/{league}").status_code == 404
    r = friend.post("/fantasy/join", json={"code": code, "team_name": "a"}, headers=OURS)
    assert r.status_code == 422 and "already called" in r.json()["detail"]
    assert friend.post("/fantasy/join", json={"code": code, "team_name": "B"}, headers=OURS).json() == {"id": league}
    assert [x["members"] for x in friend.get("/fantasy/leagues").json()["leagues"]] == [2]
    assert friend.post(f"/fantasy/leagues/{league}/link", headers=OURS).status_code == 403
    assert friend.post(f"/fantasy/leagues/{league}/name", json={"team_name": "Bee"}, headers=OURS).status_code == 200
    assert host.post("/account/delete", json={"confirm": "delete"}, headers=OURS).status_code == 200
    assert friend.get(f"/fantasy/leagues/{league}").json()["runs"]  # the league outlives the person who started it


def test_the_race_adds_up_day_by_day():
    from datetime import date

    from services.fantasy_leagues import _line

    days = [{"day": date(2027, 1, 3), "impact": -2.25}, {"day": date(2027, 1, 1), "impact": 10.1}]
    assert _line(days) == [["2027-01-01", 10.1], ["2027-01-03", 7.8]]
    assert _line([]) == []
