"""
The recent games a visitor came for (landing page, 28 Dec 2026). By date alone the first three were from Bangladesh's
D3 Trophy, and India v Sri Lanka from the night before was missing, because our balls arrive a day or more later.

A finished game scores points and the best few show, best first:
  who       both sides in the top eight 60, both Full Members 45, one Full Member 25, others don't show; a league's points
            are in LEAGUES, and a league not there doesn't show
  India     +25
  Test      +5
  drama     a tie +18; won by 10 runs or fewer, or 2 wickets or fewer +12; a hundred or five wickets +8; a T20 total of 230 +5
  age       -4 a day since it ended
and each game already picked between the same sides costs the next 15, from the same league 10, so one series doesn't fill it.

Results we haven't loaded yet come from the public scoreboard (score and result only), under the same match ids.
"""
from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen

from sqlalchemy import text

from services.competition_aliases import canonical_competition

logger = logging.getLogger(__name__)

TOP_EIGHT = {"India", "Australia", "England", "New Zealand", "South Africa", "Pakistan", "Sri Lanka", "West Indies"}
FULL_MEMBERS = TOP_EIGHT | {"Bangladesh", "Afghanistan", "Ireland", "Zimbabwe"}
LEAGUES = {"IPL": 80, "PSL": 42, "SA20": 42, "BBL": 40, "The Hundred": 38, "ILT20": 35, "CPL": 35, "MLC": 33, "BPL": 25,
           "LPL": 25, "SMAT": 25, "T20 Blast": 22}
#: The scoreboard's names for them, where ours differ (the men's leagues only).
_BOARD_LEAGUES = {"indian premier league": "IPL", "pakistan super league": "PSL", "sa20": "SA20", "big bash league": "BBL",
                  "the hundred men's competition": "The Hundred", "international league t20": "ILT20",
                  "caribbean premier league": "CPL", "major league cricket": "MLC", "bangladesh premier league": "BPL",
                  "lanka premier league": "LPL", "syed mushtaq ali trophy": "SMAT", "vitality blast": "T20 Blast"}
_OUR_LEAGUES = {"Big Bash League": "BBL", "Pakistan Super League": "PSL", "Indian Premier League": "IPL", "Men's Hundred": "The Hundred",
                "Caribbean Premier League": "CPL", "Major League Cricket": "MLC", "Syed Mushtaq Ali Trophy": "SMAT",
                "International League T20": "ILT20", "Bangladesh Premier League": "BPL", "Lanka Premier League": "LPL"}
LOOK_BACK = 21      # days
BOARD_DAYS = 5      # days of results asked of the scoreboard
KEEP_SECONDS = 600

_kept: Dict[int, tuple] = {}
_board: tuple = (0.0, [])


def stature(fmt: str, team1: str, team2: str, league: Optional[str]) -> int:
    """What the fixture is worth before a ball is bowled; 0 = not shown. By the sides, not the competition's name: the
    associates' qualifying league is filed under "ICC World Cup"."""
    if league in LEAGUES:
        return LEAGUES[league]
    sides = {team1, team2}
    full = len(sides & FULL_MEMBERS)
    if not full:
        return 0
    worth = 60 if sides <= TOP_EIGHT else 45 if full == 2 else 25
    return worth + (25 if "India" in sides else 0) + (5 if fmt == "TEST" else 0)


def drama(game: Dict[str, Any]) -> int:
    said = (game.get("result_text") or "").lower()
    points = 0
    if "tied" in said or "super over" in said:
        points += 18
    by = re.search(r"by (\d+) (run|wicket|wkt)", said)
    if by and int(by.group(1)) <= (10 if by.group(2) == "run" else 2) and "innings" not in said:
        points += 12
    if (game.get("bat") or {}).get("runs", 0) >= 100 or (game.get("bowl") or {}).get("wickets", 0) >= 5:
        points += 8
    if game["format"] == "T20" and any(int(m) >= 230 for s in (game.get("team1_score"), game.get("team2_score")) for m in re.findall(r"^\d+", s or "")):
        points += 5
    return points


def pick(games: List[Dict[str, Any]], count: int, today: date) -> List[Dict[str, Any]]:
    """The `count` best, one at a time, each pick costing the rest of its series and league."""
    left = []
    for g in games:
        worth = stature(g["format"], g["team1"], g["team2"], g.get("league"))
        if worth:
            left.append((worth + drama(g) - 4 * max(0, (today - date.fromisoformat(g["ended"])).days), g))
    out: List[Dict[str, Any]] = []
    while left and len(out) < count:
        def now(item):
            points, g = item
            same_sides = sum({g["team1"], g["team2"]} == {o["team1"], o["team2"]} for o in out)
            same_league = sum(bool(g.get("league")) and g.get("league") == o.get("league") for o in out)
            return points - 15 * same_sides - 10 * same_league, g["ended"], g["match_id"]
        best = max(left, key=now)
        left.remove(best)
        out.append(best[1])
    return out


def _loaded(db, today: date) -> List[Dict[str, Any]]:
    """Finished games we hold ball by ball, with each side's score and the best innings and bowling."""
    from services.recent_matches import _same_team, _score_label, _score_summaries_for_rows

    rows = db.execute(text("""
        SELECT id, date, venue, team1, team2, winner, outcome, competition, match_type, format FROM every_match
        WHERE date BETWEEN :since AND :today AND gender = 'male'"""), {"since": today - timedelta(days=LOOK_BACK), "today": today}).fetchall()
    rows = [r for r in rows if stature(r.format, r.team1, r.team2, _league(r.competition))]
    # A Test is dated by its first day, and stays in the feed's file while it is played.
    rows = [r for r in rows if r.format != "TEST" or r.winner or (today - r.date).days >= 5]
    if not rows:
        return []
    scores = _score_summaries_for_rows(db, rows)
    ids = [r.id for r in rows]
    bat = {r["match_id"]: dict(r) for r in db.execute(text("""
        SELECT DISTINCT ON (match_id) match_id, striker AS name, runs, balls_faced AS balls FROM (
            SELECT match_id, striker, runs, balls_faced FROM public.batting_stats WHERE match_id = ANY(:ids)
            UNION ALL SELECT match_id, striker, runs, balls_faced FROM tests.batting_stats WHERE match_id = ANY(:ids)) x
        ORDER BY match_id, runs DESC, balls_faced"""), {"ids": ids}).mappings()}
    bowl = {r["match_id"]: dict(r) for r in db.execute(text("""
        SELECT DISTINCT ON (match_id) match_id, bowler AS name, wickets, runs_conceded AS runs FROM (
            SELECT match_id, bowler, wickets, runs_conceded FROM public.bowling_stats WHERE match_id = ANY(:ids)
            UNION ALL SELECT match_id, bowler, wickets, runs_conceded FROM tests.bowling_stats WHERE match_id = ANY(:ids)) x
        ORDER BY match_id, wickets DESC, runs_conceded"""), {"ids": ids}).mappings()}
    last_day = dict(db.execute(text("SELECT p_match, MAX(day) FROM tests.delivery_details WHERE p_match = ANY(:ids) GROUP BY 1"),
                               {"ids": [r.id for r in rows if r.format == "TEST"]}).fetchall())
    out = []
    for r in rows:
        summary = scores.get(r.id) or {}
        innings = summary.get("innings_scores") or []
        if not innings:
            continue
        of = lambda side: next((_score_label(s) for s in innings if _same_team(s.get("team"), side)), None)  # noqa: E731
        # The side that batted first reads first.
        first, second = (r.team2, r.team1) if _same_team(innings[0].get("team"), r.team2) else (r.team1, r.team2)
        ended = r.date + timedelta(days=(last_day.get(r.id) or 5) - 1) if r.format == "TEST" else r.date
        out.append({"match_id": str(r.id), "format": r.format, "league": _league(r.competition), "date": r.date.isoformat(),
                    "ended": min(ended, today).isoformat(), "venue": r.venue, "team1": first, "team2": second,
                    "team1_score": of(first), "team2_score": of(second), "winner": r.winner,
                    "result_text": summary.get("result_text"), "loaded": True,
                    "bat": _without(bat.get(r.id)), "bowl": _without(bowl.get(r.id))})
    return out


def _without(row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return {k: v for k, v in row.items() if k != "match_id"} if row else None


def _league(competition: Optional[str]) -> Optional[str]:
    name = canonical_competition(competition)
    return next((x for x in (name, _OUR_LEAGUES.get(name or "")) if x in LEAGUES), None)


def board_game(event: Dict[str, Any], series: str) -> Optional[Dict[str, Any]]:
    """A finished men's game off the scoreboard, or None. Women's games are left out: we hold no balls of theirs."""
    status, sides = event.get("fullStatus") or {}, event.get("competitors") or []
    kind = (status.get("type") or {})
    if kind.get("state") != "post" or len(sides) != 2 or not all(s.get("score") for s in sides):
        return None
    if "target" in str(sides[0]["score"]):  # the side that batted first reads first
        sides = sides[::-1]
    names = [str(s.get("displayName") or "") for s in sides]
    men = {"1": "TEST", "2": "ODI", "3": "T20"}
    fmt = men.get(str((event.get("class") or {}).get("internationalClassId") or ""))
    league = None if fmt else _BOARD_LEAGUES.get(series.strip().lower())
    if not (fmt or league) or not event.get("id") or not event.get("date"):
        return None
    ist = datetime.fromisoformat(event["date"].replace("Z", "+00:00")) + timedelta(hours=5, minutes=30)
    days = max(int(status.get("dayNumber") or 1) - 1, 0) if fmt == "TEST" else 0
    # "242 (19.4/20 ov, target 260)" -> "242 (19.4)", as ours read.
    short = lambda s: re.sub(r"\s*\((?:(\d[\d.]*)(?:/\d+)? ov)?[^)]*\)$", lambda m: f" ({m[1]})" if m[1] else "", str(s))  # noqa: E731
    return {"match_id": str(event["id"]), "format": fmt or "T20", "league": league, "date": ist.date().isoformat(),
            "ended": (ist.date() + timedelta(days=days)).isoformat(), "venue": event.get("location"), "team1": names[0],
            "team2": names[1], "team1_score": short(sides[0]["score"]), "team2_score": short(sides[1]["score"]),
            "winner": next((n for n, s in zip(names, sides) if s.get("winner") is True), None),
            "result_text": str(status.get("longSummary") or status.get("summary") or "").strip() or None, "loaded": False}


def _from_board() -> List[Dict[str, Any]]:
    """The last few days' results. Anything wrong with the scoreboard is a day without them, never an error."""
    global _board
    from services.fixture_scraper import _scoreboard_url_for_date

    if time.monotonic() - _board[0] < KEEP_SECONDS and _board[0]:
        return _board[1]

    def day(back: int):
        try:
            url = _scoreboard_url_for_date(datetime.now(timezone.utc) - timedelta(days=back))
            with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; CricketDataThing/1.0)"}), timeout=5) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            logger.warning("big games: no scoreboard for %s days back: %r", back, exc)
            return {}

    with ThreadPoolExecutor(BOARD_DAYS) as pool:
        payloads = list(pool.map(day, range(BOARD_DAYS)))
    games: Dict[str, Dict[str, Any]] = {}
    for payload in payloads:
        for sport in payload.get("sports") or []:
            for series in sport.get("leagues") or []:
                for event in series.get("events") or []:
                    try:
                        game = board_game(event, str(series.get("name") or ""))
                    except Exception:
                        continue
                    if game:
                        games[game["match_id"]] = game
    _board = (time.monotonic(), list(games.values()))
    return _board[1]


def _why(db, match_id: str) -> Optional[str]:
    """The line that says why it was won, from the scorecard's recap: men's T20s with ball metrics. Kept with the match."""
    from services import jev_client
    from services.match_recap import build_recap
    from services.match_scorecard import get_match_scorecard_service
    from services.query_cache import cached_run

    def build():
        with jev_client.suppress():
            card = get_match_scorecard_service(match_id=match_id, min_balls=6, db=db)
            recap = build_recap(card, db) if (card.get("summary") or {}).get("primer") else {}
        return {"why": recap.get("headline")}

    try:
        said = cached_run(db, {"kind": "big_game_why", "match": match_id}, build).get("why")
        return re.sub(r" by Impact \([^)]*\)", "", said) if said else None
    except Exception as exc:
        logger.warning("big games: no recap for %s: %r", match_id, exc)
        db.rollback()
        return None


def big_games(db, count: int = 6, today: Optional[date] = None) -> List[Dict[str, Any]]:
    kept = _kept.get(count)
    if today is None and kept and time.monotonic() - kept[0] < KEEP_SECONDS:
        return kept[1]
    day = today or (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()
    ours = _loaded(db, day)
    have = {g["match_id"] for g in ours}
    games = pick(ours + [g for g in _from_board() if g["match_id"] not in have], count, day)
    for g in games:
        g["why"] = _why(db, g["match_id"]) if g["loaded"] and g["format"] == "T20" else None
    if today is None:
        _kept[count] = (time.monotonic(), games)
    return games
