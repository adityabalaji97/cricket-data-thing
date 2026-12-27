"""The venue and team pages (TEAM_VENUE_PLAN.md): one cached call each, for the page's window."""
from datetime import date
from functools import lru_cache
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from database import get_session

router = APIRouter(tags=["Pages"])

CACHE = "public, max-age=300, s-maxage=3600, stale-while-revalidate=86400"
BUSY = {"Retry-After": "10"}


@router.get("/auction/data")
def auction_data(request: Request, db: Session = Depends(get_session)):
    """The /auction page (AUCTION_PAGE_PLAN.md): the IPL 2027 auction list with each player's numbers, one call. Built from the
    database once per data version (the nightly load warms it), gzipped when the client accepts it."""
    import gzip
    import json

    from services.auction_page import get_page
    from services.page_builds import PageBuilding

    try:
        page = get_page(db)
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Building the auction page; try again in a few seconds", headers=BUSY)
    raw = json.dumps(page, separators=(",", ":")).encode()
    headers = {"Cache-Control": CACHE, "Vary": "Accept-Encoding"}
    if "gzip" in (request.headers.get("accept-encoding") or ""):
        return Response(content=gzip.compress(raw, 6), media_type="application/json", headers={**headers, "Content-Encoding": "gzip"})
    return Response(content=raw, media_type="application/json", headers=headers)


@router.get("/lineup-lab/data")
def lineup_lab_data(request: Request, comp: str = "ipl", db: Session = Depends(get_session)):
    """The Lineup Lab (/team-builder): every IPL 2027 squad with each player's phase numbers and the IPL baselines, one call;
    the page scores lineups itself. Built once per data version and squad change (the nightly load warms it), gzipped.
    comp=t20i: the twelve full members' T20I pools on T20I baselines instead."""
    import gzip
    import json

    from services.lineup_lab import get_page
    from services.page_builds import PageBuilding

    try:
        page = get_page(db, comp="t20i" if comp == "t20i" else "ipl")
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Building the lineup data; try again in a few seconds", headers=BUSY)
    raw = json.dumps(page, separators=(",", ":")).encode()
    headers = {"Cache-Control": CACHE, "Vary": "Accept-Encoding"}
    if "gzip" in (request.headers.get("accept-encoding") or ""):
        return Response(content=gzip.compress(raw, 6), media_type="application/json", headers={**headers, "Content-Encoding": "gzip"})
    return Response(content=raw, media_type="application/json", headers=headers)


@router.get("/venue-page")
def venue_page(
    response: Response,
    venue: str = Query(..., description="The ground, as the venue list names it"),
    format: Literal["T20", "ODI", "TEST"] = Query(default="T20"),
    period: Literal["recent", "career"] = Query(default="recent"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_session),
):
    """The venue page: summary ranked against the competition's grounds, the preview's ground cards, who does well."""
    from services.page_builds import PageBuilding
    from services.venue_page import get_page

    try:
        page = get_page(db, venue, format, period, start_date, end_date)
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Building this page; try again in a few seconds", headers=BUSY)
    if not page.get("matches"):
        raise HTTPException(status_code=404, detail=f"No {'Test' if format == 'TEST' else format} matches at {venue} in this window")
    response.headers["Cache-Control"] = CACHE
    return page


@router.get("/team-page")
def team_page(
    response: Response,
    team: str = Query(..., description="The side's full name, as the teams list names it"),
    format: Literal["T20", "ODI", "TEST"] = Query(default="T20"),
    period: Literal["recent", "career"] = Query(default="recent"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_session),
):
    """The team page: ranks against its competition's sides, rating, phases, batting order, overs, top players, results."""
    from services.page_builds import PageBuilding
    from services.team_page import get_page

    try:
        page = get_page(db, team, format, period, start_date, end_date)
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Building this page; try again in a few seconds", headers=BUSY)
    if not page.get("played"):
        raise HTTPException(status_code=404, detail=f"No {'Test' if format == 'TEST' else format} matches for {team} in this window")
    response.headers["Cache-Control"] = CACHE
    return page


@router.get("/query-suggestions")
def query_suggestions(response: Response, db: Session = Depends(get_session)):
    """Questions about the next fixture for the query builder's empty screen, in its format and our data's names."""
    from services.query_suggestions import suggestions

    response.headers["Cache-Control"] = "public, max-age=600, s-maxage=1800, stale-while-revalidate=86400"
    return suggestions(db)


@router.get("/team-squad")
def team_squad_route(response: Response, team: str = Query(..., description="An IPL side's full name or code"),
                     db: Session = Depends(get_session)):
    """The team page's Squad group (XI_BUILDER_PLAN.md X3): the current squad with this window's trades, against the
    winners' template, price v wins added and the three calls. 404 for a side without an IPL squad."""
    from services.squad_view import team_squad

    out = team_squad(db, team)
    if not out:
        raise HTTPException(status_code=404, detail=f"No IPL squad for {team}")
    response.headers["Cache-Control"] = "public, max-age=600, s-maxage=3600, stale-while-revalidate=86400"
    return out


@router.get("/xi-builder")
def xi_builder_route(response: Response, team: str = Query(..., description="An IPL side's full name or code"),
                     db: Session = Depends(get_session)):
    """The XI Builder's data (XI_BUILDER_PLAN.md X5): the squad, the auction pool, each player's role totals, the
    template benchmarks and the limits; the browser scores swaps itself (src/utils/xiEngine.js)."""
    from services.squad_view import code_for
    from services.xi_engine import payload

    code = code_for(team)
    if not code:
        raise HTTPException(status_code=404, detail=f"No IPL squad for {team}")
    response.headers["Cache-Control"] = "public, max-age=600, s-maxage=3600, stale-while-revalidate=86400"
    return payload(db, code)


@router.get("/xi-builder/score")
def xi_builder_score_route(response: Response, team: str = Query(...), add: str = Query(default=""),
                           drop: str = Query(default=""), pin: str = Query(default=""), db: Session = Depends(get_session)):
    """A builder link's squad scored (the share card's numbers): add / drop / pin as the page writes them ('~'-separated)."""
    from services.squad_view import code_for
    from services.xi_engine import score_link

    code = code_for(team)
    if not code:
        raise HTTPException(status_code=404, detail=f"No IPL squad for {team}")
    split = lambda s: [x for x in s.split("~") if x]  # noqa: E731
    response.headers["Cache-Control"] = "public, max-age=600, s-maxage=3600, stale-while-revalidate=86400"
    return score_link(db, code, split(add), split(drop), split(pin))


@router.get("/intl-xi")
def intl_xi_route(response: Response, team: str = Query(..., description="One of the top 10 T20I sides"),
                  db: Session = Depends(get_session)):
    """Pick your XI (XI_BUILDER_PLAN.md stage 3a): the side's last T20I XI as eleven slots, each with who has had it,
    the contenders and their case, and what moved last match."""
    from services.intl_xi import TEAMS, get_page
    from services.page_builds import PageBuilding

    if team not in TEAMS:
        raise HTTPException(status_code=404, detail=f"Pick your XI covers {', '.join(TEAMS)}")
    try:
        page = get_page(db, team)
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Building this XI; try again in a few seconds", headers=BUSY)
    response.headers["Cache-Control"] = CACHE
    return page


@router.get("/games/season-draft/data")
def season_draft_data(request: Request, league: str = Query(default="IPL", pattern="^[A-Za-z0-9]{2,6}$")):
    """The 19-0 game's cards and seasons (services/pinned/season_draft_IPL.json, scripts/build_season_draft.py), gzipped
    when the client accepts it (~490 KB -> ~110 KB). The app asks with ?v=<data version>, so the week-long cache is
    safe: a rebuild changes the URL. Only this route is compressed (no app-wide gzip: it would wrap the MCP stream)."""
    from pathlib import Path as P

    # One pinned file per league (scripts/build_season_draft.py --league=BBL): /games/19-0 is the IPL, /games/15-0 the BBL.
    path = P(__file__).resolve().parents[1] / f"services/pinned/season_draft_{league.upper()}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"No 19-0 data for {league}")
    raw, packed = _draft_bytes(str(path), path.stat().st_mtime)
    headers = {"Cache-Control": "public, max-age=3600, s-maxage=86400, stale-while-revalidate=604800", "Vary": "Accept-Encoding"}
    if "gzip" in (request.headers.get("accept-encoding") or ""):
        return Response(content=packed, media_type="application/json", headers={**headers, "Content-Encoding": "gzip"})
    return Response(content=raw, media_type="application/json", headers=headers)


@lru_cache(maxsize=2)
def _draft_bytes(path: str, mtime: float):
    import gzip

    raw = open(path, "rb").read()
    return raw, gzip.compress(raw, 6)


@router.get("/query-recent")
def query_recent(response: Response, db: Session = Depends(get_session)):
    """What visitors recently asked the query builder, newest first: the empty screen's "Recently asked"."""
    from services.recent_questions import recent_questions

    response.headers["Cache-Control"] = "public, max-age=120, s-maxage=300, stale-while-revalidate=3600"
    return {"items": recent_questions(db)}


@router.get("/matchup")
def matchup(
    response: Response,
    batter: str = Query(..., description="Batter"),
    bowler: str = Query(..., description="Bowler"),
    format: Literal["T20", "ODI", "TEST"] = Query(default="T20"),
    db: Session = Depends(get_session),
):
    """Batter v bowler: every ball between them, where it pitched, where he scored, how he got out, against their usual."""
    from services.matchup import get_matchup

    page = get_matchup(db, batter, bowler, format)
    if not page.get("balls"):
        raise HTTPException(status_code=404, detail=f"{batter} and {bowler} haven't met in a {'Test' if format == 'TEST' else format}")
    response.headers["Cache-Control"] = CACHE
    return page
