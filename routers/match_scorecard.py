from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from database import get_session
from services.match_recap import build_recap
from services.match_scorecard import get_match_scorecard_service


router = APIRouter(prefix="/matches", tags=["match_scorecard"])


@router.get("/{match_id}/scorecard")
def get_match_scorecard(
    match_id: str,
    min_balls: int = Query(default=6, ge=1, le=60),
    db: Session = Depends(get_session),
):
    return get_match_scorecard_service(match_id=match_id, min_balls=min_balls, db=db)



@router.get("/{match_id}/test-page")
def get_test_page(match_id: str, response: Response, db: Session = Depends(get_session)):
    """A Test's page (services/test_match_page.py). 404 for any other match: the site then opens the ordinary scorecard."""
    from services.test_match_page import get_page

    page = get_page(db, match_id)
    response.headers["Cache-Control"] = "public, max-age=120, s-maxage=600, stale-while-revalidate=3600"
    if not page:
        raise HTTPException(status_code=404, detail="Not a Test we have", headers={"Cache-Control": "public, max-age=300, s-maxage=3600"})
    return page


@router.get("/{match_id}/page")
def get_page(match_id: str, response: Response, db: Session = Depends(get_session)):
    """Any match's page: a Test's (kind "test", services/test_match_page.py) or a T20's or an ODI's (kind "match", services/match_page.py)."""
    from services import match_page, test_match_page

    page = match_page.get_page(db, match_id)
    kind = "match" if page else "test"
    page = page or test_match_page.get_page(db, match_id)
    if not page:
        raise HTTPException(status_code=404, detail="Not a match we have", headers={"Cache-Control": "public, max-age=300, s-maxage=3600"})
    response.headers["Cache-Control"] = "public, max-age=120, s-maxage=600, stale-while-revalidate=3600"
    return {"kind": kind, **page}


@router.get("/{match_id}/recap")
def get_match_recap(match_id: str, db: Session = Depends(get_session)):
    """Headline and bullets explaining a finished men's T20 (Impact/WPA facts, ranked by Jev)."""
    scorecard = get_match_scorecard_service(match_id=match_id, min_balls=6, db=db)
    if not (scorecard.get("summary") or {}).get("primer"):
        return {"available": False}
    return build_recap(scorecard, db)
