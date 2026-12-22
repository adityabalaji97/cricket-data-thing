"""
Fantasy game endpoints (services/fantasy_teams.py, services/fantasy_leagues.py,
services/fantasy_captains.py).

    GET  /fantasy-players   the year game's players and prices; public, cached
    GET  /fantasy/team      your 11: {"team": {...} | null}
    POST /fantasy/team      {"players": [11 ids]}: save it

    GET  /fantasy/scores          your score taken apart: days, players, captains

    GET  /fantasy/captain         the days ahead, who plays, when each locks, and your captain order
    POST /fantasy/captain         {"day", "player"}
    POST /fantasy/captain-order   {"players": [your 11, highest first]}

    GET  /fantasy/leagues                 the leagues you're in
    POST /fantasy/leagues                 {"name", "team_name"}: start one
    GET  /fantasy/leagues/{id}            its table and invite code, for members
    GET  /fantasy/leagues/{id}/members/{member}   a member's score taken apart, once the game has started
    POST /fantasy/leagues/{id}/name       {"team_name"}
    POST /fantasy/leagues/{id}/leave
    POST /fantasy/leagues/{id}/remove     {"member"}; for whoever runs it
    POST /fantasy/leagues/{id}/link       a new invite link; for whoever runs it
    GET  /fantasy/invite/{code}           what an invite link is for; the only one under /fantasy/ that needs no sign-in
    POST /fantasy/join                    {"code", "team_name"}

Everything under /fantasy/ is about one person and is never cached (main.private_middleware).
"""
from datetime import date
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_session
from routers.accounts import current_user, session_token, signed_in_writer
from services import accounts
from services import fantasy_captains as captains
from services import fantasy_leagues as leagues
from services import fantasy_teams as teams

router = APIRouter(tags=["fantasy"])
Person = Dict[str, Any]


def _do(db: Session, action, *args):
    """Run it and commit, or turn a refusal into its sentence."""
    try:
        done = action(db, *args)
        db.commit()
        return done
    except teams.TeamError as e:
        db.rollback()
        raise HTTPException(status_code=e.status, detail=str(e))


@router.get("/fantasy-players")
def players(response: Response, db: Session = Depends(get_session)):
    found = teams.players(db)
    if not found:  # prices not built yet: the edge must not go on saying so for an hour after they are
        response.headers["Cache-Control"] = "no-store"
    return {"game": teams.GAME, "season": teams.SEASON, "starts": teams.STARTS.isoformat(), "players": found}


@router.get("/fantasy/team")
def my_team(user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return {"team": teams.team(db, user["id"])}


class TeamBody(BaseModel):
    players: List[int] = Field(max_length=20)


@router.post("/fantasy/team")
def save_team(body: TeamBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    return {"team": _do(db, teams.save, user["id"], body.players)}


@router.get("/fantasy/scores")
def my_scores(user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return _do(db, captains.scores, user["id"])


# ---- captains ------------------------------------------------------------------------------------------------------------

class CaptainBody(BaseModel):
    day: date
    player: int


@router.get("/fantasy/captain")
def captain_days(user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return _do(db, captains.ahead, user["id"])


@router.post("/fantasy/captain")
def choose_captain(body: CaptainBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, captains.choose, user["id"], body.day, body.player)
    return {"ok": True}


@router.post("/fantasy/captain-order")
def captain_order(body: TeamBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    return {"from_day": _do(db, captains.save_order, user["id"], body.players).isoformat()}


# ---- leagues -------------------------------------------------------------------------------------------------------------

class LeagueBody(BaseModel):
    name: str = Field(max_length=200)
    team_name: str = Field(max_length=200)


class JoinBody(BaseModel):
    code: str = Field(max_length=40)
    team_name: str = Field(default="", max_length=200)


class NameBody(BaseModel):
    team_name: str = Field(max_length=200)


class MemberBody(BaseModel):
    member: int


@router.get("/fantasy/leagues")
def my_leagues(user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return {"leagues": leagues.mine(db, user["id"])}


@router.post("/fantasy/leagues")
def start_league(body: LeagueBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    return {"id": _do(db, leagues.create, user["id"], body.name, body.team_name)}


@router.get("/fantasy/invite/{code}")
def see_invite(code: str, request: Request, db: Session = Depends(get_session)):
    user = accounts.user_for_session(db, session_token(request))
    found = leagues.invite(db, code, user["id"] if user else None)
    if not found:
        raise HTTPException(status_code=404, detail="That invite link doesn't work any more. Ask your friend for a new one.")
    return found


@router.post("/fantasy/join")
def join_league(body: JoinBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    return {"id": _do(db, leagues.join, user["id"], body.code, body.team_name)}


@router.get("/fantasy/leagues/{league}")
def league_table(league: int, user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return _do(db, leagues.table, user["id"], league)


@router.get("/fantasy/leagues/{league}/members/{member}")
def member_scores(league: int, member: int, user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return _do(db, leagues.member, user["id"], league, member)


@router.post("/fantasy/leagues/{league}/name")
def rename_team(league: int, body: NameBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, leagues.rename, user["id"], league, body.team_name)
    return {"ok": True}


@router.post("/fantasy/leagues/{league}/leave")
def leave_league(league: int, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, leagues.leave, user["id"], league)
    return {"ok": True}


@router.post("/fantasy/leagues/{league}/remove")
def remove_member(league: int, body: MemberBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, leagues.remove, user["id"], league, body.member)
    return {"ok": True}


@router.post("/fantasy/leagues/{league}/link")
def change_link(league: int, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, leagues.new_link, user["id"], league)
    return {"ok": True}
