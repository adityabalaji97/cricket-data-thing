"""
The draft (FANTASY_PLAN.md F10; routes in routers/fantasy.py, tables in migration 048): a snake draft, one player each turn.

    start(db, user, league, clock)   whoever runs the league starts it; the order is drawn at random
    pick(db, user, league, pid)      only on your turn, only somebody nobody has
    seat(db, user, league, ...)      your wishlist, and whether to be picked for
    state(db, user, league, seen)    everything the draft page shows; {"same": ...} when nothing has changed since `seen`
    settle(db, league)               finish every turn whose time has run out

The same draft runs live (a minute a pick) or over days (hours a pick): only the clock differs. An hour or longer doesn't run
between midnight and 8 am in India.

Nothing runs in the background. A turn whose time has run out is finished by whoever looks next, as of the moment it ran
out, so it makes no difference who looks or when. Everything that could change what gets picked (a pick, a wishlist, autopilot,
somebody leaving) settles first, holding the draft's row, so no two browsers can pick out of turn or take one player.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from services.fantasy_members import member_of, runner_of
from services.fantasy_rules import ROLES, SIZE
from services.fantasy_teams import IST, TeamError
from services.fantasy_tournaments import RULES, TOURNAMENTS, Tournament, can_field, count_roles, locks, pool, short_of

CLOCKS = (60, 120, 3600, 4 * 3600, 12 * 3600)
SLOW = 3600                          # from here on the clock sleeps at night
WAKES = 8                            # am, IST
GRACE = timedelta(seconds=3)         # for a pick made on the last second, on its way here
MISSES = 2                           # turns missed in a row before we stop waiting for somebody

Row = Dict[str, Any]


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc)


def add_time(start: datetime, seconds: int) -> datetime:
    """When a clock started at `start` runs out."""
    if seconds < SLOW:
        return start + timedelta(seconds=seconds)
    at, left = start.astimezone(IST), timedelta(seconds=seconds)
    while True:
        if at.hour < WAKES:
            at = at.replace(hour=WAKES, minute=0, second=0, microsecond=0)
        night = (at + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        if at + left <= night:
            return (at + left).astimezone(timezone.utc)
        left -= night - at
        at = night


def on_turn(seats: List[int], turn: int) -> int:
    """The member whose turn it is: 1 2 3, 3 2 1, 1 2 3."""
    lap, place = divmod(turn, len(seats))
    return seats[place if lap % 2 == 0 else len(seats) - 1 - place]


# ---- who can be picked -------------------------------------------------------------------------------------------------------

def blocked(mine: List[Row], still: int, left: List[Row], others_short: List[Dict[str, int]]) -> Dict[str, Dict[str, str]]:
    """What somebody can't pick with `still` turns left, this one included, and why: {"roles": {role: sentence}, "sides":
    {team: sentence}}. `left`: who nobody has. `others_short`: what each other squad still needs for a legal 11, so nobody can
    take the last keeper somebody else has to have."""
    roles, sides = {}, {}
    have = [p["role"] for p in mine]
    need = short_of(count_roles(have))
    for r, rule in ROLES.items():
        if not can_field(have + [r], still - 1):
            missing = [ROLES[x]["one"] if k == 1 else f"{k} {ROLES[x]['many']}" for x, k in need.items()]
            words = missing[0] if len(missing) == 1 else f"{', '.join(missing[:-1])} and {missing[-1]}" if missing else ""
            roles[r] = (f"Your last {'pick has' if still == 1 else f'{still} picks have'} to go to {words}, or you can't put out an 11."
                        if missing else f"You have enough {rule['many']}. You need players of other kinds to put out an 11.")
        elif r not in need and sum(p["role"] == r for p in left) <= sum(s.get(r, 0) for s in others_short):
            roles[r] = f"The {rule['many']} left are needed by teams who don't have enough yet."
    for team in {p["team"] for p in mine}:
        if sum(p["team"] == team for p in mine) >= RULES["side_max"]:
            sides[team] = f"You have {RULES['side_max']} players from {team}, which is the most from one side."
    return {"roles": roles, "sides": sides}


def _stops(p: Row, no: Dict[str, Dict[str, str]]) -> Optional[str]:
    return no["roles"].get(p["role"]) or no["sides"].get(p["team"])


class _Draft:
    """A draft while its row is held: what has been picked, and finishing turns."""

    def __init__(self, db, row: Row, t: Tournament):
        self.db, self.t, self.row = db, t, dict(row)
        self.league, self.seats = row["league_id"], list(row["seats"])
        self.pool = pool(db, t.key)
        self.total = row["rounds"] * len(self.seats)
        self.people = {r["id"]: dict(r) for r in db.execute(text("""SELECT m.id, m.user_id, m.team_name, COALESCE(s.wishlist, '{}') AS wishlist,
            COALESCE(s.autopilot, FALSE) AS autopilot, COALESCE(s.missed, 0) AS missed
            FROM fantasy_members m LEFT JOIN fantasy_seats s ON s.member_id = m.id WHERE m.league_id = :l"""), {"l": self.league}).mappings()}
        self.picks = [dict(r) for r in db.execute(text("SELECT turn, member_id, pid, auto, picked_at FROM fantasy_draft_picks WHERE league_id = :l ORDER BY turn"),
                                                  {"l": self.league}).mappings()]

    @property
    def member(self) -> Optional[int]:
        return None if self.row["finished_at"] else on_turn(self.seats, self.row["turn"])

    def squad(self, member: int) -> List[Row]:
        return [self.pool[p["pid"]] for p in self.picks if p["member_id"] == member and p["pid"] in self.pool]

    def turns_left(self, member: int) -> int:
        return sum(on_turn(self.seats, n) == member for n in range(self.row["turn"], self.total))

    def left(self) -> List[Row]:
        gone = {p["pid"] for p in self.picks}
        return [p for pid, p in self.pool.items() if pid not in gone and not p["gone"]]

    def blocked(self, member: int) -> Dict[str, Dict[str, str]]:
        others = [short_of(count_roles([p["role"] for p in self.squad(m)])) for m in self.seats if m != member and m in self.people]
        return blocked(self.squad(member), self.turns_left(member), self.left(), others)

    def choose_for(self, member: int) -> Optional[int]:
        """The first on their wishlist they could have, else the best left."""
        no, left = self.blocked(member), {p["pid"]: p for p in self.left()}
        return next((pid for pid in list(self.people[member]["wishlist"]) + list(left) if pid in left and not _stops(left[pid], no)), None)

    def take(self, member: int, pid: Optional[int], at: datetime, auto: bool) -> None:
        """Finish this turn as of `at`: `pid` goes to `member` (None: the turn passes), and the next one's clock starts."""
        if pid is not None:
            made = {"turn": self.row["turn"], "member_id": member, "pid": pid, "auto": auto, "picked_at": at}
            self.db.execute(text("""INSERT INTO fantasy_draft_picks (league_id, turn, member_id, pid, auto, picked_at)
                VALUES (:l, :turn, :member_id, :pid, :auto, :picked_at)"""), {"l": self.league, **made})
            self.db.execute(text("INSERT INTO fantasy_squads (league_id, member_id, pid, from_week) VALUES (:l, :m, :p, 1)"),
                            {"l": self.league, "m": member, "p": pid})
            self.picks.append(made)
        self.row["turn"] += 1
        self.row["turn_at"], self.row["due_at"] = at, add_time(at, self.row["clock"])
        if self.row["turn"] >= self.total:
            self.row["finished_at"] = at

    def settle(self, now: datetime) -> bool:
        """Every turn that is over by `now`. True if anything changed."""
        before = self.row["turn"]
        while self.member is not None:
            m, person = self.member, self.people.get(self.member)
            if person is None:              # they have left the league
                self.take(m, None, self.row["turn_at"], True)
            elif person["autopilot"] and now >= self.row["turn_at"]:
                self.take(m, self.choose_for(m), self.row["turn_at"], True)
            elif now >= self.row["due_at"] + GRACE:
                self.take(m, self.choose_for(m), self.row["due_at"] + GRACE, True)
                person["missed"] += 1
                self.set_seat(m, missed=person["missed"], autopilot=person["missed"] >= MISSES)
            else:
                break
        if self.row["turn"] != before:
            self.store()
        return self.row["turn"] != before

    def set_seat(self, member: int, **values: Any) -> None:
        self.people[member].update(values)
        p = self.people[member]
        self.db.execute(text("""INSERT INTO fantasy_seats (member_id, wishlist, autopilot, missed) VALUES (:m, :w, :a, :n)
            ON CONFLICT (member_id) DO UPDATE SET wishlist = EXCLUDED.wishlist, autopilot = EXCLUDED.autopilot, missed = EXCLUDED.missed"""),
                        {"m": member, "w": list(p["wishlist"]), "a": p["autopilot"], "n": p["missed"]})

    def store(self) -> None:
        self.db.execute(text("""UPDATE fantasy_drafts SET turn = :turn, turn_at = :turn_at, due_at = :due_at, finished_at = :finished_at
            WHERE league_id = :league_id"""), {k: self.row[k] for k in ("turn", "turn_at", "due_at", "finished_at", "league_id")})


# ---- finding and holding a draft -----------------------------------------------------------------------------------------------

def tournament(db, league: int) -> Tournament:
    row = db.execute(text("SELECT game, season FROM fantasy_leagues WHERE id = :l"), {"l": league}).first()
    if not row or row[0] != "draft":
        raise TeamError("This league doesn't have a draft.", 404)
    return TOURNAMENTS[row[1]]


def _row(db, league: int, hold: bool = False) -> Optional[Row]:
    row = db.execute(text(f"SELECT * FROM fantasy_drafts WHERE league_id = :l{' FOR UPDATE' if hold else ''}"), {"l": league}).mappings().first()
    return dict(row) if row else None


def _hold(db, league: int, now: datetime) -> Optional[_Draft]:
    """The draft, held until the caller commits, with every finished turn settled. None before it has started."""
    row = _row(db, league, hold=True)
    if not row:
        return None
    d = _Draft(db, row, tournament(db, league))
    d.settle(now)
    return d


def settle(db, league: int, now: Optional[datetime] = None) -> Optional[Row]:
    """Finish the turns that are over, if any. Returns the draft's row, or None before it has started."""
    now, row = _now(now), _row(db, league)
    if not row or row["finished_at"]:
        return row
    member = on_turn(row["seats"], row["turn"])
    waiting = db.execute(text("""SELECT COALESCE(s.autopilot, FALSE) FROM fantasy_members m LEFT JOIN fantasy_seats s ON s.member_id = m.id
        WHERE m.id = :m"""), {"m": member}).scalar()
    if waiting is False and now < row["due_at"] + GRACE:
        return row
    return _hold(db, league, now).row


# ---- what people do ------------------------------------------------------------------------------------------------------------

def start(db, user_id: int, league: int, clock: int, now: Optional[datetime] = None) -> None:
    now, t = _now(now), tournament(db, league)
    if clock not in CLOCKS:
        raise TeamError("Pick one of the clocks on the page.")
    db.execute(text("SELECT id FROM fantasy_leagues WHERE id = :l FOR UPDATE"), {"l": league})  # nobody joins while it starts
    runner_of(db, league, user_id)
    if _row(db, league):
        raise TeamError("The draft has already started.", 409)
    members = list(db.execute(text("SELECT id FROM fantasy_members WHERE league_id = :l"), {"l": league}).scalars())
    if len(members) < min(t.sizes):
        raise TeamError("A draft needs at least two people, so send the invite link first.")
    rounds, ends = t.sizes[len(members)], now
    if not t.practice:
        first = locks(db, t)[0]
        for _ in range(rounds * len(members)):
            ends = add_time(ends, clock) + GRACE
            if ends >= first:
                raise TeamError(f"At that pace the draft could still be going when {t.name} starts, so pick a shorter clock.")
    secrets.SystemRandom().shuffle(members)
    db.execute(text("""INSERT INTO fantasy_drafts (league_id, clock, rounds, seats, started_at, turn_at, due_at)
        VALUES (:l, :c, :r, :s, :n, :n, :d)"""), {"l": league, "c": clock, "r": rounds, "s": members, "n": now, "d": add_time(now, clock)})
    # Captains and their order hang off a team, as in the year game.
    db.execute(text("""INSERT INTO fantasy_teams (user_id, game, season) SELECT user_id, 'draft', CAST(:l AS text) FROM fantasy_members
        WHERE league_id = :l ON CONFLICT DO NOTHING"""), {"l": league})
    _hold(db, league, now)  # the first turn may belong to somebody on autopilot


def pick(db, user_id: int, league: int, pid: int, now: Optional[datetime] = None) -> None:
    now, me = _now(now), member_of(db, league, user_id)["id"]
    d = _hold(db, league, now)
    if not d:
        raise TeamError("The draft hasn't started yet.", 409)
    mine = next((p for p in d.picks if p["pid"] == pid), None)
    if mine and mine["member_id"] == me:
        return  # the same tap twice, or a pick we made for them that they wanted
    p = d.pool.get(pid)
    if not p:
        raise TeamError("He isn't in this tournament's list. Reload the page and pick again.")
    if p["gone"]:
        raise TeamError(f"{p['name']} is out of the tournament, so pick someone else.")
    if d.member != me:
        last = next((x for x in reversed(d.picks) if x["member_id"] == me), None)
        ran_out = last and last["auto"] and now - last["picked_at"] < timedelta(seconds=30)
        raise TeamError("The draft is over." if d.member is None else
                        f"Your time ran out, so we picked {d.pool[last['pid']]['name']} for you." if ran_out else "It isn't your turn yet.", 409)
    if mine:
        raise TeamError(f"{d.people[mine['member_id']]['team_name']} already have {p['name']}.", 409)
    why = _stops(p, d.blocked(me))
    if why:
        raise TeamError(why)
    d.take(me, pid, now, False)
    if d.people[me]["missed"]:
        d.set_seat(me, missed=0)
    d.settle(now)
    d.store()


def seat(db, user_id: int, league: int, wishlist: Optional[List[int]] = None, autopilot: Optional[bool] = None, now: Optional[datetime] = None) -> None:
    """Change either. Turns that were already over are settled first, on the old ones."""
    now, me = _now(now), member_of(db, league, user_id)["id"]
    d = _hold(db, league, now)
    new: Dict[str, Any] = {}
    if wishlist is not None:
        known = set(db.execute(text("SELECT pid FROM fantasy_pool WHERE game = :g AND NOT gone"), {"g": tournament(db, league).key}).scalars())
        new["wishlist"] = [p for p in dict.fromkeys(wishlist) if p in known]
    if autopilot is not None:
        new.update(autopilot=autopilot, missed=0)
    if not d:
        d = _Draft(db, {"league_id": league, "seats": [me], "rounds": 0, "turn": 0, "finished_at": None}, tournament(db, league))
        d.set_seat(me, **new)
        return
    late = autopilot and d.member == me
    d.set_seat(me, **new)
    if late:                    # switched on during their own turn: from now, not from when the turn began
        d.row["turn_at"] = now
    d.settle(now)


def leaving(db, league: int, now: Optional[datetime] = None) -> None:
    """Before somebody leaves or is removed: finish the turns already over, so they stay as they were."""
    if db.execute(text("SELECT game FROM fantasy_leagues WHERE id = :l"), {"l": league}).scalar() == "draft":
        _hold(db, league, _now(now))


def left(db, league: int, user_id: int, now: Optional[datetime] = None) -> None:
    """After somebody has gone: their players are free again, and the draft moves on if it was waiting for them."""
    db.execute(text("DELETE FROM fantasy_teams WHERE user_id = :u AND game = 'draft' AND season = CAST(:l AS text)"), {"u": user_id, "l": league})
    row = _row(db, league, hold=True)
    if row and not row["finished_at"]:
        now = _now(now)
        d = _Draft(db, row, tournament(db, league))
        if d.member not in d.people:
            d.row["turn_at"] = now
        d.settle(now)


def progress(db, league: int, user_id: int, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Where a draft has got to, in a few words, for the list of leagues."""
    row = settle(db, league, now)
    going = bool(row) and not row["finished_at"]
    member = on_turn(row["seats"], row["turn"]) if going else None
    who = db.execute(text("SELECT user_id, team_name FROM fantasy_members WHERE id = :m"), {"m": member}).first() if going else None
    return {"started": bool(row), "finished": bool(row and row["finished_at"]), "yours": bool(who and who[0] == user_id),
            "on": who[1] if who else None, "due_at": _utc(row["due_at"]) if going else None}


# ---- the page ------------------------------------------------------------------------------------------------------------------

def _utc(moment: Optional[datetime]) -> Optional[str]:
    return moment and moment.astimezone(timezone.utc).isoformat()


def state(db, user_id: int, league: int, seen: Optional[str] = None, now: Optional[datetime] = None) -> Dict[str, Any]:
    now, me = _now(now), member_of(db, league, user_id)
    row = settle(db, league, now)
    people = db.execute(text("""SELECT m.id, m.team_name, COALESCE(s.autopilot, FALSE) AS autopilot FROM fantasy_members m
        LEFT JOIN fantasy_seats s ON s.member_id = m.id WHERE m.league_id = :l ORDER BY m.joined_at, m.id"""), {"l": league}).mappings().all()
    version = "-".join([str(row["turn"]) if row else "x", *(f"{p['id']}{'a' if p['autopilot'] else ''}" for p in people)])
    if seen == version:
        return {"same": True, "version": version, "now": _utc(now)}
    t = tournament(db, league)
    name, code = db.execute(text("SELECT name, code FROM fantasy_leagues WHERE id = :l"), {"l": league}).first()
    out: Dict[str, Any] = {
        "version": version, "now": _utc(now), "league": {"id": league, "name": name, "code": code, "runs": me["runs"]},
        "tournament": {"key": t.key, "name": t.name, "most": t.most, "practice": t.practice, "starts": _utc(locks(db, t)[0])},
        "sizes": t.sizes, "me": me["id"], "started": bool(row), "size": SIZE,
        "people": [{"member": p["id"], "team_name": p["team_name"], "autopilot": p["autopilot"]} for p in people]}
    seat_row = db.execute(text("SELECT wishlist FROM fantasy_seats WHERE member_id = :m"), {"m": me["id"]}).first()
    out["wishlist"] = list(seat_row[0]) if seat_row else []
    if not row:
        return out
    d = _Draft(db, row, t)
    out.update(clock=row["clock"], rounds=row["rounds"], seats=d.seats, turn=row["turn"], total=d.total, finished=bool(row["finished_at"]),
               on=d.member, turn_at=_utc(row["turn_at"]), due_at=_utc(row["due_at"]),
               picks=[{"turn": p["turn"], "member": p["member_id"], "pid": p["pid"], "auto": p["auto"]} for p in d.picks],
               blocked=d.blocked(me["id"]) if not row["finished_at"] and d.turns_left(me["id"]) else {"roles": {}, "sides": {}})
    return out
