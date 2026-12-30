from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date
from database import get_session
from services.teams import get_team_matches_service, get_team_batting_stats_service, get_team_phase_stats_service
from services.teams_fixed import get_team_phase_stats_service_fixed, get_team_bowling_phase_stats_service_fixed
from services.teams_batting_order import get_team_batting_order_service
from services.teams_bowling_order import get_team_bowling_order_service
from services.elo import get_team_elo_stats_service, get_team_matches_with_elo_service, get_teams_elo_rankings_service, get_teams_elo_history_service
from services.team_roster import get_team_roster_service
from services.team_h2h import get_team_h2h_summary_service
from services.ipl_prediction import compute_all_predictions, get_team_championship_score_service

router = APIRouter(prefix="/teams", tags=["teams"])

@router.get("/{team_name}/matches")
def get_team_matches(
    team_name: str,
    start_date: Optional[date] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date filter (YYYY-MM-DD)"),
    include_elo: bool = Query(False, description="Include ELO ratings in match data"),
    db: Session = Depends(get_session)
):
    """
    Get all matches played by a specific team within a date range
    
    Args:
        team_name: Name of the team (can be full name or abbreviation from /teams endpoint)
        start_date: Optional start date filter
        end_date: Optional end date filter
        include_elo: Whether to include ELO ratings in the response
    
    Returns:
        List of matches with team scores, opponents, results, and match details
    """
    try:
        if include_elo:
            matches = get_team_matches_with_elo_service(
                team_name=team_name,
                start_date=start_date,
                end_date=end_date,
                db=db
            )
        else:
            matches = get_team_matches_service(
                team_name=team_name,
                start_date=start_date,
                end_date=end_date,
                db=db
            )
        
        return {
            "team": team_name,
            "total_matches": len(matches),
            "date_range": {
                "start": start_date.isoformat() if start_date else None,
                "end": end_date.isoformat() if end_date else None
            },
            "includes_elo": include_elo,
            "matches": matches
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{team_name}/elo-stats")
def get_team_elo_stats(
    team_name: str,
    start_date: Optional[date] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date filter (YYYY-MM-DD)"),
    db: Session = Depends(get_session)
):
    """
    Get ELO statistics for a team within a date range
    
    Args:
        team_name: Name of the team (can be full name or abbreviation)
        start_date: Optional start date filter
        end_date: Optional end date filter
    
    Returns:
        ELO statistics including starting ELO, ending ELO, peak ELO, lowest ELO, and history
    """
    try:
        elo_stats = get_team_elo_stats_service(
            team_name=team_name,
            start_date=start_date,
            end_date=end_date,
            db=db
        )
        
        return elo_stats
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/bowling-phase-stats")
def get_team_bowling_phase_stats(
    team_name: Optional[str] = Query(None, description="Name of the team (can be full name or abbreviation)"),
    start_date: Optional[date] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date filter (YYYY-MM-DD)"),
    players: Optional[List[str]] = Query(None, description="Custom player list (alternative to team_name)"),
    db: Session = Depends(get_session)
):
    """
    Get aggregated phase-wise bowling statistics for a team or custom players (for radar chart)
    
    Args:
        team_name: Optional name of the team (can be full name or abbreviation)
        start_date: Optional start date filter
        end_date: Optional end date filter
        players: Optional custom player list (alternative to team_name)
    
    Returns:
        Aggregated phase-wise bowling stats including averages, strike rates and economy rates by phase
        
    Note:
        Either team_name OR players must be provided, but not both.
    """
    try:
        # Validation: ensure either team_name OR players is provided, but not both
        if not team_name and not players:
            raise HTTPException(
                status_code=400, 
                detail="Either 'team_name' or 'players' parameter must be provided"
            )
        
        if team_name and players:
            raise HTTPException(
                status_code=400, 
                detail="Provide either 'team_name' or 'players', not both"
            )
        
        # Use team_name or 'Custom Players' as fallback
        display_name = team_name if team_name else "Custom Players"
        
        bowling_phase_stats = get_team_bowling_phase_stats_service_fixed(
            team_name=display_name,
            start_date=start_date,
            end_date=end_date,
            players=players,
            db=db
        )
        
        return {
            "team": display_name,
            "date_range": {
                "start": start_date.isoformat() if start_date else None,
                "end": end_date.isoformat() if end_date else None
            },
            "bowling_phase_stats": bowling_phase_stats
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{team_name}/batting-stats")
def get_team_batting_stats(
    team_name: str,
    start_date: Optional[date] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date filter (YYYY-MM-DD)"),
    db: Session = Depends(get_session)
):
    """
    Get all batting stats for a specific team within a date range
    
    Args:
        team_name: Name of the team (can be full name or abbreviation)
        start_date: Optional start date filter
        end_date: Optional end date filter
    
    Returns:
        List of batting stats records with detailed metrics for each player performance
    """
    try:
        batting_stats = get_team_batting_stats_service(
            team_name=team_name,
            start_date=start_date,
            end_date=end_date,
            db=db
        )
        
        return {
            "team": team_name,
            "total_records": len(batting_stats),
            "date_range": {
                "start": start_date.isoformat() if start_date else None,
                "end": end_date.isoformat() if end_date else None
            },
            "batting_stats": batting_stats
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/phase-stats")
def get_team_phase_stats(
    team_name: Optional[str] = Query(None, description="Name of the team (can be full name or abbreviation)"),
    start_date: Optional[date] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date filter (YYYY-MM-DD)"),
    players: Optional[List[str]] = Query(None, description="Custom player list (alternative to team_name)"),
    db: Session = Depends(get_session)
):
    """
    Get aggregated phase-wise batting statistics for a team or custom players (for radar chart)
    
    Args:
        team_name: Optional name of the team (can be full name or abbreviation)
        start_date: Optional start date filter
        end_date: Optional end date filter
        players: Optional custom player list (alternative to team_name)
    
    Returns:
        Aggregated phase-wise stats including averages and strike rates by phase
        
    Note:
        Either team_name OR players must be provided, but not both.
    """
    try:
        # Validation: ensure either team_name OR players is provided, but not both
        if not team_name and not players:
            raise HTTPException(
                status_code=400, 
                detail="Either 'team_name' or 'players' parameter must be provided"
            )
        
        if team_name and players:
            raise HTTPException(
                status_code=400, 
                detail="Provide either 'team_name' or 'players', not both"
            )
        
        # Use team_name or 'Custom Players' as fallback
        display_name = team_name if team_name else "Custom Players"
        
        phase_stats = get_team_phase_stats_service_fixed(
            team_name=display_name,
            start_date=start_date,
            end_date=end_date,
            players=players,
            db=db
        )
        
        return {
            "team": display_name,
            "date_range": {
                "start": start_date.isoformat() if start_date else None,
                "end": end_date.isoformat() if end_date else None
            },
            "phase_stats": phase_stats
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/batting-order")
def get_team_batting_order(
    team_name: Optional[str] = Query(None, description="Name of the team (can be full name or abbreviation)"),
    start_date: Optional[date] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date filter (YYYY-MM-DD)"),
    players: Optional[List[str]] = Query(None, description="Custom player list (alternative to team_name)"),
    db: Session = Depends(get_session)
):
    """
    Get batting order with aggregated overall and phase-wise statistics
    
    Args:
        team_name: Optional name of the team (can be full name or abbreviation)
        start_date: Optional start date filter
        end_date: Optional end date filter
        players: Optional custom player list (alternative to team_name)
    
    Returns:
        Batting order with overall and phase-wise stats for each player
        
    Note:
        Either team_name OR players must be provided, but not both.
    """
    try:
        # Validation: ensure either team_name OR players is provided, but not both
        if not team_name and not players:
            raise HTTPException(
                status_code=400, 
                detail="Either 'team_name' or 'players' parameter must be provided"
            )
        
        if team_name and players:
            raise HTTPException(
                status_code=400, 
                detail="Provide either 'team_name' or 'players', not both"
            )
        
        # Use team_name or 'Custom Players' as fallback
        display_name = team_name if team_name else "Custom Players"
        
        batting_order_data = get_team_batting_order_service(
            team_name=display_name,
            start_date=start_date,
            end_date=end_date,
            players=players,
            db=db
        )
        
        return batting_order_data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/bowling-order")
def get_team_bowling_order(
    team_name: Optional[str] = Query(None, description="Name of the team (can be full name or abbreviation)"),
    start_date: Optional[date] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date filter (YYYY-MM-DD)"),
    players: Optional[List[str]] = Query(None, description="Custom player list (alternative to team_name)"),
    db: Session = Depends(get_session)
):
    """
    Get bowling order with aggregated overall and phase-wise statistics
    
    Args:
        team_name: Optional name of the team (can be full name or abbreviation)
        start_date: Optional start date filter
        end_date: Optional end date filter
        players: Optional custom player list (alternative to team_name)
    
    Returns:
        Bowling order with overall and phase-wise stats for each player, including most frequent over combinations
        
    Note:
        Either team_name OR players must be provided, but not both.
    """
    try:
        # Validation: ensure either team_name OR players is provided, but not both
        if not team_name and not players:
            raise HTTPException(
                status_code=400, 
                detail="Either 'team_name' or 'players' parameter must be provided"
            )
        
        if team_name and players:
            raise HTTPException(
                status_code=400, 
                detail="Provide either 'team_name' or 'players', not both"
            )
        
        # Use team_name or 'Custom Players' as fallback
        display_name = team_name if team_name else "Custom Players"
        
        bowling_order_data = get_team_bowling_order_service(
            team_name=display_name,
            start_date=start_date,
            end_date=end_date,
            players=players,
            db=db
        )
        
        return bowling_order_data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/elo-rankings")
def get_teams_elo_rankings(
    league: Optional[str] = Query(None, description="Specific league to filter by (e.g., 'Indian Premier League')"),
    include_international: Optional[bool] = Query(None, description="Whether to include international teams; left out: only without a league"),
    top_teams: Optional[int] = Query(None, description="Limit to top N international teams"),
    start_date: Optional[date] = Query(None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date filter (YYYY-MM-DD)"),
    format: str = Query("T20", description="Cricket format"),
    gender: str = Query("male", description="Men's or women's cricket"),
    db: Session = Depends(get_session)
):
    """
    Get current ELO rankings for teams based on their most recent ratings
    
    Args:
        league: Specific league to filter by (e.g., 'Indian Premier League')
        include_international: Whether to include international teams
        top_teams: Limit to top N international teams (only applies to international matches)
        start_date: Optional start date for filtering matches used to calculate latest ELO
        end_date: Optional end date for filtering matches used to calculate latest ELO
    
    Returns:
        List of team ELO rankings with current ratings
    """
    if include_international is None:
        include_international = not league
    try:
        rankings = get_teams_elo_rankings_service(
            league=league,
            include_international=include_international,
            top_teams=top_teams,
            start_date=start_date,
            end_date=end_date,
            db=db,
            fmt=format,
            gender=gender,
        )

        return {
            "total_teams": len(rankings),
            "filter_criteria": {
                "league": league,
                "include_international": include_international,
                "top_teams": top_teams,
                "date_range": {
                    "start": start_date.isoformat() if start_date else None,
                    "end": end_date.isoformat() if end_date else None
                }
            },
            "rankings": rankings
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/elo-history")
def get_teams_elo_history(
    teams: List[str] = Query(..., description="List of team names (full names or abbreviations)"),
    start_date: Optional[date] = Query(None, description="Start date for ELO history (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date for ELO history (YYYY-MM-DD)"),
    format: str = Query("T20", description="Cricket format: a side has a rating of its own in each"),
    gender: str = Query("male", description="Men's or women's cricket"),
    db: Session = Depends(get_session)
):
    """
    Get ELO history for multiple teams over a specified time period for racer chart visualization
    
    Args:
        teams: List of team names (full names or abbreviations)
        start_date: Start date for the ELO history
        end_date: End date for the ELO history
    
    Returns:
        Dictionary with team names as keys and ELO history arrays as values
    """
    try:
        team_histories = get_teams_elo_history_service(
            teams=teams,
            start_date=start_date,
            end_date=end_date,
            db=db,
            fmt=format,
            gender=gender,
        )
        
        return {
            "teams_requested": teams,
            "teams_found": list(team_histories.keys()),
            "date_range": {
                "start": start_date.isoformat() if start_date else None,
                "end": end_date.isoformat() if end_date else None
            },
            "elo_histories": team_histories
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{team_name}/roster")
def get_team_roster(
    team_name: str,
    day_or_night: Optional[str] = Query(default=None, pattern="^(day|night)$"),
    db: Session = Depends(get_session)
):
    """
    Get current team roster. Uses recent match data if available,
    otherwise falls back to pre-season hardcoded rosters.

    Args:
        team_name: Name of the team (full name or abbreviation)

    Returns:
        Player list with roles, display names, and roster source
    """
    try:
        return get_team_roster_service(
            team_name=team_name,
            db=db,
            day_or_night=day_or_night,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{team_name}/h2h-summary")
def get_team_h2h_summary(
    team_name: str,
    db: Session = Depends(get_session)
):
    """
    Get IPL head-to-head summary for a team against all other active IPL teams.
    """
    try:
        return get_team_h2h_summary_service(team_name=team_name, db=db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ipl-predictions")
def get_ipl_predictions(
    start_date: Optional[date] = Query(None, description="Start date for player metrics (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date for player metrics (YYYY-MM-DD)"),
    force_refresh: bool = Query(False, description="Bypass prediction cache"),
    db: Session = Depends(get_session)
):
    """
    Get IPL title prediction leaderboard for all active IPL teams.
    """
    try:
        return compute_all_predictions(
            db=db,
            start_date=start_date,
            end_date=end_date,
            force_refresh=force_refresh,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{team_name}/championship-score")
def get_team_championship_score(
    team_name: str,
    start_date: Optional[date] = Query(None, description="Start date for player metrics (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date for player metrics (YYYY-MM-DD)"),
    force_refresh: bool = Query(False, description="Bypass prediction cache"),
    db: Session = Depends(get_session)
):
    """
    Get championship prediction scorecard for a single IPL team.
    """
    try:
        return get_team_championship_score_service(
            team_name=team_name,
            db=db,
            start_date=start_date,
            end_date=end_date,
            force_refresh=force_refresh,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
