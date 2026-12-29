"""
Browse every scorecard: one paginated, newest-first list across all competitions, filtered by competition, team,
opponent, year, a calendar day ("on this day": the same month and day in every year) or a date range. The
/scorecards page reads it (src/components/pages/ScorecardList.jsx).

    browse(db, competition="all", team=None, opponent=None, year=None, month_day=None, date_from=None, date_to=None,
           sort="latest", limit=24, offset=0)  ->  {matches, total, offset, next_offset, has_more}

Each match is services/recent_matches._format_match's shape plus `top`: the match's biggest Impact, batting or bowling,
counted as the scorecard counts it (no wides for a batter; a bowler's Impact is the runs he saved, his wides included),
and `chance`: the winner's chance of winning, ball by ball, and its lowest point. sort="comebacks" puts the wins from the
worst position first (men's T20s since 2015, where there is a win model).
Matches before 2015 have no Impact, so `top` is None for them. Scope is the landing card's: internationals between
INTERNATIONAL_TEAMS_RANKED, and every league.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from models import INTERNATIONAL_TEAMS_RANKED
from services.recent_matches import (COMPETITION_CANONICAL_SQL, INTERNATIONAL_BUCKETS, INTERNATIONAL_LABEL_SQL,
                                     IPL_COMPETITIONS, _base_scope_clauses, _bounded_int,
                                     _competition_values_for_key, _format_match, _parse_iso_date,
                                     _score_summaries_for_rows, _team_candidates)

MAX_LIMIT = 48
MONTH_DAY = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


def _team_clause(name: str, value: Optional[str], params: Dict[str, Any]) -> Optional[str]:
    candidates = [c.lower() for c in _team_candidates(value)]
    if not candidates:
        return None
    params[name] = candidates
    return f"(LOWER(m.team1) = ANY(:{name}) OR LOWER(m.team2) = ANY(:{name}))"


def _where(competition: str, team: Optional[str], opponent: Optional[str], year: Optional[int],
           month_day: Optional[str], date_from: Optional[str], date_to: Optional[str]) -> tuple[str, Dict[str, Any]]:
    params: Dict[str, Any] = {"international_teams": INTERNATIONAL_TEAMS_RANKED}
    clauses = [f"({_base_scope_clauses()})"]
    comp = (competition or "all").strip()
    bucket = next((b for b in INTERNATIONAL_BUCKETS if b.upper() == comp.upper()), None)
    if bucket:
        clauses.append("m.match_type = 'international' AND UPPER(COALESCE(m.format, 'T20')) = :intl_format")
        params["intl_format"] = {"T20I": "T20", "ODI": "ODI", "Test": "TEST"}[bucket]
    elif comp.lower() == "main":  # what the list opens on: internationals and the leagues of the Teams page
        from services.team_table import LEAGUES

        clauses.append("(m.match_type = 'international' OR m.competition = ANY(:competition_values))")
        params["competition_values"] = sorted({v for league in LEAGUES for v in _competition_values_for_key(league)})
    elif comp.lower() != "all":
        clauses.append("m.match_type = 'league' AND m.competition = ANY(:competition_values)")
        params["competition_values"] = _competition_values_for_key(comp)
    for name, value in (("team_candidates", team), ("opponent_candidates", opponent)):
        clause = _team_clause(name, value, params)
        if clause:
            clauses.append(clause)
    if year:
        clauses.append("m.date >= :year_start AND m.date < :year_end")
        params["year_start"], params["year_end"] = date(int(year), 1, 1), date(int(year) + 1, 1, 1)
    if month_day and MONTH_DAY.match(month_day):
        clauses.append("to_char(m.date, 'MM-DD') = :month_day")
        params["month_day"] = month_day
    parsed_from, parsed_to = _parse_iso_date(date_from), _parse_iso_date(date_to)
    if parsed_from:
        clauses.append("m.date >= :date_from")
        params["date_from"] = parsed_from
    if parsed_to:
        clauses.append("m.date <= :date_to")
        params["date_to"] = parsed_to
    return " AND ".join(clauses), params


def top_impact(db: Session, match_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Each match's biggest Impact (batting or bowling), as the scorecard counts it."""
    if not match_ids:
        return {}
    rows = db.execute(text("""
        WITH balls AS (
            SELECT dd.p_match, dd.bat, dd.bowl, dd.team_bat, dd.team_bowl, bm.impact, COALESCE(dd.wide, 0) AS wide
            FROM delivery_details dd JOIN ball_metrics bm ON bm.delivery_id = dd.id
            WHERE dd.p_match = ANY(:ids)
        ),
        people AS (
            SELECT p_match, bat AS name, MIN(team_bat) AS team, 'bat' AS role, SUM(impact) AS impact
            FROM balls WHERE bat IS NOT NULL AND wide = 0 GROUP BY p_match, bat
            UNION ALL
            SELECT p_match, bowl AS name, MIN(team_bowl) AS team, 'bowl' AS role, -SUM(impact) AS impact
            FROM balls WHERE bowl IS NOT NULL GROUP BY p_match, bowl
        )
        SELECT DISTINCT ON (p.p_match) p.p_match, COALESCE(pa.canonical_name, p.name) AS name, p.team, p.role, p.impact
        FROM people p LEFT JOIN player_alias_map pa ON LOWER(p.name) = pa.name_key
        WHERE p.impact IS NOT NULL
        ORDER BY p.p_match, p.impact DESC
    """), {"ids": [str(i) for i in match_ids]}).mappings().all()
    return {str(r["p_match"]): {"name": r["name"], "team": r["team"], "role": r["role"],
                                "impact": round(float(r["impact"]), 1)} for r in rows}


POINTS = 40          # a line is drawn with at most this many
COMEBACKS = 240      # how deep the list of comebacks goes


def chances(db: Session, winners: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
    """{match: {points, low, innings, over}}: the winner's chance after each ball, and when it was lowest."""
    if not winners:
        return {}
    rows = db.execute(text("""
        SELECT dd.p_match, dd.inns, dd.over, dd.team_bat, bm.wp_after AS wp,
               dd.inns = 2 AND COALESCE(dd.max_balls::text, '') NOT IN ('', '0', '120') AS cut
        FROM delivery_details dd JOIN ball_metrics bm ON bm.delivery_id = dd.id
        WHERE dd.p_match = ANY(:ids) AND dd.inns IN (1, 2) AND bm.wp_after IS NOT NULL
        ORDER BY dd.p_match, dd.inns, dd.over, dd.ball, dd.id
    """), {"ids": list(winners)}).all()
    games: Dict[str, List[Any]] = {}
    for r in rows:
        games.setdefault(str(r.p_match), []).append(r)
    out = {}
    for match, balls in games.items():
        if winners[match] not in {b.team_bat for b in balls}:
            continue
        line = [float(b.wp) if b.team_bat == winners[match] else 1 - float(b.wp) for b in balls]
        chase = [i for i, b in enumerate(balls[:-1]) if b.inns == 2]  # the way back, so not the first innings or the last ball
        # No line for a shortened chase (the model takes it to be 20 overs) or where the winning ball is missing from the feed.
        if not chase or line[-1] < 0.5 or any(b.cut for b in balls):
            continue
        at = min(chase, key=line.__getitem__)
        step = max(1, len(line) / (POINTS - 1))
        picks = sorted({min(len(line) - 1, round(i * step)) for i in range(POINTS)} | {at, len(line) - 1})
        out[match] = {"points": [[round(i / max(1, len(line) - 1), 3), round(line[i], 3)] for i in picks], "low": round(line[at], 4),
                      "low_at": round(at / max(1, len(line) - 1), 3), "innings": balls[at].inns, "over": int(balls[at].over) + 1}
    return out


def _comebacks(db: Session, where: str, params: Dict[str, Any]) -> List[str]:
    """The matches in scope won from the worst position, worst first."""
    rows = db.execute(text(f"""
        WITH scope AS MATERIALIZED (SELECT m.id, m.winner FROM every_match m
                       WHERE {where} AND m.format = 'T20' AND m.date >= '2015-01-01' AND m.winner IS NOT NULL)
        , chase AS (
            SELECT s.id, CASE WHEN dd.team_bat = s.winner THEN bm.wp_after ELSE 1 - bm.wp_after END AS wp,
                   ROW_NUMBER() OVER (PARTITION BY s.id ORDER BY dd.over DESC, dd.ball DESC, dd.id DESC) AS from_end,
                   s.winner IN (dd.team_bat, dd.team_bowl) AS ours, COALESCE(dd.max_balls::text, '') NOT IN ('', '0', '120') AS cut
            FROM scope s JOIN delivery_details dd ON dd.p_match = s.id AND dd.inns = 2 JOIN ball_metrics bm ON bm.delivery_id = dd.id
            WHERE bm.wp_after IS NOT NULL
        ), games AS (
            SELECT id, MIN(wp) FILTER (WHERE from_end > 1) AS low, COUNT(*) FILTER (WHERE wp < 0.5) AS behind FROM chase GROUP BY id
            -- The win model takes a chase to be 20 overs, so not a shortened one; and a win the line never reaches is a gap in the feed.
            HAVING BOOL_AND(ours) AND NOT BOOL_OR(cut) AND MIN(wp) FILTER (WHERE from_end > 1) < 0.25 AND MAX(wp) FILTER (WHERE from_end = 1) >= 0.5
        )
        -- Under 1% the model can't tell one lost cause from another: those go by how long they were behind.
        SELECT id FROM games ORDER BY GREATEST(low, 0.01), behind DESC, id LIMIT :deep
    """), {**params, "deep": COMEBACKS}).all()
    return [str(r.id) for r in rows]


def browse(db: Session, competition: str = "all", team: Optional[str] = None, opponent: Optional[str] = None,
           year: Optional[int] = None, month_day: Optional[str] = None, date_from: Optional[str] = None,
           date_to: Optional[str] = None, limit: int = 24, offset: int = 0, sort: str = "latest") -> Dict[str, Any]:
    limit = _bounded_int(limit, minimum=1, maximum=MAX_LIMIT)
    offset = max(0, int(offset or 0))
    where, params = _where(competition, team, opponent, year, month_day, date_from, date_to)
    order, page = "m.date DESC NULLS LAST, m.id DESC", {"limit": limit, "offset": offset}
    if sort == "comebacks":
        from services.query_cache import cached_run

        key = {"kind": "comebacks", "v": 3, **{k: v for k, v in params.items() if k != "international_teams"}}
        ids = cached_run(db, key, lambda: {"ids": _comebacks(db, where, params)})["ids"]
        total = len(ids)
        where, params = "m.id = ANY(:ids)", {"ids": ids[offset:offset + limit]}
        order, page = "ARRAY_POSITION(CAST(:ids AS varchar[]), m.id)", {"limit": limit, "offset": 0}
    else:
        total = db.execute(text(f"SELECT COUNT(*) FROM every_match m WHERE {where}"), params).scalar() or 0
    rows = db.execute(text(f"""
        SELECT m.id, m.date, m.venue, m.team1, m.team2, m.winner, m.outcome, m.match_type, m.format,
               CASE WHEN m.match_type = 'international' THEN {INTERNATIONAL_LABEL_SQL}
                    WHEN m.competition = ANY(:ipl_competitions) THEN 'IPL'
                    ELSE {COMPETITION_CANONICAL_SQL} END AS competition
        FROM every_match m
        WHERE {where}
        ORDER BY {order}
        LIMIT :limit OFFSET :offset
    """), {**params, "ipl_competitions": list(IPL_COMPETITIONS), **page}).fetchall()
    scores = _score_summaries_for_rows(db, rows)
    tops = top_impact(db, [str(r.id) for r in rows])
    lines = chances(db, {str(r.id): r.winner for r in rows if r.winner and r.format == "T20"})
    matches = []
    for r in rows:
        m = _format_match(r, is_t20i=r.match_type == "international", score_summary=scores.get(r.id))
        m["top"] = tops.get(str(r.id))
        m["format"] = r.format
        m["chance"] = lines.get(str(r.id))
        matches.append(m)
    next_offset = offset + len(matches)
    return {"matches": matches, "total": total, "offset": offset, "limit": limit, "has_more": next_offset < total,
            "next_offset": next_offset if next_offset < total else None}
