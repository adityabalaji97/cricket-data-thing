"""
The home page's one call (GET /home-page): the day's picture, the next matches, the recent games.

The picture is the first of these there is (cricket review, 31 Dec 2026):
  story   a T20 we hold that ended in the last STORY_DAYS days, won from 25% or less, or with a winner whose own balls added 40 points of win
          chance. It leads for one day (IST) and never again; app_meta 'home_led' remembers which have.
  match   the next match: the biggest of those still to start today, else of the next day that has any, within AHEAD_DAYS
          A big one today (BIG or more, and CLEAR above the story's own match) goes before a story, which then keeps its day for later.
  game    the biggest recent game we hold

Never a player's numbers with no match behind them: a visitor can't tell why that player is there.

The rows say what has usually happened at the ground, and never who will win: ratings don't pick league winners (IPL favourites won 49% of
the time). A full member 150 or more rating points ahead of another in T20Is or ODIs is said to be well ahead: such sides won about 3 in 4.

Speed: the games are kept until the next load of balls, and a match's figures are its preview's own page (services/preview_page.py). A
preview not built yet starts building and the page says `building`, so the site asks again.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from services.big_games import _BOARD_LEAGUES, FULL_MEMBERS, drama, stature

logger = logging.getLogger(__name__)

VERSION = "h2"
STORY_DAYS = 3
STORY_STATURE = 35
FELL_TO = 0.25        # the winners' lowest chance
BIG, CLEAR = 60, 25     # points of services/big_games.stature
ADDED = 0.40          # or the win chance one winner's own balls added
AHEAD_DAYS = 3
ROWS_AHEAD = 60       # hours of matches listed
NEXT = 4
FRESH_DAYS = 7
AT_LEAST, AT_MOST = 3, 5
PLAYS_FOR = {"T20": 4, "ODI": 9}  # hours a match that has started is still shown
SOON = 2
KEEP_SECONDS = 120
IST = timedelta(hours=5, minutes=30)
NO_RESULT = re.compile(r"no result|abandoned|cancelled", re.I)

_kept: Dict[str, Any] = {"at": 0.0, "page": None}
_LOCK = threading.Lock()


# -- the rules, on plain data ------------------------------------------------------------------------

def day_of(iso: str) -> date:
    """The day a match starts, in India."""
    return (datetime.fromisoformat(iso) + IST).date()


def league_of(fixture: Dict[str, Any]) -> Optional[str]:
    return _BOARD_LEAGUES.get(str(fixture.get("series") or "").strip().lower())


def size(fixture: Dict[str, Any]) -> int:
    return stature(fixture.get("format") or "T20", fixture["team1"], fixture["team2"], league_of(fixture))


def story_points(game: Dict[str, Any], today: date) -> Optional[float]:
    """How good a story a finished T20 is; None when it isn't one."""
    age = (today - date.fromisoformat(game["date"])).days
    low, share = game.get("low"), game.get("share") or 0
    if low is None or not 0 <= age <= STORY_DAYS or game["stature"] < STORY_STATURE or not (low <= FELL_TO or share >= ADDED):
        return None
    return game["stature"] + 200 * max(0.0, FELL_TO - low) + 60 * max(0.0, share - ADDED) - 10 * age


def pick_story(games: List[Dict[str, Any]], today: date, led: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """The best story that hasn't led on an earlier day."""
    found = [(p, g) for g in games if led.get(g["match_id"], today.isoformat()) == today.isoformat() for p in [story_points(g, today)] if p is not None]
    return max(found, key=lambda q: q[0])[1] if found else None


def pick_match(fixtures: List[Dict[str, Any]], now: datetime) -> Optional[Dict[str, Any]]:
    """The biggest match still to start on the first day that has any; of equals, the next to start."""
    ahead = [f for f in fixtures if f.get("start_utc") and not f.get("is_live") and datetime.fromisoformat(f["start_utc"]) > now and size(f)]
    ahead = [f for f in ahead if (day_of(f["start_utc"]) - (now + IST).date()).days <= AHEAD_DAYS]
    if not ahead:
        return None
    first = min(day_of(f["start_utc"]) for f in ahead)
    return min((f for f in ahead if day_of(f["start_utc"]) == first), key=lambda f: (-size(f), f["start_utc"]))


def goes_first(match: Optional[Dict[str, Any]], story: Dict[str, Any], now: datetime) -> bool:
    """A big match later today is what people came for; a small league's comeback can wait a day."""
    return bool(match) and day_of(match["start_utc"]) == (now + IST).date() and size(match) >= max(BIG, story["stature"] + CLEAR)


def being_played(f: Dict[str, Any], now: datetime) -> bool:
    """Said by the scoreboard, or by the clock: its list of matches can be an hour old."""
    if f.get("is_live"):
        return True
    begun = f.get("start_utc") and datetime.fromisoformat(f["start_utc"])
    return bool(begun) and begun <= now < begun + timedelta(hours=PLAYS_FOR.get(f.get("format"), 9))


def next_rows(fixtures: List[Dict[str, Any]], now: datetime, lead_id: Optional[str]) -> List[Dict[str, Any]]:
    """The other matches: those being played, then those to start soon."""
    live = [{**f, "is_live": True} for f in fixtures if being_played(f, now)]
    live.sort(key=lambda f: -size(f))
    soon = [f for f in fixtures if f.get("start_utc") and not f.get("is_live") and now < datetime.fromisoformat(f["start_utc"]) <= now + timedelta(hours=ROWS_AHEAD)]
    soon.sort(key=lambda f: f["start_utc"])
    return [f for f in live[:2] + soon if str(f.get("match_id")) != lead_id][:NEXT]


def worth(game: Dict[str, Any], today: date) -> int:
    return game["stature"] + drama(game) - 10 * (today - date.fromisoformat(game["ended"])).days


def recent_rows(games: List[Dict[str, Any]], today: date, lead_id: Optional[str]) -> List[Dict[str, Any]]:
    """The biggest games of the last week that have a scorecard, newest first; never fewer than AT_LEAST while there are any."""
    games = [g for g in games if g["match_id"] != lead_id and g["stature"] and not NO_RESULT.search(g.get("result_text") or "")]
    newest = sorted(games, key=lambda g: g["ended"], reverse=True)
    fresh = [g for g in newest if (today - date.fromisoformat(g["ended"])).days <= FRESH_DAYS]
    best = sorted(fresh, key=lambda g: -worth(g, today))[:AT_MOST] if len(fresh) >= AT_LEAST else newest[:AT_LEAST]
    return sorted(best, key=lambda g: g["ended"], reverse=True)


def results_to_come(board: List[Dict[str, Any]], today: date, held: set) -> List[Dict[str, Any]]:
    """The biggest results of the last few days whose balls we don't have yet, newest first."""
    found = []
    for g in board:
        said = g.get("result_text") or ""
        points = stature(g["format"], g["team1"], g["team2"], g.get("league"))
        age = (today - date.fromisoformat(g["ended"])).days
        if g["match_id"] in held or not points or not g.get("winner") or age > FRESH_DAYS or NO_RESULT.search(said):
            continue
        found.append((points + drama(g) - 10 * age, g))
    best = [g for _, g in sorted(found, key=lambda q: -q[0])[:SOON]]
    return [{k: g[k] for k in ("match_id", "format", "league", "ended", "team1", "team2", "winner", "result_text")} for g in sorted(best, key=lambda g: g["ended"], reverse=True)]


# -- the games we hold -------------------------------------------------------------------------------

def _games(db, today: date) -> List[Dict[str, Any]]:
    """The newest scorecards of the main competitions, each with the winners' best player and, after rain, the target."""
    from services.match_browse import browse
    from services.match_page import get_page as match_page

    span = {"date_from": (today - timedelta(days=45)).isoformat(), "date_to": today.isoformat()}
    seen: Dict[str, Dict[str, Any]] = {}  # internationals asked for by name: in June the T20 Blast alone would fill the list
    for competition, limit in (("main", 30), ("T20I", 20), ("ODI", 8), ("Test", 6)):
        for m in browse(db, competition=competition, limit=limit, **span)["matches"]:
            seen.setdefault(str(m["match_id"]), m)
    found = sorted(seen.values(), key=lambda m: str(m["date"]), reverse=True)
    last_day = dict(db.execute(text("SELECT p_match, MAX(day) FROM tests.delivery_details WHERE p_match = ANY(:ids) GROUP BY 1"),
                               {"ids": [i for i, m in seen.items() if m["format"] == "TEST"]}).fetchall())
    out = []
    for i, m in enumerate(found):
        g = {k: m.get(k) for k in ("match_id", "date", "format", "competition_display", "venue", "team1", "team2", "team1_full", "team2_full", "winner", "result_text", "innings_scores", "chance")}
        g.update(match_id=str(m["match_id"]), date=str(m["date"])[:10], low=None, share=None, best=None, target=None)
        g["ended"] = min(today, date.fromisoformat(g["date"]) + timedelta(days=(last_day.get(g["match_id"]) or 5) - 1 if m["format"] == "TEST" else 0)).isoformat()
        g["stature"] = stature(m["format"], m["team1"], m["team2"], m["competition_display"])
        recent = (today - date.fromisoformat(g["date"])).days <= FRESH_DAYS + 1
        if m["format"] == "T20" and m.get("winner") and (recent or i < 2 * AT_MOST):
            page = match_page(db, g["match_id"]) or {}
            target = page.get("target") or {}
            if target.get("revised"):
                g["target"], g["chance"] = {"runs": target["runs"], "balls": target["balls"]}, None  # no bars either: the longer one may have lost
            if page.get("line"):
                ours = [r for r in page["ranked"] if r["team"] == page["winner"]]
                g["low"] = g["chance"]["low"] if g["chance"] else None  # a rain game isn't a story
                if ours and ours[0]["v"] > 0:
                    g["share"], g["best"] = ours[0]["v"], {"name": ours[0]["n"], "share": ours[0]["v"]}
        out.append(g)
    return out


def games(db, today: date, wait: bool = False) -> Optional[List[Dict[str, Any]]]:
    """The games, or None while they're being read (some seconds after a load of balls)."""
    from services.page_builds import PageBuilding, get_or_build

    try:
        return get_or_build(db, {"kind": "home_games", "v": VERSION, "day": today}, lambda d: {"games": _games(d, today)}, wait=wait, patience=4)["games"]
    except PageBuilding:
        return None


# -- what has led ------------------------------------------------------------------------------------

def led_before(db) -> Dict[str, str]:
    try:
        return json.loads(db.execute(text("SELECT value FROM app_meta WHERE key = 'home_led'")).scalar() or "{}")
    except Exception:
        db.rollback()
        return {}


def remember(led: Dict[str, str], match_id: str, today: date) -> None:
    """The day a story first led. Only the last few are kept: older games can't lead again."""
    from services.query_cache import _write

    since = (today - timedelta(days=30)).isoformat()
    led = {**{k: v for k, v in led.items() if v >= since}, match_id: today.isoformat()}
    _write("""INSERT INTO app_meta (key, value, updated_at) VALUES ('home_led', :v, now())
              ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()""", {"v": json.dumps(led)})


# -- the matches to come -----------------------------------------------------------------------------

def _preview(db, fixture: Dict[str, Any], wait: bool) -> Optional[Dict[str, Any]]:
    """The match's preview page, or None while it's being built."""
    from services.page_builds import PageBuilding, get_or_build
    from services.preview_page import build_page, page_key

    fmt = fixture.get("format") or "T20"
    ask = (fixture["venue"], fixture["team1"], fixture["team2"], fmt, "recent", None, None, "comp", None)
    try:
        return get_or_build(db, page_key(*ask), lambda d: build_page(d, *ask), wait=wait)
    except PageBuilding:
        return None


def row_of(fixture: Dict[str, Any], page: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    keep = ("match_id", "start_utc", "venue", "team1", "team2", "team1_abbr", "team2_abbr", "format", "is_live", "day", "stumps", "team1_score", "team2_score")
    row = {**{k: fixture.get(k) for k in keep}, "league": league_of(fixture), "where": None, "country": None, "range": None, "tests": None, "ahead": None}
    ground = (page or {}).get("ground") or {}
    row.update(where=ground.get("where"), country=ground.get("country"))
    if row["format"] == "TEST":
        if ground.get("games") and ground.get("where") == "here":
            row["tests"] = [ground["games"], ground.get("drawn") or 0, int(page["window"]["start_date"][:4])]
    elif ground.get("totals"):
        row["range"] = {k: ground["totals"][k] for k in ("lo", "mid", "hi")}
    step = (page or {}).get("stronger")
    if step in (-2, 2) and not page.get("league") and {fixture["team1"], fixture["team2"]} <= FULL_MEMBERS:
        row["ahead"] = fixture["team1"] if step < 0 else fixture["team2"]
    return row


def picture_page(page: Dict[str, Any]) -> Dict[str, Any]:
    """The part of a preview its opening picture is drawn from."""
    ground = {**page["ground"], **({"points": []} if "points" in page["ground"] else {})}
    # How close two league sides are isn't said here: it reads as a finding, and ratings don't pick league winners.
    return {**page, "ground": ground, "met": [], "meetings": None, "likely": None, "sides": None, "stronger": None if page.get("league") else page.get("stronger")}


# -- the page ----------------------------------------------------------------------------------------

def _outside(fn, seconds: float = 8) -> List[Dict[str, Any]]:
    """Fixtures and results come from outside: late or broken, the page goes without them."""
    pool = ThreadPoolExecutor(1)
    try:
        return pool.submit(fn).result(timeout=seconds)
    except Exception as exc:
        logger.warning("home page: %s: %r", getattr(fn, "__name__", "fetch"), exc)
        return []
    finally:
        pool.shutdown(wait=False)


def _upcoming() -> List[Dict[str, Any]]:
    from services.fixture_scraper import fetch_upcoming_fixtures

    return fetch_upcoming_fixtures(20, tests=True)


def _results() -> List[Dict[str, Any]]:
    from services.big_games import _from_board

    return _from_board()


def build(db, now: datetime, wait: bool = False) -> Dict[str, Any]:
    from services.match_page import get_page as match_page
    from services.test_days import with_our_scores

    today = (now + IST).date()
    fixtures = with_our_scores(db, _outside(_upcoming))
    found = games(db, today, wait)
    building, ours = found is None, found or []
    lead: Optional[Dict[str, Any]] = None
    led = led_before(db)
    match = pick_match(fixtures, now)
    story = pick_story(ours, today, led)
    if story and goes_first(match, story, now):
        story = None
    page = match_page(db, story["match_id"]) if story else None
    if story and page:
        lead = {"kind": "story", "match_id": story["match_id"], "competition": story["competition_display"], "low": story["low"], "page": page}
        if story["match_id"] not in led:
            remember(led, story["match_id"], today)
    if match and not lead and found is not None:  # until the games are read, a story may be on its way
        preview = _preview(db, match, wait)
        building = building or preview is None
        lead = {"kind": "match", "match_id": str(match.get("match_id")), "fixture": row_of(match, preview), "page": picture_page(preview) if preview else None}
    if not lead and ours:
        best = max((g for g in ours if g["format"] != "TEST" and not NO_RESULT.search(g["result_text"] or "")), default=None, key=lambda g: worth(g, today))
        page = match_page(db, best["match_id"]) if best else None
        if page:
            lead = {"kind": "game", "match_id": best["match_id"], "competition": best["competition_display"], "low": best["low"], "page": page}
    lead_id = lead and lead["match_id"]
    rows = []
    for f in next_rows(fixtures, now, lead_id):
        preview = None if f.get("is_live") else _preview(db, f, wait)
        building = building or (preview is None and not f.get("is_live"))
        rows.append(row_of(f, preview))
    board = _outside(_results)
    held = {str(i) for i in db.execute(text("SELECT id FROM every_match WHERE id = ANY(:ids)"), {"ids": [g["match_id"] for g in board]}).scalars()} if board else set()
    return {"day": today.isoformat(), "lead": lead, "next": rows, "recent": recent_rows(ours, today, lead_id), "soon": results_to_come(board, today, held), "building": building}


def get_page(db, wait: bool = False) -> Dict[str, Any]:
    """The page, kept for a couple of minutes in each web process. wait: build every preview on it now (the nightly warm job)."""
    kept = _kept["page"]
    if kept and not wait and time.monotonic() - _kept["at"] < KEEP_SECONDS:
        return kept
    page = build(db, datetime.now(timezone.utc), wait)
    if not page["building"]:
        with _LOCK:
            _kept.update(at=time.monotonic(), page=page)
    return page
