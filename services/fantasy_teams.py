"""
The year game's players and people's teams (FANTASY_PLAN.md F5; routes in routers/fantasy.py, tables 044 and 045).

    players(db)              everyone who can be picked, with role, country, price and last year's numbers
    team(db, user_id)        a person's current 11, or None
    save(db, user_id, pids)  check it against the rules and save it

Until the game starts a team can be changed freely. After that a first team counts from the next day (nobody scores from
matches already played), and changes are transfers (F8).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import text

from services.fantasy_rules import rules_for, validate

IST = ZoneInfo("Asia/Kolkata")
GAME, SEASON, STARTS = "year", "2027", date(2027, 1, 1)


class TeamError(Exception):
    """Why a team can't be saved: a sentence for the person, and an HTTP status."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def today() -> date:
    return datetime.now(IST).date()


def players(db) -> List[Dict[str, Any]]:
    """Dearest first. `impact` and `matches` are the calendar year before the season."""
    last = STARTS.year - 1
    return [{**dict(r), "price": float(r["price"]), "impact": float(r["impact"])} for r in db.execute(text("""
        SELECT p.pid AS id, r.name, r.role, r.country, p.price, COALESCE(s.matches, 0) AS matches, COALESCE(s.impact, 0) AS impact
        FROM fantasy_prices p JOIN player_roles r USING (pid)
        LEFT JOIN (SELECT pid, COUNT(*) AS matches, ROUND(SUM(impact), 0) AS impact FROM fantasy_points
                   WHERE match_date BETWEEN :a AND :b GROUP BY 1) s USING (pid)
        WHERE p.game = :g AND p.season = :s ORDER BY p.price DESC, s.impact DESC NULLS LAST, r.name
    """), {"g": GAME, "s": SEASON, "a": date(last, 1, 1), "b": date(last, 12, 31)}).mappings()]


def team(db, user_id: int) -> Optional[Dict[str, Any]]:
    row = db.execute(text("SELECT id, updated_at FROM fantasy_teams WHERE user_id = :u AND game = :g AND season = :s"),
                     {"u": user_id, "g": GAME, "s": SEASON}).first()
    if not row:
        return None
    mine = db.execute(text("SELECT pid, from_day FROM fantasy_team_players WHERE team_id = :t AND to_day IS NULL ORDER BY pid"),
                      {"t": row[0]}).all()
    return {"players": [r[0] for r in mine], "counts_from": min(r[1] for r in mine).isoformat() if mine else None,
            "saved_at": row[1].isoformat()}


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
    had = team(db, user_id)
    if had and set(had["players"]) == set(pids):
        return had
    if had and on >= STARTS:
        raise TeamError("The game has started, so your 11 can only change by transfers.", 409)
    team_id = db.execute(text("""INSERT INTO fantasy_teams (user_id, game, season) VALUES (:u, :g, :s)
        ON CONFLICT (user_id, game, season) DO UPDATE SET updated_at = now() RETURNING id"""),
                         {"u": user_id, "g": GAME, "s": SEASON}).scalar()
    db.execute(text("DELETE FROM fantasy_team_players WHERE team_id = :t"), {"t": team_id})  # only ever before the start
    db.execute(text("INSERT INTO fantasy_team_players (team_id, pid, price, from_day) VALUES (:t, :p, :price, :d)"),
               [{"t": team_id, "p": p, "price": rows[p]["price"], "d": max(STARTS, on + timedelta(days=1))} for p in pids])
    return team(db, user_id)
