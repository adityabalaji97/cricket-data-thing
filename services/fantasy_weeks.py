"""
A draft league once the draft is over (FANTASY_PLAN.md F10): weekly lineups, the bench, swaps and scores.

    lineups(db, user, league) / save_lineup   the 11 for each week, and the bench in order
    swaps(db, user, league) / save_swaps      the free players, and the one swap a week
    league_days(db, league, on)               {member id: days}, the shape services/fantasy_captains.team_days gives
    apart(db, league, member, on)             one member's score taken apart
    DraftTeam                                 what the captain page needs to know about a draft team

A week's lineup locks at the first ball of the week. When a week is over, starters who didn't play are
replaced from the bench, in its order, by those who did and keep the 11 legal; a spot nobody can fill costs 5 Impact. Captains work as in the year game.

Swaps: people ask before noon on the day after a week ends, last place gets first choice, one each. Whoever hasn't used theirs
can then take anybody still free, first come, until the next week locks. Like turns in the draft, they are decided by whoever
looks first after noon, holding the draft's row.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from itertools import combinations
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text

from services import fantasy_draft
from services.fantasy_captains import DAY, LINE, _likely, _orders, order_on, score_day, taken_apart
from services.fantasy_members import member_of
from services.fantasy_rules import SIZE
from services.fantasy_teams import TeamError, today
from services.fantasy_tournaments import EMPTY, RULES, best_eleven, can_field, legal_eleven, locks, pool

MOST_WISHES = 5
WAIT = 2  # days after a week for its last scores, before a match without any counts as not played


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc)


def _utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


class _League:
    """A league whose draft is over: who owned whom each week, and the lineups people set."""

    def __init__(self, db, league: int):
        self.db, self.id, self.t = db, league, fantasy_draft.tournament(db, league)
        self.pool = pool(db, self.t.key)
        self.members = {r["id"]: dict(r) for r in db.execute(text("""SELECT m.id, m.user_id, m.team_name, t.id AS team FROM fantasy_members m
            LEFT JOIN fantasy_teams t ON t.user_id = m.user_id AND t.game = 'draft' AND t.season = CAST(m.league_id AS text)
            WHERE m.league_id = :l"""), {"l": league}).mappings()}
        self.spells = [r for r in db.execute(text("SELECT member_id, pid, from_week, to_week FROM fantasy_squads WHERE league_id = :l"), {"l": league}).mappings()
                       if r["pid"] in self.pool]
        self.saved: Dict[int, List[Tuple[int, List[int]]]] = defaultdict(list)
        for member, week, pids in db.execute(text("SELECT member_id, week, pids FROM fantasy_lineups WHERE member_id = ANY(:m) ORDER BY week"),
                                             {"m": list(self.members)}):
            self.saved[member].append((week, list(pids)))

    @property
    def weeks(self) -> range:
        return range(1, len(self.t.weeks) + 1)

    def squad(self, member: int, week: int) -> List[int]:
        have = {s["pid"] for s in self.spells if s["member_id"] == member and s["from_week"] <= week and (s["to_week"] is None or week <= s["to_week"])}
        return [p for p in self.pool if p in have]  # the pool's order: best first

    def lineup(self, member: int, week: int) -> Tuple[List[int], List[int]]:
        """(11, bench): as last arranged, with anybody new ahead of the bench, so a new signing takes the spot of whoever he
        replaced. Until it is arranged, the best 11."""
        squad = self.squad(member, week)
        arranged = next((pids for w, pids in reversed(self.saved[member]) if w <= week), [])
        kept = [p for p in arranged[:SIZE] if p in squad]
        bench = [p for p in arranged[SIZE:] if p in squad]
        order = kept + [p for p in squad if p not in arranged] + bench
        return best_eleven([self.pool[p] for p in order])

    def owned(self) -> set:
        return {s["pid"] for s in self.spells if s["to_week"] is None}


def _open(db, league: int, now: datetime) -> _League:
    """The league, once its draft is over, with any swaps that are due decided."""
    row = fantasy_draft.settle(db, league, now)
    if not row or not row["finished_at"]:
        raise TeamError("This opens when the draft is over.", 409)
    _decide_swaps(db, league, row, now)
    return _League(db, league)


def settle(db, league: int, now: Optional[datetime] = None) -> None:
    """Decide any swaps that are due, before the league is looked at."""
    row = fantasy_draft._row(db, league)
    if row and row["finished_at"]:
        _decide_swaps(db, league, row, _now(now))


# ---- scores --------------------------------------------------------------------------------------------------------------------

def after_subs(xi: List[int], bench: List[int], played: set, roles: Dict[int, str]) -> Tuple[List[int], List[int], int]:
    """The 11 who count once a week is over: (them, who came in, spots nobody could fill). As many spots as possible are filled;
    where there is a choice, the bench's order decides."""
    absent, ready = [p for p in xi if p not in played], [p for p in bench if p in played]
    for n in range(min(len(absent), len(ready)), 0, -1):
        for came in combinations(ready, n):
            for out in combinations(absent, n):
                final = [p for p in xi if p not in out] + list(came)
                if len(xi) < SIZE or legal_eleven([roles[p] for p in final]):
                    return final, list(came), SIZE - len(xi) + len(absent) - n
    return list(xi), [], SIZE - len(xi) + len(absent)


def _weeks_over(db, lg: _League, on: date) -> List[int]:
    """Weeks whose last ball has been bowled and scored."""
    past = [w for w in lg.weeks if on > lg.t.weeks[w - 1][1]]
    if not past:
        return []
    waiting = {lg.t.week_on(r[0]) for r in db.execute(text("""SELECT match_day FROM fantasy_fixtures f WHERE competition = :c AND match_day BETWEEN :a AND :b
        AND NOT EXISTS (SELECT 1 FROM fantasy_points p WHERE p.match_id = f.match_id)"""),
                                                   {"c": lg.t.competition, "a": lg.t.weeks[0][0], "b": lg.t.weeks[-1][1]})}
    return [w for w in past if w not in waiting or on > lg.t.weeks[w - 1][1] + timedelta(days=WAIT)]


def _days(db, lg: _League, on: date, lines: bool = False, only: Optional[int] = None) -> Dict[int, List[Dict[str, Any]]]:
    members = [only] if only else list(lg.members)
    rows = db.execute(text(f"""SELECT {DAY} AS day, p.pid, p.match_id, fx.starts_at, CAST(p.impact AS float) AS impact, CAST(p.classic AS float) AS classic,
               p.classic_complete, p.competition{', ' + LINE if lines else ''}
        FROM fantasy_points p LEFT JOIN fantasy_fixtures fx ON fx.match_id = p.match_id
        WHERE p.competition = :c AND p.pid = ANY(:p) AND p.match_date BETWEEN CAST(:a AS date) - 1 AND CAST(:b AS date) + 1 AND {DAY} BETWEEN :a AND :b
        ORDER BY 1, fx.starts_at NULLS LAST, p.match_id"""),
                      {"c": lg.t.competition, "p": list({s["pid"] for s in lg.spells}), "a": lg.t.weeks[0][0], "b": min(on, lg.t.weeks[-1][1])}).mappings().all()
    by_week: Dict[int, Dict[date, Dict[int, List[Any]]]] = {w: defaultdict(lambda: defaultdict(list)) for w in lg.weeks}
    for r in rows:
        week = lg.t.week_on(r["day"])
        if week:
            by_week[week][r["day"]][r["pid"]].append(r)
    teams = {lg.members[m]["team"]: m for m in members}
    ids = [t for t in teams if t]
    chosen = {(teams[r[0]], r[1]): (r[2], r[3]) for r in db.execute(text("SELECT team_id, day, pid, set_at FROM fantasy_captains WHERE team_id = ANY(:t)"), {"t": ids})}
    orders = {teams[t]: o for t, o in _orders(db, ids).items()}
    over, roles, values = _weeks_over(db, lg, on), {p: x["role"] for p, x in lg.pool.items()}, {p: x["value"] for p, x in lg.pool.items()}
    out: Dict[int, List[Dict[str, Any]]] = {m: [] for m in members}
    for m in members:
        for w in lg.weeks:
            if on < lg.t.weeks[w - 1][0]:
                break
            xi, bench = lg.lineup(m, w)
            empty = 0
            if w in over:
                xi, _, empty = after_subs(xi, bench, {p for day in by_week[w].values() for p in day}, roles)
            squad, found = {p: values[p] for p in xi + bench}, []
            for day, played in sorted(by_week[w].items()):
                mine = {p: ms for p, ms in played.items() if p in xi}
                if mine:
                    found.append(score_day(day, mine, chosen.get((m, day)), order_on(orders.get(m, []), day, squad)))
            if empty:
                last = lg.t.weeks[w - 1][1]
                if not found or found[-1]["day"] != last:
                    found.append({"day": last, "captain": None, "chosen": None, "impact": 0.0, "classic": 0, "pending": False, "players": []})
                found[-1]["empty"] = empty
                found[-1]["impact"] = round(found[-1]["impact"] + empty * EMPTY, 2)
            out[m] += found
    return out


def league_days(db, league: int, on: Optional[date] = None) -> Dict[int, List[Dict[str, Any]]]:
    """Empty until the draft is over."""
    row = fantasy_draft._row(db, league)
    return _days(db, _League(db, league), on or today()) if row and row["finished_at"] else {}


def apart(db, league: int, member: int, on: date) -> Dict[str, Any]:
    lg = _League(db, league)
    days = _days(db, lg, on, lines=True, only=member)[member]
    week = next((w for w in lg.weeks if on <= lg.t.weeks[w - 1][1]), lg.weeks[-1])
    now, people = set(lg.squad(member, week)), {}
    for s in sorted((s for s in lg.spells if s["member_id"] == member and s["from_week"] <= week), key=lambda s: s["from_week"]):
        p = lg.pool[s["pid"]]
        people[s["pid"]] = {"pid": s["pid"], "name": p["name"], "role": p["role"], "out": None if s["pid"] in now else lg.t.weeks[s["to_week"] - 1][1].isoformat()}
    return {**taken_apart(days, people), "empty": sum(d.get("empty", 0) for d in days), "game": "draft"}


# ---- lineups -------------------------------------------------------------------------------------------------------------------

def lineups(db, user_id: int, league: int, now: Optional[datetime] = None) -> Dict[str, Any]:
    now, me = _now(now), member_of(db, league, user_id)["id"]
    lg = _open(db, league, now)
    at = locks(db, lg.t)
    games: Dict[int, Dict[str, int]] = {w: defaultdict(int) for w in lg.weeks}
    for day, a, b in db.execute(text("SELECT match_day, team1, team2 FROM fantasy_fixtures WHERE competition = :c AND match_day BETWEEN :a AND :b"),
                                {"c": lg.t.competition, "a": lg.t.weeks[0][0], "b": lg.t.weeks[-1][1]}):
        for side in (a, b) if lg.t.week_on(day) else ():
            games[lg.t.week_on(day)][side] += 1
    out = []
    for w in lg.weeks:
        xi, bench = lg.lineup(me, w)
        out.append({"week": w, "first": lg.t.weeks[w - 1][0].isoformat(), "last": lg.t.weeks[w - 1][1].isoformat(), "locks_at": _utc(at[w - 1]),
                    "locked": now >= at[w - 1], "xi": xi, "bench": bench, "games": dict(games[w])})
    return {"tournament": lg.t.key, "weeks": out, "players": [lg.pool[p] for p in lg.pool if any(p in w["xi"] or p in w["bench"] for w in out)]}


def save_lineup(db, user_id: int, league: int, week: int, pids: List[int], now: Optional[datetime] = None) -> None:
    """`pids`: the 11, then the bench in order. It also covers later weeks until they are set."""
    now, me = _now(now), member_of(db, league, user_id)["id"]
    lg = _open(db, league, now)
    if week not in lg.weeks:
        raise TeamError("There is no such week.")
    if now >= locks(db, lg.t)[week - 1]:
        raise TeamError("That week has started, so its lineup is locked.", 409)
    if len(pids) != len(set(pids)) or set(pids) != set(lg.squad(me, week)):
        raise TeamError("Your squad has changed since this page opened. Reload it and set your lineup again.", 409)
    if not legal_eleven([lg.pool[p]["role"] for p in pids[:SIZE]]):
        raise TeamError("That 11 needs 1 to 4 keepers, 3 to 6 batters, 1 to 4 all-rounders and 3 to 6 bowlers.")
    db.execute(text("""INSERT INTO fantasy_lineups (member_id, week, pids) VALUES (:m, :w, :p)
        ON CONFLICT (member_id, week) DO UPDATE SET pids = EXCLUDED.pids"""), {"m": me, "w": week, "p": pids})


# ---- swaps ---------------------------------------------------------------------------------------------------------------------

def _why_not(lg: _League, member: int, coming: int, going: int) -> str:
    """Why a swap can't happen, or ''."""
    mine = [s["pid"] for s in lg.spells if s["member_id"] == member and s["to_week"] is None]
    if coming not in lg.pool or going not in mine:
        return "One of those two has moved since this page opened. Reload it and try again."
    if lg.pool[coming]["gone"]:
        return f"{lg.pool[coming]['name']} is out of the tournament."
    if coming in lg.owned():
        return f"Somebody already has {lg.pool[coming]['name']}."
    after = [lg.pool[p] for p in mine if p != going] + [lg.pool[coming]]
    if not can_field([p["role"] for p in after]) and can_field([lg.pool[p]["role"] for p in mine]):
        return f"Without {lg.pool[going]['name']} you couldn't put out an 11, so drop somebody else."
    if sum(p["team"] == lg.pool[coming]["team"] for p in after) > RULES["side_max"]:
        return f"You can have {RULES['side_max']} players from {lg.pool[coming]['team']} at most."
    return ""


def _swap(db, lg: _League, member: int, week: int, coming: int, going: int) -> None:
    db.execute(text("UPDATE fantasy_squads SET to_week = :w WHERE league_id = :l AND pid = :p AND to_week IS NULL"), {"w": week - 1, "l": lg.id, "p": going})
    db.execute(text("INSERT INTO fantasy_squads (league_id, member_id, pid, from_week) VALUES (:l, :m, :p, :w)"), {"l": lg.id, "m": member, "p": coming, "w": week})
    lg.spells = [({**s, "to_week": week - 1} if s["pid"] == going and s["to_week"] is None else s) for s in lg.spells]
    lg.spells.append({"member_id": member, "pid": coming, "from_week": week, "to_week": None})


def _decide_swaps(db, league: int, row: Dict[str, Any], now: datetime) -> None:
    t = fantasy_draft.tournament(db, league)
    if row["swaps_done"] >= len(t.weeks) or now < t.swaps_at(row["swaps_done"] + 1):
        return
    done = db.execute(text("SELECT swaps_done FROM fantasy_drafts WHERE league_id = :l FOR UPDATE"), {"l": league}).scalar()
    lg = _League(db, league)
    while done < len(t.weeks) and now >= t.swaps_at(done + 1):
        done += 1
        asked = defaultdict(list)
        for r in db.execute(text("""SELECT member_id, rank, pid_in, pid_out FROM fantasy_swaps WHERE week = :w AND state = 'waiting' AND member_id = ANY(:m)
                ORDER BY rank"""), {"w": done, "m": list(lg.members)}).mappings():
            asked[r["member_id"]].append(r)
        if not asked:
            continue
        days = _days(db, lg, t.weeks[done - 2][1] + timedelta(days=1))
        # Last place first; level teams, whoever joined last.
        for m in sorted(lg.members, key=lambda m: (round(sum(d["impact"] for d in days[m]), 2), sum(d["classic"] for d in days[m]), -m)):
            got = next((r for r in asked[m] if not _why_not(lg, m, r["pid_in"], r["pid_out"])), None)
            if got:
                _swap(db, lg, m, done, got["pid_in"], got["pid_out"])
            for r in asked[m]:
                db.execute(text("UPDATE fantasy_swaps SET state = :s WHERE member_id = :m AND week = :w AND rank = :r"),
                           {"s": "done" if r is got else "missed", "m": m, "w": done, "r": r["rank"]})
    db.execute(text("UPDATE fantasy_drafts SET swaps_done = :w WHERE league_id = :l"), {"w": done, "l": league})


def _next_swap(db, lg: _League, me: int, now: datetime) -> Tuple[Optional[int], bool]:
    """(the week my next swap is for, whether it would happen straight away). (None, False) when there are none left."""
    at = locks(db, lg.t)
    used = set(db.execute(text("SELECT week FROM fantasy_swaps WHERE member_id = :m AND state = 'done'"), {"m": me}).scalars())
    week = next((w for w in lg.weeks if w > 1 and now < at[w - 1] and w not in used), None)
    return week, week is not None and now >= lg.t.swaps_at(week)


def swaps(db, user_id: int, league: int, now: Optional[datetime] = None) -> Dict[str, Any]:
    now, me = _now(now), member_of(db, league, user_id)["id"]
    lg = _open(db, league, now)
    week, straight = _next_swap(db, lg, me, now)
    asked = [dict(r) for r in db.execute(text("SELECT week, rank, pid_in, pid_out, state FROM fantasy_swaps WHERE member_id = :m ORDER BY week, rank"),
                                         {"m": me}).mappings()]
    owned = lg.owned()
    return {"tournament": lg.t.key, "week": week, "straight": straight, "most": MOST_WISHES,
            "decided_at": _utc(lg.t.swaps_at(week)) if week else None, "locks_at": _utc(locks(db, lg.t)[week - 1]) if week else None,
            "squad": [p for p in lg.pool if any(s["pid"] == p and s["member_id"] == me and s["to_week"] is None for s in lg.spells)],
            "taken": sorted(owned), "asked": [{"in": r["pid_in"], "out": r["pid_out"]} for r in asked if r["week"] == week and r["state"] == "waiting"],
            "past": [{"week": r["week"], "in": r["pid_in"], "out": r["pid_out"], "done": r["state"] == "done"} for r in asked if r["state"] != "waiting"]}


def save_swaps(db, user_id: int, league: int, wanted: List[Tuple[int, int]], now: Optional[datetime] = None) -> bool:
    """`wanted`: (in, out), best first; [] takes back what was asked. True when a swap has happened, False when it waits."""
    now, me = _now(now), member_of(db, league, user_id)["id"]
    _open(db, league, now)
    db.execute(text("SELECT 1 FROM fantasy_drafts WHERE league_id = :l FOR UPDATE"), {"l": league})
    lg = _League(db, league)
    week, straight = _next_swap(db, lg, me, now)
    if week is None:
        raise TeamError("There are no swaps left this season.", 409)
    if len(wanted) > MOST_WISHES or len({w[0] for w in wanted}) != len(wanted):
        raise TeamError(f"You can ask for up to {MOST_WISHES} players, each once.")
    for coming, going in wanted:
        why = _why_not(lg, me, coming, going)
        if why:
            raise TeamError(why)
    db.execute(text("DELETE FROM fantasy_swaps WHERE member_id = :m AND week = :w AND state = 'waiting'"), {"m": me, "w": week})
    if straight and wanted:
        first = db.execute(text("SELECT COALESCE(MAX(rank), 0) + 1 FROM fantasy_swaps WHERE member_id = :m AND week = :w"), {"m": me, "w": week}).scalar()
        _swap(db, lg, me, week, *wanted[0])
        db.execute(text("INSERT INTO fantasy_swaps (member_id, week, rank, pid_in, pid_out, state) VALUES (:m, :w, :r, :i, :o, 'done')"),
                   {"m": me, "w": week, "r": first, "i": wanted[0][0], "o": wanted[0][1]})
        return True
    if wanted:
        db.execute(text("INSERT INTO fantasy_swaps (member_id, week, rank, pid_in, pid_out) VALUES (:m, :w, :r, :i, :o)"),
                   [{"m": me, "w": week, "r": n + 1, "i": i, "o": o} for n, (i, o) in enumerate(wanted)])
    return False


# ---- captains ------------------------------------------------------------------------------------------------------------------

class DraftTeam:
    """A member's team as services/fantasy_captains sees one."""

    def __init__(self, db, user_id: int, league: int, now: Optional[datetime] = None):
        self.db, self.member = db, member_of(db, league, user_id)["id"]
        self.lg = _open(db, league, _now(now))
        self.id, self.starts = self.lg.members[self.member]["team"], self.lg.t.weeks[0][0]

    def _people(self, pids: List[int]) -> Dict[int, Dict[str, Any]]:
        return {p: {"pid": p, "name": self.lg.pool[p]["name"], "price": self.lg.pool[p]["value"]} for p in pids}

    def squad(self, day: date) -> Dict[int, Dict[str, Any]]:
        """Who can be captain on a day: that week's 11."""
        week = self.lg.t.week_on(day)
        return self._people(self.lg.lineup(self.member, week)[0]) if week else {}

    def everyone(self, day: date) -> Dict[int, Dict[str, Any]]:
        """Who goes in the captain order: the bench too, so it outlasts a change of lineup."""
        week = next((w for w in self.lg.weeks if day <= self.lg.t.weeks[w - 1][1]), self.lg.weeks[-1])
        bench = self.lg.lineup(self.member, week)[1]
        return {p: {**x, "bench": p in bench} for p, x in self._people(self.lg.squad(self.member, week)).items()}

    def games(self, pids: List[int], first: date, last: date) -> List[Dict[str, Any]]:
        return _likely(self.db, pids, first, last, {p: (self.lg.t.competition, self.lg.pool[p]["team"]) for p in pids})

