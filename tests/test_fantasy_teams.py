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


def test_joining_late_counts_from_the_next_day_and_then_only_transfers(db, pool, person):  # noqa: F811
    first, second = pool
    assert svc.save(db, person, first, AFTER)["counts_from"] == "2027-03-11"
    assert svc.save(db, person, first, AFTER)["players"] == first  # the same team again is no change
    with pytest.raises(svc.TeamError) as e:
        svc.save(db, person, second, AFTER)
    assert e.value.status == 409 and "transfers" in str(e.value)
    assert svc.team(db, person)["players"] == first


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
