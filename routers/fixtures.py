from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_session
from services.fixture_scraper import fetch_upcoming_fixtures
from services.test_days import for_match, with_our_scores

router = APIRouter(prefix="/fixtures", tags=["Fixtures"])


@router.get("/upcoming")
def get_upcoming_fixtures(count: int = Query(default=5, ge=1, le=20),
                          tests: bool = Query(default=False, description="Include Tests"),
                          db: Session = Depends(get_session)):
    fixtures = fetch_upcoming_fixtures(count, tests=tests)
    return with_our_scores(db, fixtures) if tests else fixtures


@router.get("/{match_id}/test-day")
def get_test_day(match_id: str, db: Session = Depends(get_session)):
    """A Test about to start or being played: the score, and what the day ahead is usually like (services/test_days.py)."""
    day = for_match(db, match_id)
    if not day:
        raise HTTPException(status_code=404, detail="No Test with this id is on or about to start")
    return day
