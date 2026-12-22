"""Picking and saving a year team (services/fantasy_teams.py, routers/fantasy.py), against the local database inside a
transaction that is rolled back."""
from datetime import date

import pytest
from sqlalchemy import text

from services import fantasy_teams as svc
from tests.test_accounts import OURS, browser, db, google, sign_in  # noqa: F401  (fixtures)

BEFORE, AFTER = date(2026, 12, 28), date(2027, 3, 10)
SHAPE = ["WK"] + ["BAT"] * 4 + ["AR"] * 2 + ["BOWL"] * 4
COUNTRIES = ["India", "England", "Australia"]


@pytest.fixture
def pool(db):  # noqa: F811
    """Two legal 11s of made-up players (1-11 and 21-31) and a few who break one rule each."""
    if db.execute(text("SELECT to_regclass('fantasy_teams')")).scalar() is None:
        pytest.skip("needs migration 045")
    db.execute(text("DELETE FROM fantasy_prices"))
    db.execute(text("DELETE FROM player_roles"))
    rows = [(base + i, role, COUNTRIES[i % 3], 9.0) for base in (1, 21) for i, role in enumerate(SHAPE)]
    rows += [(50, "BOWL", "India", 12.5), (51, "WK", "England", 5.0), (52, "BOWL", None, 5.0)]
    for pid, role, country, price in rows:
        db.execute(text("INSERT INTO player_roles (pid, name, role, country, basis) VALUES (:p, :n, :r, :c, '{}')"),
                   {"p": pid, "n": f"Player {pid}", "r": role, "c": country})
        db.execute(text("INSERT INTO fantasy_prices (game, season, pid, price, basis) VALUES ('year', '2027', :p, :c, '{}')"), {"p": pid, "c": price})
    return list(range(1, 12)), list(range(21, 32))


@pytest.fixture
def person(db):  # noqa: F811
    return db.execute(text("INSERT INTO users (email, name) VALUES ('t@example.com', 'T') RETURNING id")).scalar()


def test_save_and_change_before_the_start(db, pool, person):  # noqa: F811
    first, second = pool
    assert svc.team(db, person) is None
    saved = svc.save(db, person, first, BEFORE)
    assert saved["players"] == first and saved["counts_from"] == "2027-01-01"
    assert svc.save(db, person, second, BEFORE)["players"] == second
    assert db.execute(text("SELECT COUNT(*) FROM fantasy_team_players")).scalar() == 11  # nothing left behind


def test_joining_late_counts_from_the_next_day(db, pool, person):  # noqa: F811
    first, second = pool
    saved = svc.save(db, person, first, AFTER)
    assert saved["counts_from"] == "2027-03-11" and not saved["counting"] and saved["transfers_left"] is None
    assert svc.save(db, person, second, AFTER)["players"] == second  # nothing has counted yet, so still free
    assert svc.team(db, person, date(2027, 3, 11))["transfers_left"] == 3
    with pytest.raises(svc.TeamError, match="3 transfers left and this needs 11"):
        svc.save(db, person, first, date(2027, 3, 11))
    assert svc.team(db, person, date(2027, 3, 11))["players"] == second


@pytest.mark.parametrize("first,made,on,left", [
    (date(2027, 1, 1), {}, date(2027, 1, 31), 3),
    (date(2027, 1, 1), {(2027, 1): 1}, date(2027, 2, 1), 5),
    (date(2027, 1, 1), {}, date(2027, 6, 1), 6),                              # never more than six held
    (date(2027, 1, 1), {(2027, 3): 6}, date(2027, 4, 2), 3),
    (date(2027, 1, 1), {(2027, 1): 3, (2027, 2): 3}, date(2027, 2, 28), 0),
    (date(2027, 11, 20), {}, date(2027, 12, 1), 6),
    (date(2027, 12, 5), {(2027, 12): 2}, date(2028, 1, 1), 4),                # over a year's end
    (date(2027, 2, 1), {}, date(2027, 1, 31), 3),                             # before it counts
])
def test_transfers_left(first, made, on, left):
    assert svc.transfers_left(first, made, on) == left


def _swap(db, person, on, *pairs):  # noqa: F811
    now = svc.team(db, person, on)["players"]
    return svc.save(db, person, [dict(pairs).get(p, p) for p in now], on)


def test_transfers_count_from_tomorrow_and_the_past_stays(db, pool, person):  # noqa: F811
    first, second = pool
    svc.save(db, person, first, BEFORE)
    day = date(2027, 1, 20)
    t = _swap(db, person, day, (1, 21), (2, 22))
    assert t["transfers_left"] == 1 and t["today"] == {"in": [21, 22], "out": [1, 2]}
    t = _swap(db, person, day, (22, 2), (3, 23))  # changing your mind the same day: 2 is back, 3 goes instead
    assert t["transfers_left"] == 1 and t["today"] == {"in": [21, 23], "out": [1, 3]}
    assert svc.save(db, person, first, day)["today"] is None and svc.team(db, person, day)["transfers_left"] == 3  # undone
    _swap(db, person, day, (1, 21))
    after = svc.team(db, person, date(2027, 1, 21))
    assert after["today"] is None and after["transfers_left"] == 2 and 21 in after["players"] and 1 not in after["players"]
    spells = {r[0]: (r[1], r[2]) for r in db.execute(text("SELECT pid, from_day, to_day FROM fantasy_team_players WHERE pid IN (1, 21)"))}
    assert spells == {1: (date(2027, 1, 1), day), 21: (date(2027, 1, 21), None)}
    _swap(db, person, date(2027, 1, 25), (21, 1))  # and he can come back later, as another transfer
    assert svc.team(db, person, date(2027, 1, 26))["transfers_left"] == 1
    assert db.execute(text("SELECT COUNT(*) FROM fantasy_team_players WHERE pid = 1")).scalar() == 2


def test_running_out_and_breaking_the_rules(db, pool, person):  # noqa: F811
    svc.save(db, person, pool[0], BEFORE)
    day = date(2027, 1, 20)
    with pytest.raises(svc.TeamError, match="3 transfers left and this needs 4, so put someone back"):
        _swap(db, person, day, (1, 21), (2, 22), (3, 23), (4, 24))
    _swap(db, person, day, (1, 21), (2, 22), (3, 23))
    with pytest.raises(svc.TeamError, match="no transfers left and this needs 1"):
        _swap(db, person, date(2027, 1, 21), (4, 24))
    assert _swap(db, person, date(2027, 2, 1), (4, 24))["transfers_left"] == 2
    with pytest.raises(svc.TeamError, match="keepers"):  # a transfer must still leave a legal 11
        _swap(db, person, date(2027, 2, 2), (21, 25))


@pytest.mark.parametrize("change,says", [
    (lambda t: t[:10], "needs 11"), (lambda t: t[:10] + [t[0]], "twice"), (lambda t: t[:10] + [999], "isn't in this year's game"),
    (lambda t: t[:10] + [50], "credits"), (lambda t: t[:10] + [52], "country"), (lambda t: [], "needs 11"),
])
def test_the_server_refuses_what_the_rules_refuse(db, pool, person, change, says):  # noqa: F811
    db.execute(text("UPDATE fantasy_prices SET price = 9.5 WHERE pid = 2"))  # 99.5 for the first ten and one at 9.0
    with pytest.raises(svc.TeamError, match=says):
        svc.save(db, person, change(pool[0]), BEFORE)
    assert svc.team(db, person) is None


def test_over_the_api(browser, google, pool, db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(svc, "today", lambda: BEFORE)
    first, second = pool
    client = browser()
    r = client.get("/fantasy-players")  # no sign-in, and the edge may keep it
    db.execute(text("""INSERT INTO fantasy_points (match_id, pid, match_date, competition, team, impact, classic, classic_complete, breakdown) VALUES
        ('a', 1, '2026-03-01', 'IPL', 'x', 12, 1, TRUE, '{"line": {"runs": 40, "balls": 20, "out": true, "wickets": 1, "conceded": 9, "balls_bowled": 6}}'),
        ('b', 1, '2026-03-02', 'IPL', 'x', -2, 1, TRUE, '{"line": {"runs": 10, "balls": 10, "out": true}}'),
        ('c', 1, '2027-01-02', 'BBL', 'x', 5, 1, TRUE, '{"line": {"runs": 99, "balls": 9, "out": true}}')"""))
    r = client.get("/fantasy-players")
    one = next(p for p in r.json()["players"] if p["id"] == 1)
    assert {k: one[k] for k in ("matches", "impact", "runs", "balls", "wickets", "conceded", "balls_bowled", "season_matches", "season_impact")} == {
        "matches": 2, "impact": 10, "runs": 50, "balls": 30, "wickets": 1, "conceded": 9, "balls_bowled": 6, "season_matches": 1, "season_impact": 5}
    assert len(r.json()["players"]) == 25 and "s-maxage" in r.headers["cache-control"] and r.json()["starts"] == "2027-01-01"
    db.execute(text("ALTER TABLE fantasy_prices RENAME TO fantasy_prices_kept"))
    db.execute(text("CREATE TABLE fantasy_prices (LIKE fantasy_prices_kept)"))
    assert client.get("/fantasy-players").headers["cache-control"] == "no-store"  # an empty list is never kept
    db.execute(text("DROP TABLE fantasy_prices"))
    db.execute(text("ALTER TABLE fantasy_prices_kept RENAME TO fantasy_prices"))
    assert client.get("/fantasy/team").status_code == 401
    assert client.post("/fantasy/team", json={"players": first}, headers=OURS).status_code == 401
    sign_in(client, google)
    assert client.get("/fantasy/team").json() == {"team": None}
    assert client.post("/fantasy/team", json={"players": first}).status_code == 403  # not from our page
    r = client.post("/fantasy/team", json={"players": first}, headers=OURS)
    assert r.json()["team"]["players"] == first and r.headers["cache-control"] == "private, no-store"
    r = client.post("/fantasy/team", json={"players": first[:10]}, headers=OURS)
    assert r.status_code == 422 and r.json()["detail"] == "Your team has 10 players and needs 11."
    other = browser()  # the same person on another device, and somebody else
    sign_in(other, google)
    assert other.get("/fantasy/team").json()["team"]["players"] == first
    google.person = {"sub": "g-9", "email": "z@example.com", "name": "Zed"}
    stranger = browser()
    sign_in(stranger, google)
    assert stranger.get("/fantasy/team").json() == {"team": None}
    assert client.post("/account/delete", json={"confirm": "delete"}, headers=OURS).status_code == 200
    assert db.execute(text("SELECT COUNT(*) FROM fantasy_teams")).scalar() == 0
