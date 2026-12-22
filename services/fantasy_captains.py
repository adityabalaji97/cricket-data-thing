"""
Captains, and what a team scored (FANTASY_PLAN.md F7; routes in routers/fantasy.py, tables in migration 047).

    captain_on(plays, chosen, order)   who counts double on a day: the whole rule, no database
    team_days(db, team_ids)            {team id: [each day's players, captain and totals]}: every score comes from here
    breakdown(db, team, today)         one team's days and players, for the scores page
    ahead(db, team, now)               the days coming up, who is likely to play, and when each one locks
    choose / save_order                a captain for a day; the fallback order

On each match day (the IST date a match starts) one of the 11 scores double for all his matches, up or down. A choice counts
if it was made before his first ball that day; otherwise, or if he doesn't play, the highest in the order who does play gets
it. The screen locks earlier: at the first ball of the first match any of the 11 is likely to play in. "Likely" is his latest
side in that competition, which misses a player who has just moved, so scoring never relies on it.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import text

from services.fantasy_teams import GAME, IST, SEASON, STARTS, TeamError, today

DAYS_AHEAD = 7
SIDE_MEMORY = 400  # days: long enough to remember his side from a league's last season

# The day a match counts on. Until its start time is known, the date at the ground.
DAY = "COALESCE(fx.match_day, p.match_date)"
LINE = "p.breakdown->'line' AS line"


def captain_on(plays: Dict[int, Optional[datetime]], chosen: Optional[Tuple[int, datetime]], order: Iterable[int]) -> Optional[int]:
    """`plays`: {player: when his first match that day starts, or None if unknown}, for those of the 11 who played.
    `chosen`: (player, when it was set). `order`: the whole 11, highest first."""
    if chosen and chosen[0] in plays:
        starts = plays[chosen[0]]
        if starts is None or chosen[1] < starts:
            return chosen[0]
    return next((p for p in order if p in plays), None)


def _orders(db, team_ids: List[int]) -> Dict[int, List[Tuple[date, List[int]]]]:
    out = defaultdict(list)
    for team, day, pids in db.execute(text("""SELECT team_id, from_day, pids FROM fantasy_captain_orders
            WHERE team_id = ANY(:t) ORDER BY from_day"""), {"t": team_ids}):
        out[team].append((day, list(pids)))
    return out


def order_on(orders: List[Tuple[date, List[int]]], day: date, prices: Dict[int, float]) -> List[int]:
    """The 11 in captain order on a day: as last arranged, then anybody not in that (all of them at first) dearest first."""
    arranged = next((pids for since, pids in reversed(orders) if since <= day), [])
    mine = [p for p in arranged if p in prices]
    return mine + sorted((p for p in prices if p not in mine), key=lambda p: (-prices[p], p))


def team_days(db, team_ids: Iterable[int], until: Optional[date] = None, lines: bool = False) -> Dict[int, List[Dict[str, Any]]]:
    """Each day any of a team's players played while in it, oldest first: {day, captain, chosen, impact, classic, pending,
    players: [{pid, impact, classic, complete, matches: [...]}]}. Totals include the captain's double; `players` don't.
    `pending`: some Impact hasn't landed, so the day will change. `lines`: also what each player did ("line"), which a
    league's table doesn't need and is most of the work."""
    ids = list(team_ids)
    if not ids:
        return {}
    rows = db.execute(text(f"""
        SELECT tp.team_id, {DAY} AS day, tp.pid, p.match_id, fx.starts_at, CAST(p.impact AS float) AS impact,
               CAST(p.classic AS float) AS classic, p.classic_complete, p.competition{', ' + LINE if lines else ''}
        FROM fantasy_team_players tp JOIN fantasy_points p ON p.pid = tp.pid
        LEFT JOIN fantasy_fixtures fx ON fx.match_id = p.match_id
        WHERE tp.team_id = ANY(:t) AND p.match_date >= tp.from_day - 1 AND {DAY} >= tp.from_day
          AND {DAY} <= LEAST(COALESCE(tp.to_day, CAST('infinity' AS date)), COALESCE(CAST(:until AS date), CAST('infinity' AS date)))
        ORDER BY 1, 2, fx.starts_at NULLS LAST, p.match_id
    """), {"t": ids, "until": until}).mappings().all()
    squads = defaultdict(list)
    for r in db.execute(text("SELECT team_id, pid, CAST(price AS float) AS price, from_day, to_day FROM fantasy_team_players WHERE team_id = ANY(:t)"),
                        {"t": ids}).mappings():
        squads[r["team_id"]].append(r)
    chosen = {(r[0], r[1]): (r[2], r[3]) for r in db.execute(text("SELECT team_id, day, pid, set_at FROM fantasy_captains WHERE team_id = ANY(:t)"), {"t": ids})}
    orders = _orders(db, ids)

    days: Dict[Tuple[int, date], Dict[int, List[Any]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        days[(r["team_id"], r["day"])][r["pid"]].append(r)
    out: Dict[int, List[Dict[str, Any]]] = {t: [] for t in ids}
    for (team, day), played in sorted(days.items()):
        prices = {s["pid"]: s["price"] for s in squads[team] if s["from_day"] <= day and (s["to_day"] is None or day <= s["to_day"])}
        plays = {pid: min((m["starts_at"] for m in ms if m["starts_at"]), default=None) for pid, ms in played.items()}
        pick = chosen.get((team, day))
        captain = captain_on(plays, pick, order_on(orders[team], day, prices))
        people = [{"pid": pid, "impact": round(sum(m["impact"] or 0 for m in ms), 2), "classic": sum(m["classic"] for m in ms),
                   "complete": all(m["classic_complete"] for m in ms),
                   "matches": [{"competition": m["competition"], "impact": m["impact"], "classic": m["classic"], "line": m.get("line") or {}}
                               for m in ms]} for pid, ms in played.items()]
        double = next(p for p in people if p["pid"] == captain)
        out[team].append({
            "day": day, "captain": captain, "chosen": pick[0] if pick else None,
            "impact": round(sum(p["impact"] for p in people) + double["impact"], 2),
            "classic": sum(p["classic"] for p in people) + double["classic"],
            "pending": any(m["impact"] is None for ms in played.values() for m in ms), "players": people})
    return out


def breakdown(db, team: int, today: date) -> Dict[str, Any]:
    """A team's score taken apart: its days, newest first, and each player's share, the captain's extra included, which adds
    up to the total. Players who only count from tomorrow aren't in it, so a friend's transfer isn't given away early."""
    days = team_days(db, [team], today, lines=True)[team]
    spells = [dict(r) for r in db.execute(text("""
        SELECT tp.pid, r.name, r.role, tp.from_day, tp.to_day FROM fantasy_team_players tp JOIN player_roles r USING (pid)
        WHERE tp.team_id = :t AND tp.from_day <= :d ORDER BY tp.from_day"""), {"t": team, "d": today}).mappings()]
    people: Dict[int, Dict[str, Any]] = {}
    for s in spells:
        p = people.setdefault(s["pid"], {"pid": s["pid"], "name": s["name"], "role": s["role"], "impact": 0.0, "classic": 0.0, "matches": 0, "captained": 0})
        p["out"] = s["to_day"].isoformat() if s["to_day"] is not None and s["to_day"] < today else None  # the last day he counted
    for d in days:
        for p in d["players"]:
            mine, times = people[p["pid"]], 2 if p["pid"] == d["captain"] else 1
            mine["impact"] += times * p["impact"]
            mine["classic"] += times * p["classic"]
            mine["matches"] += len(p["matches"])
            mine["captained"] += times - 1
    for p in people.values():
        p["impact"] = round(p["impact"], 2)
    return {"impact": round(sum(d["impact"] for d in days), 2), "classic": sum(d["classic"] for d in days),
            "players": sorted(people.values(), key=lambda p: (-p["impact"], p["name"])),
            "days": [{**d, "day": d["day"].isoformat(), "players": sorted(d["players"], key=lambda p: (-p["impact"], p["pid"]))} for d in reversed(days)]}


# ---- the days ahead --------------------------------------------------------------------------------------------------------

def _team_id(db, user_id: int) -> int:
    team = db.execute(text("SELECT id FROM fantasy_teams WHERE user_id = :u AND game = :g AND season = :s"), {"u": user_id, "g": GAME, "s": SEASON}).scalar()
    if not team:
        raise TeamError("Pick your 11 first.", 404)
    return team


def scores(db, user_id: int, on: Optional[date] = None) -> Dict[str, Any]:
    return breakdown(db, _team_id(db, user_id), max(on or today(), STARTS))


def _squad(db, team: int, day: date) -> Dict[int, Dict[str, Any]]:
    """{pid: {name, price}} of the 11 on a day; before the game starts, the 11 it will start with."""
    return {r["pid"]: dict(r) for r in db.execute(text("""
        SELECT tp.pid, r.name, CAST(tp.price AS float) AS price FROM fantasy_team_players tp JOIN player_roles r USING (pid)
        WHERE tp.team_id = :t AND tp.from_day <= :d AND (tp.to_day IS NULL OR tp.to_day >= :d)"""), {"t": team, "d": day}).mappings()}


def _likely(db, pids: List[int], first: date, last: date) -> List[Dict[str, Any]]:
    """Fixtures from first to last that each player is likely to be in: his latest side in that competition."""
    return [dict(r) for r in db.execute(text("""
        WITH side AS (SELECT DISTINCT ON (pid, competition) pid, competition, team FROM fantasy_points
                      WHERE pid = ANY(:p) AND match_date >= :since ORDER BY pid, competition, match_date DESC, match_id DESC)
        SELECT s.pid, fx.match_day, fx.starts_at, fx.competition, s.team, CASE WHEN fx.team1 = s.team THEN fx.team2 ELSE fx.team1 END AS against
        FROM fantasy_fixtures fx JOIN side s ON s.competition = fx.competition AND s.team IN (fx.team1, fx.team2)
        WHERE fx.match_day BETWEEN :a AND :b ORDER BY fx.starts_at, s.pid
    """), {"p": pids, "a": first, "b": last, "since": first - timedelta(days=SIDE_MEMORY)}).mappings()]


def _lock(db, team: int, day: date) -> Optional[datetime]:
    """When a day's captain locks: the first ball of the first match any of that day's 11 is likely to play in."""
    return min((f["starts_at"] for f in _likely(db, list(_squad(db, team, day)), day, day)), default=None)


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc)


def _utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


def ahead(db, user_id: int, now: Optional[datetime] = None) -> Dict[str, Any]:
    now, team = _now(now), _team_id(db, user_id)
    first = max(now.astimezone(IST).date(), STARTS)
    # The 11 can differ by day once there are transfers, so ask for each day.
    chosen = {r[0]: r[1] for r in db.execute(text("SELECT day, pid FROM fantasy_captains WHERE team_id = :t AND day >= :d"), {"t": team, "d": first})}
    orders, days = _orders(db, [team])[team], []
    for day in (first + timedelta(days=i) for i in range(DAYS_AHEAD)):
        squad = _squad(db, team, day)
        games = [f for f in _likely(db, list(squad), day, day)]
        if not games:
            continue
        order = order_on(orders, day, {p: s["price"] for p, s in squad.items()})
        locks = games[0]["starts_at"]
        by_player = defaultdict(list)
        for f in games:
            by_player[f["pid"]].append({"competition": f["competition"], "team": f["team"], "against": f["against"], "starts_at": _utc(f["starts_at"])})
        pick = chosen.get(day)
        days.append({"day": day.isoformat(), "locks_at": _utc(locks), "locked": now >= locks, "captain": pick if pick in squad else None,
                     "stand_in": next(p for p in order if p in by_player),
                     "players": [{"pid": p, "name": squad[p]["name"], "matches": by_player[p]} for p in order if p in by_player]})
    squad = _squad(db, team, first)
    return {"days": days, "order": [{"pid": p, "name": squad[p]["name"]} for p in order_on(orders, first, {p: s["price"] for p, s in squad.items()})]}


def choose(db, user_id: int, day: date, pid: int, now: Optional[datetime] = None) -> None:
    now, team = _now(now), _team_id(db, user_id)
    today = now.astimezone(IST).date()
    if day < max(today, STARTS) or day > max(today, STARTS) + timedelta(days=DAYS_AHEAD):
        raise TeamError("You can choose a captain for today and the week ahead.")
    squad = _squad(db, team, day)
    if pid not in squad:
        raise TeamError("He isn't in your 11 that day, so pick someone who is.")
    locks = _lock(db, team, day)
    if locks and now >= locks:
        raise TeamError("That day's captain is locked: one of your players' matches has started.", 409)
    db.execute(text("""INSERT INTO fantasy_captains (team_id, day, pid, set_at) VALUES (:t, :d, :p, :n)
        ON CONFLICT (team_id, day) DO UPDATE SET pid = EXCLUDED.pid, set_at = EXCLUDED.set_at"""), {"t": team, "d": day, "p": pid, "n": now})


def save_order(db, user_id: int, pids: List[int], now: Optional[datetime] = None) -> date:
    """Returns the day it applies from: today if no counted match has started, else tomorrow. Any match, not just those of
    likely players: an order has no check on each player's first ball as a choice does (captain_on), so rearranging it after
    a match had begun could use what somebody unexpected had already done."""
    now, team = _now(now), _team_id(db, user_id)
    day = max(now.astimezone(IST).date(), STARTS)
    if db.execute(text("SELECT 1 FROM fantasy_fixtures WHERE match_day = :d AND starts_at <= :n LIMIT 1"), {"d": day, "n": now}).scalar():
        day += timedelta(days=1)
    # With a transfer waiting, the page may show today's 11 or tomorrow's; order_on places whoever is missing.
    if len(pids) != len(set(pids)) or set(pids) not in (set(_squad(db, team, day)), set(_squad(db, team, day - timedelta(days=1)))):
        raise TeamError("Your 11 has changed since this page opened. Reload it and order them again.")
    db.execute(text("""INSERT INTO fantasy_captain_orders (team_id, from_day, pids) VALUES (:t, :d, :p)
        ON CONFLICT (team_id, from_day) DO UPDATE SET pids = EXCLUDED.pids"""), {"t": team, "d": day, "p": pids})
    return day
