"""The draft and the weekly game after it (services/fantasy_draft.py, services/fantasy_weeks.py)."""
import json
import random
import sys
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_fantasy_pool
from services import fantasy_captains as captains
from services import fantasy_draft as svc
from services import fantasy_leagues as leagues
from services import fantasy_teams
from services import fantasy_tournaments as tournaments
from services import fantasy_weeks as weeks
from services.fantasy_teams import IST, TeamError
from tests.test_accounts import OURS, browser, db, google, sign_in  # noqa: F401  (fixtures)

KEY = "sa20-2027"
T = tournaments.TOURNAMENTS[KEY]
SIDES = ["Durban's Super Giants", "Joburg Super Kings", "MI Cape Town", "Paarl Royals", "Pretoria Capitals", "Sunrisers Eastern Cape"]
ROLES = ["BAT", "BOWL", "AR", "BAT", "BOWL", "WK", "BOWL", "BAT", "AR", "BOWL"]


def ist(month, day, hour, minute=0, second=0):
    return datetime(2027, month, day, hour, minute, second, tzinfo=IST)


T0 = ist(1, 10, 19)


# ---- without a database ----------------------------------------------------------------------------------------------------

def test_the_slow_clock_sleeps_at_night():
    assert svc.add_time(ist(1, 10, 23, 59, 30), 60) == ist(1, 11, 0, 0, 30)          # live clocks run on
    assert svc.add_time(ist(1, 10, 10), 4 * 3600) == ist(1, 10, 14)
    assert svc.add_time(ist(1, 10, 22), 4 * 3600) == ist(1, 11, 10)                  # two hours, then two from 8 am
    assert svc.add_time(ist(1, 10, 3), 3600) == ist(1, 10, 9)
    assert svc.add_time(ist(1, 10, 20), 4 * 3600) == ist(1, 11, 0)
    assert svc.add_time(ist(1, 10, 20), 12 * 3600) == ist(1, 11, 16)


def test_the_order_turns_round():
    assert [svc.on_turn([7, 8, 9], n) for n in range(9)] == [7, 8, 9, 9, 8, 7, 7, 8, 9]


def _p(pid, role, team="A"):
    return {"pid": pid, "role": role, "team": team}


def test_what_you_cannot_pick():
    left = [_p(100 + i, r) for i, r in enumerate(["WK", "WK"] + ["BAT", "AR", "BOWL"] * 5)]
    no = svc.blocked([_p(1, "WK")], 12, left, [{"WK": 1}, {"WK": 1}])
    assert list(no["roles"]) == ["WK"] and "left are needed by teams" in no["roles"]["WK"]    # two left, two teams without one
    assert svc.blocked([], 13, left, [{"WK": 1}])["roles"] == {}                              # needs one himself
    mine = [_p(i, r) for i, r in enumerate(["WK", "BAT", "BAT", "BAT", "AR", "BOWL", "BOWL"] + ["BAT"] * 5)]
    no = svc.blocked(mine, 1, left, [])
    assert set(no["roles"]) == {"WK", "BAT", "AR"} and no["roles"]["BAT"] == "Your last pick has to go to a bowler, or you can't put out an 11."
    side = svc.blocked([_p(i, "BAT", "Paarl Royals") for i in range(7)], 6, left, [])["sides"]
    assert list(side) == ["Paarl Royals"]


def test_the_bench_comes_in_when_it_can():
    roles = dict(enumerate(["WK"] + ["BAT"] * 3 + ["AR"] * 2 + ["BOWL"] * 5 + ["BAT", "BOWL", "WK"]))
    xi, bench, everyone = list(range(11)), [11, 12, 13], set(range(14))
    assert weeks.after_subs(xi, bench, everyone, roles) == (xi, [], 0)
    final, came, empty = weeks.after_subs(xi, bench, everyone - {0}, roles)
    assert came == [13] and empty == 0 and 13 in final                       # only the keeper can replace the keeper
    assert weeks.after_subs(xi, bench, everyone - {10}, roles)[1] == [11]   # the first on the bench
    assert weeks.after_subs(xi, bench, everyone - {10, 11}, roles)[1] == [12]
    assert weeks.after_subs(xi, bench, everyone - {0, 13}, roles)[1:] == ([], 1)
    assert weeks.after_subs(xi, bench, everyone - {8, 9, 10}, roles)[1:] == ([11, 12, 13], 0)
    assert weeks.after_subs(xi, bench[::-1], everyone - {0, 10}, roles)[1:] == ([13, 12], 0)   # the keeper is kept for the keeper's spot


def test_the_best_eleven_is_legal_or_as_near_as_it_gets():
    r = random.Random(4)
    for _ in range(300):
        squad = [_p(i, r.choice(list(tournaments.ROLES))) for i in range(13)]
        xi, bench = tournaments.best_eleven(squad)
        roles = [squad[i]["role"] for i in xi]
        assert sorted(xi + bench) == list(range(13))
        assert tournaments.legal_eleven(roles) == tournaments.can_field([p["role"] for p in squad])


# ---- a league --------------------------------------------------------------------------------------------------------------

@pytest.fixture
def pool(db):  # noqa: F811
    """70 made-up players, best first, ten to a side."""
    if db.execute(text("SELECT to_regclass('fantasy_drafts')")).scalar() is None:
        pytest.skip("needs migration 048")
    for table in ("fantasy_pool", "fantasy_prices", "player_roles"):
        db.execute(text(f"DELETE FROM {table}"))
    db.execute(text("DELETE FROM fantasy_fixtures WHERE match_day >= '2027-01-01'"))
    for i in range(70):
        db.execute(text("INSERT INTO fantasy_pool (game, pid, name, role, team, value) VALUES (:g, :p, :n, :r, :t, :v)"),
                   {"g": KEY, "p": i + 1, "n": f"Man {i + 1}", "r": ROLES[(i // 6 + i) % 10], "t": SIDES[i % 6], "v": 80 - i})


def _league(db, n):  # noqa: F811
    """(league, [user], {user: member}); the first runs it."""
    users = [db.execute(text("INSERT INTO users (email) VALUES (:e) RETURNING id"), {"e": f"d{i}@example.com"}).scalar() for i in range(n)]
    league = leagues.create(db, users[0], "Sunday Sloggers", "Team 0", KEY)
    code = db.execute(text("SELECT code FROM fantasy_leagues WHERE id = :l"), {"l": league}).scalar()
    for i, u in enumerate(users[1:], 1):
        leagues.join(db, u, code, f"Team {i}")
    return league, users, dict(db.execute(text("SELECT user_id, id FROM fantasy_members WHERE league_id = :l"), {"l": league}).all())


@pytest.fixture
def before(monkeypatch):
    """It is 10 January 2027."""
    monkeypatch.setattr(tournaments, "on_offer", lambda db, now=None: [{"key": KEY}])
    monkeypatch.setattr(leagues, "on_offer", lambda db, now=None: [{"key": KEY}])


def _on(db, league):  # noqa: F811
    r = svc._row(db, league)
    return None if r["finished_at"] else svc.on_turn(r["seats"], r["turn"])


def _user(members, member):
    return next(u for u, m in members.items() if m == member)


def test_starting(db, pool, before):  # noqa: F811
    league, users, _ = _league(db, 1)
    with pytest.raises(TeamError, match="at least two"):
        svc.start(db, users[0], league, 60, T0)
    code = db.execute(text("SELECT code FROM fantasy_leagues WHERE id = :l"), {"l": league}).scalar()
    more = [db.execute(text("INSERT INTO users (email) VALUES (:e) RETURNING id"), {"e": f"m{i}@example.com"}).scalar() for i in range(5)]
    for i, u in enumerate(more[:4]):
        leagues.join(db, u, code, f"More {i}")
    with pytest.raises(TeamError, match="5 people is the most"):
        leagues.join(db, more[4], code, "Sixth")
    leagues.leave(db, more[3], league)
    with pytest.raises(TeamError, match="Only the person who runs"):
        svc.start(db, more[0], league, 60, T0)
    with pytest.raises(TeamError, match="shorter clock"):
        svc.start(db, users[0], league, 12 * 3600, T0)      # 52 picks at 12 hours don't fit in a week
    with pytest.raises(TeamError, match="one of the clocks"):
        svc.start(db, users[0], league, 5, T0)
    svc.start(db, users[0], league, 60, T0)
    with pytest.raises(TeamError, match="already started"):
        svc.start(db, users[0], league, 60, T0)
    with pytest.raises(TeamError, match="already started"):
        leagues.join(db, more[4], code, "Late")
    assert svc.state(db, users[0], league, now=T0)["total"] == 52


def test_only_your_turn_and_only_a_free_player(db, pool, before):  # noqa: F811
    league, users, members = _league(db, 3)
    svc.start(db, users[0], league, 60, T0)
    first = _user(members, _on(db, league))
    other = next(u for u in users if u != first)
    with pytest.raises(TeamError, match="isn't your turn"):
        svc.pick(db, other, league, 1, T0)
    svc.pick(db, first, league, 1, T0 + timedelta(seconds=5))
    svc.pick(db, first, league, 1, T0 + timedelta(seconds=6))      # the same tap twice
    second = _user(members, _on(db, league))
    with pytest.raises(TeamError, match="already have Man 1"):
        svc.pick(db, second, league, 1, T0 + timedelta(seconds=9))
    with pytest.raises(TeamError, match="isn't in this tournament"):
        svc.pick(db, second, league, 999, T0 + timedelta(seconds=9))
    s = svc.state(db, second, league, now=T0 + timedelta(seconds=9))
    assert s["turn"] == 1 and s["on"] == s["me"] and [p["pid"] for p in s["picks"]] == [1]
    assert datetime.fromisoformat(s["due_at"]) == T0 + timedelta(seconds=65)     # its clock began at the pick
    assert svc.state(db, second, league, s["version"], T0 + timedelta(seconds=10))["same"]
    outsider = db.execute(text("INSERT INTO users (email) VALUES ('o@example.com') RETURNING id")).scalar()
    for call in (lambda: svc.state(db, outsider, league), lambda: svc.pick(db, outsider, league, 2), lambda: svc.seat(db, outsider, league, [2])):
        with pytest.raises(TeamError, match="aren't in that league"):
            call()


def test_time_runs_out(db, pool, before):  # noqa: F811
    league, users, members = _league(db, 3)
    svc.start(db, users[0], league, 60, T0)
    a, b, c = (_user(members, m) for m in svc._row(db, league)["seats"])
    at = lambda s: T0 + timedelta(seconds=s)  # noqa: E731
    auto = lambda u: db.execute(text("SELECT autopilot FROM fantasy_seats WHERE member_id = :m"), {"m": members[u]}).scalar()  # noqa: E731
    svc.seat(db, c, league, [9, 4], now=T0)
    svc.pick(db, a, league, 3, at(62))                                     # on the last second, and still on its way
    with pytest.raises(TeamError, match="Your time ran out, so we picked Man 1 for you"):
        svc.pick(db, b, league, 2, at(125))                                # nothing on a wishlist: the best left
    db.commit()
    svc.pick(db, c, league, 20, at(180))
    svc.settle(db, league, at(243))                                        # c's second turn: his wishlist
    assert db.execute(text("SELECT pid FROM fantasy_draft_picks WHERE turn = 3")).scalar() == 9 and not auto(c)
    svc.settle(db, league, at(306))
    assert auto(b) and _on(db, league) == members[a]                       # b has missed two running
    svc.pick(db, a, league, 21, at(310))
    svc.pick(db, a, league, 22, at(311))                                   # b is then picked for at once
    assert _on(db, league) == members[c] and svc._row(db, league)["turn"] == 8
    svc.seat(db, b, league, autopilot=False, now=at(312))
    svc.pick(db, c, league, 23, at(313))
    svc.pick(db, c, league, 24, at(314))
    assert _on(db, league) == members[b]                                   # b is back


def test_it_makes_no_difference_when_anybody_looks(db, pool, before):  # noqa: F811
    """One person leaves the page open and polls; or nobody looks until the end. Same picks, same times."""
    def run(looks):
        db.begin_nested()
        svc.start(db, users[0], league, 60, T0)
        db.execute(text("UPDATE fantasy_drafts SET seats = :s WHERE league_id = :l"), {"s": sorted(members.values()), "l": league})
        for at in looks:
            svc.settle(db, league, T0 + timedelta(seconds=at))
        out = [tuple(r) for r in db.execute(text("SELECT turn, member_id, pid, auto, picked_at FROM fantasy_draft_picks WHERE league_id = :l ORDER BY 1"), {"l": league})]
        db.execute(text("DELETE FROM fantasy_drafts WHERE league_id = :l"), {"l": league})
        db.execute(text("DELETE FROM fantasy_draft_picks WHERE league_id = :l"), {"l": league})
        db.execute(text("DELETE FROM fantasy_squads WHERE league_id = :l"), {"l": league})
        db.execute(text("UPDATE fantasy_seats SET autopilot = FALSE, missed = 0"))
        return out
    league, users, members = _league(db, 3)
    svc.seat(db, users[1], league, [30, 31, 5, 6])
    svc.seat(db, users[2], league, [31, 40])
    assert run(range(0, 1000, 7)) == run([1000]) and len(run([1000])) == 45


@pytest.mark.parametrize("n", [2, 3, 4, 5])
def test_every_draft_ends_with_squads_that_can_play(db, pool, before, n):  # noqa: F811
    """People pick at random, hoard keepers, or aren't there. Everybody still gets a full squad with a legal 11."""
    rng = random.Random(n)
    for game in range(3):
        league, users, members = _league(db, n)
        svc.start(db, users[0], league, 60, T0)
        now, greedy = T0, rng.choice(["WK", "AR", "BOWL", None])
        while _on(db, league):
            now += timedelta(seconds=rng.choice([5, 20, 70]))
            u = _user(members, _on(db, league))
            s = svc.state(db, u, league, now=now)
            if s["finished"] or s["on"] != s["me"]:
                continue
            gone = {p["pid"] for p in s["picks"]}
            fine = [p for pid, p in tournaments.pool(db, KEY).items() if pid not in gone and p["role"] not in s["blocked"]["roles"] and p["team"] not in s["blocked"]["sides"]]
            wanted = [p for p in fine if p["role"] == greedy] or fine
            svc.pick(db, u, league, rng.choice(wanted)["pid"], now)
        rounds = T.sizes[n]
        rows = db.execute(text("SELECT member_id, pid FROM fantasy_squads WHERE league_id = :l"), {"l": league}).all()
        assert len(rows) == len({r[1] for r in rows}) == rounds * n
        known = tournaments.pool(db, KEY)
        for m in members.values():
            squad = [known[r[1]] for r in rows if r[0] == m]
            assert len(squad) == rounds and tournaments.can_field([p["role"] for p in squad])
            assert max(sum(p["team"] == t for p in squad) for t in SIDES) <= 7
        for u in users:
            db.execute(text("DELETE FROM users WHERE id = :u"), {"u": u})


def test_somebody_leaves_in_the_middle(db, pool, before):  # noqa: F811
    league, users, members = _league(db, 3)
    svc.start(db, users[0], league, 60, T0)
    gone = _user(members, _on(db, league))
    svc.pick(db, gone, league, 1, T0)
    leagues.leave(db, gone, league)
    rest = [u for u in users if u != gone]
    s = svc.state(db, rest[0], league, now=T0 + timedelta(seconds=5))
    assert s["picks"] == [] and len(s["people"]) == 2
    svc.settle(db, league, T0 + timedelta(hours=9))
    rows = db.execute(text("SELECT member_id, COUNT(*) FROM fantasy_squads WHERE league_id = :l GROUP BY 1"), {"l": league}).all()
    assert sorted(rows) == sorted((members[u], 15) for u in rest)
    # An account deleted outright, with nobody told, is the same.
    db.execute(text("DELETE FROM users WHERE id = :u"), {"u": rest[0]})
    assert svc.state(db, rest[1], league, now=T0 + timedelta(hours=10))["finished"]


# ---- after the draft -------------------------------------------------------------------------------------------------------

@pytest.fixture
def drafted(db, pool, before):  # noqa: F811
    """Three people, everybody picked for, and the drafted order known."""
    league, users, members = _league(db, 3)
    svc.start(db, users[0], league, 60, T0)
    svc.settle(db, league, T0 + timedelta(hours=9))
    return league, users, members


def _squad(db, league, member):  # noqa: F811
    return weeks._League(db, league).squad(member, 1)


def _points(db, pid, day, impact, match=None, classic=10):  # noqa: F811
    db.execute(text("""INSERT INTO fantasy_points (match_id, pid, match_date, competition, team, impact, classic, classic_complete, breakdown)
        VALUES (:m, :p, :d, 'SA20', 'T', :i, :c, TRUE, '{}')"""), {"m": match or f"t-{day}", "p": pid, "d": day, "i": impact, "c": classic})


def test_lineups(db, drafted):  # noqa: F811
    league, users, members = drafted
    u, m = users[1], members[users[1]]
    page = weeks.lineups(db, u, league, ist(1, 12, 9))
    first = page["weeks"][0]
    assert len(page["weeks"]) == 4 and len(first["xi"]) == 11 and len(first["bench"]) == 4 and not first["locked"]
    role = {p["pid"]: p["role"] for p in page["players"]}
    out, into = next((o, p) for o in first["xi"] for p in first["bench"] if tournaments.legal_eleven([role[x] for x in first["xi"] if x != o] + [role[p]]))
    new = [p for p in first["xi"] if p != out] + [into, out] + [p for p in first["bench"] if p != into]
    weeks.save_lineup(db, u, league, 1, new, ist(1, 17, 18, 59))
    page = weeks.lineups(db, u, league, ist(1, 17, 19))
    assert set(page["weeks"][0]["xi"]) == set(new[:11]) and set(page["weeks"][3]["xi"]) == set(new[:11]) and page["weeks"][0]["locked"]
    with pytest.raises(TeamError, match="lineup is locked"):
        weeks.save_lineup(db, u, league, 1, new, ist(1, 17, 19))
    weeks.save_lineup(db, u, league, 2, first["xi"] + first["bench"], ist(1, 17, 19))
    assert set(weeks.lineups(db, u, league, ist(1, 17, 20))["weeks"][0]["xi"]) == set(new[:11])    # the week being played stays
    with pytest.raises(TeamError, match="squad has changed"):
        weeks.save_lineup(db, u, league, 2, new[:-1], ist(1, 18, 9))
    batters_only = sorted(new, key=lambda p: role[p] == "WK")
    with pytest.raises(TeamError, match="keepers"):
        weeks.save_lineup(db, u, league, 2, batters_only, ist(1, 18, 9))
    # ESPN moves the first match forward: the lock moves with it.
    db.execute(text("INSERT INTO fantasy_fixtures (match_id, starts_at, match_day, competition, team1, team2) VALUES ('w2', :s, '2027-01-26', 'SA20', 'A', 'B')"),
               {"s": ist(1, 26, 16)})
    with pytest.raises(TeamError, match="locked"):
        weeks.save_lineup(db, u, league, 2, new, ist(1, 26, 16))


def test_scores_count_the_bench_the_empty_spots_and_the_captain(db, drafted, monkeypatch):  # noqa: F811
    league, users, members = drafted
    u, m = users[0], members[users[0]]
    lg = weeks._League(db, league)
    xi, bench = lg.lineup(m, 1)
    roles = {p: lg.pool[p]["role"] for p in xi + bench}
    keeper = next(p for p in xi if roles[p] == "WK")
    # Everybody but a keeper and one more plays on the 18th; one of the bench plays on the 20th.
    absent = next(p for p in xi if roles[p] == "BOWL")
    for p in xi:
        if p not in (keeper, absent):
            _points(db, p, date(2027, 1, 18), 2.0)
    on_bench = [p for p in bench if roles[p] != "WK"][:1]                       # one man for two spots, so one stays open
    for p in on_bench:
        _points(db, p, date(2027, 1, 20), 7.0)
    during = weeks.apart(db, league, m, date(2027, 1, 24))
    assert during["impact"] == 9 * 2.0 + 2.0 and during["empty"] == 0            # nobody comes in until the week is over
    after = weeks.apart(db, league, m, date(2027, 1, 25))
    final, came, empty = weeks.after_subs(xi, bench, set(xi) - {keeper, absent} | set(on_bench), roles)
    assert after["empty"] == empty and empty >= 1
    # One day of nine at 2, one doubled; then those who came in, one of them doubled on his own day; and the spots left open.
    assert after["impact"] == 20.0 + 7.0 * len(came) + (7.0 if came else 0) - 5 * empty
    assert after["impact"] == round(sum(p["impact"] for p in after["players"]) - 5 * empty, 2)
    monkeypatch.setattr(leagues, "today", lambda: date(2027, 1, 25))
    row = next(r for r in leagues.table(db, u, league)["table"] if r["member"] == m)
    assert row["impact"] == after["impact"] == leagues.member(db, users[1], league, m)["impact"]
    assert leagues.mine(db, u)[0]["impact"] == after["impact"] and leagues.mine(db, u)[0]["game"] == "draft"


def test_a_match_without_a_score_holds_the_bench_back(db, drafted):  # noqa: F811
    league, users, members = drafted
    m = members[users[0]]
    db.execute(text("INSERT INTO fantasy_fixtures (match_id, starts_at, match_day, competition, team1, team2) VALUES ('late', :s, '2027-01-24', 'SA20', 'A', 'B')"),
               {"s": ist(1, 24, 19)})
    assert weeks.apart(db, league, m, date(2027, 1, 25))["empty"] == 0
    assert weeks.apart(db, league, m, date(2027, 1, 26))["empty"] == 0
    assert weeks.apart(db, league, m, date(2027, 1, 27))["empty"] == 11          # washed out: nobody played


def test_captains(db, drafted):  # noqa: F811
    league, users, members = drafted
    u, m = users[2], members[users[2]]
    lg = weeks._League(db, league)
    xi, bench = lg.lineup(m, 1)
    side = lg.pool[xi[3]]["team"]
    db.execute(text("INSERT INTO fantasy_fixtures (match_id, starts_at, match_day, competition, team1, team2) VALUES ('t-2027-01-18', :s, '2027-01-18', 'SA20', :a, 'X')"),
               {"s": ist(1, 18, 19), "a": side})
    now = ist(1, 17, 9)
    team = weeks.DraftTeam(db, u, league, now)
    page = captains.ahead(db, u, now, team)
    day = page["days"][0]
    assert day["day"] == "2027-01-18" and {p["pid"] for p in day["players"]} == {p for p in xi if lg.pool[p]["team"] == side}
    assert len(page["order"]) == 15
    captains.choose(db, u, date(2027, 1, 18), xi[3], now, team)
    with pytest.raises(TeamError, match="isn't in your 11"):
        captains.choose(db, u, date(2027, 1, 18), bench[0], now, team)
    with pytest.raises(TeamError, match="locked"):
        captains.choose(db, u, date(2027, 1, 18), xi[0], ist(1, 18, 19), team)
    _points(db, xi[3], date(2027, 1, 18), 6.0)
    _points(db, xi[0], date(2027, 1, 18), 1.0)
    assert weeks.apart(db, league, m, date(2027, 1, 18))["impact"] == 13.0
    order = [p["pid"] for p in page["order"]][::-1]
    assert captains.save_order(db, u, order, now, team) == date(2027, 1, 17)


def test_swaps_go_last_place_first(db, drafted):  # noqa: F811
    league, users, members = drafted
    lg = weeks._League(db, league)
    for i, u in enumerate(users):                                                  # users[0] is last, users[2] first
        _points(db, lg.lineup(members[u], 1)[0][0], date(2027, 1, 18), 10.0 * (i + 1), match=f"s{i}")
    free = [p for p in lg.pool if p not in lg.owned()]
    now = ist(1, 20, 9)
    role = lambda p: lg.pool[p]["role"]  # noqa: E731
    want = free[0]
    backup = next(p for p in free if p != want and role(p) == role(want))
    drops = {u: next(p for p in reversed(lg.squad(members[u], 1)) if not weeks._why_not(lg, members[u], want, p)) for u in users}
    for u in users:
        assert weeks.save_swaps(db, u, league, [(want, drops[u]), (backup, drops[u])][:1 if u == users[2] else 2], now) is False
    page = weeks.swaps(db, users[0], league, now)
    assert page["week"] == 2 and not page["straight"] and page["asked"][0] == {"in": want, "out": drops[users[0]]}
    noon = ist(1, 25, 12)
    after = weeks.swaps(db, users[0], league, noon)
    assert after["past"][0] == {"week": 2, "in": want, "out": drops[users[0]], "done": True} and want in after["squad"]
    assert weeks.swaps(db, users[1], league, noon)["past"][1] == {"week": 2, "in": backup, "out": drops[users[1]], "done": True}
    mine = weeks.swaps(db, users[2], league, noon)
    assert [p["done"] for p in mine["past"]] == [False] and mine["straight"] and mine["week"] == 2     # his first choice went
    assert after["week"] == 3 and not after["straight"]                                              # one a week
    # He can still take somebody now, and the player counts from week 2, not before.
    left = next(p for p in weeks._League(db, league).pool if p not in mine["taken"] and role(p) == role(drops[users[2]]))
    with pytest.raises(TeamError, match="Somebody already has"):
        weeks.save_swaps(db, users[2], league, [(want, drops[users[2]])], noon)
    assert weeks.save_swaps(db, users[2], league, [(left, drops[users[2]])], noon) is True
    lg = weeks._League(db, league)
    assert left not in lg.squad(members[users[2]], 1) and left in lg.squad(members[users[2]], 2)
    assert drops[users[2]] in lg.squad(members[users[2]], 1) and drops[users[2]] not in lg.squad(members[users[2]], 2)
    before = weeks.apart(db, league, members[users[2]], date(2027, 1, 25))["impact"]
    _points(db, left, date(2027, 1, 19), 50.0, match="early")
    assert weeks.apart(db, league, members[users[2]], date(2027, 1, 25))["impact"] == before
    with pytest.raises(TeamError, match="no swaps left"):
        weeks.save_swaps(db, users[2], league, [], ist(2, 9, 21))


def test_over_the_api(db, pool, before, browser, google):  # noqa: F811
    google.person = {"sub": "a", "email": "da@example.com", "name": "A"}
    a, b = browser(), browser()
    sign_in(a, google)
    google.person = {"sub": "b", "email": "db@example.com", "name": "B"}
    sign_in(b, google)
    league = a.post("/fantasy/leagues", json={"name": "L", "team_name": "A", "tournament": KEY}, headers=OURS).json()["id"]
    code = a.get(f"/fantasy/leagues/{league}").json()["code"]
    seen = b.get(f"/fantasy/invite/{code}").json()
    assert (seen["game"], seen["tournament"], seen["started"], seen["most"]) == ("draft", "SA20 2027", False, 5)
    assert b.post("/fantasy/join", json={"code": code, "team_name": "B"}, headers=OURS).json()["id"] == league
    assert a.post(f"/fantasy/leagues/{league}/draft/start", json={"clock": 60}).status_code == 403          # not from our site
    draft = a.post(f"/fantasy/leagues/{league}/draft/start", json={"clock": 60}, headers=OURS).json()
    on, off = (a, b) if draft["on"] == draft["me"] else (b, a)
    assert off.post(f"/fantasy/leagues/{league}/draft/pick", json={"player": 1}, headers=OURS).status_code == 409
    assert on.post(f"/fantasy/leagues/{league}/draft/pick", json={"player": 1}, headers=OURS).json()["turn"] == 1
    r = off.post(f"/fantasy/leagues/{league}/draft/seat", json={"wishlist": [5, 5, 777, 6]}, headers=OURS)
    assert r.json()["wishlist"] == [5, 6] and r.headers["cache-control"] == "private, no-store"
    assert on.get(f"/fantasy/leagues/{league}/draft").json()["wishlist"] == []                               # nobody sees another's
    for path in ("lineup", "swaps", "captain"):
        assert on.get(f"/fantasy/leagues/{league}/{path}").status_code == 409
    players = on.get(f"/fantasy-players/{KEY}")
    assert len(players.json()["players"]) == 70 and "s-maxage" in players.headers["cache-control"]
    assert on.get("/fantasy-players/nothing").status_code == 404


# ---- the squads ------------------------------------------------------------------------------------------------------------

def test_the_squad_file():
    """Six squads of 19 with an id each, and enough of every role for five people."""
    teams = json.loads((Path(__file__).resolve().parents[1] / T.squads).read_text())["teams"]
    everyone = [p for t in teams for p in t["players"]]
    assert sorted(t["team"] for t in teams) == SIDES and {len(t["players"]) for t in teams} == {19}
    assert len({p["pid"] for p in everyone}) == 114 and all(p.get("role") in (None, *tournaments.ROLES) for p in everyone)


def test_a_squad_changes_after_a_draft(db, drafted):  # noqa: F811
    """A newcomer can be had, somebody who is out can't, and nothing about anybody already there moves."""
    league, users, members = drafted
    known = tournaments.pool(db, KEY)
    lg = weeks._League(db, league)
    mine = lg.squad(members[users[0]], 1)[0]
    free = next(p for p in known if p not in lg.owned())
    before = weeks.lineups(db, users[0], league, ist(1, 12, 9))["weeks"][0]
    rows = [{**p, "role": "WK", "value": 1.0} for p in known.values() if p["pid"] not in (mine, free)]
    rows.append({"pid": 900, "name": "Late Call", "role": "BAT", "team": SIDES[0], "value": 4.0})
    said = build_fantasy_pool.save(db, KEY, rows, drafted=True)
    assert (said["new"], set(said["gone"]), said["back"]) == (["Late Call"], {known[mine]["name"], known[free]["name"]}, [])
    after = tournaments.pool(db, KEY)
    assert {p: {**r, "gone": False} for p, r in after.items() if p != 900} == known and after[mine]["gone"]
    assert weeks.lineups(db, users[0], league, ist(1, 12, 9))["weeks"][0] == before      # he stays, and the lineup with him
    lg = weeks._League(db, league)
    drop = next(p for p in lg.squad(members[users[0]], 1) if lg.pool[p]["role"] == lg.pool[free]["role"])
    with pytest.raises(TeamError, match="out of the tournament"):
        weeks.save_swaps(db, users[0], league, [(free, drop)], ist(1, 20, 9))
    assert weeks.save_swaps(db, users[0], league, [(900, mine)], ist(1, 20, 9)) is False
    assert build_fantasy_pool.save(db, KEY, [*rows, known[mine]], drafted=True)["back"] == [known[mine]["name"]]


def test_somebody_out_is_never_picked(db, pool, before):  # noqa: F811
    league, users, _ = _league(db, 2)
    db.execute(text("UPDATE fantasy_pool SET gone = TRUE WHERE game = :g AND pid IN (1, 2)"), {"g": KEY})
    svc.start(db, users[0], league, 60, T0)
    with pytest.raises(TeamError, match="Man 1 is out of the tournament"):
        svc.pick(db, users[0], league, 1, T0)
    svc.seat(db, users[0], league, [1, 9], now=T0)
    svc.settle(db, league, T0 + timedelta(hours=9))
    assert not set(db.execute(text("SELECT pid FROM fantasy_draft_picks WHERE league_id = :l"), {"l": league}).scalars()) & {1, 2}


# ---- two browsers at once ----------------------------------------------------------------------------------------------------

def test_two_browsers_at_the_same_moment():
    """Real connections and real commits. Everybody taps at once, over and over: one pick a turn, nobody owned twice."""
    from sqlalchemy.orm import Session

    from database import engine
    from tests.test_accounts import LOCAL_DB
    if not LOCAL_DB:
        pytest.skip("needs the local database")
    key = "sa20-2026-practice"
    with Session(engine) as s:
        if s.execute(text("SELECT to_regclass('fantasy_drafts')")).scalar() is None or not s.execute(text("SELECT 1 FROM fantasy_pool WHERE game = :g LIMIT 1"), {"g": key}).scalar():
            pytest.skip("needs migration 048 and scripts/build_fantasy_pool.py sa20-2026-practice")
        users = [s.execute(text("INSERT INTO users (email) VALUES (:e) RETURNING id"), {"e": f"race{i}@example.com"}).scalar() for i in range(3)]
        league = leagues.create(s, users[0], "Race", "R0", key)
        code = s.execute(text("SELECT code FROM fantasy_leagues WHERE id = :l"), {"l": league}).scalar()
        for i, u in enumerate(users[1:], 1):
            leagues.join(s, u, code, f"R{i}")
        svc.start(s, users[0], league, 60)
        s.commit()
        best = list(tournaments.pool(s, key))
    try:
        said, stop = [], threading.Event()

        def tap(user, seed):
            rng = random.Random(seed)
            while not stop.is_set():
                with Session(engine) as s:
                    try:
                        state = svc.state(s, user, league)
                        s.commit()
                        if state["finished"] or state["turn"] >= 24:
                            return
                        svc.pick(s, user, league, rng.choice(best[:40]))
                        s.commit()
                        said.append("picked")
                    except TeamError as e:
                        s.rollback()
                        said.append(str(e))
                    except Exception as e:  # noqa: BLE001
                        s.rollback()
                        said.append(f"BROKE {type(e).__name__}: {e}")
                        return
        threads = [threading.Thread(target=tap, args=(u, i * 10 + k)) for i, u in enumerate(users) for k in range(1)]
        [t.start() for t in threads]
        [t.join(60) for t in threads]
        stop.set()
        assert not [x for x in said if x.startswith("BROKE")]
        with Session(engine) as s:
            row = svc._row(s, league)
            picks = s.execute(text("SELECT turn, member_id, pid, auto FROM fantasy_draft_picks WHERE league_id = :l ORDER BY turn"), {"l": league}).all()
            assert [p[0] for p in picks] == list(range(row["turn"])) and row["turn"] >= 24
            assert all(p[1] == svc.on_turn(row["seats"], p[0]) and not p[3] for p in picks)
            assert len({p[2] for p in picks}) == len(picks) == s.execute(text("SELECT COUNT(*) FROM fantasy_squads WHERE league_id = :l"), {"l": league}).scalar()
        assert any("isn't your turn" in x for x in said)
    finally:
        stop.set()
        with Session(engine) as s:
            s.execute(text("DELETE FROM users WHERE id = ANY(:u)"), {"u": users})
            s.execute(text("DELETE FROM fantasy_leagues WHERE id = :l"), {"l": league})
            s.commit()
