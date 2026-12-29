from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from database import format_tables, get_session
from services import fielding

router = APIRouter(prefix="/fielding", tags=["fielding"])
CACHE = "public, max-age=300, s-maxage=3600, stale-while-revalidate=86400"
Format = Literal["T20", "ODI", "TEST"]


@router.get("")
def fielding_page(
    response: Response,
    format: Format = Query(default="T20"),
    league: Optional[str] = Query(default=None, description="A T20 competition by its short name (IPL, BBL...), or T20I"),
    db: Session = Depends(get_session),
):
    """Most catches, fielders and keepers apart."""
    response.headers["Cache-Control"] = CACHE
    with format_tables(db, format):
        out = fielding.leaders(db, format, league if format == "T20" else None)
    return {**out, "leagues": fielding.leagues(db) if format == "T20" else []}


@router.get("/boards")
def fielding_boards(response: Response, competition: str = Query(..., alias="in", description="T20I, ODI, TEST or a league"),
                    db: Session = Depends(get_session)):
    """One competition's fielders: most catches, best rate, run-outs, keepers, and the best in each part of the field."""
    out = fielding.get_boards(db, competition)
    if out is None:
        raise HTTPException(status_code=404, detail="No fielding for this competition")
    response.headers["Cache-Control"] = CACHE
    return out


@router.get("/where")
def where_catches_are_taken(response: Response, db: Session = Depends(get_session)):
    """The share of catches behind the bat, in the infield and in the deep, by format."""
    response.headers["Cache-Control"] = CACHE
    return {"formats": fielding.by_format(db)}


@router.get("/player")
def fielder(response: Response, name: str = Query(..., min_length=2), format: Format = Query(default="T20"),
            competition: Optional[str] = Query(default=None, alias="in", description="One competition only (T20I, IPL...)"),
            db: Session = Depends(get_session)):
    """One fielder's catches in a format: counts by year, and where they were taken."""
    with format_tables(db, format):
        out = fielding.player(db, name, format, competition)
    if out is None:
        raise HTTPException(status_code=404, detail=f"No {format} fielding for {name}")
    response.headers["Cache-Control"] = CACHE
    return out
