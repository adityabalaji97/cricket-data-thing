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

    A draft league (services/fantasy_draft.py until everyone is picked, services/fantasy_weeks.py after):
    GET  /fantasy-players/{tournament}              who can be drafted; public, cached
    GET  /fantasy/leagues/{id}/draft?seen=          the draft; {"same": true} when nothing has changed since `seen`
    POST /fantasy/leagues/{id}/draft/start          {"clock"}: seconds a pick; for whoever runs it
    POST /fantasy/leagues/{id}/draft/pick           {"player"}
    POST /fantasy/leagues/{id}/draft/seat           {"wishlist"?, "autopilot"?}
    GET  /fantasy/leagues/{id}/lineup               every week's 11 and bench;  POST {"week", "players"}
    GET  /fantasy/leagues/{id}/swaps                free players and your swap;  POST {"swaps": [{"in", "out"}]}
    GET, POST /fantasy/leagues/{id}/captain, POST .../captain-order   as in the year game

    GET  /fantasy/invite/{code}           what an invite link is for; the only one under /fantasy/ that needs no sign-in
    POST /fantasy/join                    {"code", "team_name"}

Everything under /fantasy/ is about one person and is never cached (main.private_middleware).
"""
from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_session
from routers.accounts import current_user, session_token, signed_in_writer
from services import accounts
from services import fantasy_captains as captains
from services import fantasy_draft as draft
from services import fantasy_leagues as leagues
from services import fantasy_teams as teams
from services import fantasy_tournaments as tournaments
from services import fantasy_weeks as weeks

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


@router.get("/fantasy-players/{tournament}")
def draft_players(tournament: str, response: Response, db: Session = Depends(get_session)):
    t = tournaments.TOURNAMENTS.get(tournament)
    found = teams.people(db, "fantasy_pool f JOIN player_roles r USING (pid) WHERE f.game = :g", "f.value", {"g": t.key}, "f.team") if t else []
    if not found:
        response.headers["Cache-Control"] = "no-store"
        raise HTTPException(status_code=404, detail="There is nobody to draft for that yet.")
    return {"tournament": t.key, "name": t.name, "players": [{k: v for k, v in p.items() if k != "price"} for p in found]}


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
    tournament: Optional[str] = Field(default=None, max_length=40)


class JoinBody(BaseModel):
    code: str = Field(max_length=40)
    team_name: str = Field(default="", max_length=200)


class NameBody(BaseModel):
    team_name: str = Field(max_length=200)


class MemberBody(BaseModel):
    member: int


@router.get("/fantasy/leagues")
def my_leagues(user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return {"leagues": _do(db, leagues.mine, user["id"]), "drafts": tournaments.on_offer(db)}


@router.post("/fantasy/leagues")
def start_league(body: LeagueBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    return {"id": _do(db, leagues.create, user["id"], body.name, body.team_name, body.tournament)}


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


# ---- a draft league ------------------------------------------------------------------------------------------------------

class StartBody(BaseModel):
    clock: int


class PickBody(BaseModel):
    player: int


class SeatBody(BaseModel):
    wishlist: Optional[List[int]] = Field(default=None, max_length=200)
    autopilot: Optional[bool] = None


class LineupBody(BaseModel):
    week: int
    players: List[int] = Field(max_length=30)


class SwapBody(BaseModel):
    coming: int = Field(alias="in")
    going: int = Field(alias="out")


class SwapsBody(BaseModel):
    swaps: List[SwapBody] = Field(max_length=20)


@router.get("/fantasy/leagues/{league}/draft")
def see_draft(league: int, seen: Optional[str] = None, user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return _do(db, draft.state, user["id"], league, seen)


@router.post("/fantasy/leagues/{league}/draft/start")
def start_draft(league: int, body: StartBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, draft.start, user["id"], league, body.clock)
    return _do(db, draft.state, user["id"], league)


@router.post("/fantasy/leagues/{league}/draft/pick")
def draft_player(league: int, body: PickBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, draft.pick, user["id"], league, body.player)
    return _do(db, draft.state, user["id"], league)


@router.post("/fantasy/leagues/{league}/draft/seat")
def draft_seat(league: int, body: SeatBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, draft.seat, user["id"], league, body.wishlist, body.autopilot)
    return _do(db, draft.state, user["id"], league)


@router.get("/fantasy/leagues/{league}/lineup")
def see_lineup(league: int, user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return _do(db, weeks.lineups, user["id"], league)


@router.post("/fantasy/leagues/{league}/lineup")
def set_lineup(league: int, body: LineupBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _do(db, weeks.save_lineup, user["id"], league, body.week, body.players)
    return _do(db, weeks.lineups, user["id"], league)


@router.get("/fantasy/leagues/{league}/swaps")
def see_swaps(league: int, user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return _do(db, weeks.swaps, user["id"], league)


@router.post("/fantasy/leagues/{league}/swaps")
def ask_swaps(league: int, body: SwapsBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    done = _do(db, weeks.save_swaps, user["id"], league, [(s.coming, s.going) for s in body.swaps])
    return {"done": done, **_do(db, weeks.swaps, user["id"], league)}


def _drafted(db: Session, league: int, action, user_id: int, *args):
    """One of the captain functions, for this league's team."""
    return _do(db, lambda d: action(d, user_id, *args, team=weeks.DraftTeam(d, user_id, league)))


@router.get("/fantasy/leagues/{league}/captain")
def draft_captain_days(league: int, user: Person = Depends(current_user), db: Session = Depends(get_session)):
    return _drafted(db, league, captains.ahead, user["id"])


@router.post("/fantasy/leagues/{league}/captain")
def choose_draft_captain(league: int, body: CaptainBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    _drafted(db, league, captains.choose, user["id"], body.day, body.player)
    return {"ok": True}


@router.post("/fantasy/leagues/{league}/captain-order")
def draft_captain_order(league: int, body: TeamBody, user: Person = Depends(signed_in_writer), db: Session = Depends(get_session)):
    return {"from_day": _drafted(db, league, captains.save_order, user["id"], body.players).isoformat()}
