"""
Fantasy game endpoints (services/fantasy_teams.py).

    GET  /fantasy-players   the year game's players and prices; public, cached
    GET  /fantasy/team      your 11: {"team": {...} | null}
    POST /fantasy/team      {"players": [11 ids]}: save it

Everything under /fantasy/ is about one person: signed in only, and never cached (main.private_middleware).
"""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_session
from routers.accounts import current_user, signed_in_writer
from services import fantasy_teams as svc

router = APIRouter(tags=["fantasy"])


@router.get("/fantasy-players")
def players(response: Response, db: Session = Depends(get_session)):
    found = svc.players(db)
    if not found:  # prices not built yet: the edge must not go on saying so for an hour after they are
        response.headers["Cache-Control"] = "no-store"
    return {"game": svc.GAME, "season": svc.SEASON, "starts": svc.STARTS.isoformat(), "players": found}


@router.get("/fantasy/team")
def my_team(user: Dict[str, Any] = Depends(current_user), db: Session = Depends(get_session)):
    return {"team": svc.team(db, user["id"])}


class TeamBody(BaseModel):
    players: List[int] = Field(max_length=20)


@router.post("/fantasy/team")
def save_team(body: TeamBody, user: Dict[str, Any] = Depends(signed_in_writer), db: Session = Depends(get_session)):
    try:
        saved = svc.save(db, user["id"], body.players)
    except svc.TeamError as e:
        db.rollback()
        raise HTTPException(status_code=e.status, detail=str(e))
    db.commit()
    return {"team": saved}
