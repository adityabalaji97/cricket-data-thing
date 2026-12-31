"""
Query Builder Service - Using delivery_details table

This service provides flexible querying of ball-by-ball cricket data
with support for filtering, grouping, and aggregation.
"""

from sqlalchemy.sql import text
from fastapi import HTTPException
import os
import re
from typing import List, Optional, Dict, Any, Tuple, Set
from datetime import date
from models import teams_mapping, INTERNATIONAL_TEAMS_RANKED
from services import nonstriker_outs
from services.delivery_data_service import get_venue_aliases
from services.shot_families import family_case_sql as shot_family_case_sql
from services.competition_aliases import canonical_sql as competition_canonical_sql
from services.player_aliases import (
    ALIAS_MAP_CTE,
    UNAMBIGUOUS_ALIASES,
    alias_map_join_sql,
    expand_name_group,
)
from services.bowler_types import PACE_TYPES as ALL_KNOWN_PACE_TYPES, SPIN_TYPES as ALL_KNOWN_SPIN_TYPES
from services.metrics import sql_defs
from services import query_dimensions, query_rank
import logging

logger = logging.getLogger(__name__)

# =============================================================================
# DUAL TABLE CONFIGURATION
# =============================================================================

# Date boundary: delivery_details starts from 2015-01-01
DELIVERY_DETAILS_START_DATE = date(2015, 1, 1)

# Columns only available in delivery_details (2015+)
ADVANCED_COLUMNS = {
    'line', 'length', 'shot', 'control', 'wagon_zone', 'wagon_x', 'wagon_y',
    'bat_hand',
    # Computed ball-position columns require the delivery_details schema.
    'ball_in_over', 'ball', 'ball_in_spell',
    # Match-context dimensions work on both tables (services/query_dimensions.build_legacy_ctes), except the
    # ones built on ball metrics (RAA starts in 2015).
    *query_dimensions.METRIC_DIMENSIONS,
    # A Test's ball, and the state of the game: not on the legacy table.
    "test_phase", "fielder", *query_dimensions.STATE_FROM_2015,
}

# Columns available in both tables (can be queried across full date range)
COMMON_COLUMNS = {
    'venue', 'competition', 'year', 'batting_team', 'bowling_team',
    'batter', 'bowler', 'innings', 'phase', 'match_id', 'country',
    'dismissal', 'over', 'match_date'
}

# Columns that exist in both but have different coverage
# crease_combo: ~91% in delivery_details, lower in deliveries
PARTIAL_COLUMNS = {'crease_combo'}

# Bowl-style sets used to infer bowl_kind when the column is NULL.
# Include legacy aliases (RO/RL/LO/LC, etc.) via shared bowler-types mapping.
SPIN_STYLES = set(ALL_KNOWN_SPIN_TYPES) | {"SLO", "OS", "RAS", "SLW"}
PACE_STYLES = set(ALL_KNOWN_PACE_TYPES)

# Canonicalize legacy short-hands to modern style labels used across the app.
LEGACY_BOWL_STYLE_CANONICAL_MAP = {
    "RO": "OB",    # Right-arm offbreak
    "RL": "LB",    # Right-arm legbreak
    "LO": "SLA",   # Left-arm orthodox spin
    "LC": "LWS",   # Left-arm chinaman / wrist-spin
    "NAN": "UNKNOWN",
    "-": "UNKNOWN",
}

# And back, for the ball-data filter: some older delivery_details rows still carry the legacy code.
_MODERN_TO_LEGACY_STYLE = {"OB": "RO", "LB": "RL", "SLA": "LO", "LWS": "LC"}

VALID_QUERY_MODES = {"delivery", "batting_stats", "bowling_stats"}
VALID_MATCH_OUTCOMES = {"win", "loss", "tie", "no_result", "draw"}  # draw: Tests
VALID_TOSS_DECISIONS = {"bat", "field"}
MATCH_CONTEXT_GROUP_BY_COLUMNS = {"match_outcome", "chase_outcome", "toss_decision", "toss_match_outcome"}

# Team names are canonicalised at write-time by team_standardization.py
# (see standardize_teams()), so the query layer can compare directly. The
# CASE-based normaliser this used to emit was 8.7K chars per call and
# was the dominant cost in match_outcome / chase_outcome filters.
TEAM_CANONICAL_MAP: Dict[str, str] = {}
for full_name, abbrev in teams_mapping.items():
    TEAM_CANONICAL_MAP[full_name.lower()] = abbrev.lower()
    TEAM_CANONICAL_MAP[abbrev.lower()] = abbrev.lower()


def _sql_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def get_team_canonical_sql(column_expr: str) -> str:
    return f"LOWER(COALESCE({column_expr}, ''))"


def get_match_outcome_sql(
    batting_team_expr: str,
    bowling_team_expr: str,
    winner_expr: str,
    outcome_json_expr: str
) -> str:
    winner_canonical = get_team_canonical_sql(winner_expr)
    batting_canonical = get_team_canonical_sql(batting_team_expr)
    bowling_canonical = get_team_canonical_sql(bowling_team_expr)

    return f"""(
        CASE
            WHEN LOWER(COALESCE({outcome_json_expr}->>'result', '')) = 'tie' THEN 'tie'
            WHEN LOWER(COALESCE({outcome_json_expr}->>'result', '')) = 'no result' THEN 'no_result'
            WHEN LOWER(COALESCE({outcome_json_expr}->>'result', '')) = 'draw' THEN 'draw'
            WHEN COALESCE({winner_expr}, '') = '' THEN 'no_result'
            WHEN {winner_canonical} = {batting_canonical} THEN 'win'
            WHEN {winner_canonical} = {bowling_canonical} THEN 'loss'
            ELSE 'no_result'
        END
    )"""


def chase_innings(fmt: Optional[str], alias: str = "dd") -> str:
    """The innings that chases, as SQL: the second, or a Test's fourth; by each row's own format across formats."""
    fmt = (fmt or "").upper()
    if fmt == "ALL":
        return f"(CASE WHEN {alias}.format = 'TEST' THEN 4 ELSE 2 END)"
    return "4" if fmt == "TEST" else "2"


def get_chase_outcome_sql(innings_expr: str, match_outcome_sql: str, chase: str = "2") -> str:
    return f"(CASE WHEN {innings_expr} = {chase} THEN {match_outcome_sql} ELSE NULL END)"


def get_toss_match_outcome_sql(
    toss_winner_expr: str,
    winner_expr: str,
    outcome_json_expr: str
) -> str:
    """Match outcome from the toss-winning team's perspective."""
    toss_canonical = get_team_canonical_sql(toss_winner_expr)
    winner_canonical = get_team_canonical_sql(winner_expr)
    return f"""(
        CASE
            WHEN LOWER(COALESCE({outcome_json_expr}->>'result', '')) = 'tie' THEN 'tie'
            WHEN LOWER(COALESCE({outcome_json_expr}->>'result', '')) = 'no result' THEN 'no_result'
            WHEN COALESCE({toss_winner_expr}, '') = '' THEN 'no_result'
            WHEN COALESCE({winner_expr}, '') = '' THEN 'no_result'
            WHEN {winner_canonical} = {toss_canonical} THEN 'win'
            ELSE 'loss'
        END
    )"""


def get_legacy_bowler_style_sql() -> str:
    """
    Build normalized legacy bowler style from delivery + players fallback sources.
    Precedence: deliveries.bowler_type -> players.bowler_type -> players.bowling_type -> players.bowl_type.
    """
    style_source_sql = """
        COALESCE(
            NULLIF(TRIM(d.bowler_type), ''),
            NULLIF(TRIM(p.bowler_type), ''),
            NULLIF(TRIM(p.bowling_type), ''),
            NULLIF(TRIM(p.bowl_type), '')
        )
    """
    normalized_style_sql = f"UPPER({style_source_sql})"
    canonical_cases = " ".join(
        f"WHEN {normalized_style_sql} = {_sql_quote(raw)} THEN {_sql_quote(canonical)}"
        for raw, canonical in LEGACY_BOWL_STYLE_CANONICAL_MAP.items()
    )
    return f"""(
        CASE
            WHEN {normalized_style_sql} IS NULL OR {normalized_style_sql} = '' THEN NULL
            {canonical_cases}
            ELSE {normalized_style_sql}
        END
    )"""


def get_legacy_bowl_kind_sql(legacy_bowler_style_sql: Optional[str] = None) -> str:
    """
    Classify legacy bowl kind from normalized style code.
    Unknown/missing styles are intentionally mapped to 'mixture/unknown'.
    """
    normalized_style_sql = legacy_bowler_style_sql or get_legacy_bowler_style_sql()
    spin_styles_sql = ", ".join(_sql_quote(v) for v in sorted(SPIN_STYLES))
    pace_styles_sql = ", ".join(_sql_quote(v) for v in sorted(PACE_STYLES))
    return f"""(
        CASE
            WHEN {normalized_style_sql} IN ({spin_styles_sql}) THEN 'spin bowler'
            WHEN {normalized_style_sql} IN ({pace_styles_sql}) THEN 'pace bowler'
            ELSE 'mixture/unknown'
        END
    )"""


def match_context_requested(
    match_outcome: List[str],
    is_chase: Optional[bool],
    chase_outcome: List[str],
    toss_decision: List[str],
    group_by: List[str],
) -> bool:
    if match_outcome or chase_outcome or toss_decision or is_chase is not None:
        return True
    return bool(set(group_by or []) & MATCH_CONTEXT_GROUP_BY_COLUMNS)


def validate_mode_filters(
    query_mode: str,
    bat_hand: Optional[str],
    bowl_style: List[str],
    bowl_kind: List[str],
    crease_combo: List[str],
    line: List[str],
    length: List[str],
    shot: List[str],
    control: Optional[int],
    wagon_zone: List[int],
    dismissal: List[str],
    over_min: Optional[int],
    over_max: Optional[int],
) -> None:
    if query_mode == "delivery":
        return

    unsupported = []
    if bat_hand:
        unsupported.append("bat_hand")
    if bowl_style:
        unsupported.append("bowl_style")
    if bowl_kind:
        unsupported.append("bowl_kind")
    if crease_combo:
        unsupported.append("crease_combo")
    if line:
        unsupported.append("line")
    if length:
        unsupported.append("length")
    if shot:
        unsupported.append("shot")
    if control is not None:
        unsupported.append("control")
    if wagon_zone:
        unsupported.append("wagon_zone")
    if dismissal:
        unsupported.append("dismissal")
    if over_min is not None:
        unsupported.append("over_min")
    if over_max is not None:
        unsupported.append("over_max")

    if unsupported:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported filters for query_mode={query_mode}: {unsupported}"
        )


def validate_wicket_filters(
    query_mode: str,
    min_wickets: Optional[int],
    max_wickets: Optional[int],
) -> None:
    if min_wickets is None and max_wickets is None:
        return
    if query_mode not in ("bowling_stats", "delivery"):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported filters for query_mode={query_mode}: ['min_wickets', 'max_wickets']",
        )
    if min_wickets is not None and max_wickets is not None and min_wickets > max_wickets:
        raise HTTPException(
            status_code=400,
            detail="min_wickets cannot be greater than max_wickets",
        )


def analyze_query_requirements(
    start_date: Optional[date],
    end_date: Optional[date],
    group_by: List[str],
    filters_used: Dict[str, Any],
    fmt: str = "T20",
    gender: str = "male",
) -> Dict[str, Any]:
    """
    Analyze query to determine which tables to use.
    
    Returns:
        {
            'use_legacy': bool,           # Should query deliveries table (pre-2015)
            'use_new': bool,              # Should query delivery_details table (2015+)
            'advanced_columns_used': set, # Advanced columns in query
            'warnings': list,             # User-facing warnings
            'legacy_date_range': tuple,   # (start, end) for legacy query
            'new_date_range': tuple,      # (start, end) for new query
        }
    """
    result = {
        'use_legacy': False,
        'use_new': False,
        'advanced_columns_used': set(),
        'warnings': [],
        'legacy_date_range': None,
        'new_date_range': None,
    }
    
    # Check which advanced columns are used (in group_by or filters)
    columns_in_query = set(group_by) if group_by else set()
    for key, value in filters_used.items():
        if value is not None and (isinstance(value, list) and len(value) > 0 or not isinstance(value, list)):
            columns_in_query.add(key)
    
    advanced_used = columns_in_query & ADVANCED_COLUMNS
    result['advanced_columns_used'] = advanced_used
    
    # Determine date ranges
    query_start = start_date or date(2005, 1, 1)  # Default to earliest data
    query_end = end_date or date.today()
    
    # The legacy `deliveries` table only ever held men's T20 from before 2015. Every other
    # format lives entirely in delivery_details regardless of date -- which matters because ODI
    # data goes back to 2000, and a date-only fork would route all of it to a table that has
    # never contained an ODI, silently returning nothing.
    from services.analytics_common import ALL_FORMATS, table_routing

    routing = table_routing(fmt, gender, start_date=start_date, end_date=end_date)
    # The 2005 floor above is a men's T20 assumption (the legacy table starts there). ODI
    # ball-by-ball goes back to 2000, so delivery_details gets no floor: with no start_date an
    # ODI query read from 2005 and dropped every 2000-04 match (as delivery_data_service did).
    details_start = start_date or date(1971, 1, 1)

    if not routing['legacy']:
        result['use_legacy'] = False
        result['use_new'] = True
        result['new_date_range'] = (details_start, query_end)
        return result

    if (fmt or "").upper() == ALL_FORMATS:
        # Cross-format. The usual "delivery_details starts in 2015" split is a fact about men's
        # T20, not about the table: it holds ODIs back to 2000. So give delivery_details the
        # full requested window and let the legacy table supply only the pre-2015 men's T20
        # tail it uniquely holds. The two do not overlap, so nothing is double counted.
        result['use_new'] = True
        result['new_date_range'] = (details_start, query_end)
        if query_start < DELIVERY_DETAILS_START_DATE and not advanced_used:
            result['use_legacy'] = True
            result['legacy_date_range'] = (query_start, min(query_end, date(2014, 12, 31)))
        return result

    has_pre_2015 = query_start < DELIVERY_DETAILS_START_DATE
    has_post_2015 = query_end >= DELIVERY_DETAILS_START_DATE

    # If advanced columns used, we can only query delivery_details (2015+)
    if advanced_used:
        result['use_new'] = True
        result['use_legacy'] = False
        
        # Adjust date range to 2015+ only
        effective_start = max(query_start, DELIVERY_DETAILS_START_DATE)
        result['new_date_range'] = (effective_start, query_end)
        
        # Warn if user requested pre-2015 data but we can't provide it
        if has_pre_2015:
            result['warnings'].append(
                f"Columns {list(advanced_used)} are only available from 2015 onwards. "
                f"Data before 2015 is excluded from results."
            )
    else:
        # No advanced columns - can query both tables
        if has_post_2015:
            result['use_new'] = True
            new_start = max(query_start, DELIVERY_DETAILS_START_DATE)
            result['new_date_range'] = (new_start, query_end)
        
        if has_pre_2015:
            result['use_legacy'] = True
            legacy_end = min(query_end, date(2014, 12, 31))
            result['legacy_date_range'] = (query_start, legacy_end)

    # bowl_style/bowl_kind are supported on legacy data via inferred classification.
    inferred_legacy_columns_used = columns_in_query & {'bowl_style', 'bowl_kind'}
    if result['use_legacy'] and inferred_legacy_columns_used:
        result['warnings'].append(
            "Legacy bowl classification is inferred using deliveries.bowler_type "
            "with players-table fallback; unknown styles are grouped as mixture/unknown."
        )

    return result


def get_player_name_variants(player_names: List[str], db, direction: str = 'new_to_old') -> Dict[str, List[str]]:
    """
    Get player name variants using the player_aliases table.
    
    Args:
        player_names: List of player names to look up
        db: Database session
        direction: 'new_to_old' (delivery_details -> deliveries) or 'old_to_new'
    
    Returns:
        Dict mapping each input name to list of all variants (including itself)
    """
    if not player_names:
        return {}
    
    result = {name: [name] for name in player_names}  # Start with self
    
    try:
        if direction == 'new_to_old':
            # Looking up: given new name (alias_name), find old name (player_name)
            query = text("""
                SELECT alias_name, player_name 
                FROM player_aliases 
                WHERE alias_name = ANY(:names)
            """)
        else:
            # Looking up: given old name (player_name), find new name (alias_name)
            query = text("""
                SELECT player_name, alias_name 
                FROM player_aliases 
                WHERE player_name = ANY(:names)
            """)
        
        aliases = db.execute(query, {'names': player_names}).fetchall()
        
        for row in aliases:
            input_name = row[0]
            variant_name = row[1]
            if input_name in result:
                if variant_name not in result[input_name]:
                    result[input_name].append(variant_name)
    except Exception as e:
        logger.warning(f"Error fetching player aliases: {e}")
    
    return result


def get_all_player_variants(player_names: List[str], db) -> List[str]:
    """Every stored spelling of these players, legacy and delivery_details alike."""
    if not player_names:
        return []
    return expand_name_group(player_names, db)


def _expand_player_names(player_names: List[str], db) -> List[str]:
    """
    Expand player names to every stored spelling (legacy initials, delivery_details full names,
    and feed spelling changes that alias to the same canonical name), from any input form.
    """
    if not player_names or not db:
        return player_names
    return expand_name_group(player_names, db)


#: Players by id (player_identity, migration 026): the display name of the ball's batter / bowler.
PLAYER_ID_JOIN_BAT = "LEFT JOIN player_identity pi_bat ON pi_bat.pid = dd.p_bat "
PLAYER_ID_JOIN_BOWL = "LEFT JOIN player_identity pi_bowl ON pi_bowl.pid = dd.p_bowl "
_SIDE_SUFFIX = re.compile(r"\s+\([A-Za-z](?:[^()]|\([^()]*\))*\)$")  # "(Indonesia)", not a legacy "Rameez Raja (2)"


def _player_ids(player_names: List[str], db) -> Optional[List[int]]:
    """The ids the requested players mean: a namesake by its display name ("Rohit Sharma (Indonesia)"), a plain name
    (any spelling) as its main player. None when there's no player_identity to ask (a filter then goes by name)."""
    if not player_names or not db:
        return None
    # A plain name (any spelling) means its main player; a suffixed one only that namesake.
    plain = [n for n in player_names if not _SIDE_SUFFIX.search(n)]
    variants = expand_name_group(plain, db) if plain else []
    try:
        ids = db.execute(text("""
            SELECT pid FROM player_identity WHERE display_name = ANY(:asked) OR display_name = ANY(:variants)
        """), {"asked": list(player_names), "variants": list(variants)}).scalars().all()
    except Exception:  # no table (before migration 026)
        db.rollback()
        return None
    return list(ids) or None


def _name_prefilter(player_names: List[str], db) -> List[str]:
    """Every stored spelling of the requested players, side suffixes aside: the indexable name match in front of the
    id match."""
    plain = [_SIDE_SUFFIX.sub("", n) for n in player_names]
    # A namesake's balls carry his display name (scripts/apply_namesake_names.py), so the name as asked matches too.
    return list(dict.fromkeys([*(_expand_player_names(plain, db) if db else plain), *player_names]))


def _stats_player_condition(name_col: str, pid_col: str, player_names: List[str], db, params: Dict[str, Any],
                            key: str) -> str:
    """The stats tables' player filter (migration 027 put the id on them): by id where the row has one; a row
    without (pre-2015) by name, and only for plain names, so "Rohit Sharma (Indonesia)" never takes in India's Rohit
    Sharma's early innings."""
    plain = [n for n in player_names if not _SIDE_SUFFIX.search(n)]
    params[key] = (_expand_player_names(plain, db) if db else plain) or ["__no_such_player__"]
    ids = _player_ids(player_names, db)
    if not ids:
        return f"{name_col} = ANY(:{key})"
    params[f"{key}_ids"] = ids
    return f"({pid_col} = ANY(:{key}_ids) OR ({pid_col} IS NULL AND {name_col} = ANY(:{key})))"


# =============================================================================
# LEGACY TABLE (deliveries) COLUMN MAPPING
# =============================================================================

def get_legacy_grouping_columns_map():
    """Map user-friendly group_by values to deliveries table column names."""
    legacy_bowler_style_sql = get_legacy_bowler_style_sql()
    legacy_bowl_kind_sql = get_legacy_bowl_kind_sql(legacy_bowler_style_sql)
    match_outcome_sql = get_match_outcome_sql(
        batting_team_expr="d.batting_team",
        bowling_team_expr="d.bowling_team",
        winner_expr="m.winner",
        outcome_json_expr="m.outcome",
    )
    chase_outcome_sql = get_chase_outcome_sql("d.innings", match_outcome_sql)

    return {
        # Location
        "venue": "m.venue",
        "country": "NULL",  # side_dimensions() has it, where a query takes dimensions
        
        # Match identifiers
        "match_id": "d.match_id",
        "match_date": "TO_CHAR(m.date, 'YYYY-MM-DD')",
        "competition": competition_canonical_sql("m.competition"),
        "year": "EXTRACT(YEAR FROM m.date)",
        
        # Teams
        "batting_team": "d.batting_team",
        "bowling_team": "d.bowling_team",
        
        # Players
        "batter": "d.batter",
        "bowler": "d.bowler",
        # Canonicalize legacy short-form names via player_aliases. pa_*
        # joins are conditionally added by query_legacy_grouped.
        "non_striker": "COALESCE(pa_ns.alias_name, d.non_striker)",
        # Bidirectional pair: (Kohli, ABD) and (ABD, Kohli) collapse to one row.
        "partnership": (
            "(LEAST("
            "COALESCE(pa_bat.alias_name, d.batter, ''), "
            "COALESCE(pa_ns.alias_name, d.non_striker, '')"
            ") || ' & ' || GREATEST("
            "COALESCE(pa_bat.alias_name, d.batter, ''), "
            "COALESCE(pa_ns.alias_name, d.non_striker, '')"
            "))"
        ),
        # Wired by the bat_pos CTE in query_legacy_grouped.
        "batting_position": "bp.pos",

        # Innings/Phase
        "innings": "d.innings",
        # Legacy `deliveries` holds men's T20 before 2015 and nothing else, so the T20 phase
        # split is correct here by construction and needs no format lookup.
        "phase": "CASE WHEN d.over < 6 THEN 'powerplay' WHEN d.over < 15 THEN 'middle' ELSE 'death' END",

        # The legacy table has no format columns because everything in it is men's T20; emit
        # literals so results merge cleanly with delivery_details rows when grouping by format.
        # Cast them: Postgres reads a bare string constant in GROUP BY as a positional
        # reference and rejects it ("non-integer constant in GROUP BY").
        "format": "CAST('T20' AS VARCHAR)",
        "gender": "CAST('male' AS VARCHAR)",
        # Over is stored on legacy deliveries; the nth-ball variants are
        # delivery_details-only (see ADVANCED_COLUMNS — they force use_new=True).
        "over": "d.over",
        
        # Batter attributes (partial coverage in legacy)
        "bat_hand": "NULL",  # Not available
        "striker_batter_type": "d.striker_batter_type",  # Backward-compatible alias
        "non_striker_batter_type": "d.non_striker_batter_type",  # Backward-compatible alias
        # Normalize crease_combo: swap RHB_LHB -> LHB_RHB and lowercase
        "crease_combo": "LOWER(CASE WHEN d.crease_combo = 'RHB_LHB' THEN 'LHB_RHB' ELSE d.crease_combo END)",
        "ball_direction": "d.ball_direction",  # Backward-compatible alias
        
        # Bowler attributes
        "bowl_style": legacy_bowler_style_sql,
        "bowl_kind": legacy_bowl_kind_sql,
        
        # Delivery details - NOT available in legacy, return NULL
        "line": "NULL",
        "length": "NULL",
        "shot": "NULL",
        "shot_family": "NULL",
        "control": "NULL",
        "wagon_zone": "NULL",
        "wagon_x": "NULL",
        "wagon_y": "NULL",
        "dismissal": "d.wicket_type",
        # Match context
        "match_outcome": match_outcome_sql,
        "chase_outcome": chase_outcome_sql,
        "toss_decision": "LOWER(COALESCE(m.toss_decision, ''))",
        "toss_match_outcome": get_toss_match_outcome_sql("m.toss_winner", "m.winner", "m.outcome"),
    }


#: The stand a delivery_details ball belongs to (migration 016, scripts/build_partnership_stands.py).
PARTNERSHIP_STANDS_JOIN = (
    "LEFT JOIN partnership_stands ps ON ps.p_match = dd.p_match AND ps.inns = dd.inns "
    "AND (dd.over, dd.ball) BETWEEN (ps.first_over, ps.first_ball) AND (ps.last_over, ps.last_ball) "
)

#: Columns the feed tags ball by ball (shot type, line, length, control, wagon zone). Coverage varies
#: by match, competition and era, so a metric or filter built on a tag is only as complete as the
#: share of balls that carry it: `<tag>_coverage_pct` on every grouped row (services docs:
#: docs/query_builder_metrics.md). A tag counts as present when the column is set; wagon zone 0
#: is "no direction recorded".
TAG_COLUMNS = {"control": "control", "line": "line", "length": "length", "shot": "shot", "wagon_zone": "wagon_zone"}


def _tagged_sql(tag: str, column: str) -> str:
    if tag == "wagon_zone":
        return f"({column} IS NOT NULL AND {column} <> 0)"
    return f"({column} IS NOT NULL)"


def _attach_coverage(row: Dict, tags) -> None:
    """`<tag>_coverage_pct` from `<tag>_tagged` and the row's balls (rounded to 0.1)."""
    balls = row.get("balls") or 0
    for tag in tags:
        tagged = row.get(f"{tag}_tagged")
        if tagged is None:
            continue
        row[f"{tag}_coverage_pct"] = round(100.0 * tagged / balls, 1) if balls else None


def build_legacy_where_clause(
    venue, start_date, end_date, leagues, teams, batting_teams, bowling_teams,
    players, batters, bowlers, bowl_style, bowl_kind, crease_combo, dismissal, innings, over_min, over_max,
    match_outcome, is_chase, chase_outcome, toss_decision,
    include_international, top_teams, group_by, base_params, db,
    day_or_night=None, match_ids=None, exclude_batters=None, exclude_bowlers=None,
    partnership_players=None,
):
    """Build dynamic WHERE clause for legacy deliveries table."""
    # Super overs (innings 3 on) aren't in anyone's record, and three matches are stored twice, the copy as "548352 2".
    conditions = ["d.innings <= 2", "d.match_id NOT LIKE '% %'"]
    params = base_params.copy()

    # Venue filter
    if venue:
        params["venue_aliases"] = get_venue_aliases(venue)
        conditions.append("m.venue = ANY(:venue_aliases)")

    # Day/night filter (matches table is already joined in legacy path)
    if day_or_night:
        conditions.append("m.day_or_night = :day_or_night")
        params["day_or_night"] = day_or_night

    # Date filters
    if start_date:
        conditions.append("m.date >= :start_date")
        params["start_date"] = start_date
    
    if end_date:
        conditions.append("m.date <= :end_date")
        params["end_date"] = end_date
    
    # Competition filters (leagues and/or international)
    # These should be OR'd together - a delivery can be from a league OR international
    competition_conditions = []
    
    if leagues:
        expanded_leagues = expand_league_abbreviations(leagues)
        # T20I can be asked for as a competition: "MS Dhoni in T20Is" had none of his 43 innings before 2015.
        competition_conditions.append("((m.match_type = 'league' OR m.competition = 'T20I') AND m.competition = ANY(:leagues))")
        params["leagues"] = expanded_leagues
    
    if include_international:
        if top_teams:
            top_team_list = INTERNATIONAL_TEAMS_RANKED[:top_teams]
            competition_conditions.append("(m.match_type = 'international' AND m.team1 = ANY(:top_teams) AND m.team2 = ANY(:top_teams))")
            params["top_teams"] = top_team_list
        else:
            competition_conditions.append("m.match_type = 'international'")
    
    # Combine competition conditions with OR
    if competition_conditions:
        conditions.append("(" + " OR ".join(competition_conditions) + ")")
    
    # Team filters
    team_conditions = []
    
    if teams:
        team_variations = []
        for team in teams:
            team_variations.extend(get_all_team_name_variations(team))
        team_conditions.append("(d.batting_team = ANY(:teams) OR d.bowling_team = ANY(:teams))")
        params["teams"] = team_variations
    
    if batting_teams:
        batting_variations = []
        for team in batting_teams:
            batting_variations.extend(get_all_team_name_variations(team))
        team_conditions.append("d.batting_team = ANY(:batting_teams)")
        params["batting_teams"] = batting_variations
    
    if bowling_teams:
        bowling_variations = []
        for team in bowling_teams:
            bowling_variations.extend(get_all_team_name_variations(team))
        team_conditions.append("d.bowling_team = ANY(:bowling_teams)")
        params["bowling_teams"] = bowling_variations
    
    if team_conditions:
        conditions.append("(" + " AND ".join(team_conditions) + ")")
    
    # Player filters - need to expand with aliases for legacy table
    if players:
        # A namesake ("Rohit Sharma (Indonesia)") has no pre-2015 balls: those go by name to the main player.
        player_variants = get_all_player_variants([n for n in players if not _SIDE_SUFFIX.search(n)], db) or ["__no_such_player__"]
        conditions.append("(d.batter = ANY(:players) OR d.bowler = ANY(:players))")
        params["players"] = player_variants
    
    if batters:
        # A namesake ("Rohit Sharma (Indonesia)") has no pre-2015 balls: those go by name to the main player.
        batter_variants = get_all_player_variants([n for n in batters if not _SIDE_SUFFIX.search(n)], db) or ["__no_such_player__"]
        conditions.append("d.batter = ANY(:batters)")
        params["batters"] = batter_variants

    if partnership_players:
        # Partnerships involving these players: every ball either of the pair faced.
        pp_variants = get_all_player_variants(partnership_players, db)
        conditions.append("(d.batter = ANY(:partnership_players) OR d.non_striker = ANY(:partnership_players))")
        params["partnership_players"] = pp_variants
    
    if bowlers:
        # A namesake ("Rohit Sharma (Indonesia)") has no pre-2015 balls: those go by name to the main player.
        bowler_variants = get_all_player_variants([n for n in bowlers if not _SIDE_SUFFIX.search(n)], db) or ["__no_such_player__"]
        conditions.append("d.bowler = ANY(:bowlers)")
        params["bowlers"] = bowler_variants

    legacy_bowler_style_sql = get_legacy_bowler_style_sql()
    legacy_bowl_kind_sql = get_legacy_bowl_kind_sql(legacy_bowler_style_sql)

    if bowl_style:
        normalized_styles = []
        for value in bowl_style:
            token = str(value).strip().upper()
            if not token:
                continue
            normalized_styles.append(LEGACY_BOWL_STYLE_CANONICAL_MAP.get(token, token))
        params["bowl_style"] = sorted(set(normalized_styles))
        conditions.append(f"{legacy_bowler_style_sql} = ANY(:bowl_style)")

    if bowl_kind:
        params["bowl_kind"] = [str(v).strip().lower() for v in bowl_kind if str(v).strip()]
        conditions.append(f"LOWER({legacy_bowl_kind_sql}) = ANY(:bowl_kind)")
    
    # Crease combo filter (partial coverage in legacy)
    if crease_combo:
        expanded_crease = []
        for combo in crease_combo:
            expanded_crease.append(combo)
            if combo == "LHB_RHB":
                expanded_crease.append("RHB_LHB")
            elif combo == "RHB_LHB":
                expanded_crease.append("LHB_RHB")
        conditions.append("d.crease_combo = ANY(:crease_combo)")
        params["crease_combo"] = list(set(expanded_crease))

    if dismissal:
        conditions.append("d.wicket_type = ANY(:dismissal)")
        params["dismissal"] = dismissal

    match_outcome_sql = get_match_outcome_sql(
        batting_team_expr="d.batting_team",
        bowling_team_expr="d.bowling_team",
        winner_expr="m.winner",
        outcome_json_expr="m.outcome",
    )
    chase_outcome_sql = get_chase_outcome_sql("d.innings", match_outcome_sql)

    if match_outcome:
        conditions.append(f"{match_outcome_sql} = ANY(:match_outcome)")
        params["match_outcome"] = match_outcome

    if is_chase is True:
        conditions.append("d.innings = 2")
    elif is_chase is False:
        conditions.append("d.innings != 2")

    if chase_outcome:
        conditions.append("d.innings = 2")
        conditions.append(f"{chase_outcome_sql} = ANY(:chase_outcome)")
        params["chase_outcome"] = chase_outcome

    if toss_decision:
        conditions.append("LOWER(COALESCE(m.toss_decision, '')) = ANY(:toss_decision)")
        params["toss_decision"] = toss_decision

    # Grouping by dismissal should only include wicket deliveries
    if group_by and "dismissal" in group_by:
        conditions.append("d.wicket_type IS NOT NULL AND d.wicket_type != ''")
    
    # Match context filters
    if innings:
        conditions.append("d.innings = :innings")
        params["innings"] = innings
    
    if over_min is not None:
        conditions.append("d.over >= :over_min")
        params["over_min"] = over_min
    
    if over_max is not None:
        conditions.append("d.over <= :over_max")
        params["over_max"] = over_max

    conditions.extend(_match_and_exclusion_conditions(
        params, db, "d.match_id", "d.batter", "d.bowler", match_ids, exclude_batters, exclude_bowlers,
        expand=get_all_player_variants,
    ))

    where_clause = "WHERE " + " AND ".join(conditions)
    return where_clause, params


def _match_and_exclusion_conditions(params, db, match_col, bat_col, bowl_col, match_ids, exclude_batters,
                                    exclude_bowlers, expand=None):
    """match_ids / exclude_batters / exclude_bowlers, shared by both tables. Excluded names expand to
    every stored spelling, so excluding "Varun Chakravarthy" also drops rows stored as "CV Varun"."""
    conditions = []
    if match_ids:
        conditions.append(f"{match_col} = ANY(:match_ids)")
        params["match_ids"] = [str(m) for m in match_ids]
    for key, col, names in (("exclude_batters", bat_col, exclude_batters), ("exclude_bowlers", bowl_col, exclude_bowlers)):
        if names:
            variants = expand(names, db) if (expand and db) else list(names)
            conditions.append(f"({col} IS NULL OR NOT ({col} = ANY(:{key})))")
            params[key] = variants
    return conditions



def bat_pos_cte_sql(legacy: bool = False, scope: str = "") -> str:
    """The bat_pos CTE: each batter's place in the order, from when he first stood at the crease (on strike or at the
    non-striker's end; on the same ball the striker comes first). Ranking by first ball faced put a No. 3 who came in
    on strike after an early wicket ahead of the non-striking opener, and left an opener run out before facing
    unranked. delivery_details spells non-strikers the old way ('V Kohli' beside bat 'Virat Kohli'), so both ends go
    through player_alias_map before ranking; rows come back keyed by the stored bat name, as the joins expect.
    `scope` (an 'AND ...' clause) limits it to the query's matches instead of the whole table.
    MATERIALIZED: Postgres guesses one row for a small side and ran the whole CTE again for every ball (Seattle Orcas:
    3,245 times, 38 s), so 13 of 21 team pages tried on 28 Dec 2026 timed out."""
    if legacy:  # one spelling per player in the legacy table
        return f"""bat_pos AS MATERIALIZED (
            SELECT match_id, innings, batter, DENSE_RANK() OVER (PARTITION BY match_id, innings ORDER BY MIN(k)) AS pos
            FROM (SELECT match_id, innings, batter, (over * 100 + ball) * 2 AS k FROM deliveries WHERE batter IS NOT NULL{scope}
                  UNION ALL
                  SELECT match_id, innings, non_striker, (over * 100 + ball) * 2 + 1 FROM deliveries WHERE non_striker IS NOT NULL{scope}) x
            GROUP BY match_id, innings, batter
        ),
        """
    canon = lambda col: f"COALESCE((SELECT am.canonical_name FROM player_alias_map am WHERE am.name_key = LOWER({col})), {col})"
    return f"""bat_pos AS MATERIALIZED (
            SELECT b.p_match, b.inns, b.bat, r.pos
            FROM (SELECT DISTINCT p_match, inns, bat FROM delivery_details WHERE bat IS NOT NULL{scope}) b
            JOIN (SELECT p_match, inns, who, DENSE_RANK() OVER (PARTITION BY p_match, inns ORDER BY MIN(k)) AS pos
                  FROM (SELECT p_match, inns, {canon("bat")} AS who, (over * 100 + ball) * 2 AS k
                        FROM delivery_details WHERE bat IS NOT NULL{scope}
                        UNION ALL
                        SELECT p_match, inns, {canon("non_striker")}, (over * 100 + ball) * 2 + 1
                        FROM delivery_details WHERE non_striker IS NOT NULL{scope}) x
                  GROUP BY p_match, inns, who) r
              ON r.p_match = b.p_match AND r.inns = b.inns AND r.who = {canon("b.bat")}
        ),
        """


def query_legacy_ungrouped(where_clause, params, limit, offset, db, merge_order=False):
    """Query legacy deliveries table for individual records.

    merge_order sorts the way merge_ungrouped_results does (year desc, then match, innings,
    over, ball), so the first N rows here are the first N this table contributes to a merge.
    """
    legacy_bowler_style_sql = get_legacy_bowler_style_sql()
    legacy_bowl_kind_sql = get_legacy_bowl_kind_sql(legacy_bowler_style_sql)
    order_by = (
        'EXTRACT(YEAR FROM m.date) DESC, d.match_id COLLATE "C", d.innings, d.over, d.ball'
        if merge_order else "m.date DESC, d.over, d.ball"
    )
    
    main_query = f"""
        SELECT 
            d.match_id,
            d.innings,
            d.over,
            d.ball,
            d.batter,
            d.bowler,
            d.runs_off_bat,
            d.runs_off_bat + d.extras as total_runs,
            d.batting_team,
            d.bowling_team,
            NULL as bat_hand,
            {legacy_bowler_style_sql} as bowl_style,
            {legacy_bowl_kind_sql} as bowl_kind,
            LOWER(CASE WHEN d.crease_combo = 'RHB_LHB' THEN 'LHB_RHB' ELSE d.crease_combo END) as crease_combo,
            NULL as line,
            NULL as length,
            NULL as shot,
            NULL as control,
            NULL as wagon_x,
            NULL as wagon_y,
            NULL as wagon_zone,
            d.wicket_type,
            m.venue,
            m.date,
            m.competition,
            EXTRACT(YEAR FROM m.date)::int as year,
            NULL as outcome
        FROM deliveries d
        JOIN matches m ON d.match_id = m.id
        LEFT JOIN players p ON p.name = d.bowler
        {where_clause}
        ORDER BY {order_by}
        LIMIT :limit
        OFFSET :offset
    """
    
    result = db.execute(text(main_query), params).fetchall()
    
    formatted_results = []
    for row in result:
        formatted_results.append({
            "match_id": row[0],
            "innings": row[1],
            "over": row[2],
            "ball": row[3],
            "batter": row[4],
            "bowler": row[5],
            "runs_off_bat": row[6],
            "total_runs": row[7],
            "batting_team": row[8],
            "bowling_team": row[9],
            "bat_hand": row[10],
            "bowl_style": row[11],
            "bowl_kind": row[12],
            "crease_combo": row[13],
            "line": row[14],
            "length": row[15],
            "shot": row[16],
            "control": row[17],
            "wagon_x": row[18],
            "wagon_y": row[19],
            "wagon_zone": row[20],
            "wicket_type": row[21],
            "venue": row[22],
            "date": row[23].isoformat() if row[23] else None,
            "competition": row[24],
            "year": row[25],
            "outcome": row[26]
        })
    
    # Count total
    count_query = f"""
        SELECT COUNT(*) 
        FROM deliveries d
        JOIN matches m ON d.match_id = m.id
        LEFT JOIN players p ON p.name = d.bowler
        {where_clause}
    """
    count_params = {k: v for k, v in params.items() if k not in ['limit', 'offset']}
    total_count = db.execute(text(count_query), count_params).scalar()
    
    return formatted_results, total_count


def query_legacy_grouped(where_clause, params, group_by, db, has_batter_filters=False, total_balls_override=None,
                         dimension_filters=None, side="bat", innings_marks=False):
    """
    Query legacy deliveries table for grouped/aggregated results.
    Returns fully calculated results matching the new table format.
    Match-context dimensions (group_by or dimension_filters) come from services/query_dimensions.build_legacy_ctes:
    scoped to the matches the query touches, joined per ball, filtered after the scope is taken (as on the new table).
    """
    grouping_columns = get_legacy_grouping_columns_map()
    ldims = query_dimensions.legacy_dimensions(competition_canonical_sql("m.competition"), side)
    for name, dim in ldims.items():
        grouping_columns[name] = dim.expr
    dimension_filters = dimension_filters or []
    dim_families = query_dimensions.needed_families(list(group_by) + [f[0] for f in dimension_filters], ldims)
    dim_ctes, dim_joins = query_dimensions.build_legacy_ctes(
        dim_families, f"FROM deliveries d JOIN matches m ON d.match_id = m.id LEFT JOIN players p ON p.name = d.bowler {where_clause}")
    
    dim_joins.extend(query_dimensions.context_joins(dim_families, competition_canonical_sql("m.competition"), legacy=True))

    # Build GROUP BY clause
    group_columns = []
    select_columns = []
    
    for col in group_by:
        db_column = grouping_columns.get(col, "NULL")
        group_columns.append(db_column)
        select_columns.append(f"{db_column} as {col}")
    
    # Filter out NULL columns from GROUP BY (can't group by NULL)
    valid_group_columns = [c for c in group_columns if c != "NULL"]
    if not valid_group_columns:
        # All requested columns are unavailable in legacy - return empty
        return [], 0
    
    group_by_clause = ", ".join(valid_group_columns)
    select_group_clause = ", ".join(select_columns)
    
    # Balls / runs / wickets / dots from the shared definitions, so pre-2015 rows mean the same
    # thing as the delivery_details rows they are merged with.
    ball_defs = sql_defs.legacy_defs(sql_defs.perspective_for(group_by, has_batter_filters), "d")
    
    query_params = {k: v for k, v in params.items() if k not in ['limit', 'offset', 'min_balls', 'max_balls', 'min_runs', 'max_runs', 'min_wickets', 'max_wickets']}
    scope_where = where_clause  # before the dimension filters, whose columns need the dimension joins
    if dimension_filters:
        where_clause = where_clause + " AND " + " AND ".join(
            query_dimensions.filter_sql(dimension_filters, {**ldims, **query_dimensions.FILTER_ONLY, "venue": query_dimensions.Dimension("m.venue", None, False)}, query_params, prefix="ldimf"))
    for name in sorted(set(group_by) & set(query_dimensions.SPARSE_DIMENSIONS)):
        where_clause = f"{where_clause} AND {ldims[name].expr} IS NOT NULL"
    dim_cte_prefix = (",\n        ".join(dim_ctes) + ",\n        ") if dim_ctes else ""
    dim_join = " ".join(dim_joins)

    # Single combined CTE — replaces total_balls_query + parent_query +
    # aggregation_query with one scan of `deliveries`. universe_balls and
    # parent_balls come from window functions in the same pass. No HAVING /
    # LIMIT applies here (route merges + filters downstream).
    if len(group_by) > 1:
        parent_partition_sql = f"SUM(g.balls) OVER (PARTITION BY g.{group_by[0]})"
    else:
        parent_partition_sql = "NULL::bigint"
    final_select_groups = ", ".join(f"g.{col} as {col}" for col in group_by)

    needs_bat_pos = "batting_position" in group_by or any(f[0] in ("batting_position", "batting_order") for f in dimension_filters)
    bat_pos_cte = ""
    bat_pos_join = ""
    if needs_bat_pos:
        bat_pos_cte = bat_pos_cte_sql(legacy=True)
        bat_pos_join = "LEFT JOIN bat_pos bp ON bp.match_id = d.match_id AND bp.innings = d.innings AND bp.batter = d.batter"

    needs_partner_canon = ("partnership" in group_by) or ("non_striker" in group_by)
    pa_join = ""
    if needs_partner_canon:
        pa_join = (
            "LEFT JOIN " + UNAMBIGUOUS_ALIASES + " pa_bat ON pa_bat.player_name = d.batter "
            "LEFT JOIN " + UNAMBIGUOUS_ALIASES + " pa_ns ON pa_ns.player_name = d.non_striker"
        )

    # Hundreds, five-fors and best scores: one more pass, an innings at a time (services/query_rank.py).
    marks_cte = marks_join = marks_select = ""
    if innings_marks:
        marks_cte = f"""innings_groups AS (
            SELECT {select_group_clause}, {ball_defs.runs_sum} as runs, {ball_defs.wickets_sum} as wickets
            FROM deliveries d
            JOIN matches m ON d.match_id = m.id
            LEFT JOIN players p ON p.name = d.bowler
            {bat_pos_join}
            {pa_join}
            {dim_join}
            {where_clause}
            GROUP BY {group_by_clause}, d.match_id, d.innings
        ), marks AS (
            SELECT {", ".join(group_by)}, {", ".join(f"{expr} as {name}" for name, (expr, _) in query_rank.INNINGS.items())}
            FROM innings_groups GROUP BY {", ".join(group_by)}
        ), """
        marks_join = "LEFT JOIN marks k ON " + " AND ".join(f"k.{c} IS NOT DISTINCT FROM g.{c}" for c in group_by)
        marks_select = "".join(f", k.{name} as {name}" for name in query_rank.INNINGS)

    combined_query = f"""
        WITH {dim_cte_prefix}{bat_pos_cte}{marks_cte}all_groups AS (
            SELECT
                {select_group_clause},
                {ball_defs.balls_sum} as balls,
                COUNT(DISTINCT (d.match_id, d.innings)) as innings_count,
                {ball_defs.runs_sum} as runs,
                {ball_defs.wickets_sum} as wickets,
                {ball_defs.dots_sum} as dots,
                SUM(CASE WHEN d.runs_off_bat IN (4, 6) THEN 1 ELSE 0 END) as boundaries,
                SUM(CASE WHEN d.runs_off_bat = 4 THEN 1 ELSE 0 END) as fours,
                SUM(CASE WHEN d.runs_off_bat = 6 THEN 1 ELSE 0 END) as sixes
            FROM deliveries d
            JOIN matches m ON d.match_id = m.id
            LEFT JOIN players p ON p.name = d.bowler
            {bat_pos_join}
            {pa_join}
            {dim_join}
            {where_clause}
            GROUP BY {group_by_clause}
        )
        SELECT
            {final_select_groups},
            g.balls, g.innings_count, g.runs, g.wickets,
            g.dots, g.boundaries, g.fours, g.sixes,
            SUM(g.balls) OVER () as universe_balls,
            {parent_partition_sql} as parent_balls{marks_select}
        FROM all_groups g
        {marks_join}
        ORDER BY g.balls DESC
    """

    result = db.execute(text(combined_query), query_params).fetchall()

    formatted_results = []
    universe_balls = 0
    n = len(group_by)
    for row in result:
        row_dict = {col: row[i] for i, col in enumerate(group_by)}
        balls = row[n] or 0
        innings_count = row[n + 1] or 0
        runs = row[n + 2] or 0
        wickets = row[n + 3] or 0
        dots = row[n + 4] or 0
        boundaries = row[n + 5] or 0
        fours = row[n + 6] or 0
        sixes = row[n + 7] or 0
        universe_balls = row[n + 8] or 0
        parent_balls = row[n + 9]

        # total_balls_override (if supplied) wins for percent_balls denom —
        # caller may want a different universe than this query's WHERE.
        denominator = total_balls_override if total_balls_override is not None else universe_balls

        if len(group_by) > 1 and parent_balls is not None and parent_balls > 0:
            percent_balls = round((balls / parent_balls) * 100, 2)
        elif denominator > 0:
            percent_balls = round((balls / denominator) * 100, 2)
        else:
            percent_balls = 0

        row_dict.update({
            "balls": balls,
            "innings_count": innings_count,
            "runs": runs,
            "wickets": wickets,
            "dots": dots,
            "boundaries": boundaries,
            "fours": fours,
            "sixes": sixes,
            "average": round(runs / wickets, 2) if wickets > 0 else None,
            "strike_rate": round((runs * 100.0) / balls, 2) if balls > 0 else 0,
            "balls_per_dismissal": round(balls / wickets, 2) if wickets > 0 else None,
            "dot_percentage": round((dots * 100.0) / balls, 2) if balls > 0 else 0,
            "boundary_percentage": round((boundaries * 100.0) / balls, 2) if balls > 0 else 0,
            "percent_balls": percent_balls,
            # control_percentage intentionally omitted — not in legacy schema
        })
        if innings_marks:
            row_dict.update({name: int(row._mapping[name] or 0) for name in query_rank.INNINGS})
        formatted_results.append(row_dict)

    # Empty result: window functions had no rows to evaluate. Fallback only
    # when caller didn't supply an override.
    if not formatted_results and total_balls_override is None:
        fallback_query = f"""
            SELECT COUNT(*)
            FROM deliveries d
            JOIN matches m ON d.match_id = m.id
            LEFT JOIN players p ON p.name = d.bowler
            {scope_where}
        """
        # The scope's balls: the dimension filter's columns live in CTEs this count doesn't build.
        universe_balls = db.execute(text(fallback_query), {k: v for k, v in query_params.items()
                                                           if not k.startswith("ldimf")}).scalar() or 0

    total_balls = total_balls_override if total_balls_override is not None else universe_balls
    return formatted_results, total_balls


def get_legacy_total_balls(where_clause, params, db):
    """Get total ball count from legacy table for a given WHERE clause."""
    count_query = f"""
        SELECT COUNT(*) 
        FROM deliveries d
        JOIN matches m ON d.match_id = m.id
        LEFT JOIN players p ON p.name = d.bowler
        {where_clause}
    """
    count_params = {k: v for k, v in params.items() if k not in ['limit', 'offset', 'min_balls', 'max_balls', 'min_runs', 'max_runs', 'min_wickets', 'max_wickets']}
    return db.execute(text(count_query), count_params).scalar()


# =============================================================================
# MERGE FUNCTIONS FOR COMBINING RESULTS FROM BOTH TABLES
# =============================================================================

class _CanonicalNames(dict):
    """Any stored spelling -> canonical name, matched case-insensitively (keys are lower-case)."""

    def get(self, name, default=None):  # type: ignore[override]
        if not isinstance(name, str):
            return default
        return super().get(name.lower(), default)


def load_player_aliases_for_merge(db) -> Dict[str, str]:
    """
    Spelling -> canonical name, for normalising merged rows.

    Reads player_alias_map (migration 011), the same lookup the stats modes group by. The raw
    player_aliases table has no uniqueness: "DJ Bravo" has rows for both Dwayne and Darren Bravo,
    so a dict built from it kept whichever row came last and could file one player's legacy
    balls under another. The map leaves ambiguous spellings unmapped instead.
    """
    try:
        rows = db.execute(text("SELECT name_key, canonical_name FROM player_alias_map")).fetchall()
        return _CanonicalNames({row[0]: row[1] for row in rows})
    except Exception as e:
        logger.warning(f"Error loading player aliases: {e}")
        return _CanonicalNames()


def normalize_player_name_for_merge(name: str, player_aliases_map: Dict[str, str]) -> str:
    """
    Normalize a player name to the canonical (new) form for merging.
    Uses pre-loaded aliases map for efficiency.
    """
    if not name:
        return name
    # If name is in aliases map (old name -> new name), use the new name
    return player_aliases_map.get(name, name)


def normalize_partnership_for_merge(value: str, player_aliases_map: Dict[str, str]) -> str:
    """
    Normalize a "X & Y" partnership string by canonicalizing each side and
    sorting alphabetically so (Kohli, ABD) and (ABD, Kohli) collapse to one
    group. Also handles the legacy/new name split: a partnership with a
    legacy name on either side is brought into the canonical form.
    """
    if not value or '&' not in value:
        return value
    parts = [p.strip() for p in value.split('&', 1)]
    if len(parts) != 2:
        return value
    a = normalize_player_name_for_merge(parts[0], player_aliases_map)
    b = normalize_player_name_for_merge(parts[1], player_aliases_map)
    a, b = sorted([a, b])
    return f"{a} & {b}"


# Upper bound on delivery_details groups fetched for a merge with the legacy table. Beyond it
# the response carries a warning rather than silently partial totals.
MERGE_GROUP_FETCH_CAP = 50_000


def _source_page_params(limit: int, offset: int, merging: bool, grouped: bool) -> Dict[str, int]:
    """LIMIT/OFFSET one source table's query runs with (see the merge comment in the service)."""
    if not merging:
        return {"limit": min(limit, 10000), "offset": offset}
    if grouped:
        return {"limit": MERGE_GROUP_FETCH_CAP, "offset": 0}
    return {"limit": offset + limit, "offset": 0}


def _apply_group_thresholds(rows, min_balls, max_balls, min_runs, max_runs, min_wickets, max_wickets,
                            metric_thresholds=None):
    """Apply the query builder's min/max group thresholds (and any metric thresholds, see
    services/metric_thresholds) to already-aggregated rows."""
    bounds = [
        ("balls", min_balls, max_balls),
        ("runs", min_runs, max_runs),
        ("wickets", min_wickets, max_wickets),
    ]
    for key, lo, hi in bounds:
        if lo is not None:
            rows = [r for r in rows if (r.get(key) or 0) >= lo]
        if hi is not None:
            rows = [r for r in rows if (r.get(key) or 0) <= hi]
    if metric_thresholds:
        from services.metric_thresholds import row_passes
        rows = [r for r in rows if row_passes(r, metric_thresholds)]
    return rows


def merge_grouped_results(
    new_results: List[Dict], 
    legacy_results: List[Dict], 
    group_by: List[str],
    player_aliases_map: Dict[str, str],
    total_balls: int
) -> List[Dict]:
    """
    Merge grouped results from both tables, combining rows with matching group keys.
    Recalculates derived metrics after merging raw counts.
    For multi-level groupings, percent_balls is relative to parent group.
    """
    if not legacy_results:
        return new_results

    def _normalize_row(row: Dict) -> None:
        if 'batter' in row and row.get('batter'):
            row['batter'] = normalize_player_name_for_merge(row['batter'], player_aliases_map)
        if 'bowler' in row and row.get('bowler'):
            row['bowler'] = normalize_player_name_for_merge(row['bowler'], player_aliases_map)
        if 'non_striker' in row and row.get('non_striker'):
            row['non_striker'] = normalize_player_name_for_merge(row['non_striker'], player_aliases_map)
        if 'partnership' in row and row.get('partnership'):
            row['partnership'] = normalize_partnership_for_merge(row['partnership'], player_aliases_map)
        if 'crease_combo' in row and row.get('crease_combo'):
            row['crease_combo'] = row['crease_combo'].lower()

    def make_group_key(row: Dict) -> tuple:
        """Create a hashable key from grouping columns."""
        key_parts = []
        for col in group_by:
            val = row.get(col)
            if col in ('batter', 'bowler', 'non_striker') and val:
                val = normalize_player_name_for_merge(val, player_aliases_map)
            elif col == 'partnership' and val:
                val = normalize_partnership_for_merge(val, player_aliases_map)
            elif col == 'crease_combo' and val:
                val = val.lower()
            key_parts.append(str(val) if val is not None else '')
        return tuple(key_parts)

    if not new_results:
        for row in legacy_results:
            _normalize_row(row)
        # Legacy groups by the raw stored spelling; once normalised, two spellings of one player
        # share a key and must be combined below rather than returned as duplicate rows.
        keys = [make_group_key(row) for row in legacy_results]
        if len(set(keys)) == len(keys):
            return legacy_results

    count_fields = ('balls', 'innings_count', 'runs', 'wickets', 'dots', 'boundaries', 'fours', 'sixes')
    merged = {}
    # New results first, so their non-additive fields (control_percentage, metrics) are kept.
    # Any two rows with the same normalised key are combined, from either table.
    for is_legacy, row in [*((False, r) for r in new_results), *((True, r) for r in legacy_results)]:
        if is_legacy:
            _normalize_row(row)
        key = make_group_key(row)
        if key in merged:
            existing = merged[key]
            for field in count_fields:
                existing[field] = (existing.get(field) or 0) + (row.get(field) or 0)
            for field, (_, add) in query_rank.INNINGS.items():
                if field in existing or field in row:
                    existing[field] = add([existing.get(field) or 0, row.get(field) or 0])
            # Tagged-ball counts add like balls; pre-2015 legacy rows carry no tags (0), which is
            # exactly what lowers a merged row's coverage.
            for field in {f for f in (*existing, *row) if f.endswith("_tagged")}:
                existing[field] = (existing.get(field) or 0) + (row.get(field) or 0)
        else:
            merged[key] = row.copy()
    
    # Convert to list
    result_list = list(merged.values())
    
    # For multi-level grouping, compute parent totals from merged data
    parent_totals = {}
    if len(group_by) > 1:
        for row in result_list:
            parent_key = str(row.get(group_by[0]))
            parent_totals[parent_key] = parent_totals.get(parent_key, 0) + (row.get('balls') or 0)
    
    # Recalculate derived metrics for all rows
    for row in result_list:
        balls = row.get('balls', 0)
        runs = row.get('runs', 0)
        wickets = row.get('wickets', 0)
        dots = row.get('dots', 0)
        boundaries = row.get('boundaries', 0)
        
        # Calculate percent_balls relative to parent group (for multi-level) or total (for single-level)
        if len(group_by) > 1 and parent_totals:
            parent_key = str(row.get(group_by[0]))
            parent_balls = parent_totals.get(parent_key, total_balls)
            row['percent_balls'] = round((balls / parent_balls) * 100, 2) if parent_balls > 0 else 0
        else:
            row['percent_balls'] = round((balls / total_balls) * 100, 2) if total_balls > 0 else 0
        
        # Recalculate other metrics
        row['average'] = round(runs / wickets, 2) if wickets > 0 else None
        row['strike_rate'] = round((runs * 100.0) / balls, 2) if balls > 0 else 0
        row['balls_per_dismissal'] = round(balls / wickets, 2) if wickets > 0 else None
        row['dot_percentage'] = round((dots * 100.0) / balls, 2) if balls > 0 else 0
        row['boundary_percentage'] = round((boundaries * 100.0) / balls, 2) if balls > 0 else 0
        
        # control_percentage stays as-is from new data (will be None if only legacy)
        _attach_coverage(row, [f[:-len("_tagged")] for f in list(row) if f.endswith("_tagged")])
    
    # Sort by balls descending
    result_list.sort(key=lambda x: x.get('balls', 0), reverse=True)
    
    return result_list


def merge_ungrouped_results(
    new_results: List[Dict],
    legacy_results: List[Dict],
    player_aliases_map: Dict[str, str]
) -> List[Dict]:
    """
    Merge ungrouped (individual delivery) results from both tables.
    Simply concatenates and sorts by date/time.
    """
    # Normalize legacy player names
    for row in legacy_results:
        if row.get('batter'):
            row['batter'] = normalize_player_name_for_merge(row['batter'], player_aliases_map)
        if row.get('bowler'):
            row['bowler'] = normalize_player_name_for_merge(row['bowler'], player_aliases_map)
        if row.get('non_striker'):
            row['non_striker'] = normalize_player_name_for_merge(row['non_striker'], player_aliases_map)
    
    # Combine and sort by year desc, then match/innings/over/ball
    combined = new_results + legacy_results
    combined.sort(
        key=lambda x: (
            -(x.get('year') or 0),
            x.get('match_id') or '',
            x.get('innings') or 0,
            x.get('over') or 0,
            x.get('ball') or 0
        )
    )
    
    return combined


def _normalize_lower_list(values: List[str]) -> List[str]:
    return [str(v).strip().lower() for v in (values or []) if str(v).strip()]


def _validate_enum_list(values: List[str], allowed: Set[str], field_name: str) -> List[str]:
    normalized = _normalize_lower_list(values)
    invalid = sorted({v for v in normalized if v not in allowed})
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} values: {invalid}")
    return normalized


def _expand_team_canonical_tokens(team_names: List[str]) -> List[str]:
    tokens = set()
    for team in team_names or []:
        for variation in get_all_team_name_variations(team):
            lowered = variation.lower()
            tokens.add(TEAM_CANONICAL_MAP.get(lowered, lowered))
        lowered_team = str(team).lower()
        tokens.add(TEAM_CANONICAL_MAP.get(lowered_team, lowered_team))
    return list(tokens)


def _validate_chase_filter_consistency(
    chase_outcome: List[str],
    is_chase: Optional[bool],
    innings: Optional[int],
    fmt: Optional[str] = None,
) -> None:
    if not chase_outcome:
        return
    if is_chase is False:
        raise HTTPException(
            status_code=400,
            detail="chase_outcome cannot be used when is_chase=false",
        )
    chases = {"TEST": (4,), "ALL": (2, 4)}.get((fmt or "").upper(), (2,))
    if innings is not None and innings not in chases:
        raise HTTPException(
            status_code=400,
            detail=f"chase_outcome requires innings={' or '.join(map(str, chases))} (or omit innings)",
        )


def _match_context_warning(match_context_used: bool) -> List[str]:
    if not match_context_used:
        return []
    return [
        "Team names are normalized for winner/batting/bowling comparison. Unresolved mismatches are classified as no_result."
    ]


def query_batting_stats_service(
    venue: Optional[str],
    start_date: Optional[date],
    end_date: Optional[date],
    leagues: List[str],
    teams: List[str],
    batting_teams: List[str],
    bowling_teams: List[str],
    players: List[str],
    batters: List[str],
    bowlers: List[str],
    innings: Optional[int],
    group_by: List[str],
    min_balls: Optional[int],
    max_balls: Optional[int],
    min_runs: Optional[int],
    max_runs: Optional[int],
    limit: int,
    offset: int,
    include_international: bool,
    top_teams: Optional[int],
    match_outcome: List[str],
    is_chase: Optional[bool],
    chase_outcome: List[str],
    toss_decision: List[str],
    db,
    fmt: str = "ALL",
    gender: str = "male",
):
    if bowlers:
        raise HTTPException(status_code=400, detail="bowlers filter is unsupported for query_mode=batting_stats")

    allowed_group_by = {
        # "format" so a cross-format query can split rows instead of blending T20 with ODI.
        "format", "venue", "competition", "year", "batting_team", "bowling_team",
        "batter", "innings", "match_outcome", "chase_outcome", "toss_decision",
        "match_id", "toss_match_outcome"
    }
    invalid_group_by = [c for c in group_by if c not in allowed_group_by]
    if invalid_group_by:
        raise HTTPException(status_code=400, detail=f"Invalid group_by columns for batting_stats: {invalid_group_by}")

    _validate_chase_filter_consistency(chase_outcome, is_chase, innings, fmt)
    match_outcome = _validate_enum_list(match_outcome, VALID_MATCH_OUTCOMES, "match_outcome")
    chase_outcome = _validate_enum_list(chase_outcome, VALID_MATCH_OUTCOMES, "chase_outcome")
    toss_decision = _validate_enum_list(toss_decision, VALID_TOSS_DECISIONS, "toss_decision")

    batting_team_expr = "bs.batting_team"
    bowling_team_expr = f"""(
        CASE
            WHEN {get_team_canonical_sql('bs.batting_team')} = {get_team_canonical_sql('m.team1')} THEN m.team2
            WHEN {get_team_canonical_sql('bs.batting_team')} = {get_team_canonical_sql('m.team2')} THEN m.team1
            ELSE NULL
        END
    )"""
    match_outcome_sql = get_match_outcome_sql(
        batting_team_expr=batting_team_expr,
        bowling_team_expr=bowling_team_expr,
        winner_expr="m.winner",
        outcome_json_expr="m.outcome",
    )
    chase_outcome_sql = get_chase_outcome_sql("bs.innings", match_outcome_sql, chase_innings(fmt, "bs"))

    conditions = ["1=1"]
    params = {"limit": min(limit, 10000), "offset": offset}
    # Scope to the requested format: these modes never received it, so a T20 query grouped by
    # competition also returned ODI and Champions Trophy rows.
    if fmt and fmt != "ALL":
        conditions.append("bs.format = :fmt")
        params["fmt"] = fmt
    if gender:
        conditions.append("bs.gender = :gender")
        params["gender"] = gender

    if venue:
        params["venue_aliases"] = get_venue_aliases(venue)
        conditions.append("m.venue = ANY(:venue_aliases)")
    if start_date:
        conditions.append("m.date >= :start_date")
        params["start_date"] = start_date
    if end_date:
        conditions.append("m.date <= :end_date")
        params["end_date"] = end_date

    competition_conditions = []
    if leagues:
        expanded_leagues = expand_league_abbreviations(leagues)
        competition_conditions.append("(m.match_type = 'league' AND m.competition = ANY(:leagues))")
        params["leagues"] = expanded_leagues
    if include_international:
        if top_teams:
            top_team_list = INTERNATIONAL_TEAMS_RANKED[:top_teams]
            competition_conditions.append(
                "(m.match_type = 'international' AND m.team1 = ANY(:top_teams) AND m.team2 = ANY(:top_teams))"
            )
            params["top_teams"] = top_team_list
        else:
            competition_conditions.append("m.match_type = 'international'")
    if competition_conditions:
        conditions.append("(" + " OR ".join(competition_conditions) + ")")

    if teams:
        params["teams_tokens"] = _expand_team_canonical_tokens(teams)
        conditions.append(
            f"({get_team_canonical_sql('bs.batting_team')} = ANY(:teams_tokens) OR {get_team_canonical_sql(bowling_team_expr)} = ANY(:teams_tokens))"
        )
    if batting_teams:
        params["batting_teams_tokens"] = _expand_team_canonical_tokens(batting_teams)
        conditions.append(f"{get_team_canonical_sql('bs.batting_team')} = ANY(:batting_teams_tokens)")
    if bowling_teams:
        params["bowling_teams_tokens"] = _expand_team_canonical_tokens(bowling_teams)
        conditions.append(f"{get_team_canonical_sql(bowling_team_expr)} = ANY(:bowling_teams_tokens)")

    if players:
        conditions.append(_stats_player_condition("bs.striker", "bs.pid", players, db, params, "players"))
    if batters:
        conditions.append(_stats_player_condition("bs.striker", "bs.pid", batters, db, params, "batters"))

    if innings:
        conditions.append("bs.innings = :innings")
        params["innings"] = innings
    if is_chase is True:
        conditions.append(f"bs.innings = {chase_innings(fmt, 'bs')}")
    elif is_chase is False:
        conditions.append(f"bs.innings != {chase_innings(fmt, 'bs')}")
    if match_outcome:
        conditions.append(f"{match_outcome_sql} = ANY(:match_outcome)")
        params["match_outcome"] = match_outcome
    if chase_outcome:
        conditions.append(f"bs.innings = {chase_innings(fmt, 'bs')}")
        conditions.append(f"{chase_outcome_sql} = ANY(:chase_outcome)")
        params["chase_outcome"] = chase_outcome
    if toss_decision:
        conditions.append("LOWER(COALESCE(m.toss_decision, '')) = ANY(:toss_decision)")
        params["toss_decision"] = toss_decision

    where_clause = "WHERE " + " AND ".join(conditions)
    filters_applied = {
        "query_mode": "batting_stats",
        "venue": venue,
        "start_date": start_date.isoformat() if start_date else None,
        "end_date": end_date.isoformat() if end_date else None,
        "leagues": leagues,
        "teams": teams,
        "batting_teams": batting_teams,
        "bowling_teams": bowling_teams,
        "players": players,
        "batters": batters,
        "innings": innings,
        "is_chase": is_chase,
        "match_outcome": match_outcome,
        "chase_outcome": chase_outcome,
        "toss_decision": toss_decision,
        "group_by": group_by,
    }
    warnings = _match_context_warning(match_context_requested(match_outcome, is_chase, chase_outcome, toss_decision, group_by))

    if not group_by:
        main_query = f"""
            SELECT
                bs.match_id,
                m.date,
                m.venue,
                m.competition,
                bs.innings,
                bs.striker AS batter,
                bs.batting_team,
                {bowling_team_expr} AS bowling_team,
                bs.runs,
                bs.balls_faced,
                bs.wickets AS dismissals,
                bs.fours,
                bs.sixes,
                bs.dots,
                bs.strike_rate,
                {match_outcome_sql} AS match_outcome,
                {chase_outcome_sql} AS chase_outcome,
                LOWER(COALESCE(m.toss_decision, '')) AS toss_decision
            FROM batting_stats bs
            JOIN matches m ON m.id = bs.match_id
            {where_clause}
            ORDER BY m.date DESC, bs.match_id
            LIMIT :limit
            OFFSET :offset
        """
        result = db.execute(text(main_query), params).fetchall()
        formatted = [
            {
                "match_id": row[0],
                "date": row[1].isoformat() if row[1] else None,
                "venue": row[2],
                "competition": row[3],
                "innings": row[4],
                "batter": row[5],
                "batting_team": row[6],
                "bowling_team": row[7],
                "runs": row[8],
                "balls_faced": row[9],
                "dismissals": row[10],
                "fours": row[11],
                "sixes": row[12],
                "dots": row[13],
                "strike_rate": float(row[14]) if row[14] is not None else 0.0,
                "match_outcome": row[15],
                "chase_outcome": row[16],
                "toss_decision": row[17],
            }
            for row in result
        ]
        count_query = f"""
            SELECT COUNT(*)
            FROM batting_stats bs
            JOIN matches m ON m.id = bs.match_id
            {where_clause}
        """
        count_params = {k: v for k, v in params.items() if k not in ["limit", "offset"]}
        total_count = db.execute(text(count_query), count_params).scalar() or 0
        return {
            "data": formatted,
            "metadata": {
                "total_matching_rows": total_count,
                "total_innings_in_query": total_count,
                "returned_rows": len(formatted),
                "limit": limit,
                "offset": offset,
                "has_more": total_count > (offset + len(formatted)),
                "filters_applied": filters_applied,
                "query_mode_used": "batting_stats",
                "data_source": "batting_stats",
                "warnings": warnings,
                "note": "Innings-level batting statistics",
            }
        }

    grouping_columns = {
        "format": "bs.format",
        "venue": "m.venue",
        "competition": competition_canonical_sql("m.competition"),
        "year": "EXTRACT(YEAR FROM m.date)",
        "batting_team": "bs.batting_team",
        "bowling_team": bowling_team_expr,
        # Canonical name, so a player stored under both naming conventions aggregates as one
        # row instead of two. See services/player_aliases.ALIAS_MAP_CTE.
        "batter": "COALESCE(pi_s.display_name, am.canonical_name, bs.striker)",  # by id first (migration 027)
        "innings": "bs.innings",
        "match_id": "bs.match_id",
        "match_outcome": match_outcome_sql,
        "chase_outcome": chase_outcome_sql,
        "toss_decision": "LOWER(COALESCE(m.toss_decision, ''))",
        "toss_match_outcome": get_toss_match_outcome_sql("m.toss_winner", "m.winner", "m.outcome"),
    }
    group_cols = [grouping_columns[c] for c in group_by]
    select_cols = [f"{grouping_columns[c]} AS {c}" for c in group_by]
    group_by_clause = ", ".join(group_cols)
    select_group_clause = ", ".join(select_cols)

    # The canonical-name expression only resolves if the alias CTE and its join are in scope.
    # Added only when a player column is actually grouped on, so other groupings pay nothing.
    needs_alias = any("am.canonical_name" in col for col in group_cols)
    alias_cte = f"WITH {ALIAS_MAP_CTE}" if needs_alias else ""
    alias_join = (alias_map_join_sql("bs.striker") + " LEFT JOIN player_identity pi_s ON pi_s.pid = bs.pid") if needs_alias else ""

    having_conditions = []
    if min_balls is not None:
        having_conditions.append("SUM(bs.balls_faced) >= :min_balls")
        params["min_balls"] = min_balls
    if max_balls is not None:
        having_conditions.append("SUM(bs.balls_faced) <= :max_balls")
        params["max_balls"] = max_balls
    if min_runs is not None:
        having_conditions.append("SUM(bs.runs) >= :min_runs")
        params["min_runs"] = min_runs
    if max_runs is not None:
        having_conditions.append("SUM(bs.runs) <= :max_runs")
        params["max_runs"] = max_runs
    having_conditions.append("(SUM(bs.runs) > 0 OR SUM(bs.balls_faced) > 0)")
    having_clause = "HAVING " + " AND ".join(having_conditions) if having_conditions else ""

    aggregation_query = f"""
        {alias_cte}
        SELECT
            {select_group_clause},
            COUNT(*) AS innings_count,
            SUM(bs.runs) AS runs,
            SUM(bs.balls_faced) AS balls_faced,
            SUM(bs.wickets) AS dismissals,
            SUM(bs.fours) AS fours,
            SUM(bs.sixes) AS sixes,
            SUM(bs.dots) AS dots,
            CASE WHEN SUM(bs.balls_faced) > 0 THEN (SUM(bs.runs)::DECIMAL * 100.0) / SUM(bs.balls_faced) ELSE 0 END AS strike_rate,
            CASE WHEN SUM(bs.wickets) > 0 THEN SUM(bs.runs)::DECIMAL / SUM(bs.wickets) ELSE NULL END AS average
        FROM batting_stats bs
        JOIN matches m ON m.id = bs.match_id
        {alias_join}
        {where_clause}
        GROUP BY {group_by_clause}
        {having_clause}
        -- Group columns break ties on innings_count. Without them equally-played players come
        -- back in whatever order the plan produces, so an unrelated change -- adding a join,
        -- say -- silently reshuffles the leaderboard.
        ORDER BY innings_count DESC, {group_by_clause}
        LIMIT :limit
        OFFSET :offset
    """
    result = db.execute(text(aggregation_query), params).fetchall()
    formatted = []
    for row in result:
        payload = {col: row[i] for i, col in enumerate(group_by)}
        s = len(group_by)
        payload.update({
            "innings_count": row[s],
            "runs": row[s + 1],
            "balls_faced": row[s + 2],
            "dismissals": row[s + 3],
            "fours": row[s + 4],
            "sixes": row[s + 5],
            "dots": row[s + 6],
            "strike_rate": round(float(row[s + 7]), 2) if row[s + 7] is not None else 0.0,
            "average": round(float(row[s + 8]), 2) if row[s + 8] is not None else None,
        })
        formatted.append(payload)

    count_query = f"""
        {alias_cte}
        SELECT COUNT(*) FROM (
            SELECT {group_by_clause}
            FROM batting_stats bs
            JOIN matches m ON m.id = bs.match_id
            {alias_join}
            {where_clause}
            GROUP BY {group_by_clause}
            {having_clause}
        ) grouped_count
    """
    count_params = {k: v for k, v in params.items() if k not in ["limit", "offset"]}
    total_groups = db.execute(text(count_query), count_params).scalar() or 0
    innings_total_query = f"""
        {alias_cte}
        SELECT COALESCE(SUM(innings_count), 0) FROM (
            SELECT COUNT(*) AS innings_count
            FROM batting_stats bs
            JOIN matches m ON m.id = bs.match_id
            {alias_join}
            {where_clause}
            GROUP BY {group_by_clause}
            {having_clause}
        ) grouped_innings
    """
    total_innings_in_query = db.execute(text(innings_total_query), count_params).scalar() or 0
    return {
        "data": formatted,
        "summary_data": None,
        "percentages": None,
        "metadata": {
            "total_groups": total_groups,
            "total_innings_in_query": total_innings_in_query,
            "returned_groups": len(formatted),
            "limit": limit,
            "offset": offset,
            "has_more": total_groups > (offset + len(formatted)),
            "grouped_by": group_by,
            "filters_applied": filters_applied,
            "has_summaries": False,
            "query_mode_used": "batting_stats",
            "data_source": "batting_stats",
            "warnings": warnings,
            "note": "Grouped innings-level batting statistics",
        },
    }


def query_bowling_stats_service(
    venue: Optional[str],
    start_date: Optional[date],
    end_date: Optional[date],
    leagues: List[str],
    teams: List[str],
    batting_teams: List[str],
    bowling_teams: List[str],
    players: List[str],
    batters: List[str],
    bowlers: List[str],
    innings: Optional[int],
    group_by: List[str],
    min_balls: Optional[int],
    max_balls: Optional[int],
    min_runs: Optional[int],
    max_runs: Optional[int],
    min_wickets: Optional[int],
    max_wickets: Optional[int],
    limit: int,
    offset: int,
    include_international: bool,
    top_teams: Optional[int],
    match_outcome: List[str],
    is_chase: Optional[bool],
    chase_outcome: List[str],
    toss_decision: List[str],
    db,
    fmt: str = "ALL",
    gender: str = "male",
):
    if batters:
        raise HTTPException(status_code=400, detail="batters filter is unsupported for query_mode=bowling_stats")

    allowed_group_by = {
        # "format" so a cross-format query can split rows instead of blending T20 with ODI.
        "format", "venue", "competition", "year", "batting_team", "bowling_team",
        "bowler", "innings", "match_outcome", "chase_outcome", "toss_decision",
        "match_id", "toss_match_outcome"
    }
    invalid_group_by = [c for c in group_by if c not in allowed_group_by]
    if invalid_group_by:
        raise HTTPException(status_code=400, detail=f"Invalid group_by columns for bowling_stats: {invalid_group_by}")

    _validate_chase_filter_consistency(chase_outcome, is_chase, innings, fmt)
    match_outcome = _validate_enum_list(match_outcome, VALID_MATCH_OUTCOMES, "match_outcome")
    chase_outcome = _validate_enum_list(chase_outcome, VALID_MATCH_OUTCOMES, "chase_outcome")
    toss_decision = _validate_enum_list(toss_decision, VALID_TOSS_DECISIONS, "toss_decision")

    bowling_team_expr = "bs.bowling_team"
    batting_team_expr = f"""(
        CASE
            WHEN {get_team_canonical_sql('bs.bowling_team')} = {get_team_canonical_sql('m.team1')} THEN m.team2
            WHEN {get_team_canonical_sql('bs.bowling_team')} = {get_team_canonical_sql('m.team2')} THEN m.team1
            ELSE NULL
        END
    )"""
    match_outcome_sql = get_match_outcome_sql(
        batting_team_expr=batting_team_expr,
        bowling_team_expr=bowling_team_expr,
        winner_expr="m.winner",
        outcome_json_expr="m.outcome",
    )
    chase_outcome_sql = get_chase_outcome_sql("bs.innings", match_outcome_sql, chase_innings(fmt, "bs"))

    conditions = ["1=1"]
    params = {"limit": min(limit, 10000), "offset": offset}
    # Scope to the requested format: these modes never received it, so a T20 query grouped by
    # competition also returned ODI and Champions Trophy rows.
    if fmt and fmt != "ALL":
        conditions.append("bs.format = :fmt")
        params["fmt"] = fmt
    if gender:
        conditions.append("bs.gender = :gender")
        params["gender"] = gender

    if venue:
        params["venue_aliases"] = get_venue_aliases(venue)
        conditions.append("m.venue = ANY(:venue_aliases)")
    if start_date:
        conditions.append("m.date >= :start_date")
        params["start_date"] = start_date
    if end_date:
        conditions.append("m.date <= :end_date")
        params["end_date"] = end_date

    competition_conditions = []
    if leagues:
        expanded_leagues = expand_league_abbreviations(leagues)
        competition_conditions.append("(m.match_type = 'league' AND m.competition = ANY(:leagues))")
        params["leagues"] = expanded_leagues
    if include_international:
        if top_teams:
            top_team_list = INTERNATIONAL_TEAMS_RANKED[:top_teams]
            competition_conditions.append(
                "(m.match_type = 'international' AND m.team1 = ANY(:top_teams) AND m.team2 = ANY(:top_teams))"
            )
            params["top_teams"] = top_team_list
        else:
            competition_conditions.append("m.match_type = 'international'")
    if competition_conditions:
        conditions.append("(" + " OR ".join(competition_conditions) + ")")

    if teams:
        params["teams_tokens"] = _expand_team_canonical_tokens(teams)
        conditions.append(
            f"({get_team_canonical_sql('bs.bowling_team')} = ANY(:teams_tokens) OR {get_team_canonical_sql(batting_team_expr)} = ANY(:teams_tokens))"
        )
    if batting_teams:
        params["batting_teams_tokens"] = _expand_team_canonical_tokens(batting_teams)
        conditions.append(f"{get_team_canonical_sql(batting_team_expr)} = ANY(:batting_teams_tokens)")
    if bowling_teams:
        params["bowling_teams_tokens"] = _expand_team_canonical_tokens(bowling_teams)
        conditions.append(f"{get_team_canonical_sql('bs.bowling_team')} = ANY(:bowling_teams_tokens)")

    if players:
        conditions.append(_stats_player_condition("bs.bowler", "bs.pid", players, db, params, "players"))
    if bowlers:
        conditions.append(_stats_player_condition("bs.bowler", "bs.pid", bowlers, db, params, "bowlers"))

    if innings:
        conditions.append("bs.innings = :innings")
        params["innings"] = innings
    if is_chase is True:
        conditions.append(f"bs.innings = {chase_innings(fmt, 'bs')}")
    elif is_chase is False:
        conditions.append(f"bs.innings != {chase_innings(fmt, 'bs')}")
    if match_outcome:
        conditions.append(f"{match_outcome_sql} = ANY(:match_outcome)")
        params["match_outcome"] = match_outcome
    if chase_outcome:
        conditions.append(f"bs.innings = {chase_innings(fmt, 'bs')}")
        conditions.append(f"{chase_outcome_sql} = ANY(:chase_outcome)")
        params["chase_outcome"] = chase_outcome
    if toss_decision:
        conditions.append("LOWER(COALESCE(m.toss_decision, '')) = ANY(:toss_decision)")
        params["toss_decision"] = toss_decision
    if not group_by:
        if min_wickets is not None:
            conditions.append("bs.wickets >= :min_wickets")
            params["min_wickets"] = min_wickets
        if max_wickets is not None:
            conditions.append("bs.wickets <= :max_wickets")
            params["max_wickets"] = max_wickets

    where_clause = "WHERE " + " AND ".join(conditions)
    filters_applied = {
        "query_mode": "bowling_stats",
        "venue": venue,
        "start_date": start_date.isoformat() if start_date else None,
        "end_date": end_date.isoformat() if end_date else None,
        "leagues": leagues,
        "teams": teams,
        "batting_teams": batting_teams,
        "bowling_teams": bowling_teams,
        "players": players,
        "bowlers": bowlers,
        "innings": innings,
        "is_chase": is_chase,
        "match_outcome": match_outcome,
        "chase_outcome": chase_outcome,
        "toss_decision": toss_decision,
        "min_wickets": min_wickets,
        "max_wickets": max_wickets,
        "group_by": group_by,
    }
    warnings = _match_context_warning(match_context_requested(match_outcome, is_chase, chase_outcome, toss_decision, group_by))

    if not group_by:
        main_query = f"""
            SELECT
                bs.match_id,
                m.date,
                m.venue,
                m.competition,
                bs.innings,
                bs.bowler,
                {batting_team_expr} AS batting_team,
                bs.bowling_team,
                bs.overs,
                bs.runs_conceded,
                bs.wickets,
                bs.dots,
                bs.fours_conceded,
                bs.sixes_conceded,
                bs.economy,
                {match_outcome_sql} AS match_outcome,
                {chase_outcome_sql} AS chase_outcome,
                LOWER(COALESCE(m.toss_decision, '')) AS toss_decision
            FROM bowling_stats bs
            JOIN matches m ON m.id = bs.match_id
            {where_clause}
            ORDER BY m.date DESC, bs.match_id
            LIMIT :limit
            OFFSET :offset
        """
        result = db.execute(text(main_query), params).fetchall()
        formatted = [
            {
                "match_id": row[0],
                "date": row[1].isoformat() if row[1] else None,
                "venue": row[2],
                "competition": row[3],
                "innings": row[4],
                "bowler": row[5],
                "batting_team": row[6],
                "bowling_team": row[7],
                "overs": float(row[8]) if row[8] is not None else 0.0,
                "runs_conceded": row[9],
                "wickets": row[10],
                "dots": row[11],
                "fours_conceded": row[12],
                "sixes_conceded": row[13],
                "economy": float(row[14]) if row[14] is not None else 0.0,
                "match_outcome": row[15],
                "chase_outcome": row[16],
                "toss_decision": row[17],
            }
            for row in result
        ]
        count_query = f"""
            SELECT COUNT(*)
            FROM bowling_stats bs
            JOIN matches m ON m.id = bs.match_id
            {where_clause}
        """
        count_params = {k: v for k, v in params.items() if k not in ["limit", "offset"]}
        total_count = db.execute(text(count_query), count_params).scalar() or 0
        return {
            "data": formatted,
            "metadata": {
                "total_matching_rows": total_count,
                "total_innings_in_query": total_count,
                "returned_rows": len(formatted),
                "limit": limit,
                "offset": offset,
                "has_more": total_count > (offset + len(formatted)),
                "filters_applied": filters_applied,
                "query_mode_used": "bowling_stats",
                "data_source": "bowling_stats",
                "warnings": warnings,
                "note": "Innings-level bowling statistics",
            }
        }

    grouping_columns = {
        "format": "bs.format",
        "venue": "m.venue",
        "competition": competition_canonical_sql("m.competition"),
        "year": "EXTRACT(YEAR FROM m.date)",
        "batting_team": batting_team_expr,
        "bowling_team": "bs.bowling_team",
        # Canonical name -- see the note on the batting map.
        "bowler": "COALESCE(pi_s.display_name, am.canonical_name, bs.bowler)",  # by id first (migration 027)
        "innings": "bs.innings",
        "match_id": "bs.match_id",
        "match_outcome": match_outcome_sql,
        "chase_outcome": chase_outcome_sql,
        "toss_decision": "LOWER(COALESCE(m.toss_decision, ''))",
        "toss_match_outcome": get_toss_match_outcome_sql("m.toss_winner", "m.winner", "m.outcome"),
    }
    group_cols = [grouping_columns[c] for c in group_by]
    select_cols = [f"{grouping_columns[c]} AS {c}" for c in group_by]
    group_by_clause = ", ".join(group_cols)
    select_group_clause = ", ".join(select_cols)

    # The canonical-name expression only resolves if the alias CTE and its join are in scope.
    # Added only when a player column is actually grouped on, so other groupings pay nothing.
    needs_alias = any("am.canonical_name" in col for col in group_cols)
    alias_cte = f"WITH {ALIAS_MAP_CTE}" if needs_alias else ""
    alias_join = (alias_map_join_sql("bs.bowler") + " LEFT JOIN player_identity pi_s ON pi_s.pid = bs.pid") if needs_alias else ""

    having_conditions = []
    if min_balls is not None:
        having_conditions.append("(SUM(bs.overs) * 6.0) >= :min_balls")
        params["min_balls"] = min_balls
    if max_balls is not None:
        having_conditions.append("(SUM(bs.overs) * 6.0) <= :max_balls")
        params["max_balls"] = max_balls
    if min_runs is not None:
        having_conditions.append("SUM(bs.runs_conceded) >= :min_runs")
        params["min_runs"] = min_runs
    if max_runs is not None:
        having_conditions.append("SUM(bs.runs_conceded) <= :max_runs")
        params["max_runs"] = max_runs
    if min_wickets is not None:
        having_conditions.append("SUM(bs.wickets) >= :group_min_wickets")
        params["group_min_wickets"] = min_wickets
    if max_wickets is not None:
        having_conditions.append("SUM(bs.wickets) <= :group_max_wickets")
        params["group_max_wickets"] = max_wickets
    having_clause = "HAVING " + " AND ".join(having_conditions) if having_conditions else ""

    aggregation_query = f"""
        {alias_cte}
        SELECT
            {select_group_clause},
            COUNT(*) AS innings_count,
            SUM(bs.overs) AS overs,
            SUM(bs.runs_conceded) AS runs_conceded,
            SUM(bs.wickets) AS wickets,
            SUM(bs.dots) AS dots,
            SUM(bs.fours_conceded) AS fours_conceded,
            SUM(bs.sixes_conceded) AS sixes_conceded,
            CASE WHEN SUM(bs.overs) > 0 THEN SUM(bs.runs_conceded)::DECIMAL / SUM(bs.overs) ELSE 0 END AS economy,
            CASE WHEN SUM(bs.wickets) > 0 THEN SUM(bs.runs_conceded)::DECIMAL / SUM(bs.wickets) ELSE NULL END AS average,
            CASE WHEN SUM(bs.wickets) > 0 THEN (SUM(bs.overs) * 6.0)::DECIMAL / SUM(bs.wickets) ELSE NULL END AS balls_per_wicket
        FROM bowling_stats bs
        JOIN matches m ON m.id = bs.match_id
        {alias_join}
        {where_clause}
        GROUP BY {group_by_clause}
        {having_clause}
        -- Group columns break ties on innings_count. Without them equally-played players come
        -- back in whatever order the plan produces, so an unrelated change -- adding a join,
        -- say -- silently reshuffles the leaderboard.
        ORDER BY innings_count DESC, {group_by_clause}
        LIMIT :limit
        OFFSET :offset
    """
    result = db.execute(text(aggregation_query), params).fetchall()
    formatted = []
    for row in result:
        payload = {col: row[i] for i, col in enumerate(group_by)}
        s = len(group_by)
        payload.update({
            "innings_count": row[s],
            "overs": round(float(row[s + 1]), 2) if row[s + 1] is not None else 0.0,
            "runs_conceded": row[s + 2],
            "wickets": row[s + 3],
            "dots": row[s + 4],
            "fours_conceded": row[s + 5],
            "sixes_conceded": row[s + 6],
            "economy": round(float(row[s + 7]), 2) if row[s + 7] is not None else 0.0,
            "average": round(float(row[s + 8]), 2) if row[s + 8] is not None else None,
            "balls_per_wicket": round(float(row[s + 9]), 2) if row[s + 9] is not None else None,
        })
        formatted.append(payload)

    count_query = f"""
        {alias_cte}
        SELECT COUNT(*) FROM (
            SELECT {group_by_clause}
            FROM bowling_stats bs
            JOIN matches m ON m.id = bs.match_id
            {alias_join}
            {where_clause}
            GROUP BY {group_by_clause}
            {having_clause}
        ) grouped_count
    """
    count_params = {k: v for k, v in params.items() if k not in ["limit", "offset"]}
    total_groups = db.execute(text(count_query), count_params).scalar() or 0
    innings_total_query = f"""
        {alias_cte}
        SELECT COALESCE(SUM(innings_count), 0) FROM (
            SELECT COUNT(*) AS innings_count
            FROM bowling_stats bs
            JOIN matches m ON m.id = bs.match_id
            {alias_join}
            {where_clause}
            GROUP BY {group_by_clause}
            {having_clause}
        ) grouped_innings
    """
    total_innings_in_query = db.execute(text(innings_total_query), count_params).scalar() or 0
    return {
        "data": formatted,
        "summary_data": None,
        "percentages": None,
        "metadata": {
            "total_groups": total_groups,
            "total_innings_in_query": total_innings_in_query,
            "returned_groups": len(formatted),
            "limit": limit,
            "offset": offset,
            "has_more": total_groups > (offset + len(formatted)),
            "grouped_by": group_by,
            "filters_applied": filters_applied,
            "has_summaries": False,
            "query_mode_used": "bowling_stats",
            "data_source": "bowling_stats",
            "warnings": warnings,
            "note": "Grouped innings-level bowling statistics",
        },
    }


def query_deliveries_service(
    # Basic filters
    venue: Optional[str],
    start_date: Optional[date],
    end_date: Optional[date],
    leagues: List[str],
    teams: List[str],
    batting_teams: List[str],
    bowling_teams: List[str],
    players: List[str],
    batters: List[str],
    bowlers: List[str],
    
    # Batter/Bowler filters
    bat_hand: Optional[str],
    bowl_style: List[str],
    bowl_kind: List[str],
    crease_combo: List[str],
    
    # Delivery detail filters
    line: List[str],
    length: List[str],
    shot: List[str],
    control: Optional[int],
    wagon_zone: List[int],
    dismissal: List[str],
    
    # Match context filters
    innings: Optional[int],
    over_min: Optional[int],
    over_max: Optional[int],
    match_outcome: List[str],
    is_chase: Optional[bool],
    chase_outcome: List[str],
    toss_decision: List[str],
    
    # Grouping and aggregation
    group_by: List[str],
    show_summary_rows: bool,
    
    # Filters for grouped results
    min_balls: Optional[int],
    max_balls: Optional[int],
    min_runs: Optional[int],
    max_runs: Optional[int],
    min_wickets: Optional[int],
    max_wickets: Optional[int],
    
    # Pagination and limits
    limit: int,
    offset: int,

    # Include international matches
    include_international: bool,
    top_teams: Optional[int],
    query_mode: str,

    db,
    ball_aggregation: str = "snapshot",
    day_or_night: Optional[str] = None,
    fmt: str = "T20",
    gender: str = "male",
    metric_thresholds: Optional[list] = None,
    threshold_warnings: Optional[list] = None,
    match_ids: Optional[List[str]] = None,
    exclude_batters: Optional[List[str]] = None,
    exclude_bowlers: Optional[List[str]] = None,
    dimension_filters: Optional[list] = None,
    metrics_perspective: Optional[str] = None,
    partnership_players: Optional[List[str]] = None,
    coverage_tags: Optional[List[str]] = None,
    rank: Optional[Dict[str, Any]] = None,
):
    """
    Main service function to query cricket delivery data with flexible filtering and grouping.

    Routes queries to appropriate tables based on format, date range and columns used:
    - delivery_details: every format; the only table for anything that is not men's T20
    - deliveries: men's T20 before 2015 only

    For queries spanning both date ranges, results are merged with player name normalization.
    """
    try:
        logger.info(
            f"Query deliveries service called with query_mode={query_mode}, venue={venue}, leagues={leagues}, group_by={group_by}"
        )
        logger.info(f"Date range: {start_date} to {end_date}")

        if query_mode not in VALID_QUERY_MODES:
            raise HTTPException(status_code=400, detail=f"Invalid query_mode: {query_mode}")

        match_outcome = _validate_enum_list(match_outcome, VALID_MATCH_OUTCOMES, "match_outcome")
        chase_outcome = _validate_enum_list(chase_outcome, VALID_MATCH_OUTCOMES, "chase_outcome")
        toss_decision = _validate_enum_list(toss_decision, VALID_TOSS_DECISIONS, "toss_decision")
        _validate_chase_filter_consistency(chase_outcome, is_chase, innings, fmt)
        validate_mode_filters(
            query_mode=query_mode,
            bat_hand=bat_hand,
            bowl_style=bowl_style,
            bowl_kind=bowl_kind,
            crease_combo=crease_combo,
            line=line,
            length=length,
            shot=shot,
            control=control,
            wagon_zone=wagon_zone,
            dismissal=dismissal,
            over_min=over_min,
            over_max=over_max,
        )
        validate_wicket_filters(
            query_mode=query_mode,
            min_wickets=min_wickets,
            max_wickets=max_wickets,
        )

        if query_mode != "delivery":
            delivery_only = [name for name, value in (
                ("match_ids", match_ids), ("exclude_batters", exclude_batters),
                ("exclude_bowlers", exclude_bowlers), ("dimension_filters", dimension_filters),
            ) if value]
            if delivery_only:
                raise HTTPException(status_code=400,
                                    detail=f"Unsupported filters for query_mode={query_mode}: {delivery_only}")

        if query_mode == "batting_stats":
            return query_batting_stats_service(
                venue=venue,
                start_date=start_date,
                end_date=end_date,
                leagues=leagues,
                teams=teams,
                batting_teams=batting_teams,
                bowling_teams=bowling_teams,
                players=players,
                batters=batters,
                bowlers=bowlers,
                innings=innings,
                group_by=group_by,
                min_balls=min_balls,
                max_balls=max_balls,
                min_runs=min_runs,
                max_runs=max_runs,
                limit=limit,
                offset=offset,
                include_international=include_international,
                top_teams=top_teams,
                match_outcome=match_outcome,
                is_chase=is_chase,
                chase_outcome=chase_outcome,
                toss_decision=toss_decision,
                db=db,
                fmt=fmt,
                gender=gender,
            )
        if query_mode == "bowling_stats":
            return query_bowling_stats_service(
                venue=venue,
                start_date=start_date,
                end_date=end_date,
                leagues=leagues,
                teams=teams,
                batting_teams=batting_teams,
                bowling_teams=bowling_teams,
                players=players,
                batters=batters,
                bowlers=bowlers,
                innings=innings,
                group_by=group_by,
                min_balls=min_balls,
                max_balls=max_balls,
                min_runs=min_runs,
                max_runs=max_runs,
                min_wickets=min_wickets,
                max_wickets=max_wickets,
                limit=limit,
                offset=offset,
                include_international=include_international,
                top_teams=top_teams,
                match_outcome=match_outcome,
                is_chase=is_chase,
                chase_outcome=chase_outcome,
                toss_decision=toss_decision,
                db=db,
                fmt=fmt,
                gender=gender,
            )
        
        # Prepare filters dict for routing analysis
        filters_for_routing = {
            'bat_hand': bat_hand,
            'bowl_style': bowl_style,
            'bowl_kind': bowl_kind,
            'line': line,
            'length': length,
            'shot': shot,
            'control': control,
            'wagon_zone': wagon_zone,
            'dismissal': dismissal,
        }
        # A filter on a match-context dimension routes like grouping by it (delivery_details only).
        for name, _op, _values in dimension_filters or []:
            filters_for_routing[name] = True
        if dimension_filters and not group_by:
            raise HTTPException(status_code=400, detail="dimension_filters need a group_by.")

        # Analyze query to determine which tables to use
        routing = analyze_query_requirements(
            start_date=start_date,
            end_date=end_date,
            group_by=group_by or [],
            filters_used=filters_for_routing,
            fmt=fmt,
            gender=gender,
        )
        
        logger.info(f"Query routing: use_new={routing['use_new']}, use_legacy={routing['use_legacy']}, warnings={routing['warnings']}")
        
        # Prepare filters metadata
        filters_applied = {
            "query_mode": query_mode,
            "venue": venue,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
            "leagues": leagues,
            "teams": teams,
            "batting_teams": batting_teams,
            "bowling_teams": bowling_teams,
            "players": players,
            "batters": batters,
            "bowlers": bowlers,
            "bat_hand": bat_hand,
            "bowl_style": bowl_style,
            "bowl_kind": bowl_kind,
            "crease_combo": crease_combo,
            "line": line,
            "length": length,
            "shot": shot,
            "control": control,
            "wagon_zone": wagon_zone,
            "dismissal": dismissal,
            "innings": innings,
            "over_range": f"{over_min}-{over_max}" if over_min is not None or over_max is not None else None,
            "match_outcome": match_outcome,
            "is_chase": is_chase,
            "chase_outcome": chase_outcome,
            "toss_decision": toss_decision,
            "min_wickets": min_wickets,
            "max_wickets": max_wickets,
            "match_ids": match_ids or [],
            "exclude_batters": exclude_batters or [],
            "exclude_bowlers": exclude_bowlers or [],
            "dimension_filters": [f"{n}:{op}:{'|'.join(v)}" for n, op, v in (dimension_filters or [])],
            "metrics_perspective": metrics_perspective,
            "group_by": group_by
        }
        
        match_context_used = match_context_requested(
            match_outcome=match_outcome,
            is_chase=is_chase,
            chase_outcome=chase_outcome,
            toss_decision=toss_decision,
            group_by=group_by,
        )
        delivery_warnings = (
            list(routing["warnings"]) + _match_context_warning(match_context_used) + list(threshold_warnings or [])
        )
        if metric_thresholds and not group_by:
            delivery_warnings.append("Metric filters (average, strike rate...) apply to grouped results only; add a group by.")
        if metric_thresholds and routing.get("use_legacy"):
            from services.metric_thresholds import PRIMER
            late = sorted({m for m, _, _ in metric_thresholds if m in PRIMER or m == "control_percentage"})
            if late:
                delivery_warnings.append(
                    f"Data for {', '.join(m.replace('_', ' ') for m in late)} starts in 2015: groups that include "
                    "earlier seasons have no value and do not pass. Start the window in 2015 for a full comparison."
                )
        # day_or_night filter requires joining matches in the modern (delivery_details) path
        join_new_matches = match_context_used or bool(day_or_night)

        has_batter_filters = bool(batters) or bool(players)
        data_sources = []

        # A batter's dismissals at the non-striker's end (services/nonstriker_outs.py): added to batting rows grouped
        # by the innings rather than the ball, so an average counts every dismissal, as the official one does.
        ns_perspective = sql_defs.perspective_for(group_by, has_batter_filters)
        if metrics_perspective == "bowling" and "batter" not in (group_by or []):
            ns_perspective = sql_defs.BOWLER
        ns_on = nonstriker_outs.applies(
            group_by, ns_perspective,
            ball_filters=dict(bowlers=bowlers, bat_hand=bat_hand, bowl_style=bowl_style, bowl_kind=bowl_kind,
                              crease_combo=crease_combo, line=line, length=length, shot=shot,
                              control=control is not None, wagon_zone=wagon_zone, dismissal=dismissal,
                              exclude_bowlers=exclude_bowlers),
            dimension_filters=dimension_filters,
            partnership=bool(partnership_players) or bool({"partnership", "non_striker"} & set(group_by or [])),
            cumulative=ball_aggregation == "cumulative",
        )
        ns_players = list(batters or players or [])
        ns_dims = {**query_dimensions.side_dimensions("bat"), **query_dimensions.state_dimensions()}
        ns_families = query_dimensions.needed_families(
            [*(group_by or []), *(f[0] for f in dimension_filters or [])], ns_dims)
        
        # =====================================================================
        # QUERY NEW TABLE (delivery_details) - 2015+
        # =====================================================================
        new_results = []
        new_total_count = 0
        new_total_balls = 0
        new_total_innings = 0
        
        # When both tables contribute, neither side may filter or paginate on its own: a group's
        # min_balls test and its rank depend on the merged totals, and an offset taken inside
        # each SQL query would then be taken again on the merged list. Each side returns an
        # unfiltered head from row 0 instead, and thresholds + pagination run once after merging.
        merging = routing['use_new'] and routing['use_legacy']
        grouped = bool(group_by)

        if routing['use_new']:
            new_date_range = routing['new_date_range']
            new_start, new_end = new_date_range if new_date_range else (DELIVERY_DETAILS_START_DATE, end_date or date.today())

            new_params = _source_page_params(limit, offset, merging, grouped)
            
            new_where_clause, new_params = build_where_clause(
                venue=venue,
                start_date=new_start,
                end_date=new_end,
                leagues=leagues,
                teams=teams,
                batting_teams=batting_teams,
                bowling_teams=bowling_teams,
                players=players,
                batters=batters,
                bowlers=bowlers,
                bat_hand=bat_hand,
                bowl_style=bowl_style,
                bowl_kind=bowl_kind,
                crease_combo=crease_combo,
                line=line,
                length=length,
                shot=shot,
                control=control,
                wagon_zone=wagon_zone,
                dismissal=dismissal,
                innings=innings,
                over_min=over_min,
                over_max=over_max,
                match_outcome=match_outcome,
                is_chase=is_chase,
                chase_outcome=chase_outcome,
                toss_decision=toss_decision,
                include_international=include_international,
                top_teams=top_teams,
                group_by=group_by,
                base_params=new_params,
                db=db,
                day_or_night=day_or_night,
                fmt=fmt,
                gender=gender,
                match_ids=match_ids,
                exclude_batters=exclude_batters,
                exclude_bowlers=exclude_bowlers,
                partnership_players=partnership_players,
            )
            
            if not group_by or len(group_by) == 0:
                # Totals for the ungrouped response. Grouped queries skip these two scans: the
                # grouped handler returns the same totals from window sums over the scan it
                # already makes (pre-HAVING, same ball definition), which cost ~200 ms here.
                new_join_clause = "JOIN matches m ON m.id = dd.p_match" if join_new_matches else ""
                total_balls_params = {k: v for k, v in new_params.items() if k not in ['limit', 'offset', 'min_balls', 'max_balls', 'min_runs', 'max_runs', 'min_wickets', 'max_wickets']}
                new_total_balls = db.execute(text(
                    f"SELECT COUNT(*) FROM delivery_details dd {new_join_clause} {new_where_clause}"
                ), total_balls_params).scalar() or 0
                new_total_innings = db.execute(text(
                    f"SELECT COUNT(DISTINCT (dd.p_match, dd.inns)) FROM delivery_details dd {new_join_clause} {new_where_clause}"
                ), total_balls_params).scalar() or 0

                # Ungrouped query
                result = handle_ungrouped_query(
                    new_where_clause, new_params, new_params["limit"], new_params["offset"], db,
                    filters_applied, join_matches=join_new_matches
                )
                new_results = result['data']
                new_total_count = result['metadata']['total_matching_rows']
            else:
                # Grouped query - get raw results for potential merging
                # Thresholds are applied after the merge when merging (see above).
                side_thresholds = {} if merging else dict(
                    min_balls=min_balls, max_balls=max_balls, min_runs=min_runs, max_runs=max_runs,
                    min_wickets=min_wickets, max_wickets=max_wickets,
                )
                result = handle_grouped_query(
                    new_where_clause, new_params, group_by,
                    side_thresholds.get("min_balls"), side_thresholds.get("max_balls"),
                    side_thresholds.get("min_runs"), side_thresholds.get("max_runs"),
                    new_params["limit"], new_params["offset"], db, filters_applied,
                    has_batter_filters, show_summary_rows, join_matches=join_new_matches,
                    min_wickets=side_thresholds.get("min_wickets"),
                    max_wickets=side_thresholds.get("max_wickets"),
                    ball_aggregation=ball_aggregation,
                    fmt=fmt, gender=gender,
                    metric_thresholds=None if merging else metric_thresholds,
                    dimension_filters=dimension_filters,
                    metrics_perspective=metrics_perspective,
                    coverage_tags=coverage_tags,
                    rank={**rank, "floor": False, "finished": False} if rank and merging else rank,
                )
                new_results = result['data']
                new_total_count = result['metadata']['total_groups']
                new_total_balls = result['metadata'].get('total_balls_in_query') or 0
                if merging and new_total_count > len(new_results):
                    delivery_warnings.append(
                        f"Only the {len(new_results):,} largest of {new_total_count:,} groups from "
                        "2015 onward were merged with pre-2015 data; narrow the filters for exact totals."
                    )
                new_total_innings = result.get("metadata", {}).get("total_innings_in_query", new_total_innings)
                if ns_on and new_results:
                    ns_where, ns_params = build_where_clause(
                        venue=venue, start_date=new_start, end_date=new_end, leagues=leagues, teams=teams,
                        batting_teams=batting_teams, bowling_teams=bowling_teams, players=[], batters=[], bowlers=[],
                        bat_hand=None, bowl_style=[], bowl_kind=[], crease_combo=[], line=[], length=[], shot=[],
                        control=None, wagon_zone=[], dismissal=[], innings=innings, over_min=over_min,
                        over_max=over_max, match_outcome=match_outcome, is_chase=is_chase,
                        chase_outcome=chase_outcome, toss_decision=toss_decision,
                        include_international=include_international, top_teams=top_teams, group_by=group_by,
                        base_params={}, db=db, day_or_night=day_or_night, fmt=fmt, gender=gender,
                        match_ids=match_ids, exclude_batters=[], exclude_bowlers=[], partnership_players=[],
                    )
                    if dimension_filters:  # only the match's or the over's (applies()): the measured side is batting
                        ns_where += " AND " + " AND ".join(query_dimensions.filter_sql(
                            dimension_filters, {**ns_dims, **query_dimensions.FILTER_ONLY},
                            ns_params, prefix="nsdimf"))
                    nonstriker_outs.add_to_rows(new_results, nonstriker_outs.new_counts(
                        db, ns_where, ns_params, group_by, get_grouping_columns_map(fmt, gender), join_new_matches,
                        _player_ids(ns_players, db) if ns_players else None,
                        _name_prefilter(ns_players, db) if ns_players else None,
                        _name_prefilter(exclude_batters, db) if exclude_batters else None,
                        extra_join=" ".join(query_dimensions.context_joins(
                            ns_families, competition_canonical_sql("m.competition"))),
                    ), group_by)
            
            # An open start (no floor, see analyze_query_requirements) is "every match up to".
            span = f"{new_start.year}-{new_end.year}" if new_start.year > 1971 else f"all to {new_end.year}"
            data_sources.append(f"delivery_details ({span})")
        
        # =====================================================================
        # QUERY LEGACY TABLE (deliveries) - Pre-2015
        # =====================================================================
        legacy_results = []
        legacy_total_count = 0
        legacy_total_balls = 0
        legacy_total_innings = 0
        
        if routing['use_legacy']:
            legacy_date_range = routing['legacy_date_range']
            legacy_start, legacy_end = legacy_date_range if legacy_date_range else (start_date or date(2005, 1, 1), date(2014, 12, 31))
            
            legacy_params = _source_page_params(limit, offset, merging, grouped)
            
            legacy_where_clause, legacy_params = build_legacy_where_clause(
                venue=venue,
                start_date=legacy_start,
                end_date=legacy_end,
                leagues=leagues,
                teams=teams,
                batting_teams=batting_teams,
                bowling_teams=bowling_teams,
                players=players,
                batters=batters,
                bowlers=bowlers,
                bowl_style=bowl_style,
                bowl_kind=bowl_kind,
                crease_combo=crease_combo,
                dismissal=dismissal,
                innings=innings,
                over_min=over_min,
                over_max=over_max,
                match_outcome=match_outcome,
                is_chase=is_chase,
                chase_outcome=chase_outcome,
                toss_decision=toss_decision,
                include_international=include_international,
                top_teams=top_teams,
                group_by=group_by,
                base_params=legacy_params,
                db=db,
                day_or_night=day_or_night,
                match_ids=match_ids,
                exclude_batters=exclude_batters,
                exclude_bowlers=exclude_bowlers,
                partnership_players=partnership_players,
            )
            
            legacy_total_balls = get_legacy_total_balls(legacy_where_clause, legacy_params, db) or 0
            legacy_count_params = {k: v for k, v in legacy_params.items() if k not in ['limit', 'offset', 'min_balls', 'max_balls', 'min_runs', 'max_runs', 'min_wickets', 'max_wickets']}
            legacy_total_innings_query = f"""
                SELECT COUNT(DISTINCT (d.match_id, d.innings))
                FROM deliveries d
                JOIN matches m ON d.match_id = m.id
                LEFT JOIN players p ON p.name = d.bowler
                {legacy_where_clause}
            """
            legacy_total_innings = db.execute(text(legacy_total_innings_query), legacy_count_params).scalar() or 0
            
            if not group_by or len(group_by) == 0:
                # Ungrouped query
                legacy_results, legacy_total_count = query_legacy_ungrouped(
                    legacy_where_clause, legacy_params, legacy_params["limit"], legacy_params["offset"], db,
                    merge_order=merging,
                )
            else:
                # Grouped query
                legacy_results, legacy_total_balls = query_legacy_grouped(
                    legacy_where_clause, legacy_params, group_by, db, has_batter_filters,
                    dimension_filters=dimension_filters,
                    side=query_dimensions.measured_side(group_by, filters_applied, metrics_perspective),
                    innings_marks=bool(rank and rank["by"] in query_rank.INNINGS),
                )
                legacy_total_count = len(legacy_results)
                legacy_total_innings = sum(int(r.get("innings_count") or 0) for r in legacy_results)
                if ns_on and legacy_results:
                    ns_lwhere, ns_lparams = build_legacy_where_clause(
                        venue=venue, start_date=legacy_start, end_date=legacy_end, leagues=leagues, teams=teams,
                        batting_teams=batting_teams, bowling_teams=bowling_teams, players=[], batters=[], bowlers=[],
                        bowl_style=[], bowl_kind=[], crease_combo=[], dismissal=[], innings=innings,
                        over_min=over_min, over_max=over_max, match_outcome=match_outcome, is_chase=is_chase,
                        chase_outcome=chase_outcome, toss_decision=toss_decision,
                        include_international=include_international, top_teams=top_teams, group_by=group_by,
                        base_params={}, db=db, day_or_night=day_or_night, match_ids=match_ids, exclude_batters=[],
                        exclude_bowlers=[], partnership_players=[],
                    )
                    ldims = {**query_dimensions.side_dimensions("bat", legacy=True), **query_dimensions.state_dimensions(legacy=True)}
                    if dimension_filters:
                        ns_lwhere += " AND " + " AND ".join(query_dimensions.filter_sql(
                            dimension_filters, ldims, ns_lparams, prefix="nsdimf"))
                    nonstriker_outs.add_to_rows(legacy_results, nonstriker_outs.legacy_counts(
                        db, ns_lwhere, ns_lparams, group_by,
                        {**get_legacy_grouping_columns_map(), **{k: d.expr for k, d in ldims.items()}},
                        get_all_player_variants([n for n in ns_players if not _SIDE_SUFFIX.search(n)], db) if ns_players else None,
                        get_all_player_variants(exclude_batters, db) if exclude_batters else None,
                        extra_join=" ".join(query_dimensions.context_joins(
                            ns_families, competition_canonical_sql("m.competition"), legacy=True)),
                    ), group_by)
            
            data_sources.append(f"deliveries ({legacy_start.year}-{legacy_end.year})")
        
        # =====================================================================
        # MERGE RESULTS
        # =====================================================================
        total_balls = new_total_balls + legacy_total_balls
        total_innings_in_query = 0
        
        if routing['use_new'] and routing['use_legacy']:
            # Load player aliases for merging
            player_aliases_map = load_player_aliases_for_merge(db)
            
            if not group_by or len(group_by) == 0:
                # Merge ungrouped results. Each side returned its first offset+limit rows in the
                # merge's own order, so the merged page below is exact.
                merged_data = merge_ungrouped_results(new_results, legacy_results, player_aliases_map)
                total_innings_in_query = new_total_innings + legacy_total_innings
                merged_data = merged_data[offset:offset + limit]
                total_count = new_total_count + legacy_total_count
            else:
                # Merge grouped results
                merged_data = merge_grouped_results(
                    new_results, legacy_results, group_by, player_aliases_map, total_balls
                )
                merged_data = _apply_group_thresholds(
                    merged_data, min_balls, max_balls, min_runs, max_runs, min_wickets, max_wickets,
                    metric_thresholds=metric_thresholds,
                )
                if rank:
                    if rank.get("finished"):
                        merged_data = query_rank.finished(merged_data, fmt)
                    if rank["floor"]:
                        rank["min_balls"] = query_rank.floor_of(merged_data, group_by, fmt, rank["floor"], rank["by"])
                        merged_data = query_rank.enough(merged_data, rank["by"], rank["min_balls"], group_by)
                    merged_data = query_rank.ranked(merged_data, rank["by"], rank["order"])
                total_innings_in_query = sum(int(r.get("innings_count") or 0) for r in merged_data)
                total_count = len(merged_data)
                # Apply pagination
                merged_data = merged_data[offset:offset + limit]
        else:
            # Single source - no merge needed
            merged_data = new_results if routing['use_new'] else legacy_results
            total_count = new_total_count if routing['use_new'] else legacy_total_count
            if routing['use_legacy'] and not routing['use_new']:
                player_aliases_map = load_player_aliases_for_merge(db)
                if group_by:
                    merged_data = merge_grouped_results(
                        [], legacy_results, group_by, player_aliases_map, legacy_total_balls
                    )
                else:
                    for row in merged_data:
                        if row.get('batter'):
                            row['batter'] = normalize_player_name_for_merge(row['batter'], player_aliases_map)
                        if row.get('bowler'):
                            row['bowler'] = normalize_player_name_for_merge(row['bowler'], player_aliases_map)
            if not group_by or len(group_by) == 0:
                total_innings_in_query = new_total_innings if routing['use_new'] else legacy_total_innings
            elif routing['use_new']:
                total_innings_in_query = result.get("metadata", {}).get("total_innings_in_query", 0)
            else:
                # query_legacy_grouped returns every group unfiltered: apply the thresholds and
                # the page here, as the delivery_details path does in SQL.
                merged_data = _apply_group_thresholds(
                    merged_data, min_balls, max_balls, min_runs, max_runs, min_wickets, max_wickets,
                    metric_thresholds=metric_thresholds,
                )
                if rank:
                    if rank.get("finished"):
                        merged_data = query_rank.finished(merged_data, fmt)
                    if rank["floor"]:
                        rank["min_balls"] = query_rank.floor_of(merged_data, group_by, fmt, rank["floor"], rank["by"])
                        merged_data = query_rank.enough(merged_data, rank["by"], rank["min_balls"], group_by)
                    merged_data = query_rank.ranked(merged_data, rank["by"], rank["order"])
                total_count = len(merged_data)
                total_innings_in_query = sum(int(r.get("innings_count") or 0) for r in merged_data)
                merged_data = merged_data[offset:offset + limit]
        
        # =====================================================================
        # BUILD RESPONSE
        # =====================================================================
        if not group_by or len(group_by) == 0:
            # Ungrouped response
            data_source_label = (
                "delivery_details+deliveries"
                if len(data_sources) > 1
                else ("delivery_details" if routing['use_new'] else "deliveries")
            )
            return {
                "data": merged_data,
                "metadata": {
                    "total_matching_rows": total_count,
                    "total_innings_in_query": total_innings_in_query,
                    "returned_rows": len(merged_data),
                    "limit": limit,
                    "offset": offset,
                    "has_more": total_count > (offset + len(merged_data)),
                    "filters_applied": filters_applied,
                    "data_sources": data_sources,
                    "query_mode_used": query_mode,
                    "data_source": data_source_label,
                    "warnings": delivery_warnings,
                    "note": "Individual delivery records" + (" (merged from multiple sources)" if len(data_sources) > 1 else "")
                }
            }
        else:
            # Grouped response
            # Generate summary data if requested (only from new table for now)
            summary_data = None
            percentages = None
            if show_summary_rows and len(group_by) >= 1 and routing['use_new'] and 'result' in dir():
                summary_data = result.get('summary_data')
                percentages = result.get('percentages')

            data_source_label = (
                "delivery_details+deliveries"
                if len(data_sources) > 1
                else ("delivery_details" if routing['use_new'] else "deliveries")
            )
            if rank:
                # Again, as run-outs at the other end were added after the SQL ranked them.
                merged_data = query_rank.ranked(merged_data, rank["by"], rank["order"])
                query_rank.name_matches(db, merged_data)

            return {
                "data": merged_data,
                "summary_data": summary_data,
                "percentages": percentages,
                "metadata": {
                    "total_groups": total_count,
                    "total_innings_in_query": total_innings_in_query,
                    "returned_groups": len(merged_data),
                    "total_balls_in_query": total_balls,
                    "limit": limit,
                    "offset": offset,
                    "has_more": total_count > (offset + len(merged_data)),
                    "grouped_by": group_by,
                    "filters_applied": filters_applied,
                    "has_summaries": summary_data is not None,
                    "data_sources": data_sources,
                    "query_mode_used": query_mode,
                    "data_source": data_source_label,
                    "warnings": delivery_warnings,
                    "ball_aggregation": ball_aggregation,
                    **({"rank": {k: rank[k] for k in ("by", "order", "min_balls") if k in rank}} if rank else {}),
                    **({"dismissals": (
                        "Every dismissal, run-outs at the non-striker's end included (as official averages count)."
                        if ns_on else
                        "The striker's own dismissals: this view is by the ball (its bowler, line, length, shot...), "
                        "so a run-out at the other end isn't counted."
                    )} if ns_perspective == sql_defs.BATTER else {}),
                    "recommended_chart": recommend_chart_for_group_by(group_by, ball_aggregation),
                    "note": "Grouped data with cricket aggregations" + (" (merged from multiple sources)" if len(data_sources) > 1 else "")
                }
            }
        
    except HTTPException:
        raise
    except query_dimensions.DimensionFilterError as e:  # the visitor's mistake, not ours
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error in query_deliveries_service: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Database query failed: {str(e)}")


def build_where_clause(
    venue, start_date, end_date, leagues, teams, batting_teams, bowling_teams,
    players, batters, bowlers, bat_hand, bowl_style, bowl_kind, crease_combo,
    line, length, shot, control, wagon_zone, dismissal, innings, over_min, over_max,
    match_outcome, is_chase, chase_outcome, toss_decision,
    include_international, top_teams, group_by, base_params, db=None,
    day_or_night=None, fmt="T20", gender="male",
    match_ids=None, exclude_batters=None, exclude_bowlers=None,
    partnership_players=None,
):
    """Build dynamic WHERE clause for delivery_details table.

    When day_or_night is provided, the caller MUST also pass join_matches=True
    to handle_grouped_query / handle_ungrouped_query so the m.* alias is in scope.

    Every query is pinned to one (format, gender). Without it, a request with no leagues and
    no include_international emits no competition predicate at all -- i.e. everything in the
    table -- so a second format would silently join men's T20 results. Defaults to men's T20
    until the format parameter is threaded through the router.
    """
    from services.analytics_common import format_filter_sql

    conditions = ["1=1", format_filter_sql("dd", fmt, gender)]
    params = base_params.copy()

    # Venue filter (ground in delivery_details)
    if venue:
        params["venue_aliases"] = get_venue_aliases(venue)
        conditions.append("dd.ground = ANY(:venue_aliases)")

    # Day/night filter (requires matches JOIN — see docstring)
    if day_or_night:
        conditions.append("m.day_or_night = :day_or_night")
        params["day_or_night"] = day_or_night

    # Date filters. `year` alone truncated the window to whole years (a June-only request
    # returned the full year), so the exact bound is on match_date -- an ISO 'YYYY-MM-DD'
    # varchar, which compares correctly as text without a cast that would defeat its index.
    # The year predicate stays as a cheap, exact superset the planner can use.
    if start_date:
        conditions.append("dd.year >= :start_year AND dd.match_date >= :start_date_str")
        params["start_year"] = start_date.year
        params["start_date_str"] = start_date.isoformat()

    if end_date:
        conditions.append("dd.year <= :end_year AND dd.match_date <= :end_date_str")
        params["end_year"] = end_date.year
        params["end_date_str"] = end_date.isoformat()
    
    # Competition filters (leagues and/or international)
    # These should be OR'd together - a delivery can be from a league OR international
    competition_conditions = []
    
    if leagues:
        expanded_leagues = expand_league_abbreviations(leagues)
        competition_conditions.append("dd.competition = ANY(:leagues)")
        params["leagues"] = expanded_leagues
    
    if include_international:
        # Was the literal 'T20I'. ODI internationals live under 'ODI', 'ICC World Cup',
        # 'ICC Champions Trophy' and 'Asia Cup', so the old predicate matched nothing and an
        # ODI query with include_international=true returned zero rows. Resolves to exactly
        # ['T20I'] for men's T20, so that path is unchanged.
        from services.competition_normalizer import international_competitions

        params["intl_comps"] = international_competitions(fmt)
        if top_teams:
            top_team_list = INTERNATIONAL_TEAMS_RANKED[:top_teams]
            competition_conditions.append("(dd.competition = ANY(:intl_comps) AND dd.team_bat = ANY(:top_teams) AND dd.team_bowl = ANY(:top_teams))")
            params["top_teams"] = top_team_list
        else:
            competition_conditions.append("dd.competition = ANY(:intl_comps)")
    
    # Combine competition conditions with OR
    if competition_conditions:
        conditions.append("(" + " OR ".join(competition_conditions) + ")")
    
    # Team filters
    team_conditions = []
    
    if teams:
        team_variations = []
        for team in teams:
            team_variations.extend(get_all_team_name_variations(team))
        team_conditions.append("(dd.team_bat = ANY(:teams) OR dd.team_bowl = ANY(:teams))")
        params["teams"] = team_variations
    
    if batting_teams:
        batting_variations = []
        for team in batting_teams:
            batting_variations.extend(get_all_team_name_variations(team))
        team_conditions.append("dd.team_bat = ANY(:batting_teams)")
        params["batting_teams"] = batting_variations
    
    if bowling_teams:
        bowling_variations = []
        for team in bowling_teams:
            bowling_variations.extend(get_all_team_name_variations(team))
        team_conditions.append("dd.team_bowl = ANY(:bowling_teams)")
        params["bowling_teams"] = bowling_variations
    
    if team_conditions:
        conditions.append("(" + " AND ".join(team_conditions) + ")")
    
    # Player filters - resolve aliases so legacy names (e.g. "YS Samra")
    # also match delivery_details full names (e.g. "Yuvraj Samra")
    # And by id where player_identity knows them: "Rohit Sharma" is India's, not Indonesia's or Haryana's.
    if players:
        params["players"] = _name_prefilter(players, db)
        ids = _player_ids(players, db)
        if ids:
            conditions.append("((dd.bat = ANY(:players) AND (dd.p_bat IS NULL OR dd.p_bat = ANY(:player_ids))) OR "
                              "(dd.bowl = ANY(:players) AND (dd.p_bowl IS NULL OR dd.p_bowl = ANY(:player_ids))))")
            params["player_ids"] = ids
        else:
            conditions.append("(dd.bat = ANY(:players) OR dd.bowl = ANY(:players))")

    if batters:
        params["batters"] = _name_prefilter(batters, db)
        conditions.append("dd.bat = ANY(:batters)")
        ids = _player_ids(batters, db)
        if ids:
            conditions.append("(dd.p_bat IS NULL OR dd.p_bat = ANY(:batter_ids))")
            params["batter_ids"] = ids

    if partnership_players:
        # Partnerships involving these players: every ball of a stand either of them was in, so a
        # stand's row counts both batters. The stand comes from partnership_stands (migration 016;
        # the feed's non_striker is wrong around wickets); the per-ball pair is the fallback for the
        # few stands that can't be paired. Alias expansion covers every stored spelling.
        pp_variants = _expand_player_names(partnership_players, db) if db else partnership_players
        # First narrow to matches where one of them had a stand (or a stand couldn't be paired), so the
        # per-ball stand lookup below runs over hundreds of matches, not every ball of the format.
        conditions.append(
            "dd.p_match IN (SELECT pss.p_match FROM partnership_stands pss WHERE pss.batter_a = ANY(:partnership_players) "
            "OR pss.batter_b = ANY(:partnership_players) OR pss.batter_a IS NULL)")
        conditions.append(
            "COALESCE((SELECT psf.batter_a = ANY(:partnership_players) OR psf.batter_b = ANY(:partnership_players) "
            "FROM partnership_stands psf WHERE psf.p_match = dd.p_match AND psf.inns = dd.inns "
            "AND (dd.over, dd.ball) BETWEEN (psf.first_over, psf.first_ball) AND (psf.last_over, psf.last_ball) "
            "AND psf.batter_a IS NOT NULL LIMIT 1), "
            "dd.bat = ANY(:partnership_players) OR dd.non_striker = ANY(:partnership_players))")
        params["partnership_players"] = pp_variants

    if bowlers:
        params["bowlers"] = _name_prefilter(bowlers, db)
        conditions.append("dd.bowl = ANY(:bowlers)")
        ids = _player_ids(bowlers, db)
        if ids:
            conditions.append("(dd.p_bowl IS NULL OR dd.p_bowl = ANY(:bowler_ids))")
            params["bowler_ids"] = ids
    
    # Batter/Bowler attribute filters
    if bat_hand:
        conditions.append("dd.bat_hand = :bat_hand")
        params["bat_hand"] = bat_hand
    
    if bowl_style:
        # The question parser and old links say RO/RL/LO/LC; the ball data since 2015 says OB/LB/SLA/LWS. Match both: "LO"
        # alone found only pre-2015 balls (Kohli v left-arm orthodox stopped in 2014, Dec 2026).
        styles = {str(v).strip().upper() for v in bowl_style if str(v).strip()}
        styles |= {LEGACY_BOWL_STYLE_CANONICAL_MAP[s] for s in styles if s in LEGACY_BOWL_STYLE_CANONICAL_MAP}
        styles |= {_MODERN_TO_LEGACY_STYLE[s] for s in styles if s in _MODERN_TO_LEGACY_STYLE}  # older rows say LO
        conditions.append("dd.bowl_style = ANY(:bowl_style)")
        params["bowl_style"] = sorted(styles)
    
    if bowl_kind:
        kind_conditions = ["dd.bowl_kind = ANY(:bowl_kind)"]
        # Fallback: when bowl_kind is NULL, infer from bowl_style
        fallback_styles = set()
        for k in bowl_kind:
            if "spin" in k.lower():
                fallback_styles.update(SPIN_STYLES)
            elif "pace" in k.lower() or "fast" in k.lower():
                fallback_styles.update(PACE_STYLES)
        if fallback_styles:
            kind_conditions.append(
                "(dd.bowl_kind IS NULL AND dd.bowl_style = ANY(:bowl_kind_fallback_styles))"
            )
            params["bowl_kind_fallback_styles"] = sorted(fallback_styles)
        conditions.append("(" + " OR ".join(kind_conditions) + ")")
        params["bowl_kind"] = bowl_kind
    
    # Crease combo filter - expand LHB_RHB to include RHB_LHB (mixed combos are equivalent)
    if crease_combo:
        expanded_crease = []
        for combo in crease_combo:
            expanded_crease.append(combo)
            if combo == "LHB_RHB":
                expanded_crease.append("RHB_LHB")
            elif combo == "RHB_LHB":
                expanded_crease.append("LHB_RHB")
        conditions.append("dd.crease_combo = ANY(:crease_combo)")
        params["crease_combo"] = list(set(expanded_crease))
    
    # Delivery detail filters
    if line:
        conditions.append("dd.line = ANY(:line)")
        params["line"] = line
    
    if length:
        conditions.append("dd.length = ANY(:length)")
        params["length"] = length
    
    if shot:
        conditions.append("dd.shot = ANY(:shot)")
        params["shot"] = shot
    
    if control is not None:
        conditions.append("dd.control = :control")
        params["control"] = control
    
    if wagon_zone:
        conditions.append("dd.wagon_zone = ANY(:wagon_zone)")
        params["wagon_zone"] = wagon_zone

    if dismissal:
        conditions.append("dd.dismissal = ANY(:dismissal)")
        params["dismissal"] = dismissal

    match_outcome_sql = get_match_outcome_sql(
        batting_team_expr="dd.team_bat",
        bowling_team_expr="dd.team_bowl",
        winner_expr="m.winner",
        outcome_json_expr="m.outcome",
    )
    chase_outcome_sql = get_chase_outcome_sql("dd.inns", match_outcome_sql, chase_innings(fmt))

    if match_outcome:
        conditions.append(f"{match_outcome_sql} = ANY(:match_outcome)")
        params["match_outcome"] = match_outcome

    if is_chase is True:
        conditions.append(f"dd.inns = {chase_innings(fmt)}")
    elif is_chase is False:
        conditions.append(f"dd.inns != {chase_innings(fmt)}")

    if chase_outcome:
        conditions.append(f"dd.inns = {chase_innings(fmt)}")
        conditions.append(f"{chase_outcome_sql} = ANY(:chase_outcome)")
        params["chase_outcome"] = chase_outcome

    if toss_decision:
        conditions.append("LOWER(COALESCE(m.toss_decision, '')) = ANY(:toss_decision)")
        params["toss_decision"] = toss_decision

    # Grouping by dismissal should only include wicket deliveries
    if group_by and "dismissal" in group_by:
        conditions.append("dd.dismissal IS NOT NULL AND dd.dismissal != ''")
    
    # Match context filters
    if innings:
        conditions.append("dd.inns = :innings")
        params["innings"] = innings
    
    if over_min is not None:
        conditions.append("dd.over >= :over_min")
        params["over_min"] = over_min
    
    if over_max is not None:
        conditions.append("dd.over <= :over_max")
        params["over_max"] = over_max

    conditions.extend(_match_and_exclusion_conditions(
        params, db, "dd.p_match", "dd.bat", "dd.bowl", match_ids, exclude_batters, exclude_bowlers,
        expand=_expand_player_names,
    ))

    where_clause = "WHERE " + " AND ".join(conditions)
    return where_clause, params


from utils.league_utils import expand_league_abbreviations


def get_all_team_name_variations(team_name):
    """Get all possible name variations for a team."""
    reverse_mapping = {}
    for full_name, abbrev in teams_mapping.items():
        if abbrev not in reverse_mapping:
            reverse_mapping[abbrev] = []
        reverse_mapping[abbrev].append(full_name)
    
    if team_name in reverse_mapping:
        return reverse_mapping[team_name] + [team_name]
    
    abbrev = teams_mapping.get(team_name)
    if abbrev and abbrev in reverse_mapping:
        return reverse_mapping[abbrev] + [team_name]
    
    return [team_name]


def handle_ungrouped_query(where_clause, params, limit, offset, db, filters, join_matches=False):
    """Return individual delivery records from delivery_details."""
    join_clause = "JOIN matches m ON m.id = dd.p_match" if join_matches else ""
    
    main_query = f"""
        SELECT 
            dd.p_match as match_id,
            dd.inns as innings,
            dd.over,
            dd.ball,
            dd.bat as batter,
            dd.bowl as bowler,
            dd.batruns as runs_off_bat,
            dd.score as total_runs,
            dd.team_bat as batting_team,
            dd.team_bowl as bowling_team,
            dd.bat_hand,
            dd.bowl_style,
            dd.bowl_kind,
            LOWER(CASE WHEN dd.crease_combo = 'RHB_LHB' THEN 'LHB_RHB' ELSE dd.crease_combo END) as crease_combo,
            dd.line,
            dd.length,
            dd.shot,
            dd.control,
            dd.wagon_x,
            dd.wagon_y,
            dd.wagon_zone,
            dd.dismissal as wicket_type,
            dd.ground as venue,
            dd.match_date as date,
            dd.competition,
            dd.year,
            dd.outcome
        FROM delivery_details dd
        {join_clause}
        {where_clause}
        ORDER BY dd.year DESC, dd.p_match, dd.inns, dd.over, dd.ball
        LIMIT :limit
        OFFSET :offset
    """
    
    result = db.execute(text(main_query), params).fetchall()
    
    formatted_results = []
    for row in result:
        formatted_results.append({
            "match_id": row[0],
            "innings": row[1],
            "over": row[2],
            "ball": row[3],
            "batter": row[4],
            "bowler": row[5],
            "runs_off_bat": row[6],
            "total_runs": row[7],
            "batting_team": row[8],
            "bowling_team": row[9],
            "bat_hand": row[10],
            "bowl_style": row[11],
            "bowl_kind": row[12],
            "crease_combo": row[13],
            "line": row[14],
            "length": row[15],
            "shot": row[16],
            "control": row[17],
            "wagon_x": row[18],
            "wagon_y": row[19],
            "wagon_zone": row[20],
            "wicket_type": row[21],
            "venue": row[22],
            "date": row[23],
            "competition": row[24],
            "year": row[25],
            "outcome": row[26]
        })
    
    # Count total
    count_query = f"""
        SELECT COUNT(*) FROM delivery_details dd
        {join_clause}
        {where_clause}
    """
    count_params = {k: v for k, v in params.items() if k not in ['limit', 'offset']}
    total_count = db.execute(text(count_query), count_params).scalar()
    
    return {
        "data": formatted_results,
        "metadata": {
            "total_matching_rows": total_count,
            "returned_rows": len(formatted_results),
            "limit": limit,
            "offset": offset,
            "has_more": total_count > (offset + len(formatted_results)),
            "filters_applied": filters,
            "note": "Individual delivery records from delivery_details"
        }
    }


# =============================================================================
# COMPUTED GROUP-BY COLUMNS (delivery-position windows)
# =============================================================================
# These columns aren't stored on delivery_details — they're produced by
# auxiliary CTEs that ROW_NUMBER() over the deliveries scan. They count LEGAL
# deliveries only (wide=0 AND noball=0) so "ball N" always means the Nth
# legal ball, matching how cricket fans count innings/spells. INNER JOINs in
# handle_grouped_query then drop wides/noballs from the result when these
# columns are in group_by.

BALL_IN_OVER_SEQ_CTE = """ball_in_over_seq AS (
    SELECT id,
           ROW_NUMBER() OVER (
               PARTITION BY p_match, inns, over
               ORDER BY ball
           ) AS ball_in_over
    FROM delivery_details
    WHERE wide = 0 AND noball = 0
)"""

BALL_IN_OVER_SEQ_JOIN = "JOIN ball_in_over_seq bio ON bio.id = dd.id"

# ball_seq carries both the ball-of-innings ROW_NUMBER (used in snapshot mode)
# AND running-window cumulative metric totals (used in cumulative mode). The
# windows partition by (p_match, inns), which caps at ~120 rows per innings,
# so the per-row cost is negligible even when only ball_in_innings is used.
# Wickets follow services/metrics/sql_defs.py: wickets_through_ball are the innings' real dismissals
# (a non-empty `dismissal` counted retired hurt and the feed's stray "not out" rows), and
# batter_wickets_through_ball the striker's own, for batter-filtered queries. Runs, wickets and
# dots here cover legal balls only, like "ball N" itself: runs off wides and no-balls fall outside
# the window (a known limitation of the cumulative view, not of the snapshot one).
_SEQ_TEAM = sql_defs.delivery_details_defs(sql_defs.TEAM, "delivery_details")
_SEQ_BATTER = sql_defs.delivery_details_defs(sql_defs.BATTER, "delivery_details")
_SEQ_BOWLER = sql_defs.delivery_details_defs(sql_defs.BOWLER, "dd")

BALL_SEQ_CTE = f"""ball_seq AS (
    SELECT id,
           ROW_NUMBER() OVER w AS ball_in_innings,
           SUM(batruns) OVER w AS runs_through_ball,
           SUM(score) OVER w AS score_through_ball,
           COUNT(*) OVER w AS balls_through_ball,
           SUM(CASE WHEN {_SEQ_TEAM.wicket} THEN 1 ELSE 0 END) OVER w AS wickets_through_ball,
           SUM(CASE WHEN {_SEQ_BATTER.wicket} THEN 1 ELSE 0 END) OVER w AS batter_wickets_through_ball,
           SUM(CASE WHEN batruns = 0 AND wide = 0 AND noball = 0 THEN 1 ELSE 0 END) OVER w AS dots_through_ball,
           SUM(CASE WHEN batruns IN (4, 6) THEN 1 ELSE 0 END) OVER w AS boundaries_through_ball,
           SUM(CASE WHEN batruns = 4 THEN 1 ELSE 0 END) OVER w AS fours_through_ball,
           SUM(CASE WHEN batruns = 6 THEN 1 ELSE 0 END) OVER w AS sixes_through_ball,
           SUM(CASE WHEN control = 1 THEN 1 ELSE 0 END) OVER w AS controlled_through_ball,
           SUM(CASE WHEN control IS NOT NULL THEN 1 ELSE 0 END) OVER w AS control_balls_through_ball
    FROM delivery_details
    WHERE wide = 0 AND noball = 0
    WINDOW w AS (
        PARTITION BY p_match, inns
        ORDER BY over, ball
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )
)"""

BALL_SEQ_JOIN = "JOIN ball_seq bs ON bs.id = dd.id"

# Spell detection: a "spell" is a continuous stint by a bowler — typically
# overs spaced by 2 (the alternating-ends rule prevents back-to-back overs
# from one bowler, so consecutive overs in a spell go N, N+2, N+4...). A
# spell break = the bowler is rotated out for more than one full pair, i.e.
# gap > 2 between two of their overs. With this threshold, overs 5, 7, 9 are
# one spell (18 legal balls); overs 5, 7, 11 are two (5+7, then 11).
SPELL_SEQ_CTES = [
    """bowler_overs AS (
        SELECT DISTINCT p_match, inns, bowl, over
        FROM delivery_details
    )""",
    """bowler_overs_marked AS (
        SELECT p_match, inns, bowl, over,
               CASE
                 WHEN LAG(over) OVER (
                        PARTITION BY p_match, inns, bowl ORDER BY over
                      ) IS NULL
                   OR over - LAG(over) OVER (
                        PARTITION BY p_match, inns, bowl ORDER BY over
                      ) > 2
                 THEN 1 ELSE 0
               END AS is_new_spell
        FROM bowler_overs
    )""",
    """bowler_spells AS (
        SELECT p_match, inns, bowl, over,
               SUM(is_new_spell) OVER (
                   PARTITION BY p_match, inns, bowl ORDER BY over
                   ROWS UNBOUNDED PRECEDING
               ) AS spell_id
        FROM bowler_overs_marked
    )""",
    # spell_seq carries both ball_in_spell AND running-window cumulative
    # totals partitioned by spell. Used in cumulative mode the same way
    # ball_seq.runs_through_ball is — the outer SUMs aggregate per-row
    # cumulative values across all spells that reached this position.
    # A spell is the bowler's: his runs (no byes / leg-byes) and the wickets credited to him (run
    # outs counted before). See the note above BALL_SEQ_CTE on legal balls only.
    f"""spell_seq AS (
        SELECT dd.id,
               ROW_NUMBER() OVER w AS ball_in_spell,
               SUM(dd.batruns) OVER w AS runs_through_ball,
               SUM(dd.score) OVER w AS score_through_ball,
               SUM({_SEQ_BOWLER.runs}) OVER w AS bowler_runs_through_ball,
               COUNT(*) OVER w AS balls_through_ball,
               SUM(CASE WHEN {_SEQ_BOWLER.wicket} THEN 1 ELSE 0 END) OVER w AS wickets_through_ball,
               SUM(CASE WHEN dd.batruns = 0 AND dd.wide = 0 AND dd.noball = 0 THEN 1 ELSE 0 END) OVER w AS dots_through_ball,
               SUM(CASE WHEN dd.batruns IN (4, 6) THEN 1 ELSE 0 END) OVER w AS boundaries_through_ball,
               SUM(CASE WHEN dd.batruns = 4 THEN 1 ELSE 0 END) OVER w AS fours_through_ball,
               SUM(CASE WHEN dd.batruns = 6 THEN 1 ELSE 0 END) OVER w AS sixes_through_ball,
               SUM(CASE WHEN dd.control = 1 THEN 1 ELSE 0 END) OVER w AS controlled_through_ball,
               SUM(CASE WHEN dd.control IS NOT NULL THEN 1 ELSE 0 END) OVER w AS control_balls_through_ball
        FROM delivery_details dd
        JOIN bowler_spells bsp
          ON bsp.p_match = dd.p_match
         AND bsp.inns = dd.inns
         AND bsp.bowl = dd.bowl
         AND bsp.over = dd.over
        WHERE dd.wide = 0 AND dd.noball = 0
        WINDOW w AS (
            PARTITION BY dd.p_match, dd.inns, dd.bowl, bsp.spell_id
            ORDER BY dd.over, dd.ball
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )
    )""",
]

SPELL_SEQ_JOIN = "JOIN spell_seq ss ON ss.id = dd.id"

# Maps a computed group_by column to the CTEs and join it requires. The
# column expression itself lives in get_grouping_columns_map() and resolves
# to the alias produced by the join (e.g. bs.ball_in_innings).
COMPUTED_GROUP_BY_COLUMNS = {
    "ball_in_over": {
        "ctes": [BALL_IN_OVER_SEQ_CTE],
        "join": BALL_IN_OVER_SEQ_JOIN,
    },
    "ball": {
        "ctes": [BALL_SEQ_CTE],
        "join": BALL_SEQ_JOIN,
    },
    "ball_in_spell": {
        "ctes": SPELL_SEQ_CTES,
        "join": SPELL_SEQ_JOIN,
    },
}


def recommend_chart_for_group_by(group_by, ball_aggregation="snapshot"):
    """Pick a default chart for a grouped /query/deliveries response.

    Returned shape matches what QueryResults.normalizeRecommendedChart accepts:
        {type, x_axis, y_axis, reason, [stacked], [secondary_y_axis], [series]}

    Returns None when no obvious default fits — the frontend then leaves the
    chart panel empty and the user picks manually.
    """
    if not group_by:
        return None

    if group_by == ["over"]:
        return {
            "type": "bar",
            "stacked": True,
            "x_axis": "over",
            "y_axis": ["runs", "wickets"],
            "reason": "Runs and wickets per over (Manhattan)",
        }

    if group_by == ["ball_in_over"]:
        return {
            "type": "bar",
            "x_axis": "ball_in_over",
            "y_axis": "strike_rate",
            "reason": "Strike rate by ball within the over",
        }

    if group_by == ["ball"]:
        if ball_aggregation == "cumulative":
            return {
                "type": "line",
                "x_axis": "ball",
                "y_axis": "strike_rate",
                "reason": "Cumulative strike rate progression",
            }
        return {
            "type": "bar",
            "x_axis": "ball",
            "y_axis": "strike_rate",
            "reason": "Per-ball strike rate (snapshot)",
        }

    if group_by == ["ball_in_spell"]:
        return {
            "type": "bar",
            "x_axis": "ball_in_spell",
            "y_axis": "strike_rate",
            "reason": "Strike rate by ball within bowler spell",
        }

    if "over" in group_by and len(group_by) == 2:
        other = next(c for c in group_by if c != "over")
        return {
            "type": "bar",
            "x_axis": "over",
            "y_axis": "runs",
            "series": other,
            "reason": f"Runs per over, split by {other}",
        }

    return None


def get_grouping_columns_map(fmt: str = "T20", gender: str = "male"):
    """Map user-friendly group_by values to delivery_details column names.

    The `phase` expression comes from format_config rather than a literal, so grouping by phase
    means powerplay/middle/death for T20 and ODI over ranges for an ODI query. For men's T20 the
    generated SQL is character-identical to the literal it replaced.
    """
    from services.analytics_common import phase_case_sql
    match_outcome_sql = get_match_outcome_sql(
        batting_team_expr="dd.team_bat",
        bowling_team_expr="dd.team_bowl",
        winner_expr="m.winner",
        outcome_json_expr="m.outcome",
    )
    chase_outcome_sql = get_chase_outcome_sql("dd.inns", match_outcome_sql, chase_innings(fmt))
    phase_sql = phase_case_sql(fmt, gender, over_column="dd.over")
    # format_config shares its keys across formats for the stats columns; an answer that says "death" for a Test would be
    # read as the end of an innings.
    test_phase = (phase_case_sql("TEST", "male", over_column="dd.over")
                  .replace("'middle'", "'old_ball'").replace("'death'", "'second_new_ball'"))
    if (fmt or "").upper() == "TEST":
        phase_sql = test_phase
    elif (fmt or "").upper() == "ALL":  # each ball by its own format: over 8 is a powerplay in an ODI, not in a T20
        phase_sql = (f"CASE dd.format WHEN 'TEST' THEN ({test_phase}) "
                     f"WHEN 'ODI' THEN ({phase_case_sql('ODI', 'male', over_column='dd.over')}) ELSE ({phase_sql}) END")

    return {
        # Location
        "venue": "dd.ground",
        "country": query_dimensions.COUNTRY,
        
        # Match identifiers
        "match_id": "dd.p_match",
        "match_date": "dd.match_date",
        "competition": competition_canonical_sql("dd.competition"),
        "year": "dd.year",
        
        # Teams
        "batting_team": "dd.team_bat",
        "bowling_team": "dd.team_bowl",
        
        # Players. Canonical names too: a feed can change how it spells a player ("Vaibhav
        # Suryavanshi" -> "Vaibhav Sooryavanshi"), and player_aliases links the spellings.
        # pa_bat / pa_bowl joins are added by handle_grouped_query.
        # And by player id first (player_identity, PLAYER_IDS_PLAN.md): one name can be several players
        # (Rohit Sharma: India, Indonesia, Haryana); a namesake shows as "Rohit Sharma (Indonesia)".
        "batter": "COALESCE(pi_bat.display_name, pa_bat.alias_name, dd.bat)",
        "bowler": "COALESCE(pi_bowl.display_name, pa_bowl.alias_name, dd.bowl)",
        # delivery_details.non_striker is mostly stored in legacy short-form
        # ("V Kohli") while dd.bat is canonical. Use player_aliases to project
        # to canonical, so non_striker / partnership groupings collapse the
        # name variants. pa_ns/pa_bat joins are added by handle_grouped_query.
        #
        # The feed's non_striker is wrong around wickets (it names the incoming batter on the dismissal
        # ball), so both come from the stand the ball belongs to (ps: partnership_stands, migration
        # 016, joined by handle_grouped_query): the partner is the stand's other batter. The per-ball
        # value is only the fallback for the ~1% of stands that can't be paired.
        "non_striker": (
            "COALESCE(CASE WHEN ps.batter_a = COALESCE(pa_bat.alias_name, dd.bat) THEN ps.batter_b "
            "WHEN ps.batter_b = COALESCE(pa_bat.alias_name, dd.bat) THEN ps.batter_a END, "
            "pa_ns.alias_name, dd.non_striker)"
        ),
        # Bidirectional pair: (Kohli, ABD) and (ABD, Kohli) collapse to one row.
        "partnership": (
            "COALESCE(ps.batter_a || ' & ' || ps.batter_b, "
            "(LEAST("
            "COALESCE(pa_bat.alias_name, dd.bat, ''), "
            "COALESCE(pa_ns.alias_name, dd.non_striker, '')"
            ") || ' & ' || GREATEST("
            "COALESCE(pa_bat.alias_name, dd.bat, ''), "
            "COALESCE(pa_ns.alias_name, dd.non_striker, '')"
            ")))"
        ),
        # Wired by the bat_pos CTE in handle_grouped_query.
        "batting_position": "bp.pos",

        # Innings/Phase
        "innings": "dd.inns",
        "phase": phase_sql,

        # Format/gender. Only meaningful alongside format=ALL, which lifts the single-format
        # pin; with a specific format selected these collapse to one row, which is harmless.
        "format": "dd.format",
        "gender": "dd.gender",
        # Delivery-position groupings.
        # `over` is a stored column. `ball_in_over` / `ball` / `ball_in_spell`
        # are computed via auxiliary CTEs (see COMPUTED_GROUP_BY_COLUMNS) and
        # joined in conditionally by handle_grouped_query.
        "over": "dd.over",
        "ball_in_over": "bio.ball_in_over",
        "ball": "bs.ball_in_innings",
        "ball_in_spell": "ss.ball_in_spell",
        
        # Batter attributes
        "bat_hand": "dd.bat_hand",
        "striker_batter_type": "dd.bat_hand",  # Backward-compatible alias
        "non_striker_batter_type": "NULL",  # Not available in delivery_details
        # Normalize crease_combo: RHB_LHB and LHB_RHB are both "mixed" - normalize to lowercase lhb_rhb
        "crease_combo": "LOWER(CASE WHEN dd.crease_combo = 'RHB_LHB' THEN 'LHB_RHB' ELSE dd.crease_combo END)",
        "ball_direction": "NULL",  # Not available in delivery_details
        
        # Bowler attributes
        "bowl_style": "dd.bowl_style",
        "bowl_kind": "dd.bowl_kind",
        
        # Delivery details
        "line": "dd.line",
        "length": "dd.length",
        "shot": "dd.shot",
        # One name per shot across the feed's two tagging schemes (services/shot_families.py).
        "shot_family": shot_family_case_sql("dd.shot"),
        "control": "dd.control",
        "wagon_zone": "dd.wagon_zone",
        # Where the ball went, on the feed's 0-363 grid (a fixed view of the ground: a right-hander's leg side on the
        # right, a left-hander's on the left); 0,0 means no position recorded. For plotting points, e.g. catches.
        "wagon_x": "dd.wagon_x",
        "wagon_y": "dd.wagon_y",
        "dismissal": "dd.dismissal",
        # Match context
        "match_outcome": match_outcome_sql,
        "chase_outcome": chase_outcome_sql,
        "toss_decision": "LOWER(COALESCE(m.toss_decision, ''))",
        "toss_match_outcome": get_toss_match_outcome_sql("m.toss_winner", "m.winner", "m.outcome"),
        # Match-context dimensions (services/query_dimensions.py); their CTEs and joins are added
        # by handle_grouped_query.
        **{name: dim.expr for name, dim in query_dimensions.dimensions(
            competition_canonical_sql("dd.competition")).items()},
    }


def _primer_metric_fields(values, innings_count, perspective: str, leverage_values=(None, None)) -> Dict:
    """Totals and rates for the T20 Primer metrics on one grouped row (None where uncovered).

    raa_lw_per_100 is leverage-weighted RAA per 100 balls: 100 * sum(raa * leverage) / sum(leverage),
    i.e. the stakes-weighted mean RAA per ball. A run saved at a high-leverage moment counts for
    more than one saved when the game was settled; on a group with average stakes it equals
    raa_per_100.
    """
    metric_balls, impact, raa, waa, wpa, avg_leverage = values
    raa_lev, lev_sum = leverage_values if leverage_values else (None, None)
    metric_balls = int(metric_balls or 0)
    if not metric_balls:
        # A bowling group of nothing but wides still has an Impact and WPA (they cost runs), but no balls to rate them over.
        only_wides = round(float(impact), 2) if impact is not None else None
        return {"metric_balls": 0, "metrics_perspective": perspective, "impact": only_wides, "impact_per_100": None,
                "impact_per_innings": round(float(impact) / innings_count, 2) if impact is not None and innings_count else None, "raa": None, "raa_per_100": None, "waa": None, "waa_per_100": None,
                "wpa": round(float(wpa), 3) if wpa is not None else None, "avg_leverage": None, "raa_lw_per_100": None}

    def rate(total):
        return round(float(total) * 100.0 / metric_balls, 2) if total is not None else None

    return {
        "metric_balls": metric_balls,
        "metrics_perspective": perspective,
        "impact": round(float(impact), 2) if impact is not None else None,
        "impact_per_100": rate(impact),
        "impact_per_innings": round(float(impact) / innings_count, 2) if impact is not None and innings_count else None,
        "raa": round(float(raa), 2) if raa is not None else None,
        "raa_per_100": rate(raa),
        "waa": round(float(waa), 3) if waa is not None else None,
        "waa_per_100": rate(waa),
        "wpa": round(float(wpa), 3) if wpa is not None else None,
        "avg_leverage": round(float(avg_leverage), 3) if avg_leverage is not None else None,
        "raa_lw_per_100": (round(float(raa_lev) * 100.0 / float(lev_sum), 2)
                           if raa_lev is not None and lev_sum else None),
    }


def _allow_working_memory(db) -> None:
    """More memory for this transaction's grouping: at the server's 4 MB, a query over every ball groups on disk."""
    db.execute(text("SET LOCAL work_mem = '64MB'"))


def handle_grouped_query(
    where_clause, params, group_by, min_balls, max_balls,
    min_runs, max_runs, limit, offset, db, filters_applied=None,
    has_batter_filters=False, show_summary_rows=False, join_matches=False,
    min_wickets=None, max_wickets=None,
    ball_aggregation="snapshot",
    fmt="T20", gender="male",
    metric_thresholds=None,
    dimension_filters=None,
    metrics_perspective=None,
    coverage_tags=None,
    rank=None,
):
    """Return aggregated cricket statistics grouped by specified columns.

    rank: {by, order, floor}: which groups come back and in what order (services/query_rank.py); None is most balls.

    coverage_tags: extra tags (TAG_COLUMNS) to count as `<tag>_tagged` / `<tag>_coverage_pct`;
    control is always counted, since every row carries control_percentage.

    dimension_filters: parsed services.query_dimensions filters (name, op, values).
    metrics_perspective: 'bowling' / 'batting' pins the sign of the Primer metrics (and, for
    'bowling', bowler-charged runs); None keeps the inferred view (bowling when grouped by bowler
    and not batter).

    One statement, one scan of delivery_details: every count and sum is taken per (group, innings),
    then rolled up per group. A second scan used to fetch the rich columns (dots, sixes, control,
    Primer metrics) for the groups on the page and join them back by name; over every ball that wrote
    all of them to disk and took 34 s (27 Dec 2026), against 12-16 s for the one scan.
    """

    grouping_columns = get_grouping_columns_map(fmt, gender)
    join_clause = "JOIN matches m ON m.id = dd.p_match" if join_matches else ""

    invalid_columns = [col for col in group_by if col not in grouping_columns]
    if invalid_columns:
        raise HTTPException(status_code=400, detail=f"Invalid group_by columns: {invalid_columns}")

    # Cumulative ball_aggregation: each row at ball position N reports the
    # average of per-innings running totals through ball N (rather than just
    # what happened ON ball N). The cumulative columns are pre-computed in
    # ball_seq / spell_seq via SUM(...) OVER (... ROWS UNBOUNDED PRECEDING),
    # then summed again by the outer GROUP BY. Two consequences:
    #   1. The metric SQL below switches from `dd.batruns` etc. to the
    #      cumulative columns on bs/ss.
    #   2. Mixing `ball` and `ball_in_spell` in cumulative mode is ambiguous
    #      (which partition's running totals do we expose?), so we 400.
    cumulative_source = None  # "bs" or "ss" — None means snapshot semantics
    if ball_aggregation == "cumulative":
        has_ball = "ball" in group_by
        has_spell = "ball_in_spell" in group_by
        if has_ball and has_spell:
            raise HTTPException(
                status_code=400,
                detail=(
                    "ball_aggregation=cumulative cannot combine `ball` and "
                    "`ball_in_spell` in the same group_by — running totals "
                    "would be ambiguous. Pick one."
                ),
            )
        if has_ball:
            cumulative_source = "bs"
        elif has_spell:
            cumulative_source = "ss"
        else:
            # Toggle is meaningless without a position-based group-by; quietly
            # fall back to snapshot rather than failing the request.
            ball_aggregation = "snapshot"

    # batting_position needs an aux CTE that ranks batters by first-ball order
    # within each innings. Compute it once over the full table and LEFT JOIN.
    needs_bat_pos = "batting_position" in group_by or any(f[0] in ("batting_position", "batting_order") for f in (dimension_filters or []))
    bat_pos_cte = ""
    bat_pos_join = ""
    if needs_bat_pos:
        bat_pos_cte = bat_pos_cte_sql(scope=f" AND p_match IN (SELECT DISTINCT dd.p_match FROM delivery_details dd {join_clause} {where_clause})")
        bat_pos_join = "LEFT JOIN bat_pos bp ON bp.p_match = dd.p_match AND bp.inns = dd.inns AND bp.bat = dd.bat"

    # Partnership / non_striker grouping: player_aliases JOIN canonicalizes
    # the legacy-form non_striker/bat values to alias_name (the canonical
    # form), so name variants for the same player collapse to one row.
    needs_partner_canon = ("partnership" in group_by) or ("non_striker" in group_by)
    pa_join = ""
    if needs_partner_canon or "batter" in group_by:
        pa_join += "LEFT JOIN " + UNAMBIGUOUS_ALIASES + " pa_bat ON pa_bat.player_name = dd.bat "
    if "batter" in group_by:
        pa_join += PLAYER_ID_JOIN_BAT
    if needs_partner_canon:
        pa_join += "LEFT JOIN " + UNAMBIGUOUS_ALIASES + " pa_ns ON pa_ns.player_name = dd.non_striker "
        # The stand each ball belongs to (migration 016), for partnership / non_striker.
        pa_join += PARTNERSHIP_STANDS_JOIN
    if "bowler" in group_by:
        pa_join += "LEFT JOIN " + UNAMBIGUOUS_ALIASES + " pa_bowl ON pa_bowl.player_name = dd.bowl "
        pa_join += PLAYER_ID_JOIN_BOWL

    # Delivery-position grouping: ROW_NUMBER over delivery_details to produce
    # ball_in_over / ball_in_innings / ball_in_spell. Each requested column
    # contributes its own CTE(s) and an INNER JOIN by dd.id (drops wides/
    # noballs from the group-by result, which is what "legal ball N" means).
    computed_ctes = []
    computed_joins = []
    for col in group_by:
        spec = COMPUTED_GROUP_BY_COLUMNS.get(col)
        if spec:
            computed_ctes.extend(spec["ctes"])
            computed_joins.append(spec["join"])
    # Match-context dimensions (services/query_dimensions.py): scoped to the matches this query
    # touches, then joined per ball. Their filters go into the WHERE after the scope is taken, so
    # e.g. "overs 2+ of the bowler" still numbers overs from his real first one.
    primer_enabled = (
        os.environ.get("QB_PRIMER_METRICS", "1") != "0" and fmt not in ("ODI", "TEST") and gender != "female"
    )
    dimension_filters = dimension_filters or []
    dim_names = list(group_by) + [f[0] for f in dimension_filters]
    side = query_dimensions.measured_side(group_by, filters_applied or {}, metrics_perspective)
    dims = query_dimensions.dimensions(competition_canonical_sql("dd.competition"), side)
    if set(dim_names) & set(query_dimensions.SPARSE_DIMENSIONS):
        for name in query_dimensions.SIDE_DIMENSIONS:
            grouping_columns[name] = dims[name].expr
        # A ball the split says nothing about (no home ground, no target) gets no nameless row.
        for name in sorted(set(group_by) & set(query_dimensions.SPARSE_DIMENSIONS)):
            where_clause = f"{where_clause} AND {dims[name].expr} IS NOT NULL"
    families = query_dimensions.needed_families(dim_names, dims)
    dim_ctes, dim_joins = query_dimensions.build_ctes(
        families, f"FROM delivery_details dd {join_clause} {where_clause}", primer_enabled,
    )
    computed_ctes.extend(dim_ctes)
    computed_joins.extend(dim_joins)
    computed_joins.extend(query_dimensions.context_joins(families, competition_canonical_sql("m.competition")))
    if dimension_filters:
        where_clause = where_clause + " AND " + " AND ".join(
            query_dimensions.filter_sql(dimension_filters, {**dims, **query_dimensions.FILTER_ONLY}, params)
        )
    # A filter-only name counts too: the summary rows don't carry its joins.
    uses_dimensions = any(n in dims or n in query_dimensions.FILTER_ONLY for n in [f[0] for f in dimension_filters]) or any(n in dims for n in dim_names)

    computed_cte_prefix = ""
    if computed_ctes:
        computed_cte_prefix = ",\n        ".join(computed_ctes) + ",\n        "
    computed_join = " ".join(computed_joins)

    group_columns = [grouping_columns[col] for col in group_by]
    select_group_clause = ", ".join(f"{db_col} as {col}" for col, db_col in zip(group_by, group_columns))
    group_by_clause = ", ".join(group_columns)
    group_cols_plain = ", ".join(group_by)

    batter_grouping = "batter" in group_by
    use_runs_off_bat_only = batter_grouping or has_batter_filters
    perspective = sql_defs.perspective_for(group_by, has_batter_filters)
    if metrics_perspective == "bowling" and "batter" not in group_by:
        # A bowling view charges the bowler only with his own runs (no byes / leg-byes).
        perspective = sql_defs.BOWLER
    ball_defs = sql_defs.delivery_details_defs(perspective, "dd")

    # Snapshot vs cumulative metric expressions. In snapshot mode each row
    # in the underlying scan contributes its own outcome. In cumulative mode
    # the per-row values are pre-summed by ball_seq/spell_seq window functions
    # (`*_through_ball`), and the outer SUM() then aggregates those running
    # totals across innings/spells.
    if cumulative_source:
        metrics_enabled = False
        src = cumulative_source  # "bs" (ball_seq) or "ss" (spell_seq)
        if use_runs_off_bat_only:
            runs_column = "runs_through_ball"
        elif src == "ss":
            runs_column = "bowler_runs_through_ball"  # a spell is the bowler's
        else:
            runs_column = "score_through_ball"  # an innings: every run
        runs_calculation = f"SUM({src}.{runs_column})"
        balls_expr = f"SUM({src}.balls_through_ball)"
        wickets_column = (
            "batter_wickets_through_ball" if (src == "bs" and use_runs_off_bat_only) else "wickets_through_ball"
        )
        wickets_expr = f"SUM({src}.{wickets_column})"
        dots_expr = f"SUM({src}.dots_through_ball)"
        boundaries_expr = f"SUM({src}.boundaries_through_ball)"
        fours_expr = f"SUM({src}.fours_through_ball)"
        sixes_expr = f"SUM({src}.sixes_through_ball)"
        control_num_expr = f"SUM({src}.controlled_through_ball)"
        control_den_expr = f"SUM({src}.control_balls_through_ball)"
        # Running totals: coverage per ball position is not defined, so none is reported.
        extra_tags = []
    else:
        # ball_metrics covers men's T20 only: skip the join elsewhere (an ODI query joined 1.4M
        # metric rows for nothing).
        metrics_enabled = primer_enabled
        # Shared definitions (services/metrics/sql_defs.py): a batter's balls exclude wides, a
        # bowler's runs exclude byes/leg-byes, wickets are the perspective's own dismissals.
        runs_calculation = ball_defs.runs_sum
        balls_expr = ball_defs.balls_sum
        wickets_expr = ball_defs.wickets_sum
        dots_expr = sql_defs.delivery_details_defs(perspective, "dd").dots_sum
        boundaries_expr = "SUM(CASE WHEN dd.batruns IN (4, 6) THEN 1 ELSE 0 END)"
        fours_expr = "SUM(CASE WHEN dd.batruns = 4 THEN 1 ELSE 0 END)"
        sixes_expr = "SUM(CASE WHEN dd.batruns = 6 THEN 1 ELSE 0 END)"
        # Control over the row's own balls: the same legal-ball rule as `balls` (a batter's balls
        # exclude wides; a bowler's and a team's exclude no-balls too). Counting every tagged row put
        # wides in the denominator: Gill's ODI control read 87.64% (3,183 of 3,632) against 87.98%
        # (3,156 of 3,587) from group_by=control. docs/query_builder_metrics.md.
        legal_ball = ball_defs.legal_ball
        control_num_expr = f"SUM(CASE WHEN {legal_ball} AND dd.control = 1 THEN 1 ELSE 0 END)"
        control_den_expr = f"SUM(CASE WHEN {legal_ball} AND dd.control IS NOT NULL THEN 1 ELSE 0 END)"
        extra_tags = [t for t in (coverage_tags or []) if t in TAG_COLUMNS and t != "control"]

    # HAVING in the new pattern is a WHERE on the aggregated CTE; predicates
    # reference the aggregated column aliases (balls/runs/wickets) rather
    # than re-issuing the SUM/COUNT.
    having_conditions = []
    if min_balls is not None:
        having_conditions.append("balls >= :min_balls")
        params["min_balls"] = min_balls
    if max_balls is not None:
        having_conditions.append("balls <= :max_balls")
        params["max_balls"] = max_balls
    if min_runs is not None:
        having_conditions.append("runs >= :min_runs")
        params["min_runs"] = min_runs
    if max_runs is not None:
        having_conditions.append("runs <= :max_runs")
        params["max_runs"] = max_runs
    if min_wickets is not None:
        having_conditions.append("wickets >= :min_wickets")
        params["min_wickets"] = min_wickets
    if max_wickets is not None:
        having_conditions.append("wickets <= :max_wickets")
        params["max_wickets"] = max_wickets
    if metric_thresholds:
        # average / strike_rate / balls_per_dismissal from the same balls/runs/wickets aliases,
        # so they filter before ORDER BY and LIMIT, like the count thresholds above.
        from services.metric_thresholds import sql_conditions
        having_conditions.extend(sql_conditions(metric_thresholds, params))

    having_predicate = " AND ".join(having_conditions) if having_conditions else "TRUE"
    having_where_clause = f"WHERE {having_predicate}" if having_conditions else ""

    # Multi-level grouping: percent_balls is shown relative to the first
    # group_by column's total. Single-level: relative to the universe.
    if len(group_by) > 1:
        parent_partition_sql = f"SUM(g.balls) OVER (PARTITION BY g.{group_by[0]})"
    else:
        parent_partition_sql = "NULL::bigint"

    final_select_groups = ", ".join(f"q.{col} as {col}" for col in group_by)
    final_order_by = ", ".join(f"q.{col}" for col in group_by)

    # T20 Primer metrics (services/metrics, table ball_metrics). Stored from the batting side;
    # grouped by bowler (and not batter) they are shown from the bowling side, as the Primer's
    # bowling tables are. Wides are left out, as in the Primer, except from a bowling view's Impact and WPA: a
    # bowler answers for his wides (sql_defs.impact_wpa_ball). Rates stay per non-wide ball, as economy
    # charges wides over legal balls. metric_balls counts the balls
    # that have metrics (men's T20 only for now), so per-100 rates stay honest when a group
    # mixes covered and uncovered deliveries. Sums run in double precision: float4 totals over
    # tens of thousands of balls wobble in the last shown digit with parallel aggregation order.
    # QB_PRIMER_METRICS=0 drops the join (kill switch if it ever costs too much on a big scan).
    metrics_join = "LEFT JOIN ball_metrics bm ON bm.delivery_id = dd.id" if metrics_enabled else ""
    if metrics_perspective in ("bowling", "batting"):
        metric_sign = -1 if metrics_perspective == "bowling" else 1
    else:
        metric_sign = -1 if ("bowler" in group_by and "batter" not in group_by) else 1
    metrics_perspective = "bowling" if metric_sign == -1 else "batting"
    metric_ball = "dd.wide = 0 AND bm.impact IS NOT NULL"
    impact_role = sql_defs.BOWLER if metric_sign == -1 else sql_defs.BATTER
    charged_ball = sql_defs.impact_wpa_ball(impact_role, "dd")

    # The rich columns, summed per (group, innings) and then per group: (name, per-ball SUM, outer type).
    # Totals only; the shares and averages are taken from them in the final SELECT.
    rich = [
        ("r_dots", dots_expr, "::bigint"), ("r_boundaries", boundaries_expr, "::bigint"),
        ("r_fours", fours_expr, "::bigint"), ("r_sixes", sixes_expr, "::bigint"),
        ("r_control_num", control_num_expr, "::bigint"), ("r_control_den", control_den_expr, "::bigint"),
    ]
    rich += [(f"r_{t}_tagged", f"SUM(CASE WHEN {legal_ball} AND {_tagged_sql(t, 'dd.' + TAG_COLUMNS[t])} THEN 1 ELSE 0 END)",
              "::bigint") for t in extra_tags]
    if metrics_enabled:
        rich += [
            ("r_metric_balls", f"SUM(CASE WHEN {metric_ball} THEN 1 ELSE 0 END)", "::bigint"),
            ("r_impact", f"SUM(CASE WHEN {charged_ball} THEN bm.impact::double precision END)", ""),
            ("r_raa", f"SUM(CASE WHEN {metric_ball} THEN bm.raa::double precision END)", ""),
            ("r_waa", f"SUM(CASE WHEN {metric_ball} THEN bm.waa::double precision END)", ""),
            ("r_wpa", f"SUM(CASE WHEN {charged_ball} THEN bm.wpa::double precision END)", ""),
            # Leverage-weighted RAA: each ball's RAA weighted by its stakes (see _primer_metric_fields).
            ("r_raa_lev", f"SUM(CASE WHEN {metric_ball} THEN bm.raa::double precision * bm.leverage::double precision END)", ""),
            ("r_lev_sum", f"SUM(CASE WHEN {metric_ball} THEN bm.leverage::double precision END)", ""),
            ("r_lev_n", f"COUNT(CASE WHEN {metric_ball} THEN bm.leverage END)", "::bigint"),
        ]
        metric_selects = f"""
            q.r_metric_balls as metric_balls,
            {metric_sign} * q.r_impact as impact,
            {metric_sign} * q.r_raa as raa,
            {metric_sign} * q.r_waa as waa,
            {metric_sign} * q.r_wpa as wpa,
            q.r_lev_sum / NULLIF(q.r_lev_n, 0) as avg_leverage,
            {metric_sign} * q.r_raa_lev as raa_lev,
            q.r_lev_sum as lev_sum"""
    else:
        metric_selects = """
            0 as metric_balls, NULL::float8 as impact, NULL::float8 as raa, NULL::float8 as waa, NULL::float8 as wpa,
            NULL::float8 as avg_leverage, NULL::float8 as raa_lev, NULL::float8 as lev_sum"""
    # Running totals: coverage per ball position is not defined, so none is reported.
    coverage_selects = ", ".join(
        ["NULL::bigint AS control_tagged" if cumulative_source else "q.r_control_den AS control_tagged"]
        + [f"q.r_{t}_tagged AS {t}_tagged" for t in extra_tags])

    # Metric thresholds on stage-2 metrics (dot/boundary/control %, Impact...) need those totals in
    # stage 1, before ORDER BY / LIMIT. Added only when a threshold asks for them; definitions match
    # the stage-2 columns below (services/metric_thresholds).
    from services.metric_thresholds import needs as threshold_needs
    extra_needs = threshold_needs(metric_thresholds or [])
    inner_extra, outer_extra = [], []
    if "dots" in extra_needs:
        inner_extra.append(f"{ball_defs.dots_sum} as t_dots")
        outer_extra.append("SUM(t_dots)::bigint as t_dots")
    if "boundaries" in extra_needs:
        inner_extra.append("SUM(CASE WHEN dd.batruns IN (4, 6) THEN 1 ELSE 0 END) as t_boundaries")
        outer_extra.append("SUM(t_boundaries)::bigint as t_boundaries")
    if "control" in extra_needs:
        # Same legal-ball rule as the stage-2 control_percentage it filters on.
        legal_dd = sql_defs.delivery_details_defs(perspective, "dd").legal_ball
        inner_extra.append(f"SUM(CASE WHEN {legal_dd} AND dd.control = 1 THEN 1 ELSE 0 END) as t_ctrl_num")
        inner_extra.append(f"SUM(CASE WHEN {legal_dd} AND dd.control IS NOT NULL THEN 1 ELSE 0 END) as t_ctrl_den")
        outer_extra.append("SUM(t_ctrl_num)::bigint as t_ctrl_num")
        outer_extra.append("SUM(t_ctrl_den)::bigint as t_ctrl_den")
    if "metrics" in extra_needs and metrics_enabled:
        mb = "dd.wide = 0 AND bm.impact IS NOT NULL"
        inner_extra += [
            f"SUM(CASE WHEN {mb} THEN 1 ELSE 0 END) as t_metric_balls",
            f"{metric_sign} * SUM(CASE WHEN {sql_defs.impact_wpa_ball(impact_role, 'dd')} THEN bm.impact::double precision END) as t_impact",
            f"{metric_sign} * SUM(CASE WHEN {mb} THEN bm.raa::double precision END) as t_raa",
            f"{metric_sign} * SUM(CASE WHEN {mb} THEN bm.waa::double precision END) as t_waa",
            f"{metric_sign} * SUM(CASE WHEN {sql_defs.impact_wpa_ball(impact_role, 'dd')} THEN bm.wpa::double precision END) as t_wpa",
            f"SUM(CASE WHEN {mb} THEN bm.leverage::double precision END) as t_lev_sum",
            f"COUNT(CASE WHEN {mb} THEN bm.leverage END) as t_lev_n",
        ]
        outer_extra += [
            "SUM(t_metric_balls)::bigint as t_metric_balls", "SUM(t_impact) as t_impact", "SUM(t_raa) as t_raa",
            "SUM(t_waa) as t_waa", "SUM(t_wpa) as t_wpa", "SUM(t_lev_sum) as t_lev_sum",
            "SUM(t_lev_n)::bigint as t_lev_n",
        ]
    inner_extra += [f"{expr} as {name}" for name, expr, _ in rich]
    outer_extra += [f"SUM({name}){cast} as {name}" for name, _, cast in rich]
    if rank and rank["by"] in query_rank.INNINGS:
        outer_extra += [f"{expr} as r_{name}" for name, (expr, _) in query_rank.INNINGS.items()]
        metric_selects += "".join(f", q.r_{name} as {name}" for name in query_rank.INNINGS)
    rank_order, rank_floor_col = "balls DESC", ""
    if rank:
        rank_order = query_rank.order_sql(rank["by"], rank["order"], metric_sign, bool(metrics_enabled))
        if rank["floor"]:
            counted_by = rank["by"] if metrics_enabled else None
            rank_floor_col = ", " + query_rank.floor_sql(group_by, fmt, rank["floor"], counted_by) + " as rank_floor"
            outs = query_rank.MIN_OUTS if rank["by"] in query_rank.PER_OUT and "match_id" not in group_by else 0
            having_where_clause = f"WHERE {having_predicate} AND {query_rank.counted(counted_by)} >= rank_floor AND wickets >= {outs}"
            coverage_selects += ", q.rank_floor AS rank_floor"
        if rank.get("finished"):
            having_where_clause = f"{having_where_clause or 'WHERE TRUE'} AND {query_rank.finished_sql(fmt)}"
    final_rank = rank_order if not rank else re.sub(r"\b(balls|runs|wickets|innings_count|r_\w+)\b", r"q.\1", rank_order)
    stage1_inner_extra = "".join(f",\n                {c}" for c in inner_extra)
    stage1_outer_extra = "".join(f",\n                {c}" for c in outer_extra)

    combined_query = f"""
        WITH {bat_pos_cte}{computed_cte_prefix}group_innings AS (
            -- Two-level aggregation: per (group, innings) first, then per group. COUNT(*) of the
            -- innings rows is exactly COUNT(DISTINCT (p_match, inns)), without the sort of every
            -- matching ball that the DISTINCT forced (3 s of 6 s for all men's T20 by phase).
            SELECT
                {select_group_clause},
                {balls_expr} as balls,
                {runs_calculation} as runs,
                {wickets_expr} as wickets{stage1_inner_extra}
            FROM delivery_details dd
            {bat_pos_join}
            {pa_join}
            {computed_join}
            {join_clause}
            {metrics_join}
            {where_clause}
            GROUP BY {group_by_clause}, dd.p_match, dd.inns
        ),
        all_groups AS (
            SELECT
                {group_cols_plain},
                SUM(balls)::bigint as balls,
                COUNT(*) as innings_count,
                SUM(runs)::bigint as runs,
                SUM(wickets)::bigint as wickets{stage1_outer_extra}
            FROM group_innings
            GROUP BY {group_cols_plain}
        ),
        with_totals AS (
            SELECT g.*,
                SUM(g.balls) OVER () as universe_balls,
                {parent_partition_sql} as parent_balls{rank_floor_col}
            FROM all_groups g
        ),
        qualifying AS (
            SELECT *,
                COUNT(*) OVER () as total_groups_after_having,
                SUM(innings_count) OVER () as total_innings_after_having
            FROM with_totals
            {having_where_clause}
            -- Group columns break ties, so which tied groups make a page is not left to the plan.
            ORDER BY {rank_order}, {group_cols_plain}
            LIMIT :limit OFFSET :offset
        )
        SELECT
            {final_select_groups},
            q.balls, q.innings_count, q.runs, q.wickets,
            q.universe_balls, q.parent_balls,
            q.total_groups_after_having, q.total_innings_after_having,
            q.r_dots as dots,
            q.r_boundaries as boundaries,
            q.r_fours as fours,
            q.r_sixes as sixes,
            CASE WHEN q.wickets > 0 THEN CAST(q.runs AS DECIMAL) / q.wickets ELSE NULL END as average,
            CASE WHEN q.balls > 0 THEN (CAST(q.runs AS DECIMAL) * 100.0) / q.balls ELSE 0 END as strike_rate,
            CASE WHEN q.wickets > 0 THEN CAST(q.balls AS DECIMAL) / q.wickets ELSE NULL END as balls_per_dismissal,
            CASE WHEN q.balls > 0
                THEN (CAST(q.r_dots AS DECIMAL) * 100.0) / q.balls
                ELSE 0 END as dot_percentage,
            CASE WHEN q.balls > 0
                THEN (CAST(q.r_boundaries AS DECIMAL) * 100.0) / q.balls
                ELSE 0 END as boundary_percentage,
            CASE WHEN q.r_control_den > 0
                THEN (CAST(q.r_control_num AS DECIMAL) * 100.0) / q.r_control_den
                ELSE NULL END as control_percentage,
            {metric_selects},
            {coverage_selects}
        FROM qualifying q
        ORDER BY {final_rank if rank else 'q.balls DESC'}, {final_order_by}
    """

    _allow_working_memory(db)
    result = db.execute(text(combined_query), params).fetchall()

    universe_balls = 0
    total_groups = 0
    total_innings_in_query = 0
    formatted_results = []
    n = len(group_by)

    for row in result:
        row_dict = {col: row[i] for i, col in enumerate(group_by)}
        balls = row[n]
        innings_count = row[n + 1]
        runs = row[n + 2]
        wickets = row[n + 3]
        universe_balls = row[n + 4] or 0
        parent_balls = row[n + 5]
        total_groups = row[n + 6] or 0
        total_innings_in_query = row[n + 7] or 0
        dots = row[n + 8]
        boundaries = row[n + 9]
        fours = row[n + 10]
        sixes = row[n + 11]
        average = row[n + 12]
        strike_rate = row[n + 13]
        balls_per_dismissal = row[n + 14]
        dot_percentage = row[n + 15]
        boundary_percentage = row[n + 16]
        control_percentage = row[n + 17]
        metric_balls = row[n + 18] or 0

        if len(group_by) > 1 and parent_balls is not None and parent_balls > 0:
            percent_balls = round((balls / parent_balls) * 100, 2)
        elif universe_balls > 0:
            percent_balls = round((balls / universe_balls) * 100, 2)
        else:
            percent_balls = 0

        row_dict.update({
            "balls": balls,
            "innings_count": innings_count,
            "runs": runs,
            "wickets": wickets,
            "dots": dots,
            "boundaries": boundaries,
            "fours": fours,
            "sixes": sixes,
            "average": float(average) if average is not None else None,
            "strike_rate": float(strike_rate) if strike_rate is not None else 0,
            "balls_per_dismissal": float(balls_per_dismissal) if balls_per_dismissal is not None else None,
            "dot_percentage": float(dot_percentage) if dot_percentage is not None else 0,
            "boundary_percentage": float(boundary_percentage) if boundary_percentage is not None else 0,
            "control_percentage": float(control_percentage) if control_percentage is not None else None,
            "percent_balls": percent_balls,
            **_primer_metric_fields(row[n + 18:n + 24], innings_count, metrics_perspective, row[n + 24:n + 26]),
        })
        mapping = row._mapping
        for tag in ["control", *extra_tags]:
            tagged = mapping.get(f"{tag}_tagged")
            row_dict[f"{tag}_tagged"] = int(tagged) if tagged is not None else None
        _attach_coverage(row_dict, ["control", *extra_tags])
        if rank and rank["by"] in query_rank.INNINGS:
            row_dict.update({name: int(mapping[name] or 0) for name in query_rank.INNINGS})
        if rank and rank["floor"]:
            rank["min_balls"] = int(mapping["rank_floor"])
        formatted_results.append(row_dict)

    # Empty Stage 2 means no rows passed HAVING (or LIMIT/OFFSET past the
    # end). Window-function metadata is unavailable in that case — fall back
    # to one cheap aggregate over the same all_groups CTE so the response
    # still carries accurate totals.
    if not formatted_results:
        fallback_params = {k: v for k, v in params.items() if k not in ['limit', 'offset']}
        fallback_query = f"""
            WITH {bat_pos_cte}{computed_cte_prefix}all_groups AS (
                SELECT
                    {select_group_clause},
                    {balls_expr} as balls,
                    COUNT(DISTINCT (dd.p_match, dd.inns)) as innings_count,
                    {runs_calculation} as runs,
                    {wickets_expr} as wickets
                FROM delivery_details dd
                {bat_pos_join}
                {pa_join}
                {computed_join}
                {join_clause}
                {where_clause}
                GROUP BY {group_by_clause}
            )
            SELECT
                COALESCE(SUM(balls), 0) as universe_balls,
                COUNT(*) FILTER (WHERE {having_predicate}) as total_groups,
                COALESCE(SUM(innings_count) FILTER (WHERE {having_predicate}), 0) as total_innings
            FROM all_groups
        """
        fb_row = db.execute(text(fallback_query), fallback_params).fetchone()
        if fb_row:
            universe_balls = fb_row[0] or 0
            total_groups = fb_row[1] or 0
            total_innings_in_query = fb_row[2] or 0

    summary_data = None
    percentages = None
    # Summary rows roll up parent groups under snapshot semantics (raw SUM
    # over deliveries). They don't have a clean meaning in cumulative mode —
    # the metrics there are already cross-innings averages of running totals
    # — so skip summaries when cumulative is active.
    # Summary rows are built without the dimension joins; skip them when dimensions are in play.
    if show_summary_rows and len(group_by) >= 1 and not cumulative_source and not uses_dimensions:
        summary_data, percentages = generate_summary_data(
            where_clause, params, group_by, ball_defs, db, universe_balls,
            join_matches=join_matches, fmt=fmt, gender=gender,
        )

    return {
        "data": formatted_results,
        "summary_data": summary_data,
        "percentages": percentages,
        "metadata": {
            "total_groups": total_groups,
            "total_innings_in_query": total_innings_in_query,
            "returned_groups": len(formatted_results),
            "total_balls_in_query": universe_balls,
            "limit": limit,
            "offset": offset,
            "has_more": total_groups > (offset + len(formatted_results)),
            "grouped_by": group_by,
            "filters_applied": filters_applied,
            "has_summaries": summary_data is not None,
            "ball_aggregation": ball_aggregation,
            "recommended_chart": recommend_chart_for_group_by(group_by, ball_aggregation),
            "note": "Grouped data from delivery_details with cricket aggregations"
        }
    }


def generate_summary_data(where_clause, params, group_by, ball_defs, db, total_balls, join_matches=False,
                          fmt="T20", gender="male"):
    """Generate hierarchical summary data for grouped queries with percent_balls."""
    try:
        grouping_columns = get_grouping_columns_map(fmt, gender)
        join_clause = "JOIN matches m ON m.id = dd.p_match" if join_matches else ""
        summaries = {}
        percentages = {}
        
        # Generate summaries for each level of grouping
        for level in range(1, len(group_by) + 1):
            summary_group_by = group_by[:level]
            
            if level == 1:
                summary_key = f"{summary_group_by[0]}_summaries"
            else:
                summary_key = f"level_{level}_summaries"
            
            summary_columns = []
            summary_group_clause = []
            
            for col in summary_group_by:
                db_column = grouping_columns[col]
                summary_group_clause.append(db_column)
                summary_columns.append(f"{db_column} as {col}")
            
            summary_group_by_clause = ", ".join(summary_group_clause)
            summary_select_clause = ", ".join(summary_columns)
            summary_needs_bat_pos = "batting_position" in summary_group_by
            summary_bat_pos_cte = ""
            summary_bat_pos_join = ""
            if summary_needs_bat_pos:
                summary_bat_pos_cte = "WITH " + bat_pos_cte_sql().rstrip().rstrip(",") + "\n                "
                summary_bat_pos_join = "LEFT JOIN bat_pos bp ON bp.p_match = dd.p_match AND bp.inns = dd.inns AND bp.bat = dd.bat"

            summary_needs_partner_canon = ("partnership" in summary_group_by) or ("non_striker" in summary_group_by)
            summary_pa_join = ""
            if summary_needs_partner_canon or "batter" in summary_group_by:
                summary_pa_join += "LEFT JOIN " + UNAMBIGUOUS_ALIASES + " pa_bat ON pa_bat.player_name = dd.bat "
            if "batter" in summary_group_by:
                summary_pa_join += PLAYER_ID_JOIN_BAT
            if summary_needs_partner_canon:
                summary_pa_join += "LEFT JOIN " + UNAMBIGUOUS_ALIASES + " pa_ns ON pa_ns.player_name = dd.non_striker "
                summary_pa_join += PARTNERSHIP_STANDS_JOIN
            if "bowler" in summary_group_by:
                summary_pa_join += "LEFT JOIN " + UNAMBIGUOUS_ALIASES + " pa_bowl ON pa_bowl.player_name = dd.bowl "
                summary_pa_join += PLAYER_ID_JOIN_BOWL

            # Same conditional CTE/join splicing as handle_grouped_query for
            # ball_in_over / ball / ball_in_spell. The bat_pos block uses a
            # leading WITH; for summaries we need to emit a single WITH that
            # combines bat_pos (if any) with the computed CTEs.
            summary_computed_ctes = []
            summary_computed_joins = []
            for col in summary_group_by:
                spec = COMPUTED_GROUP_BY_COLUMNS.get(col)
                if spec:
                    summary_computed_ctes.extend(spec["ctes"])
                    summary_computed_joins.append(spec["join"])
            summary_computed_join = " ".join(summary_computed_joins)

            if summary_computed_ctes:
                if summary_bat_pos_cte:
                    # Strip the trailing newline/whitespace from bat_pos block,
                    # extract its CTE body, and merge.
                    bat_pos_body = bat_pos_cte_sql().rstrip().rstrip(",")
                    all_ctes = [bat_pos_body] + summary_computed_ctes
                    summary_bat_pos_cte = "WITH " + ",\n                ".join(all_ctes) + "\n                "
                else:
                    summary_bat_pos_cte = "WITH " + ",\n                ".join(summary_computed_ctes) + "\n                "

            summary_query = f"""
                {summary_bat_pos_cte}
                SELECT
                    {summary_select_clause},
                    {ball_defs.balls_sum} as total_balls,
                    {ball_defs.runs_sum} as total_runs,
                    {ball_defs.wickets_sum} as total_wickets,
                    {ball_defs.dots_sum} as total_dots,
                    SUM(CASE WHEN dd.batruns IN (4, 6) THEN 1 ELSE 0 END) as total_boundaries,
                    CASE WHEN {ball_defs.balls_sum} > 0
                        THEN (CAST({ball_defs.runs_sum} AS DECIMAL) * 100.0) / {ball_defs.balls_sum}
                        ELSE 0 END as strike_rate
                FROM delivery_details dd
                {summary_bat_pos_join}
                {summary_pa_join}
                {summary_computed_join}
                {join_clause}
                {where_clause}
                GROUP BY {summary_group_by_clause}
                ORDER BY total_balls DESC
            """
            
            summary_params = {k: v for k, v in params.items() if k not in ['limit', 'offset', 'min_balls', 'max_balls', 'min_runs', 'max_runs', 'min_wickets', 'max_wickets']}
            summary_result = db.execute(text(summary_query), summary_params).fetchall()
            
            formatted_summaries = []
            level_percentages = {}
            
            for row in summary_result:
                summary_dict = {}
                for i, col in enumerate(summary_group_by):
                    summary_dict[col] = row[i]
                
                stats_start = len(summary_group_by)
                balls = row[stats_start]
                # Summary rows show percent of total query
                percent_balls = round((balls / total_balls) * 100, 2) if total_balls > 0 else 0
                
                summary_dict.update({
                    "total_balls": balls,
                    "total_runs": row[stats_start + 1],
                    "total_wickets": row[stats_start + 2],
                    "total_dots": row[stats_start + 3],
                    "total_boundaries": row[stats_start + 4],
                    "strike_rate": float(row[stats_start + 5]) if row[stats_start + 5] is not None else 0,
                    "percent_balls": percent_balls
                })
                formatted_summaries.append(summary_dict)
                
                # Build key for percentage lookup (level 1 only)
                if level == 1:
                    key = str(row[0])
                    level_percentages[key] = {"percent": percent_balls, "balls": balls}
            
            summaries[summary_key] = formatted_summaries
            
            # Store first-level data for easy lookup
            if level == 1:
                percentages = level_percentages
        
        return summaries, percentages
        
    except Exception as e:
        logger.error(f"Error generating summary data: {str(e)}")
        return None, None


# ---------------------------------------------------------------------------------------------
# Keyword entry point shared by the HTTP route (routers/query_builder_v2.py) and the MCP
# connector (mcp_server/). query_deliveries_service takes every filter positionally with no
# defaults; this wrapper supplies the same defaults as the route's Query() declarations and
# owns the per-format bounds check, so the two callers cannot drift apart.
# ---------------------------------------------------------------------------------------------


#: Columns the query builder can group by. Advertised by /query/deliveries/columns and used as
#: the MCP tool's enum, so both stay in step with what the service supports.
GROUP_BY_COLUMNS = (
    "venue", "country", "match_id", "match_date", "competition", "year",
    "batting_team", "bowling_team",
    "batter", "bowler", "non_striker", "partnership", "batting_position",
    "innings", "phase",
    "over", "ball_in_over", "ball", "ball_in_spell",
    "match_outcome", "chase_outcome", "toss_decision",
    "bat_hand", "striker_batter_type",
    "bowl_style", "bowl_kind", "crease_combo",
    "line", "length", "shot", "shot_family", "control", "wagon_zone", "dismissal",
    "format",
    *query_dimensions.DIMENSION_NAMES,
)


class QueryValidationError(ValueError):
    """A request the query builder rejects as invalid (the route maps this to HTTP 422)."""


def validate_format_bounds(
    fmt: str,
    gender: str,
    over_min: Optional[int],
    over_max: Optional[int],
    innings: Optional[int],
) -> None:
    """
    Reject over/innings values outside the requested format. A 40th over is a normal ODI filter
    and a nonsense T20 one, so the limits cannot be static. 'ALL' spans formats, so the widest
    (Test) bounds apply.
    """
    from format_config import effective_over_max, get_format

    spec = get_format("TEST" if fmt == "ALL" else fmt, gender)
    over_cap = effective_over_max(spec)
    for name, value in (("over_min", over_min), ("over_max", over_max)):
        if value is not None and value > over_cap:
            raise QueryValidationError(
                f"{name}={value} is out of range for {spec.label}: valid overs are 0-{over_cap}."
            )
    if innings is not None and not (1 <= innings <= spec.innings_count):
        raise QueryValidationError(
            f"innings={innings} is invalid for {spec.label}: valid innings are 1-{spec.innings_count}."
        )


def _run_deliveries_query_uncached(
    db,
    *,
    venue: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    leagues: Optional[List[str]] = None,
    teams: Optional[List[str]] = None,
    batting_teams: Optional[List[str]] = None,
    bowling_teams: Optional[List[str]] = None,
    players: Optional[List[str]] = None,
    batters: Optional[List[str]] = None,
    bowlers: Optional[List[str]] = None,
    bat_hand: Optional[str] = None,
    bowl_style: Optional[List[str]] = None,
    bowl_kind: Optional[List[str]] = None,
    crease_combo: Optional[List[str]] = None,
    line: Optional[List[str]] = None,
    length: Optional[List[str]] = None,
    shot: Optional[List[str]] = None,
    control: Optional[int] = None,
    wagon_zone: Optional[List[int]] = None,
    dismissal: Optional[List[str]] = None,
    innings: Optional[int] = None,
    over_min: Optional[int] = None,
    over_max: Optional[int] = None,
    match_outcome: Optional[List[str]] = None,
    is_chase: Optional[bool] = None,
    chase_outcome: Optional[List[str]] = None,
    toss_decision: Optional[List[str]] = None,
    day_or_night: Optional[str] = None,
    group_by: Optional[List[str]] = None,
    show_summary_rows: bool = False,
    ball_aggregation: str = "snapshot",
    min_balls: Optional[int] = None,
    max_balls: Optional[int] = None,
    min_runs: Optional[int] = None,
    max_runs: Optional[int] = None,
    min_wickets: Optional[int] = None,
    max_wickets: Optional[int] = None,
    limit: int = 1000,
    offset: int = 0,
    include_international: bool = False,
    top_teams: Optional[int] = None,
    query_mode: str = "delivery",
    fmt: str = "ALL",
    gender: str = "male",
    having: Optional[List[str]] = None,
    match_ids: Optional[List[str]] = None,
    exclude_batters: Optional[List[str]] = None,
    exclude_bowlers: Optional[List[str]] = None,
    dimension_filters: Optional[List[str]] = None,
    metrics_perspective: Optional[str] = None,
    shot_family: Optional[List[str]] = None,
    partnership_players: Optional[List[str]] = None,
    rank_by: Optional[str] = None,
    rank_order: Optional[str] = None,
    finished: bool = False,
) -> Dict[str, Any]:
    """Validate and run a query-builder request. Raises QueryValidationError on bad bounds.

    shot_family: shot families (services/shot_families.py), OR'd with `shot`.
    partnership_players: partnerships involving these players -- every ball either batter faced.
    With group_by=partnership, a `batters` filter is read this way too (it used to count only the
    named batter's balls of each stand), and the response says so.
    """
    from database import FORMAT_PATHS

    validate_format_bounds(fmt, gender, over_min, over_max, innings)
    if metrics_perspective not in (None, "", "auto", "bowling", "batting"):
        raise QueryValidationError("metrics_perspective must be 'bowling' or 'batting' (or omitted to infer it).")
    metrics_perspective = metrics_perspective if metrics_perspective in ("bowling", "batting") else None
    rank = None
    if rank_by:
        if rank_by not in query_rank.RANKS:
            raise QueryValidationError(f"rank_by must be one of: {', '.join(query_rank.RANKS)}.")
        if group_by and query_mode == "delivery" and ball_aggregation != "cumulative":
            named = query_rank.named_kind(group_by, batters, bowlers, bool(players or partnership_players or match_ids))
            rank = {"by": rank_by, "order": "asc" if rank_order == "asc" else "desc",
                    "floor": query_rank.needs_floor(rank_by, min_balls, named),
                    "finished": finished and {"match_id", "batting_team"} <= set(group_by)}
    notes: List[str] = []
    if shot_family:
        from services.shot_families import UnknownShotFamily, describe, shots_for
        try:
            shot = list(dict.fromkeys([*(shot or []), *shots_for(shot_family)]))
        except UnknownShotFamily as exc:
            raise QueryValidationError(str(exc))
        notes.append(f"Shot families: {describe(shot_family)}.")
    partnership_players = list(partnership_players or [])
    if "partnership" in (group_by or []) and batters and not partnership_players:
        partnership_players, batters = list(batters), []
        notes.append("Grouped by partnership, the batters filter means partnerships involving those players: "
                      "both batters' balls are counted (use partnership_players to say so explicitly).")
    if (getattr(db, "info", None) or {}).get("format_path") == FORMAT_PATHS["ALL"] and "format" not in (group_by or []) and not leagues and not match_ids:
        notes.append("These rows add T20s, ODIs and Tests together. Group by format to split them, or pin one format.")
    if query_mode == "team_innings":
        from services.team_innings import query_team_innings
        return query_team_innings(
            db, venue=venue, start_date=start_date, end_date=end_date, leagues=leagues or [],
            teams=teams or [], batting_teams=batting_teams or [], bowling_teams=bowling_teams or [],
            innings=innings, match_outcome=match_outcome or [], is_chase=is_chase, toss_decision=toss_decision or [],
            day_or_night=day_or_night, group_by=group_by or [], include_international=include_international,
            top_teams=top_teams, fmt=fmt, gender=gender, match_ids=match_ids or [],
            dimension_filters=dimension_filters or [], limit=limit, offset=offset,
            ball_level=dict(players=players, batters=batters, bowlers=bowlers, bat_hand=bat_hand,
                            bowl_style=bowl_style, bowl_kind=bowl_kind, crease_combo=crease_combo, line=line,
                            length=length, shot=shot, control=control, wagon_zone=wagon_zone, dismissal=dismissal,
                            over_min=over_min, over_max=over_max, exclude_batters=exclude_batters,
                            exclude_bowlers=exclude_bowlers, having=having),
        )
    try:
        parsed_dimension_filters = query_dimensions.parse_filters(dimension_filters, query_dimensions.FILTER_NAMES)
    except query_dimensions.DimensionFilterError as exc:
        raise QueryValidationError(str(exc))
    # A ground goes by several names in the data: leaving it out leaves out all of them.
    parsed_dimension_filters = [f for name, op, values in parsed_dimension_filters for f in (
        [(name, op, [a]) for v in values for a in {v, *get_venue_aliases(v)}] if name == "venue" and op == "ne" else [(name, op, values)])]
    from services.metric_thresholds import ThresholdError, parse as parse_thresholds
    try:
        metric_thresholds, threshold_warnings = parse_thresholds(having)
    except ThresholdError as exc:
        raise QueryValidationError(str(exc))
    if metric_thresholds and query_mode == "delivery":
        from services.metric_thresholds import applicable
        metric_thresholds, more = applicable(
            metric_thresholds,
            # Same rule as handle_grouped_query's metrics_enabled (ball_metrics is men's T20 only).
            primer_available=(
                os.environ.get("QB_PRIMER_METRICS", "1") != "0"
                and fmt not in ("ODI", "TEST") and gender != "female"
            ),
            cumulative=(ball_aggregation == "cumulative"),
        )
        threshold_warnings = threshold_warnings + more
    if metric_thresholds and query_mode != "delivery":
        # The innings-table modes do not support them yet: say so rather than drop them silently.
        threshold_warnings = threshold_warnings + [
            "Metric filters (average, strike rate...) currently apply in ball-by-ball mode only; not applied here."
        ]
    result = query_deliveries_service(
        venue=venue,
        start_date=start_date,
        end_date=end_date,
        leagues=leagues or [],
        teams=teams or [],
        batting_teams=batting_teams or [],
        bowling_teams=bowling_teams or [],
        players=players or [],
        batters=batters or [],
        bowlers=bowlers or [],
        bat_hand=bat_hand,
        bowl_style=bowl_style or [],
        bowl_kind=bowl_kind or [],
        crease_combo=crease_combo or [],
        line=line or [],
        length=length or [],
        shot=shot or [],
        control=control,
        wagon_zone=wagon_zone or [],
        dismissal=dismissal or [],
        innings=innings,
        over_min=over_min,
        over_max=over_max,
        match_outcome=match_outcome or [],
        is_chase=is_chase,
        chase_outcome=chase_outcome or [],
        toss_decision=toss_decision or [],
        group_by=group_by or [],
        show_summary_rows=show_summary_rows,
        min_balls=min_balls,
        max_balls=max_balls,
        min_runs=min_runs,
        max_runs=max_runs,
        min_wickets=min_wickets,
        max_wickets=max_wickets,
        limit=limit,
        offset=offset,
        include_international=include_international,
        top_teams=top_teams,
        query_mode=query_mode,
        db=db,
        ball_aggregation=ball_aggregation,
        day_or_night=day_or_night,
        fmt=fmt,
        gender=gender,
        metric_thresholds=metric_thresholds if query_mode == "delivery" else None,
        threshold_warnings=threshold_warnings,
        match_ids=match_ids or [],
        exclude_batters=exclude_batters or [],
        exclude_bowlers=exclude_bowlers or [],
        dimension_filters=parsed_dimension_filters,
        metrics_perspective=metrics_perspective,
        partnership_players=partnership_players,
        rank=rank,
    )
    if isinstance(result, dict) and query_mode == "delivery" and group_by and ball_aggregation != "cumulative":
        tag_filters = [t for t, on in (("line", line), ("length", length), ("shot", shot),
                                      ("control", control is not None), ("wagon_zone", wagon_zone)) if on]
        if tag_filters and result.get("data"):
            # A tag filter keeps only the balls that carry the tag, so a group's count is short by
            # its untagged balls. Coverage has to come from the group's balls before that filter.
            coverage = query_deliveries_service(
                venue=venue, start_date=start_date, end_date=end_date, leagues=leagues or [], teams=teams or [],
                batting_teams=batting_teams or [], bowling_teams=bowling_teams or [], players=players or [],
                batters=batters or [], bowlers=bowlers or [], bat_hand=bat_hand, bowl_style=bowl_style or [],
                bowl_kind=bowl_kind or [], crease_combo=crease_combo or [], line=[], length=[], shot=[],
                control=None, wagon_zone=[], dismissal=dismissal or [], innings=innings, over_min=over_min,
                over_max=over_max, match_outcome=match_outcome or [], is_chase=is_chase,
                chase_outcome=chase_outcome or [], toss_decision=toss_decision or [], group_by=group_by,
                show_summary_rows=False, min_balls=None, max_balls=None, min_runs=None, max_runs=None,
                min_wickets=None, max_wickets=None, limit=100000, offset=0,
                include_international=include_international, top_teams=top_teams, query_mode=query_mode, db=db,
                ball_aggregation=ball_aggregation, day_or_night=day_or_night, fmt=fmt, gender=gender,
                match_ids=match_ids or [], exclude_batters=exclude_batters or [],
                exclude_bowlers=exclude_bowlers or [], dimension_filters=parsed_dimension_filters,
                metrics_perspective=metrics_perspective, partnership_players=partnership_players,
                coverage_tags=tag_filters,
            )
            by_key = {tuple(str(r.get(g)) for g in group_by): r for r in coverage.get("data") or []}
            for row in result["data"]:
                base = by_key.get(tuple(str(row.get(g)) for g in group_by)) or {}
                for tag in tag_filters:
                    row[f"{tag}_coverage_pct"] = base.get(f"{tag}_coverage_pct")
            result.setdefault("metadata", {})["coverage"] = {
                "tags": tag_filters,
                "basis": "share of the group's balls with the tag, before the tag filters",
            }
    if isinstance(result, dict) and notes:
        meta = result.setdefault("metadata", {})
        meta["warnings"] = list(meta.get("warnings") or []) + notes
    if isinstance(result, dict) and "partnership" in (group_by or []):
        result.setdefault("metadata", {})["definitions"] = PARTNERSHIP_DEFINITIONS
    if metric_thresholds and query_mode == "delivery" and isinstance(result, dict):
        from services.metric_thresholds import describe
        result.setdefault("metadata", {})["metric_filters"] = describe(metric_thresholds)
    if query_mode != "delivery" and threshold_warnings and isinstance(result, dict):
        result.setdefault("metadata", {}).setdefault("warnings", [])
        result["metadata"]["warnings"] = list(result["metadata"]["warnings"] or []) + threshold_warnings
    return result


#: What a partnership row counts (group_by=partnership): docs/query_builder_metrics.md.
PARTNERSHIP_DEFINITIONS = {
    "partnership": "The two batters at the crease, either way round (A & B is B & A).",
    "runs": "Every run scored while the pair batted, extras included (wides, no-balls, byes, leg-byes).",
    "balls": "Legal balls bowled to the pair (wides and no-balls excluded), whichever of them faced.",
    "wickets": "Dismissals while the pair batted, run-outs included; retirements are not dismissals.",
    "average": "Runs per dismissal: the partnership's runs divided by the times it ended in a dismissal.",
    "control_percentage": "Controlled shots / balls with a control tag, over the pair's legal balls.",
}


def run_deliveries_query(db, **kwargs):
    """Run a query-builder query through the persistent result cache (services/query_cache.py).

    The website, the connector and embeds all come through here, so a heavy query (all-time ODI
    partnerships, ~17s) is computed once per data load instead of once per viewer.
    """
    from services.query_cache import cached_run

    from database import format_tables

    def run(session):
        with format_tables(session, kwargs.get("fmt")):
            return _run_deliveries_query_uncached(session, **kwargs)

    # "ALL" asked for by name is T20s, ODIs and Tests; a caller that leaves the format out gets T20s and ODIs, as it always
    # has. The marker keeps answers cached before "ALL" held Tests from being served.
    key = {**kwargs, "tests_in_all": 1} if kwargs.get("fmt") == "ALL" else kwargs
    return cached_run(db, key, lambda: run(db), later=run)
