"""
Query Builder Router - Using delivery_details table

Provides flexible querying of ball-by-ball cricket data with filtering,
grouping, and aggregation capabilities.
"""

import time

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional, Literal
from datetime import date
from database import get_session
from services.query_builder_v2 import GROUP_BY_COLUMNS, QueryValidationError, run_deliveries_query
from services.shot_families import FAMILIES as SHOT_FAMILIES
from services.query_dimensions import FILTER_NAMES as _FILTER_NAMES
from services.team_innings import FILTERS as _TEAM_INNINGS_FILTERS, GROUP_BY as _TEAM_INNINGS_GROUP_BY
try:
    from venue_standardization import VENUE_STANDARDIZATION
except Exception:  # pragma: no cover - defensive fallback
    VENUE_STANDARDIZATION = {}

router = APIRouter(prefix="/query", tags=["query_builder"])


def preprocess_list_param(items: List[str]) -> List[str]:
    """
    Preprocess list parameters to handle comma-separated values.
    
    This fixes an issue where URLs like ?group_by=batter,shot are parsed
    by FastAPI as ['batter,shot'] instead of ['batter', 'shot'].
    
    Converts ['a,b', 'c'] to ['a', 'b', 'c']
    Also removes empty strings and duplicates while preserving order.
    """
    if not items:
        return []
    
    processed = []
    for item in items:
        if item is None:
            continue
        item_str = str(item)
        if ',' in item_str:
            # Split comma-separated values and strip whitespace
            processed.extend([x.strip() for x in item_str.split(',')])
        else:
            processed.append(item_str.strip())
    
    # Remove empty strings and duplicates while preserving order
    seen = set()
    result = []
    for item in processed:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    
    return result


def preprocess_int_list_param(items: List[int]) -> List[int]:
    """
    Preprocess integer list parameters to handle comma-separated string values.
    
    Handles cases where wagon_zone might come in as ['0,1,2'] instead of [0, 1, 2].
    """
    if not items:
        return []
    
    processed = []
    for item in items:
        if item is None:
            continue
        # Handle case where it might be a string like "0,1,2"
        if isinstance(item, str):
            if ',' in item:
                processed.extend([int(x.strip()) for x in item.split(',') if x.strip().isdigit()])
            elif item.strip().isdigit():
                processed.append(int(item.strip()))
        else:
            processed.append(int(item))
    
    # Remove duplicates while preserving order
    seen = set()
    result = []
    for item in processed:
        if item not in seen:
            seen.add(item)
            result.append(item)
    
    return result


@router.get("/deliveries")
def query_deliveries(
    # Basic filters
    venue: Optional[str] = Query(default=None, description="Filter by venue/ground"),
    start_date: Optional[date] = Query(default=None, description="Start date filter"),
    end_date: Optional[date] = Query(default=None, description="End date filter"),
    leagues: List[str] = Query(default=[], description="Filter by leagues (IPL, BBL, T20I, etc.)"),
    teams: List[str] = Query(default=[], description="Filter by teams (batting or bowling)"),
    batting_teams: List[str] = Query(default=[], description="Filter by specific batting teams"),
    bowling_teams: List[str] = Query(default=[], description="Filter by specific bowling teams"),
    players: List[str] = Query(default=[], description="Filter by players (batter or bowler)"),
    batters: List[str] = Query(default=[], description="Filter by specific batters"),
    bowlers: List[str] = Query(default=[], description="Filter by specific bowlers"),
    
    # Batter/Bowler attribute filters
    bat_hand: Optional[str] = Query(default=None, description="Filter by batting hand (LHB, RHB)"),
    striker_batter_type: Optional[str] = Query(default=None, description="Backward-compatible alias for bat_hand"),
    non_striker_batter_type: Optional[str] = Query(default=None, description="Backward-compatible alias (not available in delivery_details)"),
    bowl_style: List[str] = Query(default=[], description="Filter by bowling style (RF, RM, SLA, OB, etc.)"),
    bowl_kind: List[str] = Query(default=[], description="Filter by bowl kind (pace bowler, spin bowler, mixture/unknown)"),
    crease_combo: List[str] = Query(default=[], description="Filter by crease combo (RHB_RHB, RHB_LHB, LHB_RHB, LHB_LHB)"),
    
    # Delivery detail filters (NEW)
    line: List[str] = Query(default=[], description="Filter by line (ON_THE_STUMPS, OUTSIDE_OFFSTUMP, DOWN_LEG, etc.)"),
    length: List[str] = Query(default=[], description="Filter by length (GOOD_LENGTH, YORKER, FULL, SHORT, etc.)"),
    shot: List[str] = Query(default=[], description="Filter by shot type (COVER_DRIVE, FLICK, PULL, DEFENDED, etc.)"),
    shot_family: List[str] = Query(default=[], description="Filter by shot family across both tagging schemes "
                                   "(PULL_HOOK, CUT, DRIVE, FLICK_GLANCE, SWEEP, REVERSE, RAMP_SCOOP, SLOG, WORK_PUSH, "
                                   "DEFENCE, LEAVE); OR'd with shot"),
    control: Optional[int] = Query(default=None, ge=0, le=1, description="Filter by shot control (0=uncontrolled, 1=controlled)"),
    wagon_zone: List[int] = Query(default=[], description="Filter by wagon wheel zone (0-8)"),
    dismissal: List[str] = Query(default=[], description="Filter by dismissal type (caught, bowled, lbw, etc.)"),
    
    # Match context filters
    innings: Optional[int] = Query(default=None, description="Filter by innings (1-2, or 1-4 for Tests)"),
    # Bounds are validated against the format below rather than pinned here: 19 is right for T20,
    # 49 for ODIs and there is no fixed cap for Tests.
    over_min: Optional[int] = Query(default=None, ge=0, description="Minimum over (0-indexed)"),
    over_max: Optional[int] = Query(default=None, ge=0, description="Maximum over (0-indexed)"),
    match_outcome: List[str] = Query(default=[], description="Filter by batting-side outcome (win, loss, tie, no_result)"),
    is_chase: Optional[bool] = Query(default=None, description="Filter to chase innings only (true) or non-chase innings only (false)"),
    chase_outcome: List[str] = Query(default=[], description="Filter by batting-side chase outcome (win, loss, tie, no_result)"),
    toss_decision: List[str] = Query(default=[], description="Filter by toss decision (bat, field)"),
    day_or_night: Optional[str] = Query(default=None, pattern="^(day|night)$", description="Filter by day/night classification (IPL only)"),
    match_ids: List[str] = Query(default=[], description="Only these matches (ESPNcricinfo match ids)"),
    exclude_batters: List[str] = Query(default=[], description="Drop balls faced by these batters (any spelling)"),
    exclude_bowlers: List[str] = Query(default=[], description="Drop balls bowled by these bowlers (any spelling)"),
    partnership_players: List[str] = Query(default=[], description="Partnerships involving these players: every ball "
                                           "either batter faced (with group_by=partnership)"),
    dimension_filters: List[str] = Query(
        default=[],
        description="Filters on match-context dimensions, name:op:value (op eq|ne|gt|gte|lt|lte|in, 'in' values "
                    "separated by |), e.g. bowler_over_number:gte:2, prev_over_runs_bucket:in:7-9|10+. "
                    "team_innings mode: total, wickets, full_length, season, impact_player_era, match_outcome.",
    ),
    metrics_perspective: Optional[Literal["bowling", "batting"]] = Query(
        default=None,
        description="Sign of Impact/RAA/WAA/WPA: bowling (+ = good for the bowler) or batting. Default: "
                    "bowling when grouped by bowler and not batter, batting otherwise.",
    ),

    # Grouping and aggregation
    group_by: List[str] = Query(default=[], description="Group results by columns"),
    show_summary_rows: bool = Query(default=False, description="Include summary rows for multi-level grouping"),
    ball_aggregation: Literal["snapshot", "cumulative"] = Query(
        default="snapshot",
        description="When grouping by `ball` or `ball_in_spell`: snapshot = stats AT ball N (default); cumulative = running totals through ball N (not yet implemented).",
    ),
    
    # Filters for grouped results
    min_balls: Optional[int] = Query(default=None, ge=1, description="Minimum balls for grouped results"),
    max_balls: Optional[int] = Query(default=None, ge=1, description="Maximum balls for grouped results"),
    min_runs: Optional[int] = Query(default=None, ge=0, description="Minimum runs for grouped results"),
    max_runs: Optional[int] = Query(default=None, ge=0, description="Maximum runs for grouped results"),
    min_wickets: Optional[int] = Query(default=None, ge=0, description="Minimum wickets for bowling grouped/innings results"),
    max_wickets: Optional[int] = Query(default=None, ge=0, description="Maximum wickets for bowling grouped/innings results"),
    having: List[str] = Query(
        default=[],
        description="Metric thresholds on grouped results, metric:op:value (op gte|lte|gt|lt), e.g. "
                    "average:gte:50, strike_rate:gte:100, control_percentage:gte:80. Supported: average, strike_rate, "
                    "balls_per_dismissal, dot/boundary/control_percentage, impact(_per_100/_per_innings), raa(_per_100), "
                    "waa(_per_100), wpa, avg_leverage (Impact family men's T20 only).",
    ),
    
    rank_by: Optional[str] = Query(default=None, description="Return the top groups by this measure (runs, sixes, hundreds, "
                                   "strike_rate, economy, impact...) instead of those with the most balls. A rate gets a "
                                   "sensible minimum number of balls unless min_balls is set (metadata.rank.min_balls)."),
    rank_order: Literal["asc", "desc"] = Query(default="desc", description="With rank_by: highest or lowest first"),

    finished: bool = Query(default=False, description="With rank_by, by match and batting_team: only innings all out or with their overs used"),

    # Pagination and limits
    limit: int = Query(default=1000, le=10000, description="Maximum results (max 10,000)"),
    offset: int = Query(default=0, ge=0, description="Results to skip"),
    
    # Include international matches
    include_international: bool = Query(default=False, description="Include international T20I matches"),
    top_teams: Optional[int] = Query(default=None, description="Include only top N international teams"),
    query_mode: Literal["delivery", "batting_stats", "bowling_stats", "team_innings"] = Query(
        default="delivery",
        description="Query source mode: delivery (default), batting_stats, bowling_stats, team_innings "
                    "(one record per team innings: total, wickets, run rate, phase runs, result)"
    ),

    # Cross-format by default: "how does he compare across formats" is a first-class question
    # here, and pinning to T20 made it unaskable. Every other endpoint still defaults to men's
    # T20 -- a scorecard or preview is structurally one format, and get_format('ALL') raises.
    #
    # Caveat worth knowing: phase boundaries differ per format (T20 0-5/6-14/15-19 vs ODI
    # 0-9/10-39/40-49), and a cross-format query has to pick one, so group_by=phase under
    # format=ALL labels everything with T20 phases. Group by format alongside it, or pin the
    # format, when phases matter.
    format: Literal["T20", "ODI", "TEST", "ALL"] = Query(
        default="ALL",
        description="Cricket format. Defaults to 'ALL' (across formats); pair it with "
                    "group_by=format so the rows stay comparable."
    ),
    gender: Literal["male", "female"] = Query(
        default="male", description="Men's or women's cricket"
    ),
    usual: bool = Query(default=False, include_in_schema=False, description="What the others do under the same filters (services/usual.py), not the rows"),
    nl_ref: Optional[str] = Query(
        default=None, max_length=32, include_in_schema=False,
        description="log_ref from /nl2query/parse: records this run's outcome on that question's log row",
    ),

    db: Session = Depends(get_session)
):
    """
    Query ball-by-ball data from delivery_details with flexible filtering and grouping.
    
    **New Features:**
    - Line analysis (ON_THE_STUMPS, OUTSIDE_OFFSTUMP, DOWN_LEG)
    - Length analysis (GOOD_LENGTH, YORKER, FULL, SHORT)
    - Shot type analysis (COVER_DRIVE, FLICK, PULL, etc.)
    - Shot control metrics
    - Wagon wheel zone filtering
    - Crease combo analysis (RHB_RHB, LHB_RHB, etc.)
    
    **Example Queries:**
    - Short ball shots: `?length=SHORT&group_by=shot&min_balls=50`
    - Controlled vs uncontrolled by zone: `?group_by=control,wagon_zone`
    - Spin bowling by line: `?bowl_kind=spin bowler&group_by=line,length`
    - Left-right combo analysis: `?group_by=crease_combo&min_balls=100`
    """
    started = time.monotonic()
    try:
        # PREPROCESSING: Handle comma-separated list parameters
        # This fixes URLs like ?group_by=batter,shot which FastAPI parses as ['batter,shot']
        leagues = preprocess_list_param(leagues)
        teams = preprocess_list_param(teams)
        batting_teams = preprocess_list_param(batting_teams)
        bowling_teams = preprocess_list_param(bowling_teams)
        players = preprocess_list_param(players)
        batters = preprocess_list_param(batters)
        bowlers = preprocess_list_param(bowlers)
        bowl_style = preprocess_list_param(bowl_style)
        bowl_kind = preprocess_list_param(bowl_kind)
        crease_combo = preprocess_list_param(crease_combo)
        line = preprocess_list_param(line)
        length = preprocess_list_param(length)
        shot = preprocess_list_param(shot)
        dismissal = preprocess_list_param(dismissal)
        match_outcome = preprocess_list_param(match_outcome)
        chase_outcome = preprocess_list_param(chase_outcome)
        toss_decision = preprocess_list_param(toss_decision)
        group_by = preprocess_list_param(group_by)
        match_ids = preprocess_list_param(match_ids)
        exclude_batters = preprocess_list_param(exclude_batters)
        exclude_bowlers = preprocess_list_param(exclude_bowlers)
        shot_family = preprocess_list_param(shot_family)
        partnership_players = preprocess_list_param(partnership_players)
        
        # Handle wagon_zone separately since it's List[int]
        wagon_zone = preprocess_int_list_param(wagon_zone)

        # Backward compatibility for older links and saved URLs.
        if not bat_hand and striker_batter_type:
            bat_hand = striker_batter_type

        from services import tracking_guard

        tag_filters = {"line": line, "length": length, "shot": shot, "shot_family": shot_family,
                       "wagon_zone": wagon_zone, "control": control}
        grouped = bool([g for g in (group_by or []) if g])
        if not grouped and query_mode == "delivery":  # the other modes reject delivery-only filters themselves
            err = tracking_guard.ungrouped_tag_filter_error(tag_filters)
            if err:
                raise HTTPException(status_code=422, detail=err)

        params = dict(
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
            day_or_night=day_or_night,
            group_by=group_by,
            show_summary_rows=show_summary_rows,
            ball_aggregation=ball_aggregation,
            min_balls=min_balls,
            max_balls=max_balls,
            min_runs=min_runs,
            max_runs=max_runs,
            min_wickets=min_wickets,
            max_wickets=max_wickets,
            having=preprocess_list_param(having),
            limit=limit,
            offset=offset,
            include_international=include_international,
            top_teams=top_teams,
            query_mode=query_mode,
            fmt=format,
            gender=gender,
            match_ids=match_ids,
            exclude_batters=exclude_batters,
            exclude_bowlers=exclude_bowlers,
            dimension_filters=[f for f in dimension_filters if f and f.strip()],
            metrics_perspective=metrics_perspective,
            shot_family=shot_family,
            partnership_players=partnership_players,
            **({"rank_by": rank_by, "rank_order": rank_order, **({"finished": True} if finished else {})} if rank_by else {}),
        )
        if usual:
            from services.page_builds import PageBuilding
            from services.usual import get as what_is_usual

            try:
                return what_is_usual(db, params)
            except PageBuilding:
                raise HTTPException(status_code=503, detail="Working out the usual; ask again in a few seconds", headers={"Retry-After": "4"})
        result = run_deliveries_query(db, **params)
        # Licensed tracking columns in aggregate only (services/tracking_guard.py).
        result = dict(result)
        meta = dict(result.get("metadata") or {})
        if not grouped and query_mode == "delivery":
            result["data"] = tracking_guard.strip_tags(result.get("data") or [])
        elif grouped:
            result["data"], hidden = tracking_guard.floor_groups(list(result.get("data") or []), group_by, tag_filters)
            if hidden:
                meta["note"] = ". ".join(n.rstrip(".") for n in (meta.get("note"), tracking_guard.hidden_note(hidden)) if n) + "."
                meta["hidden_small_tracking_groups"] = hidden
        result["metadata"] = meta
        rows = len(result.get("data") or [])
        _record_run(nl_ref, "ok" if rows else "empty", started, rows=rows)
        return result
    except QueryValidationError as e:
        _record_run(nl_ref, "error", started, error=f"422: {e}")
        raise HTTPException(status_code=422, detail=str(e))
    except HTTPException as e:
        if e.status_code != 503:  # still being worked out: the page asks again, and that run is the one to record
            _record_run(nl_ref, "error", started, error=f"{e.status_code}: {e.detail}")
        raise
    except Exception as e:
        _record_run(nl_ref, "error", started, error=f"500: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def _fielders(db: Session, fmt: str) -> List[str]:
    from database import format_tables
    from services import fielding

    try:
        with format_tables(db, fmt):
            return fielding.names(db, fmt)
    except Exception:  # the filter goes without its list; every other one still has its own
        db.rollback()
        return []


def _record_run(nl_ref: Optional[str], status: str, started: float, rows: Optional[int] = None,
                error: Optional[str] = None) -> None:
    """The outcome of a run that came from a natural-language question (nl2query.record_nl_run)."""
    if nl_ref:
        from services.nl2query import record_nl_run

        record_nl_run(nl_ref, status, rows=rows, ms=int((time.monotonic() - started) * 1000), error=error)


@router.get("/deliveries/columns")
def get_available_columns(
    format: Literal["T20", "ODI", "TEST", "ALL"] = Query(default="ALL", description="Cricket format"),
    gender: Literal["male", "female"] = Query(default="male", description="Men's or women's"),
    db: Session = Depends(get_session),
):
    """
    Get available columns for filtering and grouping, scoped to one format.

    Reads from the precomputed query_builder_metadata table. Entries are cached per
    (format, gender) so an ODI competition never appears in the T20 dropdown; men's T20 also
    keeps the unscoped keys, which is what the fallback below reads.

    Run scripts/refresh_query_builder_metadata.py to update after data loads.
    """
    try:
        from sqlalchemy.sql import text
        
        # Read all metadata in one query
        result = db.execute(text("""
            SELECT key, values, coverage_percent
            FROM query_builder_metadata
        """)).fetchall()
        
        # Build lookup dict
        metadata = {}
        for row in result:
            # JSONB returns already-parsed Python objects, no need for json.loads
            metadata[row[0]] = {
                "values": row[1] if row[1] else [],
                "coverage": row[2]
            }
        
        # Scoped entries win; the unscoped key is the men's T20 fallback, and also covers a
        # format whose cache has not been refreshed yet.
        scoped_suffix = "" if (format, gender) in (("T20", "male"), ("ALL", "male")) else f":{format}:{gender}"

        def _entry(key):
            # 'ALL' unions every format's cached values, so the dropdowns offer ODI
            # competitions and venues alongside the T20 ones. Without this the endpoint
            # 422'd on format=ALL and the query builder showed "Failed to load column
            # metadata" with every filter empty.
            if format == "ALL":
                merged, coverage = [], None
                seen = set()
                for meta_key, entry in metadata.items():
                    if meta_key != key and not meta_key.startswith(f"{key}:"):
                        continue
                    raw = entry.get("values")
                    # Not every metadata entry is a list -- some hold a scalar count, and
                    # iterating one raised "'int' object is not iterable" for the whole
                    # endpoint. Scalars have nothing to union, so take the first as-is.
                    if not isinstance(raw, list):
                        if raw is not None and not merged:
                            return {"values": raw, "coverage": entry.get("coverage")}
                        continue
                    for value in raw:
                        marker = str(value)
                        if marker not in seen:
                            seen.add(marker)
                            merged.append(value)
                    if entry.get("coverage") is not None:
                        coverage = entry["coverage"] if coverage is None else min(coverage, entry["coverage"])
                if merged or coverage is not None:
                    return {"values": merged, "coverage": coverage}
                return {}
            return metadata.get(f"{key}{scoped_suffix}") or metadata.get(key, {})

        def get_values(key):
            return _entry(key).get("values", [])

        def get_coverage(key):
            return _entry(key).get("coverage")
        
        # Get total deliveries. Under ALL it is the sum of every format's count -- _entry()
        # takes the first scalar it meets, which reported one format's total as the whole.
        # The bare key is men's T20 and the scoped keys are the other formats, so nothing is
        # counted twice.
        if format == "ALL":
            total_deliveries = sum(
                entry["values"]
                for meta_key, entry in metadata.items()
                if (meta_key == "total_deliveries" or meta_key.startswith("total_deliveries:"))
                and isinstance(entry.get("values"), (int, float))
            )
        else:
            total_deliveries = get_values("total_deliveries")
        if isinstance(total_deliveries, int):
            total_count = total_deliveries
        elif isinstance(total_deliveries, list) and len(total_deliveries) == 0:
            total_count = metadata.get("total_deliveries", {}).get("values", 0)
        else:
            total_count = total_deliveries
        
        # Combine batting and bowling teams for "teams" dropdown
        batting_teams = get_values("batting_teams")
        bowling_teams = get_values("bowling_teams")
        all_teams = sorted(list(set(batting_teams + bowling_teams)))
        raw_venues = get_values("venues")
        canonical_venues = sorted({
            VENUE_STANDARDIZATION.get(v, v)
            for v in raw_venues
            if v
        })
        
        return {
            "total_deliveries": total_count,
            
            "filter_columns": {
                "basic": ["venue", "start_date", "end_date", "leagues", "teams", "batting_teams", "bowling_teams", "players", "batters", "bowlers"],
                "match": ["innings", "over_min", "over_max"],
                "match_context": ["match_outcome", "is_chase", "chase_outcome", "toss_decision"],
                "batter": ["bat_hand", "crease_combo"],
                "bowler": ["bowl_style", "bowl_kind"],
                "delivery": ["line", "length", "shot", "control", "wagon_zone", "dismissal"],
                "grouped_filters": ["min_balls", "max_balls", "min_runs", "max_runs", "min_wickets", "max_wickets", "having"]
            },
            
            "group_by_columns": list(GROUP_BY_COLUMNS),
            # Match-context dimensions (also filterable via dimension_filters) and the team_innings mode.
            "dimension_columns": list(_FILTER_NAMES),  # country, batting_position: a filter here, a plain group-by elsewhere
            "team_innings_group_by_columns": list(_TEAM_INNINGS_GROUP_BY),
            "team_innings_filter_columns": list(_TEAM_INNINGS_FILTERS),

            "query_mode_options": ["delivery", "batting_stats", "bowling_stats"],
            "match_outcome_options": ["win", "loss", "draw", "tie", "no_result"] if format in ("TEST", "ALL") else ["win", "loss", "tie", "no_result"],
            "chase_outcome_options": ["win", "loss", "tie", "no_result"],
            "toss_decision_options": get_values("toss_decision") or ["bat", "field"],
            
            # Options with coverage info
            "line_options": get_values("line"),
            "line_coverage": get_coverage("line"),
            
            "length_options": get_values("length"),
            "length_coverage": get_coverage("length"),
            
            "shot_options": get_values("shot"),
            "shot_coverage": get_coverage("shot"),
            # One name per shot across both tagging schemes (services/shot_families.py).
            "shot_family_options": list(SHOT_FAMILIES),
            "shot_family_definitions": {k: {"label": v[0], "shots": list(v[1])} for k, v in SHOT_FAMILIES.items()},
            
            "control_options": [0, 1],
            "control_coverage": get_coverage("control"),
            
            "wagon_zone_options": get_values("wagon_zone"),
            "wagon_zone_coverage": get_coverage("wagon_zone"),
            
            "bowl_style_options": get_values("bowl_style"),
            "bowl_style_coverage": get_coverage("bowl_style"),
            
            "bowl_kind_options": get_values("bowl_kind"),
            "bowl_kind_coverage": get_coverage("bowl_kind"),
            
            "bat_hand_options": get_values("bat_hand"),
            "bat_hand_coverage": get_coverage("bat_hand"),
            
            "crease_combo_options": ["RHB_RHB", "RHB_LHB", "LHB_RHB", "LHB_LHB"],
            "crease_combo_coverage": get_coverage("crease_combo"),
            
            "innings_options": [1, 2],
            
            # Basic filter options
            "venues": canonical_venues,
            "batters": get_values("batters"),
            "bowlers": get_values("bowlers"),
            "teams": all_teams,
            "batting_teams": batting_teams,
            "bowling_teams": bowling_teams,
            "competitions": get_values("competitions"),
            "fielders": _fielders(db, format),
            
            # Coverage summary for UI warnings
            "coverage_summary": {
                "high": ["wagon_zone", "bat_hand", "bowl_style", "bowl_kind", "crease_combo"],
                "medium": ["shot", "control"],
                "low": ["line", "length"]
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
