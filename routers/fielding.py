from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from database import get_session
from services import fielding

router = APIRouter(prefix="/fielding", tags=["fielding"])
CACHE = "public, max-age=300, s-maxage=3600, stale-while-revalidate=86400"


@router.get("")
def fielding_page(
    response: Response,
    league: Optional[str] = Query(default=None, description="A T20 competition by its short name (IPL, BBL...), or T20I"),
    since: Optional[date] = Query(default=None),
    db: Session = Depends(get_session),
):
    """Most catches in T20s (from 2015), fielders and keepers apart."""
    response.headers["Cache-Control"] = CACHE
    return {**fielding.leaders(db, league, since), "leagues": fielding.leagues(db)}


@router.get("/where")
def where_catches_are_taken(response: Response, db: Session = Depends(get_session)):
    """The share of catches behind the bat, in the infield and in the deep, by format."""
    response.headers["Cache-Control"] = CACHE
    return {"formats": fielding.by_format(db)}


@router.get("/player")
def fielder(response: Response, name: str = Query(..., min_length=2), db: Session = Depends(get_session)):
    """One fielder's T20 catches: counts by year, and where they were taken."""
    out = fielding.player(db, name)
    if out is None:
        raise HTTPException(status_code=404, detail=f"No T20 fielding for {name}")
    response.headers["Cache-Control"] = CACHE
    return out
