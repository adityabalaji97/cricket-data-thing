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
DAY = r"^\d{4}(-\d{2}-\d{2})?$"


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


@router.get("/home-page")
def home_page(response: Response, db: Session = Depends(get_session)):
    """The home page: the day's picture, the next matches and the recent games (services/home_page.py). `building`: ask again shortly."""
    from services.home_page import get_page

    page = get_page(db)
    response.headers["Cache-Control"] = "no-store" if page["building"] else "public, max-age=60, s-maxage=300, stale-while-revalidate=3600"
    return page


@router.get("/player-page")
def player_page(
    response: Response,
    name: str = Query(..., min_length=2, description="Any spelling of the player's name"),
    format: Literal["T20", "ODI", "TEST"] = Query(default="T20"),
    role: Optional[Literal["bat", "bowl"]] = Query(default=None, description="Default: the skill with more balls"),
    scope: Literal["strong", "all"] = Query(default="strong", description="strong: major leagues and internationals between the top 12"),
    period: Literal["recent", "career"] = Query(default="recent"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_session),
):
    """The player page: where they stand among their peers, and what makes them good or beatable."""
    from services.page_builds import PageBuilding
    from services.player_page import get_page

    try:
        page = get_page(db, name, format, role, scope, period, start_date.isoformat() if start_date else None, end_date.isoformat() if end_date else None)
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Building this page; try again in a few seconds", headers=BUSY)
    response.headers["Cache-Control"] = CACHE
    return page


@router.get("/preview-page")
def preview_page(
    response: Response,
    venue: str = Query(..., description="The ground, as the venue list names it"),
    team1: str = Query(..., description="A side's name or short code"),
    team2: str = Query(...),
    format: Literal["T20", "ODI", "TEST"] = Query(default="T20"),
    period: Literal["recent", "career"] = Query(default="recent"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    scope: Literal["comp", "all"] = Query(default="comp", description="The match's competition, or every match at the ground"),
    light: Optional[Literal["day", "night"]] = Query(default=None),
    db: Session = Depends(get_session),
):
    """The match preview: what the two sides can expect here, from what has happened before."""
    from services.page_builds import PageBuilding
    from services.preview_page import get_page

    try:
        page = get_page(db, venue, team1, team2, format, period, start_date, end_date, scope, light)
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Building this page; try again in a few seconds", headers=BUSY)
    response.headers["Cache-Control"] = CACHE
    return page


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


def _ask(
    format: Literal["T20", "ODI", "TEST"] = Query(default="T20"),
    bat: Optional[str] = Query(default=None, description="A batter"),
    bat_team: Optional[str] = Query(default=None, description="The batting side; with `bat`, the side he is seen as part of"),
    bat_hand: Optional[Literal["LHB", "RHB"]] = Query(default=None),
    bowl: Optional[str] = Query(default=None, description="A bowler"),
    bowl_team: Optional[str] = Query(default=None),
    bowl_type: Optional[Literal["pace", "spin", "rap", "lap", "off", "leg", "sla", "lws"]] = Query(default=None),
    league: Optional[str] = Query(default=None, description="A T20 competition, as the query builder names it"),
    country: Optional[str] = Query(default=None, description="Matches played in this country"),
    length: Optional[Literal["SHORT", "SHORT_OF_A_GOOD_LENGTH", "GOOD_LENGTH", "FULL", "YORKER", "FULL_TOSS"]] = Query(default=None),
    since: Optional[int] = Query(default=None, ge=1990, le=2100, description="First year"),
    squads: bool = Query(default=False, description="Two IPL sides' players today, for any side"),
):
    from services.matchup_page import ask_from

    if not (bat or bowl or bat_team or bowl_team):
        raise HTTPException(status_code=422, detail="Name a player or a team on at least one side")
    return ask_from(format, bat=bat, bat_team=bat_team, bat_hand=None if bat else bat_hand, bowl=bowl, bowl_team=bowl_team, bowl_type=None if bowl else bowl_type,
                    league=league if format == "T20" else None, country=country, length=length, since=since, squads=squads)


@router.get("/matchup-page")
def matchup_page(response: Response, ask=Depends(_ask), db: Session = Depends(get_session)):
    """Matchups: any batting side against any bowling side (services/matchup_page.py)."""
    from services.matchup_page import get_page
    from services.page_builds import PageBuilding

    try:
        page = get_page(db, ask)
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Working this matchup out; try again in a few seconds", headers=BUSY)
    if not page.get("balls"):
        raise HTTPException(status_code=404, detail="They haven't met in this")
    response.headers["Cache-Control"] = CACHE
    return page


@router.get("/team-table")
def team_table(response: Response, comp: str = Query(default="IPL", alias="in", max_length=40, description="T20I, ODI, TEST or a T20 league"), db: Session = Depends(get_session)):
    """The sides of one competition, best first (services/team_table.py)."""
    from services.team_table import INTERNATIONAL, LEAGUES, get_table

    if comp not in INTERNATIONAL and comp not in LEAGUES:
        raise HTTPException(status_code=404, detail="Not a competition listed here")
    response.headers["Cache-Control"] = CACHE
    return get_table(db, comp)


@router.get("/compare-page")
def compare_page(
    response: Response,
    a: str = Query(..., min_length=2, max_length=80), b: str = Query(..., min_length=2, max_length=80),
    format: Literal["T20", "ODI", "TEST"] = Query(default="T20"), role: Optional[Literal["bat", "bowl"]] = Query(default=None, description="Left out: bowling for two who bowl more than they bat"),
    scope: str = Query(default="strong", max_length=60, description="'strong' sides, 'all', or a T20 competition"),
    since: Optional[int] = Query(default=None, ge=2015, le=2100, description="First year"),
    db: Session = Depends(get_session),
):
    """Two players side by side, one role at a time (services/compare_page.py)."""
    from services.compare_page import default_since, get_page
    from services.page_builds import PageBuilding

    try:
        page = get_page(db, a, b, format, role, scope if format == "T20" or scope == "all" else "strong", since or default_since(format))
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Working this comparison out; try again in a few seconds", headers=BUSY)
    response.headers["Cache-Control"] = CACHE
    return page


def _batters(a: str = Query(..., min_length=2, max_length=80), b: Optional[str] = Query(default=None, min_length=2, max_length=80, description="Another batter; left out, a against himself"),
             format: Literal["T20", "ODI", "TEST"] = Query(default="T20"), scope: str = Query(default="strong", max_length=60, description="'strong' sides, 'all', or a T20 competition")):
    return a, b, format, scope if format == "T20" or scope == "all" else "strong"


@router.get("/sides-page")
def sides_page(response: Response, who=Depends(_batters), since: Optional[str] = Query(default=None, pattern=DAY, description="First year: of both sides for two batters; for one, the first year or day looked at"),
               split: Optional[str] = Query(default=None, pattern=f"{DAY[:-1]}(,{DAY[1:-1]})?$", description="For one: the first year or day of his next spell, or of his next two: '2020', '2025-05-23,2026-04-29'"), db: Session = Depends(get_session)):
    """One batter then and now, or two batters, each against the field of the same balls (services/sides_page.py)."""
    from services.compare_page import default_since
    from services.page_builds import PageBuilding
    from services.sides_page import days_of, get_page

    a, b, fmt, scope = who
    try:
        start, _ = (days_of(since) or [None])[0], days_of(split)
        if b and isinstance(start, str):
            raise ValueError("two batters are set side by side over whole years")
    except ValueError:
        raise HTTPException(status_code=422, detail="No such day")
    try:
        page = get_page(db, a, b, fmt, scope, start or (int(default_since(fmt)) if b else None), split)
    except PageBuilding:
        raise HTTPException(status_code=503, detail="Working this comparison out; try again in a few seconds", headers=BUSY)
    response.headers["Cache-Control"] = CACHE
    return page


@router.get("/sides-behind")
def sides_behind(response: Response, who=Depends(_batters), path: str = Query(..., max_length=160, description="'kind=pace|length=GOOD_LENGTH'"), years: str = Query(..., max_length=80, description="Each side's years, '2014-2019,2020-2026', or days, '2016-04-11:2025-05-22,2025-05-23:2026-12-25'"),
                 db: Session = Depends(get_session)):
    """What is behind a row of that page: the balls within a set of filters, and each way of cutting them further."""
    from services.sides_page import get_behind, parse_path, spans_of

    a, b, fmt, scope = who
    try:
        parse_path(path)
        spans = spans_of(years)
        if len(spans) > 2 and b or len(spans) < 2 and not b:
            raise ValueError("years")
    except ValueError:
        raise HTTPException(status_code=422, detail="No such balls")
    response.headers["Cache-Control"] = CACHE
    return get_behind(db, a, b, fmt, scope, spans * (2 if len(spans) == 1 else 1), path)


@router.get("/matchup-options")
def matchup_options(response: Response, side: Literal["bat", "bowl", "more"] = Query(...), ask=Depends(_ask), db: Session = Depends(get_session)):
    """What can be chosen for one side of a matchup, with the balls each choice leaves."""
    from services.matchup_page import get_options

    response.headers["Cache-Control"] = CACHE
    return get_options(db, ask, side)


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
