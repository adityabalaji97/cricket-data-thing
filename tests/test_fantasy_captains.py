"""Captains, match days and team scores (services/fantasy_captains.py), and the schedule they rest on
(scripts/sync_fantasy_fixtures.py)."""
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from services import fantasy_captains as svc
from services import fantasy_teams
from sync_fantasy_fixtures import fixture, save
from tests.test_accounts import OURS, browser, db, google, sign_in  # noqa: F401  (fixtures)
from tests.test_fantasy_teams import BEFORE, pool  # noqa: F401


def utc(day, hour, minute=0, month=1):
    return datetime(2027, month, day, hour, minute, tzinfo=timezone.utc)


# ---- who counts double ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("plays,chosen,order,captain", [
    ({1: utc(5, 8), 2: utc(5, 14)}, (2, utc(5, 7)), [1, 2, 3], 2),       # chosen in time
    ({1: utc(5, 8), 2: utc(5, 14)}, (2, utc(5, 13, 59)), [1, 2, 3], 2),  # up to his own first ball
    ({1: utc(5, 8), 2: utc(5, 14)}, (2, utc(5, 14)), [1, 2, 3], 1),      # not from it: the order decides
    ({1: utc(5, 8), 2: utc(5, 14)}, (3, utc(5, 7)), [3, 2, 1], 2),       # the one chosen doesn't play
    ({1: utc(5, 8), 2: utc(5, 14)}, None, [3, 2, 1], 2),                 # nobody chosen
    ({2: None}, (2, utc(5, 20)), [1, 2], 2),                             # start unknown: take their word
    ({}, (2, utc(5, 7)), [1, 2], None),                                  # nobody plays
])
def test_captain_on(plays, chosen, order, captain):
    assert svc.captain_on(plays, chosen, order) == captain


def test_order_on():
    prices = {1: 5.0, 2: 9.0, 3: 9.0, 4: 12.0}
    assert svc.order_on([], date(2027, 1, 5), prices) == [4, 2, 3, 1]  # dearest first until they arrange it
    orders = [(date(2027, 1, 3), [1, 2, 3, 4]), (date(2027, 1, 6), [3, 9, 1])]
    assert svc.order_on(orders, date(2027, 1, 5), prices) == [1, 2, 3, 4]
    assert svc.order_on(orders, date(2027, 1, 6), prices) == [3, 1, 4, 2]  # 9 has left; the unplaced follow by price
    assert svc.order_on(orders, date(2027, 1, 2), prices) == [4, 2, 3, 1]


# ---- the schedule -----------------------------------------------------------------------------------------------------------

def _event(league, sides, start="2027-01-17T13:30:00Z", cls="0"):
    return {"id": 77, "league": league, "date": start, "class": {"internationalClassId": cls}, "competitors": [{"displayName": s} for s in sides]}


def test_which_matches_count():
    f = fixture(_event("SA20", ["Sunrisers Eastern Cape", "Pretoria Capitals"]))
    assert f["competition"] == "SA20" and f["match_id"] == "77" and f["match_day"] == date(2027, 1, 17)
    assert fixture(_event("Twenty20 Cup (England)", ["Kent", "Essex"]))["competition"] == "T20 Blast"
    assert fixture(_event("Lanka Premier League", ["Dambulla Sixers", "Jaffna Kings"]))["team1"] == "Dambulla Thunders"
    assert fixture(_event("Sri Lanka tour of New Zealand 2026/27", ["New Zealand", "Sri Lanka"], cls="3"))["competition"] == "T20I"
    for no in (_event("Women's Premier League", ["Mumbai Indians Women", "UP Warriorz Women"]), _event("Indian Street Premier League", ["A", "B"]),
               _event("Tour", ["India", "Nepal"], cls="3"), _event("Tour", ["India", "England"], cls="10"), _event("Tour", ["India", "England"], cls="2"),
               _event("Big Bash League", ["TBC", "TBC"]), _event("Big Bash League", ["Hobart Hurricanes"])):
        assert fixture(no) is None


def test_an_evening_in_the_caribbean_is_the_next_day_in_india():
    f = fixture(_event("Caribbean Premier League", ["Barbados Royals", "Guyana Amazon Warriors"], start="2027-08-20T23:00:00Z"))
    assert f["match_day"] == date(2027, 8, 21)


# ---- against the local database ---------------------------------------------------------------------------------------------

@pytest.fixture
def person(db, pool):  # noqa: F811
    if db.execute(text("SELECT to_regclass('fantasy_fixtures')")).scalar() is None:
        pytest.skip("needs migration 047")
    db.execute(text("DELETE FROM fantasy_fixtures"))  # real ones may be loaded; these tests bring their own
    user = db.execute(text("INSERT INTO users (email) VALUES ('t@example.com') RETURNING id")).scalar()
    fantasy_teams.save(db, user, pool[0], BEFORE)
    for pid, team in ((1, "Sixers"), (2, "Heat"), (3, "India")):  # last season's sides
        db.execute(text("""INSERT INTO fantasy_points (match_id, pid, match_date, competition, team, impact, classic, classic_complete, breakdown)
            VALUES ('old', :p, '2026-02-01', :c, :t, 0, 0, TRUE, '{}')"""), {"p": pid, "t": team, "c": "T20I" if team == "India" else "BBL"})
    return user


def _team(db, user):  # noqa: F811
    return db.execute(text("SELECT id FROM fantasy_teams WHERE user_id = :u"), {"u": user}).scalar()


def _match(db, match, starts, comp="BBL", sides=("Sixers", "Thunder"), points=()):  # noqa: F811
    save(db, [{"match_id": match, "starts_at": starts, "match_day": starts.astimezone(fantasy_teams.IST).date(), "competition": comp,
               "team1": sides[0], "team2": sides[1]}])
    for pid, impact, classic in points:
        db.execute(text("""INSERT INTO fantasy_points (match_id, pid, match_date, competition, team, impact, classic, classic_complete, breakdown)
            VALUES (:m, :p, :d, :c, 'x', :i, :k, TRUE, '{"line": {"runs": 9}}')"""),
                   {"m": match, "p": pid, "d": starts.date(), "c": comp, "i": impact, "k": classic})


def test_the_captain_doubles_all_his_matches_that_day_up_or_down(db, person):  # noqa: F811
    team = _team(db, person)
    _match(db, "a", utc(5, 8), points=[(1, 10, 30), (2, -4, 5)])
    _match(db, "b", utc(5, 14), comp="T20I", sides=("India", "England"), points=[(2, -6, 2), (3, 20, 50)])
    svc.choose(db, person, date(2027, 1, 5), 2, now=utc(5, 5))
    day = svc.team_days(db, [team])[team][0]
    assert day["captain"] == 2 and day["impact"] == (10 - 4 - 6 + 20) - 10 and day["classic"] == 87 + 7
    assert {p["pid"]: (p["impact"], len(p["matches"])) for p in day["players"]} == {1: (10, 1), 2: (-10, 2), 3: (20, 1)}


def test_days_are_indian_days_at_both_ends(db, pool):  # noqa: F811
    """A match on 31 December in the Caribbean starts on 1 January in India, and counts; the ground's date alone would drop it."""
    user = db.execute(text("INSERT INTO users (email) VALUES ('u@example.com') RETURNING id")).scalar()
    fantasy_teams.save(db, user, pool[0], BEFORE)
    team = _team(db, user)
    _match(db, "late", datetime(2026, 12, 31, 23, 0, tzinfo=timezone.utc), comp="CPL", points=[(1, 7, 7)])
    _match(db, "early", datetime(2026, 12, 31, 14, 0, tzinfo=timezone.utc), points=[(1, 99, 99)])
    assert [(d["day"], d["impact"]) for d in svc.team_days(db, [team])[team]] == [(date(2027, 1, 1), 14)]
    db.execute(text("UPDATE fantasy_team_players SET to_day = '2027-01-01' WHERE team_id = :t AND pid = 1"), {"t": team})
    _match(db, "after", utc(1, 23), comp="CPL", points=[(1, 50, 50)])  # 2 January in India: he has left
    assert [d["day"] for d in svc.team_days(db, [team])[team]] == [date(2027, 1, 1)]


def test_impact_still_to_come(db, person):  # noqa: F811
    team = _team(db, person)
    _match(db, "a", utc(5, 8), points=[(1, None, 30)])
    day = svc.team_days(db, [team])[team][0]
    assert day["pending"] and day["impact"] == 0 and day["classic"] == 60


def test_the_days_ahead_and_the_lock(db, person):  # noqa: F811
    _match(db, "a", utc(5, 8))                                                                  # player 1's side
    _match(db, "b", utc(5, 13), comp="T20I", sides=("England", "India"))                        # player 3's
    _match(db, "c", utc(5, 3), sides=("Stars", "Renegades"))                                    # nobody's: doesn't lock the day
    _match(db, "d", utc(7, 8), comp="SA20", sides=("Sixers", "Heat"))                           # same names, another league
    a = svc.ahead(db, person, now=utc(5, 7, 59))
    assert [d["day"] for d in a["days"]] == ["2027-01-05"]
    day = a["days"][0]
    assert (day["locked"], day["locks_at"], day["captain"]) == (False, "2027-01-05T08:00:00+00:00", None)
    assert [p["pid"] for p in day["players"]] == [1, 3] and day["players"][1]["matches"][0]["against"] == "England"
    assert day["stand_in"] == 1 and len(a["order"]) == 11
    svc.choose(db, person, date(2027, 1, 5), 3, now=utc(5, 7, 59))
    assert svc.ahead(db, person, now=utc(5, 8))["days"][0]["captain"] == 3
    with pytest.raises(fantasy_teams.TeamError, match="locked") as e:  # his own match is still to come, but the day has started
        svc.choose(db, person, date(2027, 1, 5), 1, now=utc(5, 8))
    assert e.value.status == 409 and svc.ahead(db, person, now=utc(5, 8))["days"][0]["locked"]


def test_who_and_when_can_be_chosen(db, person):  # noqa: F811
    svc.choose(db, person, date(2027, 1, 1), 5, now=datetime(2026, 12, 28, tzinfo=timezone.utc))  # before the game starts, for its first day
    for day, pid in ((date(2027, 1, 4), 1), (date(2027, 1, 20), 1), (date(2027, 1, 5), 21)):  # past, too far ahead, not in the 11
        with pytest.raises(fantasy_teams.TeamError):
            svc.choose(db, person, day, pid, now=utc(5, 5))
    stranger = db.execute(text("INSERT INTO users (email) VALUES ('s@example.com') RETURNING id")).scalar()
    with pytest.raises(fantasy_teams.TeamError, match="Pick your 11 first"):
        svc.ahead(db, stranger)


def test_a_new_order_never_changes_a_day_that_has_started(db, person, pool):  # noqa: F811
    team, mine = _team(db, person), pool[0]
    _match(db, "a", utc(5, 8), points=[(1, 10, 0), (2, 50, 0)])
    _match(db, "b", utc(6, 8), points=[(1, 10, 0), (2, 50, 0)])
    assert svc.save_order(db, person, [1] + mine[1:], now=utc(5, 7)) == date(2027, 1, 5)
    assert svc.save_order(db, person, [2, 1] + mine[2:], now=utc(5, 9)) == date(2027, 1, 6)  # after seeing player 2's fifty
    assert [d["captain"] for d in svc.team_days(db, [team])[team]] == [1, 2]
    for bad in (mine[:10], mine[:10] + [99], mine[:10] + [mine[0]]):
        with pytest.raises(fantasy_teams.TeamError, match="has changed"):
            svc.save_order(db, person, bad, now=utc(5, 7))


def test_an_order_waits_if_any_counted_match_has_started(db, person, pool):  # noqa: F811
    """Not only those the 11 were expected in: a player who has moved clubs may be in it."""
    _match(db, "c", utc(5, 3), sides=("Stars", "Renegades"))
    assert svc.save_order(db, person, pool[0], now=utc(5, 2)) == date(2027, 1, 5)
    assert svc.save_order(db, person, pool[0][::-1], now=utc(5, 4)) == date(2027, 1, 6)


def test_a_moved_match_moves_and_a_cancelled_one_goes(db, person):  # noqa: F811
    row = {"match_id": "m1", "starts_at": utc(5, 8, month=6), "match_day": date(2027, 6, 5), "competition": "BBL", "team1": "A", "team2": "B"}
    assert save(db, [row, {**row, "match_id": "m2"}, {**row, "match_id": "m3"}]) == (3, 0)
    assert save(db, [row]) == (0, 0)  # the same again changes nothing, and without a full answer nothing is dropped
    db.execute(text("""INSERT INTO fantasy_points (match_id, pid, match_date, competition, team, classic, classic_complete, breakdown)
        VALUES ('m3', 1, '2027-06-05', 'BBL', 'A', 0, TRUE, '{}')"""))
    assert save(db, [{**row, "starts_at": utc(6, 8, month=6), "match_day": date(2027, 6, 6)}], date(2027, 6, 1), date(2027, 6, 9)) == (1, 1)
    assert {r[0]: r[1] for r in db.execute(text("SELECT match_id, match_day FROM fantasy_fixtures"))} == {"m1": date(2027, 6, 6), "m3": date(2027, 6, 5)}


def test_breakdown_adds_up_and_keeps_transfers_quiet(db, person, pool):  # noqa: F811
    team, mine = _team(db, person), pool[0]
    _match(db, "a", utc(5, 8), points=[(1, 10.25, 30), (2, -4.5, 5)])
    _match(db, "b", utc(6, 8), points=[(1, 3, 1), (3, 20, 50)])
    svc.choose(db, person, date(2027, 1, 5), 2, now=utc(5, 5))
    fantasy_teams.save(db, person, [21] + mine[1:], date(2027, 1, 6))  # 1 out, 21 in, from the 7th
    b = svc.breakdown(db, team, date(2027, 1, 6))
    assert [d["day"] for d in b["days"]] == ["2027-01-06", "2027-01-05"]
    assert b["impact"] == round(sum(p["impact"] for p in b["players"]), 2) == round(sum(d["impact"] for d in b["days"]), 2)
    assert b["classic"] == sum(p["classic"] for p in b["players"]) == sum(d["classic"] for d in b["days"])
    by = {p["pid"]: p for p in b["players"]}
    assert (by[2]["impact"], by[2]["captained"], by[2]["matches"]) == (-9.0, 1, 1)
    assert 21 not in by and not by[1]["out"]
    assert b["days"][0]["players"][0]["matches"][0]["line"] == {"runs": 9}
    later = {p["pid"]: p for p in svc.breakdown(db, team, date(2027, 1, 7))["players"]}
    assert 21 in later and later[1]["out"] == "2027-01-06" and later[1]["impact"] == by[1]["impact"]


def test_over_the_api(browser, google, db, person, pool):  # noqa: F811
    client = browser()
    assert client.get("/fantasy/captain").status_code == 401
    sign_in(client, google)
    assert client.get("/fantasy/captain").status_code == 404  # no 11 yet
    assert client.post("/fantasy/team", json={"players": pool[1]}, headers=OURS).status_code == 200
    r = client.get("/fantasy/captain")
    assert len(r.json()["order"]) == 11 and r.headers["cache-control"] == "private, no-store"
    assert client.post("/fantasy/captain", json={"day": "2027-01-01", "player": 21}).status_code == 403
    assert client.post("/fantasy/captain", json={"day": "2027-01-01", "player": 1}, headers=OURS).status_code == 422
    assert client.post("/fantasy/captain-order", json={"players": pool[1][::-1]}, headers=OURS).json()["from_day"] >= "2027-01-01"
    assert [p["pid"] for p in client.get("/fantasy/captain").json()["order"]] == pool[1][::-1]
