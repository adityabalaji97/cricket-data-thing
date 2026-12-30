"""
A Test day by day: where a match being played stands, and what its next (or current) day is usually like.

The score is ours when our data has every ball up to the close, otherwise ESPN's (services/fixture_scraper.py). The feed
loads once a night and can run days behind, so during play and most mornings it is ESPN's.

"Usually like" comes from a day book: one row for each day of each Test. The feed numbers each ball's day and session,
but some matches have no day numbers (68, mostly 1999-2000) and in 208 more every ball is on day 1 or a day runs far past
90 overs (nearly all 2001-05). Those Tests are left out, whole.
"""
from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import text

from services.preview_cards.copy import plural, short_venue

logger = logging.getLogger(__name__)

BOOK_VERSION = "2026-12-27a"
MAX_DAY_BALLS = 660      # 110 overs with wides and no-balls: more than any real day
MIN_GROUND_TESTS = 5     # fewer Tests than this with that day at the ground: the country's instead
COUNTRY_YEARS = 10
MIN_ALIKE = 10           # fewer matches in the same position say nothing
LEAD_WITHIN = (30, 50, 75)
WICKETS_WITHIN = 1

COLS = ("match", "ground", "country", "year", "day", "runs", "wickets", "balls", "pace", "spin",
        # The position at the close, seen from the side batting last that day, and how its match ended.
        "innings", "lead", "down", "result")

BOOK = f"""
    WITH days AS (
        SELECT p_match, day, inns, MIN(team_bat) AS team, MIN(ground) AS ground, MIN(country) AS country, MIN(year) AS year,
               COUNT(*) AS balls, SUM(COALESCE(score, 0)) AS runs, COUNT(*) FILTER (WHERE LOWER("out") = 'true') AS wickets,
               COUNT(*) FILTER (WHERE LOWER("out") = 'true' AND bowl_kind = 'pace bowler') AS pace,
               COUNT(*) FILTER (WHERE LOWER("out") = 'true' AND bowl_kind = 'spin bowler') AS spin,
               MAX(COALESCE(inns_runs, 0)) AS total, MAX(COALESCE(inns_wkts, 0)) AS down
        FROM tests.delivery_details GROUP BY 1, 2, 3)
    SELECT d.*, m.winner, m.outcome->>'result' AS ended FROM days d JOIN tests.matches m ON m.id = d.p_match
    WHERE NOT EXISTS (SELECT 1 FROM days b WHERE b.p_match = d.p_match
                      GROUP BY b.day HAVING COALESCE(b.day, 0) = 0 OR SUM(b.balls) > {MAX_DAY_BALLS})
    ORDER BY d.p_match, d.day, d.inns"""


def book_rows(rows: Sequence[Any]) -> List[List[Any]]:
    """The day book from one row per match, day and innings, in order."""
    matches: Dict[str, List[Any]] = {}
    for r in rows:
        matches.setdefault(r.p_match, []).append(r)
    out = []
    for match_id, parts in matches.items():
        last_day = parts[-1].day
        over = bool(parts[0].winner or parts[0].ended)
        totals: Dict[int, tuple] = {}
        for day in sorted({p.day for p in parts}):
            today = [p for p in parts if p.day == day]
            for p in today:
                totals[p.inns] = (p.team, int(p.total))
            end, position = today[-1], [None] * 4
            if over and day < last_day:
                lead = sum(t if side == end.team else -t for side, t in totals.values())
                result = "won" if end.winner == end.team else "lost" if end.winner else "drew"
                position = [int(end.inns), lead, int(end.down), result]
            out.append([match_id, end.ground, end.country, int(end.year), int(day), *(int(sum(getattr(p, c) for p in today))
                        for c in ("runs", "wickets", "balls", "pace", "spin")), *position])
    return out


def day_book(db) -> List[Dict[str, Any]]:
    from services.query_cache import cached_run

    kept = cached_run(db, {"endpoint": "test_day_book", "book_version": BOOK_VERSION},
                      lambda: {"rows": book_rows(db.execute(text(BOOK)).all())})
    return [dict(zip(COLS, r)) for r in kept["rows"]]


# -- where a match stands ---------------------------------------------------------------------------

INNINGS = re.compile(r"(\d+)(?:/(\d+))?(d)?", re.I)


def parse_score(score: Optional[str]) -> List[Dict[str, Any]]:
    """ESPN's "363 & 273/4 (88.1 ov, target 351)" -> [{runs, wickets, declared}]."""
    out = []
    for part in re.sub(r"\(.*?\)", "", score or "").split("&"):
        m = INNINGS.search(part)
        if m:
            out.append({"runs": int(m.group(1)), "wickets": int(m.group(2)) if m.group(2) else 10, "declared": bool(m.group(3))})
    return out


def runs_of(score: Optional[str]) -> int:
    return sum(i["runs"] for i in parse_score(score))


def our_scores(db, match_id: str) -> Optional[Dict[str, Any]]:
    """{day, scores: {team: "363 & 8/0 (4 ov)"}, runs} from our balls, or None."""
    from services.test_matches import innings_declared, side_line

    rows = db.execute(text("""SELECT inns, MIN(team_bat) AS team, MAX(COALESCE(inns_runs, 0)) AS runs, MAX(COALESCE(inns_wkts, 0)) AS wickets,
        MAX(COALESCE(inns_balls, 0)) AS balls, MAX(COALESCE(day, 0)) AS day FROM tests.delivery_details
        WHERE p_match = :m GROUP BY 1 ORDER BY 1"""), {"m": str(match_id)}).mappings().all()
    if not rows:
        return None
    sides: Dict[str, List[Dict[str, Any]]] = {}
    for n, r in enumerate(rows):
        last = n == len(rows) - 1
        sides.setdefault(r["team"], []).append({**r, "declared": innings_declared(r["inns"], r["wickets"], last, None), "last": last})
    scores = {}
    for team, theirs in sides.items():
        now = theirs[-1]
        overs = f" ({now['balls'] // 6}{'.' + str(now['balls'] % 6) if now['balls'] % 6 else ''} ov)" if now["last"] and now["wickets"] < 10 else ""
        scores[team] = side_line(theirs) + overs
    return {"day": max(r["day"] for r in rows), "scores": scores, "runs": sum(r["runs"] for r in rows)}


def agreed(ours: Optional[str], espn: Optional[str]) -> Optional[str]:
    """Our score; in ESPN's words where the runs are the same, as ours can't tell a declaration, or all out at nine down
    with one man hurt (8 of the last 25 Tests)."""
    return espn if [i["runs"] for i in parse_score(ours)] == [i["runs"] for i in parse_score(espn)] else ours


def with_our_scores(db, fixtures: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Fixtures with each Test at the close of a day on our score, where we have that whole day. Anything wrong here
    leaves ESPN's score."""
    out = []
    for f in fixtures:
        if f.get("format") == "TEST" and f.get("is_live") and f.get("stumps") and f.get("day"):
            try:
                ours = our_scores(db, f["match_id"])
                espn = runs_of(f.get("team1_score")) + runs_of(f.get("team2_score"))
                sides = {f["team1"], f["team2"]}
                # A day we hold only part of has fewer runs than ESPN's.
                if ours and ours["day"] >= f["day"] and ours["runs"] >= espn and set(ours["scores"]) <= sides:
                    f = {**f, "team1_score": agreed(ours["scores"].get(f["team1"]), f.get("team1_score")),
                         "team2_score": agreed(ours["scores"].get(f["team2"]), f.get("team2_score")), "score_source": "hindsight"}
            except Exception as exc:
                logger.warning("our score for Test %s failed: %r", f.get("match_id"), exc)
                db.rollback()
        out.append(f)
    return out


def position(fixture: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The close-of-play position from the batting side: {innings, lead, down, team}. None between innings."""
    batting = fixture.get("batting")
    ours, theirs = ("team1_score", "team2_score") if batting == fixture.get("team1") else ("team2_score", "team1_score")
    if not batting or batting not in (fixture.get("team1"), fixture.get("team2")):
        return None
    mine, other = parse_score(fixture.get(ours)), parse_score(fixture.get(theirs))
    if not mine or mine[-1]["wickets"] >= 10 or mine[-1]["declared"]:
        return None
    return {"innings": len(mine) + len(other), "down": mine[-1]["wickets"], "team": batting,
            "lead": sum(i["runs"] for i in mine) - sum(i["runs"] for i in other)}


NOTES = "https://site.api.espn.com/apis/site/v2/sports/cricket/8048/summary?event={id}"
CLOSE = re.compile(r"^(Innings Break|End Of Day): (.+?) - (\d+)/(\d+)")
CLOSE_KEPT = {True: 6 * 3600, False: 600}   # seconds: a close never changes; a failed read is tried again
_closes: Dict[Any, Any] = {}


def close_of(notes: Sequence[Dict[str, Any]], day: int, teams: Sequence[str]) -> Optional[Dict[str, Any]]:
    """The position at the close of `day` from ESPN's match notes, as position(). None between innings, or if a line is missing."""
    done, end = [], None
    for n in notes:
        if not str(n.get("dayNumber") or "").isdigit() or int(n["dayNumber"]) > day:
            continue
        m = CLOSE.match(n.get("text") or "")
        if not m or m.group(2) not in teams:
            continue
        inns = (m.group(2), int(m.group(3)), int(m.group(4)))
        if m.group(1) == "Innings Break":
            if inns not in done:
                done.append(inns)
        elif int(n["dayNumber"]) == day:
            end = inns
    if not end or end in done or end[2] >= 10 or len(done) > 3:
        return None
    if sum(t == end[0] for t, _, _ in done) > 1:
        return None  # three innings for one side: a line is wrong
    return {"innings": len(done) + 1, "down": end[2], "team": end[0],
            "lead": end[1] + sum(r if t == end[0] else -r for t, r, _ in done)}


def last_close(fixture: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """During play: where the match stood at last night's close."""
    import json
    import time
    from urllib.request import Request, urlopen

    day = (fixture.get("day") or 0) - 1
    if day < 1 or not str(fixture.get("match_id") or "").isdigit():
        return None
    key = (str(fixture["match_id"]), day)
    kept = _closes.get(key)
    if kept and time.monotonic() - kept[0] < CLOSE_KEPT[kept[1] is not None]:
        return kept[1]
    pos = None
    try:
        with urlopen(Request(NOTES.format(id=key[0]), headers={"User-Agent": "Mozilla/5.0"}), timeout=5) as r:
            pos = close_of(json.load(r).get("notes") or [], day, (fixture["team1"], fixture["team2"]))
    except Exception as exc:
        logger.warning("last close of Test %s failed: %r", key[0], exc)
    if len(_closes) > 50:
        _closes.clear()
    _closes[key] = (time.monotonic(), pos)
    return pos


# -- what the day is usually like ---------------------------------------------------------------------

def day_ahead(fixture: Dict[str, Any]) -> Optional[int]:
    """The day being played, or the next one once play has closed. None after the fifth."""
    day = fixture.get("day") or 0
    if not fixture.get("is_live") or not day:
        return 1
    day += bool(fixture.get("stumps"))
    return day if day <= 5 else None


def averages(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    n, wickets, kinds = len(rows), sum(r["wickets"] for r in rows), sum(r["pace"] + r["spin"] for r in rows)
    return {"n": n, "runs": round(sum(r["runs"] for r in rows) / n), "wickets": round(wickets / n, 1),
            "spin": round(100 * sum(r["spin"] for r in rows) / kinds) if kinds else None}


def alike(book: Sequence[Dict[str, Any]], day: int, pos: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """How it ended for sides in the same position at the close of `day`: the narrowest margin of runs that finds enough."""
    same = [r for r in book if r["day"] == day and r["innings"] == pos["innings"] and r["down"] is not None
            and r["down"] < 10 and abs(r["down"] - pos["down"]) <= WICKETS_WITHIN]
    for within in LEAD_WITHIN:
        found = [r for r in same if abs(r["lead"] - pos["lead"]) <= within]
        if len(found) >= MIN_ALIKE:
            count = Counter(r["result"] for r in found)
            return {"n": len(found), "within": within, "won": count["won"], "lost": count["lost"], "drew": count["drew"]}
    return None


def expect(book: Sequence[Dict[str, Any]], fixture: Dict[str, Any], venues: Sequence[str], today: Optional[date] = None,
           overnight: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """What the day ahead is usually like at this ground: {day, line, extra, cards}, or None."""
    day = day_ahead(fixture)
    if not day:
        return None
    here = [r for r in book if r["ground"] in venues]
    rows, place = here, f"at {short_venue(fixture['venue'])}"
    if len([r for r in here if r["day"] == day]) < MIN_GROUND_TESTS:
        country = here[-1]["country"] if here else None
        if not country:
            return None
        since = (today or date.today()).year - COUNTRY_YEARS
        rows = [r for r in book if r["country"] == country and r["year"] >= since]
        place = f"in {country}"
    days = {d: averages([r for r in rows if r["day"] == d]) for d in range(1, 6) if any(r["day"] == d for r in rows)}
    if day not in days:
        return None
    now, tests, start = days[day], len({r["match"] for r in rows}), min(r["year"] for r in rows)
    about = f"{now['runs']} runs and {now['wickets']:.0f} wickets on average"
    sample = f"{plural(tests, 'Test')} {place} since {start}"
    kind = None if now["spin"] is None else ("Spin", now["spin"]) if now["spin"] >= 50 else ("Pace", 100 - now["spin"])
    cards = [{
        "id": "test-day", "visual": "metric_bars", "title": f"Day {day} {place}: {about}",
        "help": f"Wickets a day. {kind[0]} takes {kind[1]}% of them on day {day}" if kind else "Wickets a day",
        "sample": sample + (f", {now['n']} reached day {day}" if now["n"] < tests else ""), "small_sample": now["n"] < 15, "help_on_card": True,
        "payload": {"metric": {"label": "Wickets", "format": "dec1"}, "label_width": 150, "rows": [
            {"name": f"Day {d}", "value": a["wickets"], "highlight": d == day,
             "detail": f"{a['runs']} runs" + (f", spin {a['spin']}%" if a["spin"] is not None else "")} for d, a in days.items()]},
        "info": {"what": f"The average runs and wickets on each day of a Test {place}, and spin's share of the wickets.",
                 "how_to_read": "Later days average fewer partly because some matches end during them. Days cut short by rain are counted.",
                 "method": "Tests whose balls have no reliable day number are left out (nearly all before 2006). Where fewer than "
                           f"{MIN_GROUND_TESTS} Tests at a ground reached the day, its country's last {COUNTRY_YEARS} years are used.",
                 "definitions": []},
    }]

    pos = position(fixture) if fixture.get("stumps") else overnight  # during play: last night's close
    ended = alike(book, day - 1, pos) if pos else None
    if ended:
        gap = "level" if not pos["lead"] else f"{abs(pos['lead'])} {'ahead' if pos['lead'] > 0 else 'behind'}"
        most = max(ended["won"], ended["lost"], ended["drew"])
        tied = [ended["won"], ended["lost"], ended["drew"]].count(most) > 1
        be, when = ("are", "") if fixture.get("stumps") else ("were", " overnight")
        stand = (f"{pos['team']} {be} {pos['lead']}/{pos['down']}{when}" if pos["innings"] == 1 else
                 f"{pos['team']} {be} {gap}{when} with {plural(10 - pos['down'], 'wicket')} left")
        cards.append({
            "id": "test-position", "visual": "metric_bars", "within": ended["within"], "overnight": not fixture.get("stumps"),
            "title": f"{stand}: {ended['won']} of {ended['n']} sides won from about there",
            "help": f"How Tests ended for the side batting, from a similar position after day {day - 1}",
            "sample": f"{ended['n']} Tests at any ground since {min(r['year'] for r in book)}", "small_sample": ended["n"] < 15, "help_on_card": True,
            "payload": {"metric": {"label": "Tests", "format": "int"}, "label_width": 80, "rows": [
                {"name": name, "value": ended[k], "highlight": ended[k] == most and not tied} for name, k in (("Won", "won"), ("Lost", "lost"), ("Drew", "drew"))]},
            "info": {"what": "What became of sides in about the same position at the same stage of a Test.",
                     "how_to_read": "It says how matches like this have gone, not who is better: the two sides and the pitch aren't considered.",
                     "definitions": [{"term": "A similar position", "meaning": "The same innings of the match at the close of the same day, "
                                      f"within {ended['within']} runs and {WICKETS_WITHIN} wicket of this one."}]},
        })
    where = "here" if rows is here else place
    return {"day": day, "line": f"Day {day} {where}: {about}",
            "extra": f"{kind[0]} takes {kind[1]}% of the wickets" if kind else None, "cards": cards}


def for_match(db, match_id: str) -> Optional[Dict[str, Any]]:
    from services.delivery_data_service import get_venue_aliases
    from services.fixture_scraper import fetch_upcoming_fixtures

    fixture = next((f for f in fetch_upcoming_fixtures(20, tests=True)
                    if str(f.get("match_id")) == str(match_id) and f.get("format") == "TEST"), None)
    if not fixture:
        return None
    fixture = with_our_scores(db, [fixture])[0]
    overnight = last_close(fixture) if fixture.get("is_live") and not fixture.get("stumps") else None
    ahead = expect(day_book(db), fixture, get_venue_aliases(fixture.get("venue")) or [fixture.get("venue")], overnight=overnight)
    return {"match": fixture, "expect": ahead}
