"""
The tournaments a league can draft for (FANTASY_PLAN.md F10): weeks, squad sizes, and what the rules say about a squad.

A tournament is on offer once fantasy_pool has its players (scripts/build_fantasy_pool.py). Weeks are IST match days, both ends
included; the lineup locks at the first ball of the week, taken from fantasy_fixtures once ESPN has it, else `locks`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text

from services.fantasy_rules import ROLES, SIZE, rules_for
from services.fantasy_teams import IST, people

RULES = rules_for("draft")
EMPTY = -5.0  # Impact for a spot in the 11 nobody can fill


def _ist(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), IST)


@dataclass(frozen=True)
class Tournament:
    key: str
    name: str
    competition: str                 # as fantasy_points.competition
    sizes: Dict[int, int]            # people: players each
    weeks: Tuple[Tuple[date, date, datetime], ...]
    squads: str = ""                 # its squad file; without one, whoever played in it
    practice: bool = False           # already played: scores are in as soon as the draft is

    @property
    def most(self) -> int:
        return max(self.sizes)

    def week_on(self, day: date) -> Optional[int]:
        return next((i + 1 for i, (a, b, _) in enumerate(self.weeks) if a <= day <= b), None)

    def swaps_at(self, week: int) -> datetime:
        """Swaps for a week are decided at noon the day after the week before it ends, once the scores are in."""
        return _ist(self.weeks[week - 2][1] + timedelta(days=1), 12)


TOURNAMENTS = {t.key: t for t in (
    Tournament("sa20-2027", "SA20 2027", "SA20", {2: 15, 3: 15, 4: 13, 5: 13}, (
        (date(2027, 1, 17), date(2027, 1, 24), _ist(date(2027, 1, 17), 19)),
        (date(2027, 1, 26), date(2027, 1, 31), _ist(date(2027, 1, 26), 21)),
        (date(2027, 2, 2), date(2027, 2, 7), _ist(date(2027, 2, 2), 21)),
        (date(2027, 2, 9), date(2027, 2, 14), _ist(date(2027, 2, 9), 21))), squads="data/squads/sa20_2027.json"),
    # January 2026's league stage, less its first week, which has no fantasy points.
    Tournament("sa20-2026-practice", "Practice on SA20 2026", "SA20", {2: 15, 3: 15, 4: 13, 5: 13}, (
        (date(2026, 1, 1), date(2026, 1, 6), _ist(date(2026, 1, 1), 19)),
        (date(2026, 1, 7), date(2026, 1, 13), _ist(date(2026, 1, 7), 19)),
        (date(2026, 1, 14), date(2026, 1, 19), _ist(date(2026, 1, 14), 19))), practice=True),
)}


def locks(db, t: Tournament) -> List[datetime]:
    """When each week's lineup locks. Never later than its first match, however the schedule has moved."""
    found = {r[0]: r[1] for r in db.execute(text("""SELECT match_day, MIN(starts_at) FROM fantasy_fixtures WHERE competition = :c
        AND match_day BETWEEN :a AND :b GROUP BY 1"""), {"c": t.competition, "a": t.weeks[0][0], "b": t.weeks[-1][1]})}
    return [min((s for d, s in found.items() if a <= d <= b), default=at).astimezone(timezone.utc) for a, b, at in t.weeks]


def on_offer(db, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Tournaments somebody could start a draft league for now."""
    now = now or datetime.now(timezone.utc)
    have = {r[0] for r in db.execute(text("SELECT DISTINCT game FROM fantasy_pool"))}
    return [{"key": t.key, "name": t.name, "most": t.most, "practice": t.practice, "starts": t.weeks[0][0].isoformat()}
            for t in TOURNAMENTS.values() if t.key in have and (t.practice or now < locks(db, t)[0])]


# ---- squads ----------------------------------------------------------------------------------------------------------------

def count_roles(roles: List[str]) -> Dict[str, int]:
    return {r: roles.count(r) for r in ROLES}


def short_of(have: Dict[str, int]) -> Dict[str, int]:
    """What a squad still needs before it can field a legal 11."""
    return {r: ROLES[r]["min"] - n for r, n in have.items() if n < ROLES[r]["min"]}


def can_field(roles: List[str], still: int = 0) -> bool:
    """Whether a squad with `still` more players to come can put out a legal 11."""
    have = count_roles(roles)
    return sum(short_of(have).values()) <= still and sum(min(n, ROLES[r]["max"]) for r, n in have.items()) + still >= SIZE


def legal_eleven(roles: List[str]) -> bool:
    have = count_roles(roles)
    return len(roles) == SIZE and all(ROLES[r]["min"] <= n <= ROLES[r]["max"] for r, n in have.items())


def best_eleven(players: List[Dict[str, Any]]) -> Tuple[List[int], List[int]]:
    """(11, bench): the first in the list who make a legal 11, each role's minimum and then whoever comes next with room; the
    rest, in order, are the bench. Fewer than 11 when a role can't be covered: its spot stays empty."""
    have = {r: 0 for r in ROLES}
    size = SIZE - sum(max(0, ROLES[r]["min"] - sum(p["role"] == r for p in players)) for r in ROLES)
    chosen = []
    for want_minimum in (True, False):
        for p in players:
            r = p["role"]
            if p["pid"] in chosen or len(chosen) >= size or have[r] >= ROLES[r]["min" if want_minimum else "max"]:
                continue
            chosen.append(p["pid"])
            have[r] += 1
    place = {p["pid"]: i for i, p in enumerate(players)}
    return sorted(chosen, key=place.get), [p["pid"] for p in players if p["pid"] not in chosen]


def pool(db, key: str) -> Dict[int, Dict[str, Any]]:
    """{pid: {pid, name, role, team, value, gone}}, the best first. `gone`: out of the tournament, so nobody new can have him."""
    return {r["pid"]: {**dict(r), "value": float(r["value"])} for r in db.execute(text("""SELECT pid, name, role, team, value, gone
        FROM fantasy_pool WHERE game = :g ORDER BY value DESC, name, pid"""), {"g": key}).mappings()}


def players(db, key: str) -> List[Dict[str, Any]]:
    """The draft page's list: everyone in the pool, best first, with last year's numbers from the matches the year game counts."""
    source = """fantasy_pool f CROSS JOIN LATERAL (SELECT f.name, f.role, (SELECT country FROM player_roles x WHERE x.pid = f.pid) AS country) r
        WHERE f.game = :g"""
    gone = {p for p, r in pool(db, key).items() if r["gone"]}
    return [{**{k: v for k, v in p.items() if k != "price"}, "gone": p["id"] in gone} for p in people(db, source, "f.value", {"g": key}, "f.team")]
