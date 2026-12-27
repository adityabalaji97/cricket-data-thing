"""
Match-context dimensions for the query builder: computed per ball, usable as group_by columns and
as `dimension_filters` ('name:op:value').

    bowler_over_number             that bowler's 1st, 2nd, 3rd... over in the innings
    bowler_entry_over              the over (0-indexed, like `over`) in which the bowler first bowled
    spell_number                   1, 2, ...: a new spell starts when two of the bowler's consecutive
                                   overs are not exactly two apart
    bowler_first_over_runs(_bucket) runs the bowler conceded in his first over of the innings
    prev_over_runs(_bucket)        runs (all of them, extras included) off the previous over of the
                                   innings -- bowled from the other end
    prev_over_raa(_bucket)         the previous over's RAA from the batting side (+ = the batters did
                                   better than average for the game state), men's T20 only
    next_over_runs(_bucket)        runs off the NEXT over of the innings -- a placebo: what happens
                                   after a ball cannot cause it, so any pattern here is confounding
    batter_balls_faced(_bucket)    innings length: balls the batter faced in that whole innings (wides excluded)
    batter_ball_number(_bucket)    the batter's Nth ball of the innings at that delivery (1, 2, ...; a wide keeps
                                   the count before it): "his first 10 balls" is batter_ball_number <= 10
    batter_innings_strike_rate(_bucket) the batter's strike rate over that whole innings
    impact_player_era              'pre-2023' / '2023+' by the season's start year (the IPL's Impact
                                   Player rule began in 2023; BBL 2022/23 counts as pre-2023)
    home_away                      'home' / 'away' / 'neutral' for the side being measured (NULL in a league without home games)
    in_sena                        'in SENA' / 'outside SENA': where the match was played (South Africa, England, New Zealand, Australia)
    against_sena                   'v SENA' / 'v others': the measured side's opponent
    season                         the year, or 'YYYY/YY' for leagues whose season straddles New Year

Each comes from a CTE over every ball of the matches the query touches (scope_matches), not just
the filtered balls: a bowler's over number or the previous over must count overs the filters drop.
Every dimension works on both tables: delivery_details (2015+ men's T20, ODIs from 2000) and the legacy
`deliveries` table (men's T20, 2005-2014) through build_legacy_ctes / legacy_dimensions, which use the same CTE
aliases so most expressions are shared. The exception is prev_over_raa(_bucket): RAA needs ball metrics, which
start in 2015, so it is NULL on legacy rows (and routing keeps it to delivery_details).

Bucket labels are ASCII so they survive URLs: '0-6', '7-9', '10+'.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from services.metrics import sql_defs


class DimensionFilterError(ValueError):
    pass


# Competitions whose season runs across New Year (canonical names): a January match belongs to
# the season that began the previous July or later, labelled 'YYYY/YY'.
CROSS_YEAR_COMPETITIONS = ("BBL", "Super Smash", "ILT20", "SA20", "BPL")

RUNS_BUCKETS = (("0-6", None, 6), ("7-9", 7, 9), ("10+", 10, None))
RAA_BUCKETS = (("below -2", None, -2), ("-2 to +2", -2, 2), ("above +2", 2, None))
BALL_NUMBER_BUCKETS = (("1-10", None, 10), ("11-20", 11, 20), ("21-30", 21, 30), ("31+", 31, None))
BALLS_FACED_BUCKETS = (("1-9", None, 9), ("10-19", 10, 19), ("20-29", 20, 29), ("30-39", 30, 39),
                       ("40-49", 40, 49), ("50+", 50, None))
STRIKE_RATE_BUCKETS = ("under 110", "110-129", "130-149", "150+")


def _strike_rate_bucket_sql(expr: str) -> str:
    return (f"(CASE WHEN {expr} IS NULL THEN NULL WHEN {expr} < 110 THEN 'under 110' "
            f"WHEN {expr} < 130 THEN '110-129' WHEN {expr} < 150 THEN '130-149' ELSE '150+' END)")


def _int_bucket_sql(expr: str, buckets: Sequence[Tuple[str, Optional[int], Optional[int]]]) -> str:
    whens = []
    for label, _lo, hi in buckets[:-1]:
        whens.append(f"WHEN {expr} <= {hi} THEN '{label}'")
    return f"(CASE WHEN {expr} IS NULL THEN NULL {' '.join(whens)} ELSE '{buckets[-1][0]}' END)"


def _float_bucket_sql(expr: str) -> str:
    # RAA is continuous: strictly below -2, strictly above +2, the rest in the middle.
    return (f"(CASE WHEN {expr} IS NULL THEN NULL WHEN {expr} < -2 THEN 'below -2' "
            f"WHEN {expr} > 2 THEN 'above +2' ELSE '-2 to +2' END)")


def season_start_sql(competition_expr: str, date_expr: str = "dd.match_date", year_expr: str = "dd.year") -> str:
    """The calendar year a match's season began in (a January BBL match -> the previous year)."""
    comps = ", ".join(f"'{c}'" for c in CROSS_YEAR_COMPETITIONS)
    month = f"CAST(SUBSTRING({date_expr} FROM 6 FOR 2) AS integer)"
    return (f"(CASE WHEN {competition_expr} IN ({comps}) AND {month} < 7 THEN {year_expr} - 1 "
            f"ELSE {year_expr} END)")


def season_sql(competition_expr: str, date_expr: str = "dd.match_date", year_expr: str = "dd.year") -> str:
    """'2024' for most leagues; '2024/25' for a cross-year league's season (match_date is ISO text)."""
    comps = ", ".join(f"'{c}'" for c in CROSS_YEAR_COMPETITIONS)
    start = season_start_sql(competition_expr, date_expr, year_expr)
    return (f"(CASE WHEN {competition_expr} IN ({comps}) THEN "
            f"{start}::text || '/' || LPAD(((({start}) + 1) % 100)::text, 2, '0') "
            f"ELSE {year_expr}::text END)")


def era_sql(competition_expr: str, date_expr: str = "dd.match_date", year_expr: str = "dd.year") -> str:
    start = season_start_sql(competition_expr, date_expr, year_expr)
    return f"(CASE WHEN {start} >= 2023 THEN '2023+' ELSE 'pre-2023' END)"


@dataclass(frozen=True)
class Dimension:
    expr: str                     # group-by expression
    needs: Optional[str]          # CTE family: 'bowler_ctx' | 'prev_over' | 'batter_inns' | None
    numeric: bool                 # filter values are numbers
    filter_expr: Optional[str] = None  # filter on this instead of expr (e.g. unrounded RAA)
    order: Tuple[str, ...] = ()   # natural order of bucket labels


SENA = ("South Africa", "England", "New Zealand", "Australia")
HOME_AWAY = ("home", "away", "neutral")
IN_SENA = ("in SENA", "outside SENA")
AGAINST_SENA = ("v SENA", "v others")
#: Dimensions about the match and the two sides.
SIDE_DIMENSIONS = ("home_away", "in_sena", "against_sena")
#: Filters that describe the match, innings or over, not the ball: a run-out at the other end belongs to them too
#: (services/nonstriker_outs.py).
CONTEXT_FILTERS = (*SIDE_DIMENSIONS, "test_phase")

def measured_side(group_by: Optional[Sequence[str]], filters: Dict, metrics_perspective: Optional[str] = None) -> str:
    """'bat' | 'bowl' | 'teams': whose home it is. The batting side, unless the question is about bowlers (by bowler,
    or filtered to them with no batter named) or about one side whichever way round (a `teams` filter)."""
    cols = set(group_by or ())
    if "batter" in cols or filters.get("batters") or filters.get("players"):
        return "bat"
    if metrics_perspective == "bowling" or "bowler" in cols or filters.get("bowlers"):
        return "bowl"
    if metrics_perspective == "batting" or "batting_team" in cols or filters.get("batting_teams"):
        return "bat"
    if "bowling_team" in cols or filters.get("bowling_teams"):
        return "bowl"
    return "teams" if filters.get("teams") else "bat"


def _side_exprs(side: str, bat: str, bowl: str) -> Tuple[str, str]:
    """(the measured side, its opponent)."""
    if side == "teams":  # :teams is the teams filter's own parameter
        return (f"(CASE WHEN {bat} = ANY(:teams) THEN {bat} ELSE {bowl} END)",
                f"(CASE WHEN {bat} = ANY(:teams) THEN {bowl} ELSE {bat} END)")
    return (bowl, bat) if side == "bowl" else (bat, bowl)


#: Leagues played home and away. In the others (BPL, MLC, LPL, Syed Mushtaq Ali...) every game is at a shared ground.
HOME_LEAGUES = ("IPL", "BBL", "T20 Blast", "CPL", "PSL", "Super Smash", "Men's Hundred", "SA20", "ILT20")
#: Seasons moved to neutral grounds: a side that happened to play most of the games at one wasn't at home.
NEUTRAL_SEASONS = (("IPL", 2009), ("IPL", 2020), ("IPL", 2021), ("IPL", 2022), ("PSL", 2016), ("PSL", 2017), ("PSL", 2018),
                   ("PSL", 2019), ("PSL", 2021), ("PSL", 2022))


#: Sides renamed since: matches, delivery_details and the pre-2015 table don't always use the same one.
RENAMED = {"Royal Challengers Bangalore": "Royal Challengers Bengaluru", "Kings XI Punjab": "Punjab Kings",
           "Delhi Daredevils": "Delhi Capitals", "Rising Pune Supergiant": "Rising Pune Supergiants",
           "Barbados Tridents": "Barbados Royals", "St Lucia Zouks": "St Lucia Kings", "St Lucia Stars": "St Lucia Kings",
           "Trinidad & Tobago Red Steel": "Trinbago Knight Riders", "Birmingham Bears": "Warwickshire",
           "Sharjah Warriors": "Sharjah Warriorz"}


def _name_now(expr: str) -> str:
    return f"(CASE {expr} " + " ".join(f"WHEN '{old}' THEN '{new}'" for old, new in RENAMED.items()) + f" ELSE {expr} END)"


# Five counties' "County Ground"s (Chelmsford, Derby, Hove, Northampton, Taunton) are all stored as Bristol's; the city
# still tells them apart.
_GROUND = "(CASE WHEN m.venue = 'County Ground, Bristol' THEN m.venue || COALESCE(m.city, '') ELSE m.venue END)"


def home_side_join(match_id: str, competition: str) -> str:
    """LEFT JOIN hs(id, home, away): the league matches of HOME_LEAGUES, and whose home each is. A side is at home on a
    ground where it plays most of the games, two or more, over that season and the last (a season's first weeks have too
    few of their own); `home` is NULL when that is neither side. `competition` is the canonical one over matches m."""
    year = season_start_sql(competition, "TO_CHAR(m.date, 'YYYY-MM-DD')", "EXTRACT(YEAR FROM m.date)::int")
    leagues = ", ".join("'" + c.replace("'", "''") + "'" for c in HOME_LEAGUES)
    neutral = ", ".join(f"('{c}', {y})" for c, y in NEUTRAL_SEASONS)
    return f"""LEFT JOIN (
        WITH g AS MATERIALIZED (
            SELECT * FROM (SELECT m.id, {_GROUND} AS venue, {_name_now("m.team1")} AS team1, {_name_now("m.team2")} AS team2, {competition} AS c, {year} AS y
                           FROM matches m WHERE m.match_type = 'league' OFFSET 0) l WHERE c IN ({leagues})
        ), played AS (
            SELECT c, y, venue, team, COUNT(*) AS n
            FROM (SELECT c, y, venue, team1 AS team FROM g UNION ALL SELECT c, y, venue, team2 FROM g) x
            WHERE (c, y) NOT IN ({neutral}) GROUP BY c, y, venue, team
        ), two_seasons AS (
            SELECT c, y, venue, team, SUM(n) AS n FROM (
                SELECT c, y, venue, team, n FROM played UNION ALL SELECT c, y + 1, venue, team, n FROM played) x
            WHERE (c, y) NOT IN ({neutral}) GROUP BY c, y, venue, team
        ), home AS (
            SELECT c, y, venue, team FROM (
                SELECT *, SUM(n) OVER (PARTITION BY c, y, venue) / 2 AS games FROM two_seasons) x
            WHERE n >= 2 AND n > games * 0.5
        )
        SELECT g.id, MIN(home.team) AS home, MIN(CASE WHEN home.team = g.team1 THEN g.team2 WHEN home.team = g.team2 THEN g.team1 END) AS away
        FROM g LEFT JOIN home ON home.c = g.c AND home.y = g.y AND home.venue = g.venue AND home.team IN (g.team1, g.team2)
        GROUP BY g.id HAVING COUNT(home.team) < 2
    ) hs ON hs.id = {match_id}"""


def _country_before_2015() -> str:
    from services.ground_countries import BEFORE_2015

    whens = " ".join("WHEN m.venue IN ({}) THEN '{}'".format(", ".join("'" + v.replace("'", "''") + "'" for v in venues), country)
                     for country, venues in BEFORE_2015.items())
    return f"(CASE {whens} END)"


def side_dimensions(side: str = "bat", legacy: bool = False) -> Dict[str, "Dimension"]:
    """Home/away and SENA for the measured side. An international is at home in the side's own country (national sides are
    named as their country is); a ground that is neither side's (Pakistan's Tests in the UAE) is neutral. A league game
    goes by home_side_join; NULL in a league without home games. SENA is internationals only."""
    if legacy:
        mine, other = _side_exprs(side, "d.batting_team", "d.bowling_team")
        international, country = "m.competition = 'T20I'", _country_before_2015()
    else:
        mine, other = _side_exprs(side, "dd.team_bat", "dd.team_bowl")
        international, country = "(dd.format IN ('ODI', 'TEST') OR dd.competition = 'T20I')", "dd.country"
    sena = ", ".join(f"'{c}'" for c in SENA)
    side_now = _name_now(mine)
    return {
        "home_away": Dimension(
            f"(CASE WHEN {international} THEN (CASE WHEN {country} IS NULL THEN NULL WHEN {mine} = {country} THEN 'home' "
            f"WHEN {other} = {country} THEN 'away' ELSE 'neutral' END) "
            f"WHEN hs.id IS NULL THEN NULL WHEN hs.home IS NULL THEN 'neutral' "
            f"WHEN {side_now} = hs.home THEN 'home' WHEN {side_now} = hs.away THEN 'away' "
            "ELSE 'neutral' END)", "home_side", False, order=HOME_AWAY),
        "in_sena": Dimension(f"(CASE WHEN NOT ({international}) OR {country} IS NULL THEN NULL WHEN {country} IN ({sena}) "
                             "THEN 'in SENA' ELSE 'outside SENA' END)", None, False, order=IN_SENA),
        "against_sena": Dimension(f"(CASE WHEN NOT ({international}) THEN NULL WHEN {other} IN ({sena}) THEN 'v SENA' "
                                  "ELSE 'v others' END)", None, False, order=AGAINST_SENA),
    }


def dimensions(competition_expr: str, side: str = "bat") -> Dict[str, Dimension]:
    """The dimension table; season needs the query's canonical competition expression, home/away the measured side."""
    return {
        **side_dimensions(side),
        "bowler_over_number": Dimension("bo.bowler_over_number", "bowler_ctx", True),
        "bowler_entry_over": Dimension("bo.bowler_entry_over", "bowler_ctx", True),
        "spell_number": Dimension("bo.spell_number", "bowler_ctx", True),
        "bowler_first_over_runs": Dimension("bo.first_over_runs", "bowler_ctx", True),
        "bowler_first_over_runs_bucket": Dimension(
            _int_bucket_sql("bo.first_over_runs", RUNS_BUCKETS), "bowler_ctx", False,
            order=tuple(b[0] for b in RUNS_BUCKETS)),
        "prev_over_runs": Dimension("po.runs", "prev_over", True),
        "prev_over_runs_bucket": Dimension(
            _int_bucket_sql("po.runs", RUNS_BUCKETS), "prev_over", False, order=tuple(b[0] for b in RUNS_BUCKETS)),
        # Grouped as whole runs (a raw float would make one group per over); filtered unrounded.
        "next_over_runs": Dimension("nxo.runs", "next_over", True),
        "next_over_runs_bucket": Dimension(
            _int_bucket_sql("nxo.runs", RUNS_BUCKETS), "next_over", False, order=tuple(b[0] for b in RUNS_BUCKETS)),
        "prev_over_raa": Dimension("ROUND(po.raa::numeric)::int", "prev_over", True, filter_expr="po.raa"),
        "prev_over_raa_bucket": Dimension(_float_bucket_sql("po.raa"), "prev_over", False,
                                          order=tuple(b[0] for b in RAA_BUCKETS)),
        "batter_balls_faced": Dimension("bi.balls_faced", "batter_inns", True),
        "batter_balls_faced_bucket": Dimension(
            _int_bucket_sql("bi.balls_faced", BALLS_FACED_BUCKETS), "batter_inns", False,
            order=tuple(b[0] for b in BALLS_FACED_BUCKETS)),
        # The feed's own running count of the batter's balls (current ball included, no-balls counted; checked
        # against a recount: 98.9% of T20 and 99.3% of ODI balls agree).
        "batter_ball_number": Dimension("dd.cur_bat_bf", None, True),
        "batter_ball_number_bucket": Dimension(_int_bucket_sql("dd.cur_bat_bf", BALL_NUMBER_BUCKETS), None, False,
                                               order=tuple(b[0] for b in BALL_NUMBER_BUCKETS)),
        "batter_innings_strike_rate": Dimension("ROUND(bi.strike_rate)::int", "batter_inns", True,
                                                filter_expr="bi.strike_rate"),
        "batter_innings_strike_rate_bucket": Dimension(_strike_rate_bucket_sql("bi.strike_rate"), "batter_inns", False,
                                                       order=STRIKE_RATE_BUCKETS),
        "impact_player_era": Dimension(era_sql(competition_expr), None, False, order=("pre-2023", "2023+")),
        "season": Dimension(season_sql(competition_expr), None, False),
    }


#: Names, in a stable order, for GROUP_BY_COLUMNS and the connector's enum.
DIMENSION_NAMES = (
    "bowler_over_number", "bowler_entry_over", "spell_number", "bowler_first_over_runs",
    "bowler_first_over_runs_bucket", "prev_over_runs", "prev_over_runs_bucket", "prev_over_raa",
    "prev_over_raa_bucket", "next_over_runs", "next_over_runs_bucket", "batter_balls_faced", "batter_balls_faced_bucket",
    "batter_ball_number", "batter_ball_number_bucket", "batter_innings_strike_rate",
    "batter_innings_strike_rate_bucket", "impact_player_era", "season", *SIDE_DIMENSIONS,
)

# Filter-only names: columns the query builder already groups by through its own joins, not a dimension CTE family.
# batting_position is the bat_pos CTE's rank by first ball faced in the innings (1 and 2 = the openers), as a group-by
# on it shows. Claude kept asking for 'batting_position:lte:2' and got "Unknown dimension" (Dec 2026).
FILTER_ONLY: Dict[str, "Dimension"] = {
    "batting_position": Dimension("bp.pos", None, True),
    # A Test's phase, for the profile cards' filter: the old ball is overs 21-80 and 101-160, which over_min/over_max can't say.
    "test_phase": Dimension("CASE WHEN dd.format <> 'TEST' THEN NULL WHEN dd.over < 20 THEN 'new_ball' WHEN dd.over % 80 < 20 THEN 'second_new_ball' ELSE 'old_ball' END", None, False),
}
FILTER_NAMES = DIMENSION_NAMES + tuple(FILTER_ONLY)


# ----------------------------------------------------------------------------------------------
# dimension_filters: 'name:op:value'
# ----------------------------------------------------------------------------------------------

_OPS = {"eq": "=", "ne": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<=", "in": "IN"}
_FILTER = re.compile(r"^\s*([a-z_]+)\s*:\s*(eq|ne|gt|gte|lt|lte|in)\s*:\s*(.+?)\s*$")


def parse_filters(raw: Optional[Sequence[str]], allowed: Sequence[str]) -> List[Tuple[str, str, List[str]]]:
    """'bowler_over_number:gte:2', 'prev_over_runs_bucket:in:7-9|10+' -> (name, op, [values])."""
    out = []
    for item in raw or []:
        match = _FILTER.match(str(item))
        if not match:
            raise DimensionFilterError(
                f"Bad dimension filter {item!r}: use 'name:op:value' with op eq/ne/gt/gte/lt/lte/in "
                "(values for 'in' separated by '|').")
        name, op, value = match.groups()
        if name not in allowed:
            raise DimensionFilterError(f"Unknown dimension {name!r} in {item!r}. Known: {', '.join(allowed)}.")
        values = [v.strip() for v in value.split("|")] if op == "in" else [value.strip()]
        out.append((name, op, values))
    return out


def filter_sql(filters, dims: Dict[str, Dimension], params: Dict, prefix: str = "dimf") -> List[str]:
    """SQL predicates for parsed filters, binding values into params."""
    conditions = []
    for i, (name, op, values) in enumerate(filters):
        dim = dims[name]
        expr = dim.filter_expr or dim.expr
        cast = []
        for v in values:
            if dim.numeric:
                try:
                    cast.append(float(v) if "." in v else int(v))
                except ValueError:
                    raise DimensionFilterError(f"{name} takes numbers, got {v!r}.")
            else:
                cast.append(v)
        key = f"{prefix}_{i}"
        if op == "in":
            params[key] = cast
            conditions.append(f"{expr} = ANY(:{key})")
        else:
            params[key] = cast[0]
            conditions.append(f"{expr} {_OPS[op]} :{key}")
    return conditions


def needed_families(names: Sequence[str], dims: Dict[str, Dimension]) -> List[str]:
    fams = []
    for n in names:
        d = dims.get(n)
        if d and d.needs and d.needs not in fams:
            fams.append(d.needs)
    return fams


def build_ctes(families: Sequence[str], scope_from_where: str, metrics_enabled: bool) -> Tuple[List[str], List[str]]:
    """CTEs and joins for the requested families. scope_from_where = 'FROM delivery_details dd ... WHERE ...'."""
    families = [f for f in families if f != "home_side"]  # home_side_join: needs no scope
    if not families:
        return [], []
    bowler_runs = sql_defs.delivery_details_defs(sql_defs.BOWLER, "d").runs
    ctes = [f"scope_matches AS MATERIALIZED (SELECT DISTINCT dd.p_match {scope_from_where})"]
    joins = []
    in_scope = "d.p_match IN (SELECT p_match FROM scope_matches)"
    if "bowler_ctx" in families:
        ctes.append(f"""bowler_over_runs AS (
            SELECT d.p_match, d.inns, d.bowl, d.over, SUM({bowler_runs}) AS runs
            FROM delivery_details d
            WHERE {in_scope}
            GROUP BY d.p_match, d.inns, d.bowl, d.over
        )""")
        ctes.append("""bowler_over_ctx AS (
            SELECT p_match, inns, bowl, over,
                   ROW_NUMBER() OVER w AS bowler_over_number,
                   MIN(over) OVER (PARTITION BY p_match, inns, bowl) AS bowler_entry_over,
                   SUM(new_spell) OVER (w ROWS UNBOUNDED PRECEDING) AS spell_number,
                   FIRST_VALUE(runs) OVER w AS first_over_runs
            FROM (
                SELECT r.*,
                       CASE WHEN LAG(over) OVER (PARTITION BY p_match, inns, bowl ORDER BY over) IS NULL
                              OR over - LAG(over) OVER (PARTITION BY p_match, inns, bowl ORDER BY over) <> 2
                            THEN 1 ELSE 0 END AS new_spell
                FROM bowler_over_runs r
            ) marked
            WINDOW w AS (PARTITION BY p_match, inns, bowl ORDER BY over)
        )""")
        joins.append("LEFT JOIN bowler_over_ctx bo ON bo.p_match = dd.p_match AND bo.inns = dd.inns "
                     "AND bo.bowl = dd.bowl AND bo.over = dd.over")
    if "prev_over" in families or "next_over" in families:
        raa = ("SUM(CASE WHEN COALESCE(d.wide, 0) = 0 THEN pbm.raa::double precision END)"
               if metrics_enabled else "NULL::double precision")
        metrics_join = "LEFT JOIN ball_metrics pbm ON pbm.delivery_id = d.id" if metrics_enabled else ""
        ctes.append(f"""innings_over AS (
            SELECT d.p_match, d.inns, d.over, SUM(COALESCE(d.score, 0)) AS runs, {raa} AS raa
            FROM delivery_details d
            {metrics_join}
            WHERE {in_scope}
            GROUP BY d.p_match, d.inns, d.over
        )""")
        if "prev_over" in families:
            joins.append("LEFT JOIN innings_over po ON po.p_match = dd.p_match AND po.inns = dd.inns "
                         "AND po.over = dd.over - 1")
        if "next_over" in families:
            joins.append("LEFT JOIN innings_over nxo ON nxo.p_match = dd.p_match AND nxo.inns = dd.inns "
                         "AND nxo.over = dd.over + 1")
    if "batter_inns" in families:
        ctes.append(f"""batter_inns AS (
            SELECT d.p_match, d.inns, d.bat,
                   SUM(CASE WHEN COALESCE(d.wide, 0) = 0 THEN 1 ELSE 0 END) AS balls_faced,
                   SUM(COALESCE(d.batruns, 0)) * 100.0
                       / NULLIF(SUM(CASE WHEN COALESCE(d.wide, 0) = 0 THEN 1 ELSE 0 END), 0) AS strike_rate
            FROM delivery_details d
            WHERE {in_scope}
            GROUP BY d.p_match, d.inns, d.bat
        )""")
        joins.append("LEFT JOIN batter_inns bi ON bi.p_match = dd.p_match AND bi.inns = dd.inns AND bi.bat = dd.bat")
    return ctes, joins


#: Dimensions that need ball metrics (2015+ only): a query using one stays on delivery_details.
METRIC_DIMENSIONS = ("prev_over_raa", "prev_over_raa_bucket")


def legacy_dimensions(competition_expr: str, side: str = "bat") -> Dict[str, Dimension]:
    """The same dimensions for the legacy `deliveries d` / `matches m` query (build_legacy_ctes): the shared CTE
    aliases keep most expressions as they are; season and era read m.date; the batter's ball number is counted
    (the legacy table has no running count); RAA doesn't exist before 2015."""
    dims = dict(dimensions(competition_expr))
    date_expr, year_expr = "TO_CHAR(m.date, 'YYYY-MM-DD')", "EXTRACT(YEAR FROM m.date)::int"
    dims["season"] = Dimension(season_sql(competition_expr, date_expr, year_expr), None, False)
    dims["impact_player_era"] = Dimension(era_sql(competition_expr, date_expr, year_expr), None, False,
                                          order=("pre-2023", "2023+"))
    dims["batter_ball_number"] = Dimension("bb.n", "batter_ball", True)
    dims["batter_ball_number_bucket"] = Dimension(_int_bucket_sql("bb.n", BALL_NUMBER_BUCKETS), "batter_ball", False,
                                                  order=tuple(b[0] for b in BALL_NUMBER_BUCKETS))
    dims.update(side_dimensions(side, legacy=True))
    dims["prev_over_raa"] = Dimension("NULL::int", None, True, filter_expr="NULL::double precision")
    dims["prev_over_raa_bucket"] = Dimension("NULL::text", None, False)
    return dims


def build_legacy_ctes(families: Sequence[str], scope_from_where: str) -> Tuple[List[str], List[str]]:
    """build_ctes for the legacy `deliveries` table (men's T20 before 2015): the same families and aliases, joined
    to `d`. scope_from_where = 'FROM deliveries d JOIN matches m ... WHERE ...'. Balls are ordered by over, ball."""
    families = [f for f in families if f != "home_side"]  # home_side_join: needs no scope
    if not families:
        return [], []
    bowler_runs = sql_defs.legacy_defs(sql_defs.BOWLER, "x").runs
    ctes = [f"scope_matches AS MATERIALIZED (SELECT DISTINCT d.match_id {scope_from_where})"]
    joins = []
    in_scope = "x.match_id IN (SELECT match_id FROM scope_matches)"
    if "bowler_ctx" in families:
        ctes.append(f"""bowler_over_runs AS (
            SELECT x.match_id, x.innings, x.bowler, x.over, SUM({bowler_runs}) AS runs
            FROM deliveries x
            WHERE {in_scope}
            GROUP BY x.match_id, x.innings, x.bowler, x.over
        )""")
        ctes.append("""bowler_over_ctx AS (
            SELECT match_id, innings, bowler, over,
                   ROW_NUMBER() OVER w AS bowler_over_number,
                   MIN(over) OVER (PARTITION BY match_id, innings, bowler) AS bowler_entry_over,
                   SUM(new_spell) OVER (w ROWS UNBOUNDED PRECEDING) AS spell_number,
                   FIRST_VALUE(runs) OVER w AS first_over_runs
            FROM (
                SELECT r.*,
                       CASE WHEN LAG(over) OVER (PARTITION BY match_id, innings, bowler ORDER BY over) IS NULL
                              OR over - LAG(over) OVER (PARTITION BY match_id, innings, bowler ORDER BY over) <> 2
                            THEN 1 ELSE 0 END AS new_spell
                FROM bowler_over_runs r
            ) marked
            WINDOW w AS (PARTITION BY match_id, innings, bowler ORDER BY over)
        )""")
        joins.append("LEFT JOIN bowler_over_ctx bo ON bo.match_id = d.match_id AND bo.innings = d.innings "
                     "AND bo.bowler = d.bowler AND bo.over = d.over")
    if "prev_over" in families or "next_over" in families:
        ctes.append(f"""innings_over AS (
            SELECT x.match_id, x.innings, x.over,
                   SUM(COALESCE(x.runs_off_bat, 0) + COALESCE(x.extras, 0)) AS runs, NULL::double precision AS raa
            FROM deliveries x
            WHERE {in_scope}
            GROUP BY x.match_id, x.innings, x.over
        )""")
        if "prev_over" in families:
            joins.append("LEFT JOIN innings_over po ON po.match_id = d.match_id AND po.innings = d.innings "
                         "AND po.over = d.over - 1")
        if "next_over" in families:
            joins.append("LEFT JOIN innings_over nxo ON nxo.match_id = d.match_id AND nxo.innings = d.innings "
                         "AND nxo.over = d.over + 1")
    if "batter_inns" in families:
        ctes.append(f"""batter_inns AS (
            SELECT x.match_id, x.innings, x.batter,
                   SUM(CASE WHEN COALESCE(x.wides, 0) = 0 THEN 1 ELSE 0 END) AS balls_faced,
                   SUM(COALESCE(x.runs_off_bat, 0)) * 100.0
                       / NULLIF(SUM(CASE WHEN COALESCE(x.wides, 0) = 0 THEN 1 ELSE 0 END), 0) AS strike_rate
            FROM deliveries x
            WHERE {in_scope}
            GROUP BY x.match_id, x.innings, x.batter
        )""")
        joins.append("LEFT JOIN batter_inns bi ON bi.match_id = d.match_id AND bi.innings = d.innings "
                     "AND bi.batter = d.batter")
    if "batter_ball" in families:
        ctes.append(f"""batter_ball AS (
            SELECT x.id,
                   SUM(CASE WHEN COALESCE(x.wides, 0) = 0 THEN 1 ELSE 0 END)
                       OVER (PARTITION BY x.match_id, x.innings, x.batter ORDER BY x.over, x.ball, x.id
                             ROWS UNBOUNDED PRECEDING) AS n
            FROM deliveries x
            WHERE {in_scope}
        )""")
        joins.append("LEFT JOIN batter_ball bb ON bb.id = d.id")
    return ctes, joins
