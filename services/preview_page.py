"""
The match preview page (GET /preview-page): what two sides can expect at a ground, from what has happened before.

One cached call returns the numbers the page draws (src/components/look/previewCards.js), most important first:

* white ball: first innings and chases, here or wider, against the competition's; how the ground plays; each side by
  phase; which side looks stronger, in five steps;
* Tests: spin's share, both sides' records in the country, innings totals, runs a wicket against pace and spin there,
  who does well there;
* the last meetings, players who have met, and the players each side is likely to pick from.

Rules agreed with the cricket review (30 Dec 2026):
* A ground with few games is not a sample. White ball: 20+ first innings stand alone, fewer are dots over a wider band.
  Tests: 8+. "Wider" is the country for internationals and the competition for leagues.
* League ratings don't pick winners (the higher-rated IPL side won 380 of 764 since 2015), so a league side is never
  more than slightly stronger, and only when both its rating and most phases say so. Internationals go by rating alone:
  150+ ahead won 60-80%, 50-150 about 57%, less is a coin toss.
* A side outside the top TOP_PAIR is set against the two sides' own internationals, not the leading sides'; fewer than MIN_WIDE
  first innings give no range.
* A T20 total from an earlier season is moved by how far that season's average was from the latest one's.

The older story of cards (services/preview_cards) still makes the Instagram posts and saved graphics.
"""
from __future__ import annotations

import logging
import math
from collections import defaultdict
from datetime import date
from statistics import mean, median, quantiles
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy import text

logger = logging.getLogger(__name__)

PAGE_VERSION = "v3"  # each Test where a day has few
FEW_TESTS = 15            # a day with fewer is drawn Test by Test
YEARS_BACK = {"T20": 5, "ODI": 5, "TEST": 10}
FIRST_YEAR = {"T20": 2015, "ODI": 2000, "TEST": 1999}   # "all years": where the ball-by-ball data starts
BALLS = {"T20": 120, "ODI": 300}
PHASES = {"T20": (("powerplay", 0, 6), ("middle", 6, 15), ("death", 15, 20)),
          "ODI": (("powerplay", 0, 10), ("middle", 10, 40), ("death", 40, 50))}
TOP_SIDES = {"T20": 20, "ODI": 12}
TOP_PAIR = 12
STAND_ALONE = {"T20": 20, "ODI": 20, "TEST": 8}
MIN_WIDE = 20             # a country with fewer first innings than this: every ground instead
SEASON_GAP = 90           # days without a game that end a league's season
POINTS = 150              # dots a picture can hold: the latest
MIN_SEASON = 20           # first innings before a season's average is worth moving others to
MEETINGS = 5
MET_SINCE, MET_BALLS, MET_SHOWN = 2018, {"T20": 30, "ODI": 30, "TEST": 60}, {"T20": 4, "ODI": 4, "TEST": 5}
NOT_OUT = ("retired not out (hurt)", "retired not out", "retired hurt", "not out")
NOT_BOWLERS = (*NOT_OUT, "run out", "retired out", "obstructing the field", "timed out")


# -- small sums --------------------------------------------------------------------------------------

def band(values: Sequence[float]) -> Optional[Dict[str, int]]:
    """The middle half (lo to hi), the middle eight in ten (p10 to p90) and the middle one."""
    if len(values) < 2:
        return None
    q = quantiles(values, n=20, method="inclusive")
    return {"lo": round(q[4]), "mid": round(median(values)), "hi": round(q[14]), "p10": round(q[1]), "p90": round(q[17]),
            "n": len(values)}


def wilson(won: int, n: int) -> Tuple[int, int]:
    """The 95% range of a share, in per cent."""
    p, z = won / n, 1.96
    d = 1 + z * z / n
    half = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    centre = (p + z * z / 2 / n) / d
    return round(100 * (centre - half)), round(100 * (centre + half))


def seasons(games: Sequence[Dict[str, Any]], league: bool) -> Dict[str, str]:
    """{match: season}. Internationals by year; a league's season ends with SEASON_GAP days off ("2026", "2026–27")."""
    if not league:
        return {g["id"]: str(g["date"].year) for g in games}
    out, run, last = {}, [], None

    def close():
        if run:
            a, b = run[0]["date"].year, run[-1]["date"].year
            # A summer league still in its first half is named for both its years.
            both = a != b or (run[0]["date"].month >= 10)
            name = f"{a}–{str(a + 1)[2:]}" if both else str(a)
            out.update({g["id"]: name for g in run})
    for g in sorted(games, key=lambda g: g["date"]):
        if last and (g["date"] - last).days > SEASON_GAP:
            close()
            run = []
        run.append(g)
        last = g["date"]
    close()
    return out


def latest_level(totals: Dict[str, List[int]]) -> Tuple[Optional[str], Optional[float]]:
    """The latest season and its average first innings, with the one before while the latest is young."""
    names = sorted(totals)
    if not names:
        return None, None
    now = list(totals[names[-1]])
    if len(now) < MIN_SEASON and len(names) > 1:
        now += totals[names[-2]]
    return names[-1], mean(now)


def stronger(fmt: str, league: bool, ratings: Sequence[Optional[float]], phases: Sequence[Dict[str, Any]]) -> Optional[int]:
    """-2 (the first side, clearly) to 2 (the second), 0 level; None when we can't say. See the rules above."""
    if len(ratings) != 2 or None in ratings:
        return None
    gap = ratings[0] - ratings[1]
    side = -1 if gap > 0 else 1
    if league:
        ahead = sum((r["a"] > r["b"]) == (gap > 0) for r in phases if r["a"] != r["b"])
        return side if abs(gap) >= 100 and ahead >= 4 else 0
    return 0 if abs(gap) < 50 else side * (1 if abs(gap) < 150 else 2)


# -- the matches -------------------------------------------------------------------------------------

def _rows(db, sql: str, **p) -> List[Dict[str, Any]]:
    return [dict(r) for r in db.execute(text(sql), p).mappings()]


#: Short codes on links from the older preview.
NATIONS = {"AFG": "Afghanistan", "AUS": "Australia", "BAN": "Bangladesh", "BD": "Bangladesh", "ENG": "England", "IND": "India",
           "IRE": "Ireland", "NAM": "Namibia", "NED": "Netherlands", "NEP": "Nepal", "NZ": "New Zealand", "OMN": "Oman", "PAK": "Pakistan",
           "PNG": "Papua New Guinea", "SA": "South Africa", "SCO": "Scotland", "SL": "Sri Lanka", "WI": "West Indies", "ZIM": "Zimbabwe"}


def full_name(team: str) -> str:
    """'MI' -> 'Mumbai Indians', 'AUS' -> 'Australia'; a full name stays."""
    from services.teams import get_all_team_name_variations
    from models import teams_mapping
    from services.squad_view import TEAMS

    team = NATIONS.get(team.strip().upper(), team.strip())
    if team.upper() in TEAMS:
        return TEAMS[team.upper()]["name"]
    return get_all_team_name_variations(team)[0] if team in teams_mapping.values() else team


def _window(fmt: str, period: str, start: Optional[date], end: Optional[date]) -> Tuple[date, Optional[date]]:
    if start:
        return start, end
    return date(FIRST_YEAR[fmt] if period == "career" else date.today().year - YEARS_BACK[fmt], 1, 1), end


def _smaller(ctx) -> bool:
    """An international with a side outside the leading ones."""
    from models import INTERNATIONAL_TEAMS_RANKED

    return any(not set(names) & set(INTERNATIONAL_TEAMS_RANKED[:TOP_PAIR]) for names in ctx.team_names.values())


def _games(ctx, scope: str, league: bool, own: bool = False) -> List[Dict[str, Any]]:
    """Every match to set this one against: its competition's (or with scope 'all' any at the ground), in the window. own: only
    the two sides' matches."""
    from models import INTERNATIONAL_TEAMS_RANKED
    from services.competition_aliases import variants_for
    from services.competition_normalizer import international_competitions

    where, p = [], {"f": ctx.fmt, "s": ctx.start, "e": ctx.end, "v": ctx.venue_aliases}
    if scope == "all":
        where.append("venue = ANY(:v)")
    elif league:
        p["c"] = variants_for(ctx.fixture_competition) or [ctx.fixture_competition]
        where.append("competition = ANY(:c)")
    else:
        p["c"] = international_competitions(ctx.fmt)
        p["top"] = list({*INTERNATIONAL_TEAMS_RANKED[:TOP_SIDES[ctx.fmt]], *(n for v in ctx.team_names.values() for n in v)})
        if own:
            p["top"] = [n for v in ctx.team_names.values() for n in v]
        where.append(f"competition = ANY(:c) AND (team1 = ANY(:top) {'OR' if own else 'AND'} team2 = ANY(:top))")
    if ctx.day_or_night:
        p["dn"] = ctx.day_or_night
        where.append("day_or_night = :dn")
    return _rows(ctx.db, f"""SELECT id, date, venue, team1, team2, winner, competition, day_or_night,
               COALESCE(outcome::text, '') ~ '(D/L|DLS)' AS rain FROM matches
        WHERE format = :f AND gender = 'male' AND date >= :s AND (CAST(:e AS date) IS NULL OR date <= :e)
          AND id !~ ' ' AND {' AND '.join(where)}""", **p)


def _innings(db, fmt: str, ids: Sequence[str]) -> Tuple[Dict[str, Dict[int, Dict[str, Any]]], List[Dict[str, Any]]]:
    """({match: {innings: totals}}, one row per match, phase and kind of bowling). Super overs are left out."""
    cuts = PHASES[fmt]
    case = " ".join(f"WHEN over < {hi} THEN '{name}'" for name, _, hi in cuts[:-1])
    rows = _rows(db, f"""
        SELECT p_match AS m, inns, CASE {case} ELSE '{cuts[-1][0]}' END AS phase, bowl_kind AS kind, MIN(team_bat) AS bat,
               MIN(country) AS country, SUM(COALESCE(score, 0)) AS runs, MAX(COALESCE(NULLIF(max_balls, 0), {BALLS[fmt]})) AS most,
               COUNT(*) FILTER (WHERE COALESCE(wide, 0) = 0 AND COALESCE(noball, 0) = 0) AS balls,
               COUNT(*) FILTER (WHERE LOWER("out") = 'true' AND COALESCE(dismissal, '') <> ALL(:no)) AS wickets
        FROM delivery_details WHERE p_match = ANY(:ids) AND inns IN (1, 2) GROUP BY 1, 2, 3, 4""", ids=list(ids), no=list(NOT_OUT))
    inns: Dict[str, Dict[int, Dict[str, Any]]] = defaultdict(dict)
    for r in rows:
        i = inns[r["m"]].setdefault(int(r["inns"]), {"bat": r["bat"], "country": r["country"], "runs": 0, "balls": 0, "wickets": 0, "most": r["most"]})
        for k in ("runs", "balls", "wickets"):
            r[k] = int(r[k] or 0)
            i[k] += r[k]
    return inns, rows


def _complete(first: Dict[str, Any], fmt: str) -> bool:
    """A first innings that had all its overs (a few balls may be missing from the feed), or was bowled out."""
    return first["most"] >= BALLS[fmt] and (first["balls"] >= BALLS[fmt] - 6 or first["wickets"] >= 10)


def _chases(games: Iterable[Dict[str, Any]], inns) -> Optional[Dict[str, Any]]:
    done = [g for g in games if g["winner"] in (g["team1"], g["team2"])]
    if not done:
        return None
    won = sum(g["winner"] != inns[g["id"]][1]["bat"] for g in done)
    return {"won": won, "n": len(done), "range": wilson(won, len(done))}


def _rates(rows: List[Dict[str, Any]], fmt: str, here: set, season: Dict[str, str]) -> Dict[str, List[Dict[str, Any]]]:
    """Runs an over by phase, here and in the same seasons everywhere; and by pace and spin."""
    def add(pick):
        got = [r for r in rows if pick(r)]
        return sum(r["runs"] for r in got), sum(r["balls"] for r in got)
    share: Dict[str, int] = defaultdict(int)
    for m in here:
        share[season[m]] += 1
    phases, kinds = [], []
    for name, _, _ in PHASES[fmt]:
        runs, balls = add(lambda r: r["m"] in here and r["phase"] == name)
        if not balls:
            continue
        usual = n = 0.0
        for s, games in share.items():
            a, b = add(lambda r: r["phase"] == name and season[r["m"]] == s)
            if b:
                usual += games * 6 * a / b
                n += games
        now = 6 * runs / balls
        phases.append({"phase": name, "here": round(now, 2), "all": round(usual / n, 2), "diff": round(now - usual / n, 2)})
        s, p = (add(lambda r, k=k: r["m"] in here and r["phase"] == name and r["kind"] == k) for k in ("spin bowler", "pace bowler"))
        if s[1] >= 60 and p[1] >= 60:
            kinds.append({"phase": name, "spin_pct": round(100 * s[1] / (s[1] + p[1])), "spin_econ": round(6 * s[0] / s[1], 2),
                          "pace_econ": round(6 * p[0] / p[1], 2), "spin_balls": s[1], "pace_balls": p[1]})
    return {"phases": phases, "kinds": kinds if len(kinds) == len(PHASES[fmt]) else []}


def white_ball(ctx, scope: str, league: bool) -> Dict[str, Any]:
    fmt = ctx.fmt
    own = scope != "all" and not league and _smaller(ctx)
    games = _games(ctx, scope, league, own)
    inns, rows = _innings(ctx.db, fmt, [g["id"] for g in games])
    games = [g for g in games if 1 in inns.get(g["id"], {})]
    at_ground = [g for g in games if g["venue"] in ctx.venue_aliases]
    # Some grounds have changed name since the feed's: ours is the country most of its games carry.
    country = next((inns[g["id"]][1]["country"] for g in sorted(at_ground, key=lambda g: g["date"], reverse=True)), None) or _country(ctx)
    season = seasons(games, league)
    full = {g["id"] for g in games if not g["rain"] and _complete(inns[g["id"]][1], fmt)}
    whole = [g for g in games if g["id"] in full]
    first = lambda g: inns[g["id"]][1]["runs"]  # noqa: E731
    by_season: Dict[str, List[int]] = defaultdict(list)
    for g in whole:
        by_season[season[g["id"]]].append(first(g))
    latest, level = latest_level(by_season)
    moved = fmt == "T20" and scope != "all" and level is not None
    total = lambda g: first(g) + (level - mean(by_season[season[g["id"]]]) if moved else 0)  # noqa: E731

    ground = [g for g in whole if g["venue"] in ctx.venue_aliases]
    pool, where = at_ground, "here"
    if len(ground) < STAND_ALONE[fmt] and scope != "all":
        pool, where = games, "sides" if own else "all"
        if not league and country:
            near = [g for g in games if inns[g["id"]][1]["country"] == country]
            if sum(g["id"] in full for g in near) >= MIN_WIDE:
                pool, where = near, "country"
    out: Dict[str, Any] = {"where": where, "country": country, "games": len([g for g in pool if g["winner"]]), "here": len(at_ground)}
    picked = [g for g in pool if g["id"] in full]
    out["totals"] = band([total(g) for g in picked]) if len(picked) >= (MIN_WIDE if own else 5) else None
    out["short"] = len(pool) - len(picked)
    out["scoring"] = latest if moved else None
    usual = band([total(g) for g in whole])
    out["usual"] = {"mid": usual["mid"], "chases": _chases(games, inns)} if usual and not own and scope != "all" and where != "all" else None
    out["dots"] = sorted(round(total(g)) for g in ground) if where != "here" else []
    out["chases"] = _chases(pool, inns)
    names = sorted({season[g["id"]] for g in pool})[-2:]
    out["points"] = [{"total": first(g), "won": g["winner"] == inns[g["id"]][1]["bat"], "match_id": g["id"], "year": season[g["id"]],
                      "recent": season[g["id"]] in names} for g in sorted(picked, key=lambda g: g["date"]) if g["winner"]][-POINTS:]
    out.update(_rates(rows, fmt, {g["id"] for g in pool}, season) if pool else {"phases": [], "kinds": []})
    if where in ("all", "sides") or own or scope == "all":
        out["phases"] = []  # nothing wider to set them against
    known = [g["day_or_night"] for g in at_ground if g["day_or_night"]]
    out["by_light"] = bool(ctx.day_or_night) or (len(known) >= 0.8 * max(1, len(at_ground)) and len(set(known)) > 1)
    return out


def _country(ctx) -> Optional[str]:
    return ctx.db.execute(text("SELECT country FROM delivery_details WHERE ground = ANY(:v) AND country IS NOT NULL LIMIT 1"),
                          {"v": ctx.venue_aliases}).scalar()


# -- Tests -------------------------------------------------------------------------------------------

def _record(games: Sequence[Dict[str, Any]], names: Sequence[str]) -> Dict[str, int]:
    mine = [g for g in games if g["team1"] in names or g["team2"] in names]
    won, drew = sum(g["winner"] in names for g in mine), sum(not g["winner"] for g in mine)
    return {"won": won, "drew": drew, "lost": len(mine) - won - drew, "n": len(mine)}


def days(book: Sequence[Dict[str, Any]], games: Dict[str, Any], ground: set, there: set) -> List[Dict[str, Any]]:
    """What each day of a Test is usually like: runs, wickets, spin's share of them, and how many Tests ended on it. Each day has
    its own sample: this ground when STAND_ALONE Tests here reached it, else the country, else everywhere.
    book: services/test_days.day_book; games: {match: winner} for the finished Tests in the window."""
    rows = [r for r in book if r["match"] in games]
    last: Dict[str, int] = {}
    for r in rows:
        last[r["match"]] = max(last.get(r["match"], 0), r["day"])
    out = []
    for day in range(1, 6):
        reached = [r for r in rows if r["day"] == day]
        picks = (("here", [r for r in reached if r["match"] in ground]), ("country", [r for r in reached if r["match"] in there]), ("all", reached))
        where, got = next(((w, p) for w, p in picks if len(p) >= STAND_ALONE["TEST"]), (None, []))
        if not where:
            continue
        spin = lambda part: round(100 * sum(r["spin"] for r in part) / max(1, sum(r["spin"] + r["pace"] for r in part)))  # noqa: E731
        ended = [r for r in got if last[r["match"]] == day]
        out.append({"day": day, "where": where, "n": len(got), "runs": band([r["runs"] for r in got]), "wickets": band([r["wickets"] for r in got]),
                    **({"each": [[int(r["runs"]), int(r["wickets"])] for r in got]} if len(got) < FEW_TESTS else {}), "spin": spin(got), "won": sum(bool(games[r["match"]]) for r in ended), "drawn": sum(not games[r["match"]] for r in ended),
                    "usual": {"runs": round(median([r["runs"] for r in reached])), "wickets": round(median([r["wickets"] for r in reached])),
                              "spin": spin(reached)} if where != "all" else None})
    return out


def red_ball(ctx) -> Dict[str, Any]:
    from services.preview_cards.red_ball import country as country_of

    country, names = country_of(ctx), ctx.team_names
    games = _rows(ctx.db, """SELECT id, date, venue, city, team1, team2, winner FROM matches
        WHERE date >= :s AND (CAST(:e AS date) IS NULL OR date <= :e) AND id !~ ' '
          AND (winner IS NOT NULL OR outcome->>'result' IS NOT NULL)""", s=ctx.start, e=ctx.end)
    there = [g for g in games if g["city"] == country]
    ground = [g for g in there if g["venue"] in ctx.venue_aliases]
    where, pool = ("here", ground) if len(ground) >= STAND_ALONE["TEST"] else ("country", there)
    if len(pool) < STAND_ALONE["TEST"]:
        where, pool = "all", games
    rows = _rows(ctx.db, """
        SELECT p_match AS m, inns, MIN(team_bat) AS bat, GREATEST(SUM(COALESCE(score, 0)), MAX(COALESCE(inns_runs, 0))) AS runs,
               COUNT(*) FILTER (WHERE LOWER("out") = 'true' AND bowl_kind = 'spin bowler') AS spin,
               COUNT(*) FILTER (WHERE LOWER("out") = 'true' AND bowl_kind = 'pace bowler') AS pace
        FROM delivery_details WHERE p_match = ANY(:ids) GROUP BY 1, 2""", ids=[g["id"] for g in games])

    def spin(ids: set) -> Optional[int]:
        s, p = (sum(r[k] for r in rows if r["m"] in ids) for k in ("spin", "pace"))
        return round(100 * s / (s + p)) if s + p >= 30 else None
    of = lambda part: {g["id"] for g in part}  # noqa: E731
    innings = []
    for i in range(1, 5):
        b = band([int(r["runs"]) for r in rows if r["m"] in of(pool) and int(r["inns"]) == i])
        if b and b["n"] >= 5:
            dots = [int(r["runs"]) for r in rows if r["m"] in of(ground) and int(r["inns"]) == i] if where != "here" else []
            innings.append({"innings": i, **b, "here": dots})
    host = next((label for label, n in names.items() if country in n), None)
    out: Dict[str, Any] = {
        "where": where, "country": country, "games": len(pool), "here": len(ground), "host": host,
        "spin": {"share": spin(of(pool)), "all": spin(of(games))} if where != "all" else {"share": spin(of(games)), "all": None},
        "drawn": sum(not g["winner"] for g in pool), "innings": innings,
        "records": {label: _record(there, n) for label, n in names.items()}, "there": len(there)}
    try:
        from services.test_days import day_book

        out["days"] = days(day_book(ctx.db), {g["id"]: g["winner"] for g in games}, of(ground), of(there))
    except Exception as exc:  # the rest of the page stands without it
        logger.warning("preview page: day book failed: %r", exc)
        ctx.db.rollback()
        out["days"] = []
    if host:
        home = _rows(ctx.db, """SELECT team1, team2, winner FROM matches WHERE city = :c AND (team1 = ANY(:n) OR team2 = ANY(:n))
            AND (CAST(:e AS date) IS NULL OR date <= :e) AND id !~ ' ' AND (winner IS NOT NULL OR outcome->>'result' IS NOT NULL)
            ORDER BY date DESC LIMIT 10""", c=country, n=names[host], e=ctx.end)
        out["last_ten"] = _record(home, names[host]) if len(home) == 10 else None
    # Runs off the bat for each wicket a bowler took, in this country only: who plays its bowling better.
    kind = {(r["bat"], r["kind"]): r for r in _rows(ctx.db, """
        SELECT team_bat AS bat, bowl_kind AS kind, SUM(COALESCE(batruns, 0)) AS runs,
               COUNT(*) FILTER (WHERE LOWER("out") = 'true' AND COALESCE(dismissal, '') <> ALL(:no)) AS outs
        FROM delivery_details WHERE p_match = ANY(:ids) AND team_bat = ANY(:t) AND bowl_kind IN ('pace bowler', 'spin bowler')
        GROUP BY 1, 2""", ids=list(of(there)), t=[n for v in names.values() for n in v], no=list(NOT_BOWLERS))}

    def average(label: str, k: str) -> Optional[Dict[str, Any]]:
        got = [kind[(n, k)] for n in names[label] if (n, k) in kind]
        outs = sum(r["outs"] for r in got)
        return {"value": round(sum(int(r["runs"]) for r in got) / outs, 1), "outs": outs} if outs >= 20 else None
    batting = [{"kind": k, "a": average(ctx.t1, f"{k} bowler"), "b": average(ctx.t2, f"{k} bowler")} for k in ("spin", "pace")]
    out["batting"] = [{"kind": r["kind"], "a": r["a"]["value"], "b": r["b"]["value"]} for r in batting if r["a"] and r["b"]]
    out["players"] = _here_players(ctx)
    return out


def _here_players(ctx) -> Dict[str, List[Dict[str, Any]]]:
    """Averages in the country for both sides' recent players: 10+ times out, 10+ wickets."""
    from services.preview_cards.red_ball import batters_here, bowlers_here

    out = {}
    for key, make, floor in (("bat", batters_here, "out "), ("bowl", bowlers_here, "")):
        card = make(ctx)
        rows = []
        for r in (card.payload["rows"] if card else []):
            n = int((r["detail"].split("out ")[1] if floor else r["detail"].split(" ")[0]).replace(",", ""))
            if n >= 10:
                rows.append({"name": r["name"], "side": r["team"], "value": r["value"], "detail": r["detail"]})
        out[key] = rows
    return out


# -- the two sides -----------------------------------------------------------------------------------

def _phase_gaps(ctx) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    from services.preview_cards.teams import where_won

    try:
        card = where_won(ctx)
    except Exception as exc:  # a side with no games in the competition
        logger.warning("preview page: phases failed: %r", exc)
        ctx.db.rollback()
        return [], None
    if not card:
        return [], None
    return ([{"group": "bat" if r["group"] == "Batting" else "bowl", "phase": r["phase"], "a": r["team1"], "b": r["team2"]}
             for r in card.payload["rows"]], card.sample.split(" · ")[-1])


def meetings(ctx, country: Optional[str]) -> Optional[Dict[str, Any]]:
    """The last few meetings in the window, latest first. Tests: in this country when they have met there twice."""
    from services.match_browse import chances
    from services.preview_cards.copy import has_primer

    a, b = ctx.team_names[ctx.t1], ctx.team_names[ctx.t2]
    games = _rows(ctx.db, """SELECT id, date, venue, city, winner, outcome FROM matches
        WHERE ((team1 = ANY(:a) AND team2 = ANY(:b)) OR (team1 = ANY(:b) AND team2 = ANY(:a))) AND format = :f AND gender = 'male'
          AND date >= :s AND (CAST(:e AS date) IS NULL OR date <= :e) AND id !~ ' '
          AND (winner IS NOT NULL OR outcome->>'result' IS NOT NULL) ORDER BY date DESC, id DESC""",
                  a=a, b=b, f=ctx.fmt, s=ctx.start, e=ctx.end)
    there = [g for g in games if g["city"] == country] if ctx.fmt == "TEST" and country else []
    only = len(there) >= 2
    pick = (there if only else games)
    if not pick:
        return None
    shown = 4 if ctx.fmt == "TEST" else MEETINGS
    last = pick[:shown + 3]  # a washout has no second innings to show
    ids = [g["id"] for g in last]
    inns: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in _rows(ctx.db, """SELECT p_match AS m, inns, MIN(team_bat) AS bat, GREATEST(SUM(COALESCE(score, 0)), MAX(COALESCE(inns_runs, 0))) AS runs,
            COUNT(*) FILTER (WHERE LOWER("out") = 'true' AND COALESCE(dismissal, '') <> ALL(:no)) AS wickets
            FROM delivery_details WHERE p_match = ANY(:ids) AND inns <= :k GROUP BY 1, 2 ORDER BY 1, 2""",
                   ids=ids, no=list(NOT_OUT), k=4 if ctx.fmt == "TEST" else 2):
        inns[r["m"]].append(r)
    lines = {}
    if has_primer(ctx.fmt, "male"):
        try:
            lines = chances(ctx.db, {g["id"]: next((i["bat"] for i in inns[g["id"]] if ctx.side_of(i["bat"]) == ctx.side_of(g["winner"])), g["winner"])
                                     for g in last if g["winner"]})
        except Exception as exc:
            logger.warning("preview page: chances failed: %r", exc)
            ctx.db.rollback()
    out = []
    for g in last:
        declared = (g["outcome"] or {}).get("declared") if isinstance(g["outcome"], dict) else None
        rows, scores = inns[g["id"]], []
        for k, r in enumerate(rows):
            # A Test innings that ended eight or nine down, neither declared nor cut off by the end, was all out with men missing.
            ended = k < len(rows) - 1 or (g["winner"] and ctx.side_of(r["bat"]) != ctx.side_of(g["winner"]))
            all_out = r["wickets"] >= 10 or (ctx.fmt == "TEST" and declared is not None and r["wickets"] >= 8 and ended and (k + 1) not in declared)
            closed = "d" if ctx.fmt == "TEST" and declared and (k + 1) in declared and not all_out else ""
            scores.append({"side": ctx.side_of(r["bat"]), "score": f"{int(r['runs'])}{'' if all_out else '/' + str(r['wickets'])}{closed}"})
        cut = ctx.fmt != "TEST" and len(rows) == 2 and ctx.side_of(g["winner"]) == ctx.side_of(rows[1]["bat"]) and rows[1]["runs"] < rows[0]["runs"]
        if len(rows) >= 2 and len(out) < shown:
            out.append({"id": g["id"], "date": g["date"].isoformat(), "venue": g["venue"], "winner": ctx.side_of(g["winner"]),
                        "innings": scores, "cut": cut, "chance": lines.get(g["id"])})
    return {"n": len(pick), "country": country if only else None, "last": out} if out else None


def _twelfth(ctx, match_id: str, names: Sequence[str], players: List[str]) -> Optional[Tuple[str, str]]:
    """(hurt, replacement) when a side used twelve because a man retired hurt: whoever batted after him and didn't bowl."""
    rows = _rows(ctx.db, """SELECT bat, MIN(ball_id) AS start, BOOL_OR(COALESCE(dismissal, '') = ANY(:hurt)) AS hurt FROM delivery_details
        WHERE p_match = :m AND team_bat = ANY(:n) GROUP BY 1""", m=match_id, n=list(names), hurt=list(NOT_OUT[:3]))
    hurt = [r for r in rows if r["hurt"]]
    if len(hurt) != 1:
        return None
    bowled = set(ctx.db.execute(text("SELECT DISTINCT bowl FROM delivery_details WHERE p_match = :m AND team_bowl = ANY(:n)"),
                                {"m": match_id, "n": list(names)}).scalars())
    after = [r["bat"] for r in rows if float(r["start"]) > float(hurt[0]["start"]) and r["bat"] not in bowled and r["bat"] in players]
    return (hurt[0]["bat"], after[0]) if len(after) == 1 else None


def _places(ctx, names: Sequence[str], players: Sequence[str]) -> Dict[str, float]:
    """Each player's usual place in the order for this side over the last eighteen months or so."""
    since = date((ctx.end or date.today()).year - 1, 1, 1)
    return {r["striker"]: float(r["place"]) for r in _rows(ctx.db, """
        SELECT striker, AVG(batting_position) AS place FROM batting_stats b JOIN matches m ON m.id = b.match_id
        WHERE m.format = :f AND m.date >= :s AND b.batting_team = ANY(:n) AND striker = ANY(:p) AND batting_position IS NOT NULL
        GROUP BY 1""", f=ctx.fmt, s=since, n=list(names), p=list(players))}


def likely(ctx) -> Dict[str, Any]:
    """Who each side may pick. IPL: this season's squad, most used first (last season's XI is out of date after an auction).
    Elsewhere the latest XI. {kind: 'squad'|'xi', sides: {label: {date?, players: [{name, or?}]}}}, and everyone in `all`."""
    from services.competition_aliases import variants_for

    if ctx.fixture_competition == "IPL":
        from services.ipl_squads import squad
        from services.squad_view import code_for

        codes = {label: code_for(names[-1]) or next((code_for(n) for n in names if code_for(n)), None) for label, names in ctx.team_names.items()}
        if all(codes.values()):
            sides, everyone = {}, {}
            since = date((ctx.end or date.today()).year - 1, 1, 1)
            for label, code in codes.items():
                men = [v.get("name") or n for n, v in squad(ctx.db, code).items()]
                used = _rows(ctx.db, """SELECT who, COUNT(DISTINCT m) AS games, AVG(place) AS place FROM (
                        SELECT striker AS who, match_id AS m, batting_position AS place FROM batting_stats WHERE striker = ANY(:p)
                        UNION ALL SELECT bowler, match_id, NULL FROM bowling_stats WHERE bowler = ANY(:p)) u
                    JOIN matches ON matches.id = u.m WHERE matches.date >= :s AND matches.competition = ANY(:c) AND matches.format = 'T20'
                    GROUP BY 1 ORDER BY 2 DESC, 1""", p=men, s=since, c=variants_for("IPL"))
                top = sorted(used[:12], key=lambda r: float(r["place"]) if r["place"] is not None else 12)
                sides[label] = {"players": [{"name": r["who"]} for r in top]}
                everyone[label] = [r["who"] for r in top]
            if all(len(v) >= 8 for v in everyone.values()):
                return {"kind": "squad", "sides": sides, "all": everyone}
    xis = ctx.last_xis
    if len(xis) < 2:
        return {"kind": None, "sides": {}, "all": {}}
    sides, everyone = {}, {}
    for label, x in xis.items():
        names, players, swap = ctx.team_names[label], list(x["players"]), None
        if len(players) > 11 and ctx.fixture_competition != "IPL":
            m = ctx.db.execute(text("""SELECT id FROM matches WHERE date = :d AND (team1 = ANY(:n) OR team2 = ANY(:n)) AND format = :f
                AND gender = 'male' ORDER BY id DESC LIMIT 1"""), {"d": x["date"], "n": names, "f": ctx.fmt}).scalar()
            swap = _twelfth(ctx, m, names, players)
        place = _places(ctx, names, players)
        latest = {n: i for i, n in enumerate(players)}
        players.sort(key=lambda n: place.get(n, 11 + latest[n] / 100))
        everyone[label] = players
        sides[label] = {"date": x["date"].isoformat(), "players": [
            {"name": n, **({"or": swap[1]} if swap and swap[0] == n else {})} for n in players if not (swap and n == swap[1])]}
    return {"kind": "xi", "sides": sides, "all": everyone}


def met(ctx, players: Dict[str, List[str]], batters: Optional[Dict[str, List[str]]] = None) -> List[Dict[str, Any]]:
    """How the two sides' players have done against each other: runs, balls and times out, no verdict. batters: only these bat
    (Tests: a bowler getting tailenders out isn't a contest)."""
    if len(players) < 2:
        return []
    out = []
    for bat, bowl in ((ctx.t1, ctx.t2), (ctx.t2, ctx.t1)):
        out += [{"bat": r["bat"], "bowl": r["bowl"], "side": bat, "runs": int(r["runs"]), "balls": int(r["balls"]), "outs": int(r["outs"])} for r in _rows(ctx.db, """
            SELECT bat, bowl, SUM(COALESCE(batruns, 0)) AS runs, SUM(COALESCE(ballfaced, 0)) AS balls,
                   COUNT(*) FILTER (WHERE LOWER("out") = 'true' AND COALESCE(dismissal, '') <> ALL(:no)) AS outs
            FROM delivery_details WHERE format = :f AND gender = 'male' AND year >= :y AND bat = ANY(:a) AND bowl = ANY(:b) AND inns <= 4
            GROUP BY 1, 2 HAVING SUM(COALESCE(ballfaced, 0)) >= :k""",
            f=ctx.fmt, y=MET_SINCE, a=list((batters or players).get(bat, [])), b=list(players[bowl]), k=MET_BALLS[ctx.fmt], no=list(NOT_BOWLERS))]
    if ctx.fmt == "TEST":  # a batter's trouble with a bowler is the story of a Test
        out = sorted((r for r in out if r["outs"] >= 3), key=lambda r: (-r["outs"], r["runs"]))
    else:
        out.sort(key=lambda r: (-r["balls"], r["bat"]))
    return out[:MET_SHOWN[ctx.fmt]]


# -- the page ----------------------------------------------------------------------------------------

def build_page(db, venue: str, team1: str, team2: str, fmt: str, period: str, start: Optional[date], end: Optional[date],
               scope: str, light: Optional[str]) -> Dict[str, Any]:
    from database import format_tables
    from services.competition_normalizer import international_competitions
    from services.player_identity import drop_obvious_sides
    from services.preview_cards import PreviewContext

    start, end = _window(fmt, period, start, end)
    with format_tables(db, fmt):  # Tests have tables of their own
        ctx = PreviewContext(db=db, venue=venue, team1=full_name(team1), team2=full_name(team2), fmt=fmt, start=start, end=end,
                             include_international=True, top_teams=20, day_or_night=light)
        test = fmt == "TEST"
        comp = "TEST" if test else ctx.fixture_competition
        league = bool(comp) and not test and comp not in international_competitions(fmt)
        page: Dict[str, Any] = {"venue": venue, "team1": ctx.t1, "team2": ctx.t2, "format": fmt, "league": comp if league else None,
                                "scope": scope, "light": light, "window": {"start_date": start.isoformat(), "end_date": end.isoformat() if end else None}}
        if test:
            page["ground"] = red_ball(ctx)
            page["sides"], page["stronger"] = None, None
            from services.preview_cards.red_ball import squad, top_order
            page["met"] = met(ctx, squad(ctx), top_order(ctx))
            page["likely"] = None
        else:
            page["ground"] = white_ball(ctx, scope if comp else "all", league)
            rows, seen = _phase_gaps(ctx)
            page["sides"] = {"rows": rows, "years": seen} if rows else None
            last = [(s[-1]["elo"] if s else None) for s in (ctx.elo_series.get(t) for t in (ctx.t1, ctx.t2))]
            page["stronger"] = stronger(fmt, league, last, rows)
            who = likely(ctx)
            page["met"] = met(ctx, who.pop("all"))
            page["likely"] = who if who["kind"] else None
        page["meetings"] = meetings(ctx, page["ground"].get("country"))
        return drop_obvious_sides(page, [ctx.t1, ctx.t2])


def page_key(venue, team1, team2, fmt, period, start, end, scope, light) -> Dict[str, Any]:
    # The viewer's "today" and the nightly warm-up's must share a page, so an open end stays open.
    return {"kind": "preview_page", "v": PAGE_VERSION, "venue": venue, "team1": full_name(team1), "team2": full_name(team2), "fmt": fmt,
            "period": "custom" if start else period, "start": start, "end": end, "scope": scope, "light": light, "year": date.today().year}


def get_page(db, venue: str, team1: str, team2: str, fmt: str = "T20", period: str = "recent", start: Optional[date] = None,
             end: Optional[date] = None, scope: str = "comp", light: Optional[str] = None, wait: bool = False) -> Dict[str, Any]:
    """The cached page, or PageBuilding while it's built in the background (services/page_builds.py)."""
    from services.page_builds import get_or_build

    return get_or_build(db, page_key(venue, team1, team2, fmt, period, start, end, scope, light),
                        lambda d: build_page(d, venue, team1, team2, fmt, period, start, end, scope, light), wait=wait, patience=6)
