"""
The year game's players and people's teams (FANTASY_PLAN.md F5; routes in routers/fantasy.py, tables 044 and 045).

    players(db)              everyone who can be picked, with role, country, price and last year's numbers
    team(db, user_id)        a person's current 11, or None
    save(db, user_id, pids)  check it against the rules and save it

Until a team starts counting it can be changed freely: until 1 January, or for somebody who joins later until the day after
they first save (nobody scores from matches already played). After that every new player is a transfer: MONTHLY a month,
unused ones carry over, never more than MOST held. A transfer counts from the next day, and can be changed or undone until
then.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import text

from services.fantasy_rules import rules_for, validate

IST = ZoneInfo("Asia/Kolkata")
GAME, SEASON, STARTS = "year", "2027", date(2027, 1, 1)
MONTHLY, MOST = 3, 6


class TeamError(Exception):
    """Why a team can't be saved: a sentence for the person, and an HTTP status."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def today() -> date:
    return datetime.now(IST).date()


def players(db) -> List[Dict[str, Any]]:
    """Dearest first. `impact`, `matches` and the batting and bowling figures are the calendar year before the season, in the
    matches the game counts; `season_*` are this season so far."""
    return people(db, "fantasy_prices f JOIN player_roles r USING (pid) WHERE f.game = :g AND f.season = :s", "f.price", {"g": GAME, "s": SEASON})


def people(db, source: str, worth: str, params: Dict[str, Any], side: str = "") -> List[Dict[str, Any]]:
    """`source`: FROM and WHERE, with player_roles as r and somebody's row as f. `worth`: the column to rank on, as `price`.
    `side`: the column with his team, if he has one here."""
    last = STARTS.year - 1
    line = {c: f"COALESCE(SUM(CAST(breakdown->'line'->>'{c}' AS int)) FILTER (WHERE match_date <= :b), 0) AS {c}"
            for c in ("runs", "balls", "wickets", "conceded", "balls_bowled")}
    return [{**dict(r), "price": float(r["price"]), "impact": float(r["impact"]), "season_impact": float(r["season_impact"])}
            for r in db.execute(text(f"""
        SELECT q.id, q.name, q.role, q.country, {'q.team, ' if side else ''}q.price, COALESCE(s.matches, 0) AS matches, COALESCE(s.impact, 0) AS impact,
               {', '.join(f'COALESCE(s.{c}, 0) AS {c}' for c in line)},
               COALESCE(s.season_matches, 0) AS season_matches, COALESCE(s.season_impact, 0) AS season_impact
        FROM (SELECT f.pid AS id, r.name, r.role, r.country, {worth} AS price{f', {side} AS team' if side else ''} FROM {source}) q
        LEFT JOIN (SELECT pid, COUNT(*) FILTER (WHERE match_date <= :b) AS matches, ROUND(SUM(impact) FILTER (WHERE match_date <= :b), 0) AS impact,
                          COUNT(*) FILTER (WHERE match_date > :b) AS season_matches, ROUND(SUM(impact) FILTER (WHERE match_date > :b), 0) AS season_impact,
                          {', '.join(line.values())}
                   FROM fantasy_points WHERE match_date >= :a GROUP BY 1) s ON s.pid = q.id
        ORDER BY q.price DESC, s.impact DESC NULLS LAST, q.name
    """), {**params, "a": date(last, 1, 1), "b": date(last, 12, 31)}).mappings()]


def transfers_left(first_day: date, made: Dict[Tuple[int, int], int], on: date) -> int:
    """How many transfers somebody has on a day. `made`: {(year, month): transfers made in it}. The month their team starts
    counting is their first."""
    month, last, left = (first_day.year, first_day.month), max((on.year, on.month), (first_day.year, first_day.month)), 0
    while month <= last:
        left = min(MOST, left + MONTHLY) - made.get(month, 0)
        month = (month[0] + month[1] // 12, month[1] % 12 + 1)
    return left


def _spells(db, team_id: int) -> List[Dict[str, Any]]:
    return [dict(r) for r in db.execute(text("SELECT pid, from_day, to_day FROM fantasy_team_players WHERE team_id = :t ORDER BY pid, from_day"),
                                        {"t": team_id}).mappings()]


def _state(spells: List[Dict[str, Any]], on: date) -> Dict[str, Any]:
    """Where a team stands on a day: who counts today, who will from tomorrow, and the transfers left after today's."""
    first = min(s["from_day"] for s in spells)
    made: Dict[Tuple[int, int], int] = {}
    for s in spells:
        if s["from_day"] > first:  # he came in by a transfer, made the day before he counts
            day = s["from_day"] - timedelta(days=1)
            made[(day.year, day.month)] = made.get((day.year, day.month), 0) + 1
    now = {s["pid"] for s in spells if s["from_day"] <= on and (s["to_day"] is None or s["to_day"] >= on)}
    after = {s["pid"] for s in spells if s["to_day"] is None}
    return {"first": first, "counting": first <= on, "now": now, "after": after, "left": transfers_left(first, made, on)}


def team(db, user_id: int, on: Optional[date] = None) -> Optional[Dict[str, Any]]:
    row = db.execute(text("SELECT id, updated_at FROM fantasy_teams WHERE user_id = :u AND game = :g AND season = :s"),
                     {"u": user_id, "g": GAME, "s": SEASON}).first()
    if not row:
        return None
    on = on or today()
    s = _state(_spells(db, row[0]), on)
    changing = s["counting"] and s["now"] != s["after"]
    return {"players": sorted(s["after"]), "counts_from": s["first"].isoformat(), "saved_at": row[1].isoformat(), "counting": s["counting"],
            "transfers_left": s["left"] if s["counting"] else None,
            # Made today, counting from tomorrow; until then they can be undone.
            "today": {"in": sorted(s["after"] - s["now"]), "out": sorted(s["now"] - s["after"])} if changing else None}


def save(db, user_id: int, pids: List[int], on: Optional[date] = None) -> Dict[str, Any]:
    """The caller commits. Raises TeamError."""
    on = on or today()
    rows = {r["pid"]: r for r in db.execute(text("""
        SELECT p.pid, r.name, r.role, r.country, p.price FROM fantasy_prices p JOIN player_roles r USING (pid)
        WHERE p.game = :g AND p.season = :s AND p.pid = ANY(:p)"""), {"g": GAME, "s": SEASON, "p": list(set(pids))}).mappings()}
    if any(p not in rows for p in pids):
        raise TeamError("One of those players isn't in this year's game any more. Reload the page and pick again.")
    broken = validate([{"id": p, "name": rows[p]["name"], "role": rows[p]["role"], "price": float(rows[p]["price"]),
                        "side": rows[p]["country"], "overseas": False} for p in pids], rules_for(GAME))
    if broken:
        raise TeamError(broken[0]["message"])
    # One save at a time for each person: two tabs can't both think they are first.
    db.execute(text("SELECT id FROM users WHERE id = :u FOR UPDATE"), {"u": user_id})
    had = team(db, user_id, on)
    if had and set(had["players"]) == set(pids):
        return had
    if had and had["counting"]:
        _transfer(db, user_id, {p: rows[p]["price"] for p in pids}, on)
        return team(db, user_id, on)
    team_id = db.execute(text("""INSERT INTO fantasy_teams (user_id, game, season) VALUES (:u, :g, :s)
        ON CONFLICT (user_id, game, season) DO UPDATE SET updated_at = now() RETURNING id"""),
                         {"u": user_id, "g": GAME, "s": SEASON}).scalar()
    db.execute(text("DELETE FROM fantasy_team_players WHERE team_id = :t"), {"t": team_id})  # only ever before it counts
    db.execute(text("INSERT INTO fantasy_team_players (team_id, pid, price, from_day) VALUES (:t, :p, :price, :d)"),
               [{"t": team_id, "p": p, "price": rows[p]["price"], "d": max(STARTS, on + timedelta(days=1))} for p in pids])
    return team(db, user_id, on)


def _transfer(db, user_id: int, wanted: Dict[int, Any], on: date) -> None:
    """From today's 11 to `wanted` (already a legal 11), from tomorrow. Whatever was changed earlier today is undone first,
    so only the difference from the 11 that counts today is paid for."""
    team_id = db.execute(text("""UPDATE fantasy_teams SET updated_at = now() WHERE user_id = :u AND game = :g AND season = :s
        RETURNING id"""), {"u": user_id, "g": GAME, "s": SEASON}).scalar()
    tomorrow = on + timedelta(days=1)
    db.execute(text("DELETE FROM fantasy_team_players WHERE team_id = :t AND from_day = :d"), {"t": team_id, "d": tomorrow})
    db.execute(text("UPDATE fantasy_team_players SET to_day = NULL WHERE team_id = :t AND to_day = :d"), {"t": team_id, "d": on})
    s = _state(_spells(db, team_id), on)
    coming, going = [p for p in wanted if p not in s["now"]], [p for p in s["now"] if p not in wanted]
    if len(coming) > s["left"]:
        have = "no transfers" if not s["left"] else "1 transfer" if s["left"] == 1 else f"{s['left']} transfers"
        raise TeamError(f"You have {have} left and this needs {len(coming)}, so put {'someone' if len(coming) - s['left'] == 1 else 'some players'} back.")
    db.execute(text("UPDATE fantasy_team_players SET to_day = :d WHERE team_id = :t AND to_day IS NULL AND pid = ANY(:p)"),
               {"d": on, "t": team_id, "p": going})
    if coming:
        db.execute(text("INSERT INTO fantasy_team_players (team_id, pid, price, from_day) VALUES (:t, :p, :price, :d)"),
                   [{"t": team_id, "p": p, "price": wanted[p], "d": tomorrow} for p in coming])
