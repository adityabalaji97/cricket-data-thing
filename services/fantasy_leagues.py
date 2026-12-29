"""
Leagues: friends, an invite link and a table (FANTASY_PLAN.md F6; routes in routers/fantasy.py, tables in migration 046).

A person has one 11 for the year game, and it plays in every league they are in. The table ranks by Impact and shows Classic
beside it. Members see each other's team names and scores, never a name or email; once the game
is on they also see each other's players and days (member), but never a transfer that is still to come. Whoever joined first runs the league: they can remove people and change the link.

A draft league (game 'draft') has a team of its own for each member instead: services/fantasy_draft.py until everyone is
picked, services/fantasy_weeks.py after. The rest, the table and the invite included, is shared.

Scores come from services/fantasy_captains.team_days or fantasy_weeks.league_days, captains doubled.
"""
from __future__ import annotations

import re
import secrets
from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from services import fantasy_draft, fantasy_weeks
from services.fantasy_captains import breakdown, team_days
from services.fantasy_members import member_of, runner_of
from services.fantasy_teams import GAME, SEASON, STARTS
from services.fantasy_teams import TeamError as LeagueError
from services.fantasy_teams import today
from services.fantasy_tournaments import TOURNAMENTS, on_offer

MOST_MEMBERS, MOST_LEAGUES = 100, 20
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o or 1/l/i: a code can be read out
CODE = re.compile("^[" + ALPHABET + "]{10}$")


def _name(value: str, what: str) -> str:
    """A name people typed: spaces tidied, nothing invisible, 1 to 30 characters."""
    clean = " ".join("".join(c if c.isprintable() else " " if c.isspace() else "" for c in (value or "")).split())
    if not 1 <= len(clean) <= 30:
        raise LeagueError(f"Give your {what} a name of up to 30 characters.")
    return clean


def _new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(10))


def _lock_user(db, user_id: int) -> None:
    db.execute(text("SELECT id FROM users WHERE id = :u FOR UPDATE"), {"u": user_id})


def _room_for_one_more(db, user_id: int) -> None:
    if db.execute(text("SELECT COUNT(*) FROM fantasy_members WHERE user_id = :u"), {"u": user_id}).scalar() >= MOST_LEAGUES:
        raise LeagueError(f"You can be in {MOST_LEAGUES} leagues at most, so leave one first.")


def _add(db, league: int, user_id: int, team_name: str) -> None:
    db.execute(text("INSERT INTO fantasy_members (league_id, user_id, team_name, joined_at) VALUES (:l, :u, :t, clock_timestamp())"),
               {"l": league, "u": user_id, "t": team_name})


def create(db, user_id: int, name: str, team_name: str, tournament: Optional[str] = None) -> int:
    """`tournament`: draft for that one, instead of playing the year game."""
    if tournament and tournament not in {t["key"] for t in on_offer(db)}:
        raise LeagueError("You can't start a draft for that any more.")
    name, team_name = _name(name, "league"), _name(team_name, "team")
    _lock_user(db, user_id)
    _room_for_one_more(db, user_id)
    # Leagues whose last member deleted their account.
    db.execute(text("DELETE FROM fantasy_leagues l WHERE NOT EXISTS (SELECT 1 FROM fantasy_members m WHERE m.league_id = l.id)"))
    league = db.execute(text("INSERT INTO fantasy_leagues (name, game, season, code) VALUES (:n, :g, :s, :c) RETURNING id"),
                        {"n": name, "g": "draft" if tournament else GAME, "s": tournament or SEASON, "c": _new_code()}).scalar()
    _add(db, league, user_id, team_name)
    return league


def invite(db, code: str, user_id: Optional[int]) -> Optional[Dict[str, Any]]:
    """What the link shows before joining: the league's name and size, and the team name of whoever runs it; `id` only for
    someone already in it."""
    if not CODE.match(code or ""):
        return None
    row = db.execute(text("""SELECT l.name, l.game, l.season, EXISTS (SELECT 1 FROM fantasy_drafts d WHERE d.league_id = l.id) AS started, COUNT(m.id) AS members, MAX(l.id) FILTER (WHERE m.user_id = :u) AS id,
               (ARRAY_AGG(m.team_name ORDER BY m.joined_at, m.id))[1] AS run_by
        FROM fantasy_leagues l JOIN fantasy_members m ON m.league_id = l.id WHERE l.code = :c GROUP BY l.id"""),
                     {"c": code, "u": user_id}).mappings().first()
    if not row:
        return None
    found = dict(row)
    season = TOURNAMENTS.get(found.pop("season"))
    return {**found, "tournament": season.name if season else None, "most": season.most if season else MOST_MEMBERS}


def join(db, user_id: int, code: str, team_name: str) -> int:
    """The league's id. Joining one you're in already changes nothing."""
    _lock_user(db, user_id)
    # The lock on the league makes the size and name checks hold when friends join at the same moment.
    league, game, season = None, None, None
    if CODE.match(code or ""):
        league, game, season = db.execute(text("SELECT id, game, season FROM fantasy_leagues WHERE code = :c FOR UPDATE"), {"c": code}).first() or (None, None, None)
    if not league:
        raise LeagueError("That invite link doesn't work any more. Ask your friend for a new one.", 404)
    if db.execute(text("SELECT 1 FROM fantasy_members WHERE league_id = :l AND user_id = :u"), {"l": league, "u": user_id}).scalar():
        return league
    _room_for_one_more(db, user_id)
    most = TOURNAMENTS[season].most if game == "draft" else MOST_MEMBERS
    if db.execute(text("SELECT COUNT(*) FROM fantasy_members WHERE league_id = :l"), {"l": league}).scalar() >= most:
        raise LeagueError(f"That league is full: {most} people is the most.")
    if game == "draft" and db.execute(text("SELECT 1 FROM fantasy_drafts WHERE league_id = :l"), {"l": league}).scalar():
        raise LeagueError("Their draft has already started, so nobody else can join.")
    team_name = _name(team_name, "team")
    _free(db, league, team_name)
    _add(db, league, user_id, team_name)
    return league


def _free(db, league: int, team_name: str, but: int = 0) -> None:
    if db.execute(text("SELECT 1 FROM fantasy_members WHERE league_id = :l AND lower(team_name) = lower(:t) AND id <> :but"),
                  {"l": league, "t": team_name, "but": but}).scalar():
        raise LeagueError(f"Somebody in this league is already called {team_name}, so pick another name.")


def _line(days: List[Dict[str, Any]]) -> List[List[Any]]:
    """A team's Impact added up, match day by match day: [[day, total so far]]."""
    total, by = 0.0, {}
    for d in sorted(days, key=lambda d: d["day"]):
        total += d["impact"]
        by[d["day"].isoformat()] = round(total, 1)
    return [[day, v] for day, v in by.items()]


def _scores(db, leagues: List[int], on: Optional[date] = None) -> List[Dict[str, Any]]:
    """Every member of these leagues with their totals, best first; people with no 11 come last, unranked. Nobody has a
    place until somebody's player has played. Counts days up to `on` (today), as the scores page does, so the two totals can't
    differ. `recent`: what each made on the league's latest match day."""
    rows = [dict(r) for r in db.execute(text("""
        SELECT m.league_id, m.id, m.user_id, m.team_name, t.id AS team, t.id IS NOT NULL AS picked,
               ROW_NUMBER() OVER (PARTITION BY m.league_id ORDER BY m.joined_at, m.id) AS joined
        FROM fantasy_members m LEFT JOIN fantasy_teams t ON t.user_id = m.user_id AND t.game = :g AND t.season = :s
        WHERE m.league_id = ANY(:l)"""), {"l": leagues, "g": GAME, "s": SEASON}).mappings()]
    drafts = {r[0]: r[1] for r in db.execute(text("""SELECT l.id, d.finished_at IS NOT NULL FROM fantasy_leagues l
        LEFT JOIN fantasy_drafts d ON d.league_id = l.id WHERE l.id = ANY(:l) AND l.game = 'draft'"""), {"l": leagues})}
    days = team_days(db, {r["team"] for r in rows if r["team"] and r["league_id"] not in drafts}, on or today())
    for league, drafted in drafts.items():
        found = fantasy_weeks.league_days(db, league, on or today()) if drafted else {}
        for r in rows:
            if r["league_id"] == league:  # a member's team here is theirs in this league alone
                r["team"], r["picked"] = ("draft", r["id"]), drafted
                days[r["team"]] = found.get(r["id"], [])
    for r in rows:
        played = days.get(r["team"], [])
        r.update(runs=r["joined"] == 1, impact=round(sum(d["impact"] for d in played), 2), classic=sum(d["classic"] for d in played),
                 played=sum(len(d["players"]) for d in played), line=_line(played))
    rows.sort(key=lambda r: (not r["picked"], -r["impact"], -r["classic"], r["joined"]))
    for league in leagues:
        latest = max((days[r["team"]][-1]["day"] for r in rows if r["league_id"] == league and days.get(r["team"])), default=None)
        for r in rows:
            if r["league_id"] == league and latest:
                r["recent"] = {"day": latest.isoformat(), "impact": round(sum(d["impact"] for d in days.get(r["team"], []) if d["day"] == latest), 1)}
        ranked = [r for r in rows if r["league_id"] == league and r["picked"]]
        if not any(r["played"] for r in ranked):
            continue
        for i, r in enumerate(ranked):
            above = ranked[i - 1] if i else None
            level = above is not None and (above["impact"], above["classic"]) == (r["impact"], r["classic"])
            r["rank"] = above["rank"] if level else i + 1
    return rows


def _gap(ranked: List[Dict[str, Any]], me: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The nearest rival: the next team above, or for the leader the next below. None when level or alone."""
    above = [r for r in ranked if r["impact"] > me["impact"]]
    below = [r for r in ranked if r["impact"] < me["impact"]]
    rival = above[-1] if above else below[0] if below and me["rank"] == 1 and sum(r["rank"] == 1 for r in ranked) == 1 else None
    return rival and {"team_name": rival["team_name"], "impact": round(abs(rival["impact"] - me["impact"]), 1), "ahead": bool(above)}


def mine(db, user_id: int, on: Optional[date] = None) -> List[Dict[str, Any]]:
    """The leagues a person is in, with where they stand; `gap` is how far off the next place up is, or how far they lead."""
    found = db.execute(text("""SELECT l.id, l.name, l.game, l.season FROM fantasy_leagues l JOIN fantasy_members m ON m.league_id = l.id
        WHERE m.user_id = :u AND ((l.game = :g AND l.season = :s) OR l.game = 'draft') ORDER BY m.joined_at"""), {"u": user_id, "g": GAME, "s": SEASON}).all()
    drafts = {league: fantasy_draft.progress(db, league, user_id) for league, _, game, _ in found if game == "draft"}
    for league, d in drafts.items():
        if d["finished"]:
            fantasy_weeks.settle(db, league)
    rows = _scores(db, [r[0] for r in found], on) if found else []
    out = []
    for league, name, game, season in found:
        members = [r for r in rows if r["league_id"] == league]
        me = next(r for r in members if r["user_id"] == user_id)
        out.append({"id": league, "name": name, "members": len(members), "team_name": me["team_name"], "rank": me.get("rank"),
                    "impact": round(me["impact"], 1), "classic": me["classic"],
                    "gap": _gap([r for r in members if r.get("rank")], me) if me.get("rank") else None, "game": game,
                    **({"tournament": TOURNAMENTS[season].name, "draft": drafts[league]} if game == "draft" else {})})
    return out


def table(db, user_id: int, league: int, on: Optional[date] = None) -> Dict[str, Any]:
    me = member_of(db, league, user_id)
    name, code, game, season = db.execute(text("SELECT name, code, game, season FROM fantasy_leagues WHERE id = :l"), {"l": league}).first()
    draft = None
    if game == "draft":
        draft = {**fantasy_draft.progress(db, league, user_id), "tournament": TOURNAMENTS[season].name, "practice": TOURNAMENTS[season].practice,
                 "sizes": TOURNAMENTS[season].sizes, "most": TOURNAMENTS[season].most}
        if draft["finished"]:
            fantasy_weeks.settle(db, league)
    return {"id": league, "name": name, "code": code, "runs": me["runs"], "game": game, "draft": draft,
            "starts": (TOURNAMENTS[season].weeks[0][0] if draft else STARTS).isoformat(),
            "table": [{"member": r["id"], "team_name": r["team_name"], "you": r["user_id"] == user_id, "runs": r["runs"],
                       "picked": r["picked"], "rank": r.get("rank"), "impact": round(r["impact"], 1), "classic": r["classic"],
                       "played": r["played"], "recent": r.get("recent"), "line": r["line"]} for r in _scores(db, [league], on)]}


def member(db, user_id: int, league: int, who: int, on: Optional[date] = None) -> Dict[str, Any]:
    """Another member's score taken apart. Their 11 stays hidden until the game starts, so nobody can copy it."""
    member_of(db, league, user_id)
    row = db.execute(text("""SELECT m.team_name, m.user_id, t.id AS team, (SELECT game FROM fantasy_leagues WHERE id = :l) AS game FROM fantasy_members m
        LEFT JOIN fantasy_teams t ON t.user_id = m.user_id AND t.game = :g AND t.season = :s WHERE m.id = :m AND m.league_id = :l"""),
                     {"m": who, "l": league, "g": GAME, "s": SEASON}).mappings().first()
    if not row:
        raise LeagueError("They aren't in this league any more.", 404)
    on = on or today()
    if row["game"] == "draft":  # everyone watched everyone pick, so there is nothing to hide
        draft = fantasy_draft.settle(db, league)
        if not draft or not draft["finished_at"]:
            raise LeagueError("There is nothing to show until the draft is over.", 409)
        return {"team_name": row["team_name"], "you": row["user_id"] == user_id, **fantasy_weeks.apart(db, league, who, on)}
    if on < STARTS and row["user_id"] != user_id:
        raise LeagueError("You can see each other's 11s once the game starts on 1 January.", 403)
    return {"team_name": row["team_name"], "you": row["user_id"] == user_id, **(breakdown(db, row["team"], on) if row["team"] else
                                                                                {"impact": 0, "classic": 0, "players": [], "days": []})}


def rename(db, user_id: int, league: int, team_name: str) -> None:
    team_name = _name(team_name, "team")
    db.execute(text("SELECT id FROM fantasy_leagues WHERE id = :l FOR UPDATE"), {"l": league})
    me = member_of(db, league, user_id)
    _free(db, league, team_name, but=me["id"])
    db.execute(text("UPDATE fantasy_members SET team_name = :t WHERE id = :m"), {"t": team_name, "m": me["id"]})


def leave(db, user_id: int, league: int) -> None:
    fantasy_draft.leaving(db, league)
    db.execute(text("DELETE FROM fantasy_members WHERE id = :m"), {"m": member_of(db, league, user_id)["id"]})
    db.execute(text("DELETE FROM fantasy_leagues l WHERE id = :l AND NOT EXISTS (SELECT 1 FROM fantasy_members WHERE league_id = l.id)"),
               {"l": league})
    fantasy_draft.left(db, league, user_id)


def remove(db, user_id: int, league: int, member: int) -> None:
    """Take somebody out, and change the link, or they could walk straight back in."""
    if runner_of(db, league, user_id)["id"] == member:
        raise LeagueError("You can't remove yourself. Leave the league instead.")
    fantasy_draft.leaving(db, league)
    gone = db.execute(text("DELETE FROM fantasy_members WHERE id = :m AND league_id = :l RETURNING user_id"), {"m": member, "l": league}).scalar()
    if gone is None:
        raise LeagueError("They aren't in this league any more.", 404)
    fantasy_draft.left(db, league, gone)
    new_link(db, user_id, league)


def new_link(db, user_id: int, league: int) -> None:
    runner_of(db, league, user_id)
    db.execute(text("UPDATE fantasy_leagues SET code = :c WHERE id = :l"), {"c": _new_code(), "l": league})
