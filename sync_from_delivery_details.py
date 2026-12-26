#!/usr/bin/env python3
"""
Sync From Delivery Details - Creates matches from delivery_details table.

COLUMN MAPPING:
    p_match -> match_id, inns -> innings, bat -> batter, bowl -> bowler,
    team_bat -> batting_team, team_bowl -> bowling_team, match_date -> date

FILTERS OUT: Incomplete matches (where innings 1 doesn't start at over 0)
"""

import logging
from typing import Dict, List, Tuple, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session
from tqdm import tqdm
from database import get_database_connection
from models import Match

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)



def clean_winner(value):
    """The feed's winner, or None for a blank, "-" or "N/A" (no team won: a tie, a no-result, an unfinished match)."""
    v = (value or "").strip()
    return None if v in ("", "-", "--", "N/A", "NA", "None", "null") else v

class DeliveryDetailsSync:
    INTERNATIONAL_COMPETITIONS = ['T20I', 'T20 World Cup', 'ICC', 'World Cup', 'Asia Cup']
    
    def __init__(self):
        self.engine, self.SessionLocal = get_database_connection()
    
    def get_incomplete_match_ids(self, session: Session) -> List[str]:
        """Get match IDs where innings 1 doesn't start at over 0 (incomplete data)"""
        result = session.execute(text('''
            WITH innings_starts AS (
                SELECT p_match, inns, MIN(over) as first_over
                FROM delivery_details
                WHERE p_match IS NOT NULL AND inns = 1
                GROUP BY p_match, inns
            )
            SELECT p_match FROM innings_starts WHERE first_over > 0
        ''')).fetchall()
        return [r[0] for r in result]
    
    def get_missing_match_ids(self, session: Session, limit: Optional[int] = None) -> List[str]:
        """Get match_ids that exist in delivery_details but not in matches.
        EXCLUDES incomplete matches (innings 1 doesn't start at over 0)."""
        query = """
            WITH complete_matches AS (
                -- Only include matches where innings 1 starts at over 0
                SELECT p_match
                FROM delivery_details
                WHERE p_match IS NOT NULL AND inns = 1
                GROUP BY p_match
                HAVING MIN(over) = 0
            )
            SELECT DISTINCT dd.p_match 
            FROM delivery_details dd
            INNER JOIN complete_matches cm ON dd.p_match = cm.p_match
            LEFT JOIN matches m ON dd.p_match = m.id
            WHERE m.id IS NULL
            ORDER BY dd.p_match
        """
        if limit:
            query += f" LIMIT {limit}"
        result = session.execute(text(query))
        return [row[0] for row in result.fetchall()]
    
    def get_match_ids_missing_stats(self, session: Session, limit: Optional[int] = None) -> List[str]:
        """Get match_ids that need stats. EXCLUDES incomplete matches."""
        query = """
            WITH complete_matches AS (
                SELECT p_match
                FROM delivery_details
                WHERE p_match IS NOT NULL AND inns = 1
                GROUP BY p_match
                HAVING MIN(over) = 0
            )
            SELECT DISTINCT dd.p_match
            FROM delivery_details dd
            INNER JOIN complete_matches cm ON dd.p_match = cm.p_match
            LEFT JOIN batting_stats bs ON dd.p_match = bs.match_id
            WHERE bs.match_id IS NULL
            ORDER BY dd.p_match
        """
        if limit:
            query += f" LIMIT {limit}"
        result = session.execute(text(query))
        return [row[0] for row in result.fetchall()]
    
    def check_sync_status(self) -> Dict:
        session = self.SessionLocal()
        try:
            # Total matches in delivery_details
            dd_matches = session.execute(text(
                "SELECT COUNT(DISTINCT p_match) FROM delivery_details WHERE p_match IS NOT NULL"
            )).scalar()
            
            # Complete matches only (innings 1 starts at over 0)
            complete_matches = session.execute(text('''
                SELECT COUNT(DISTINCT p_match)
                FROM delivery_details
                WHERE p_match IS NOT NULL AND inns = 1
                GROUP BY p_match
                HAVING MIN(over) = 0
            ''')).scalar() or 0
            
            # Incomplete matches
            incomplete_count = len(self.get_incomplete_match_ids(session))
            
            matches_count = session.execute(text("SELECT COUNT(*) FROM matches")).scalar()
            missing_matches = len(self.get_missing_match_ids(session))
            missing_stats = len(self.get_match_ids_missing_stats(session))
            sample_missing = self.get_missing_match_ids(session, limit=5)
            
            return {
                'delivery_details_matches': dd_matches,
                'complete_matches': complete_matches,
                'incomplete_matches': incomplete_count,
                'matches_table_count': matches_count,
                'missing_in_matches': missing_matches,
                'missing_batting_stats': missing_stats,
                'sample_missing_ids': sample_missing
            }
        finally:
            session.close()
    
    def extract_match_data_from_dd(self, session: Session, match_id: str) -> Optional[Dict]:
        # max_over_in_innings replaces max_balls as the source for matches.overs: max_balls is 0
        # for a third of ODI matches, varies within a match, and the Test feed omits it entirely.
        query = text("""
            SELECT p_match, match_date, ground, country, competition, winner, toss,
                   team_bat, team_bowl, inns, max_balls,
                   tournament, trophy_name, daynight, format, gender,
                   MAX(over) AS max_over_in_innings
            FROM delivery_details
            WHERE p_match = :match_id
            GROUP BY p_match, match_date, ground, country, competition, winner, toss,
                     team_bat, team_bowl, inns, max_balls,
                     tournament, trophy_name, daynight, format, gender
            ORDER BY inns
        """)
        rows = session.execute(query, {'match_id': match_id}).fetchall()
        if not rows:
            return None
        
        first_row = rows[0]
        teams = set()
        innings_teams = {}
        
        for row in rows:
            if row.team_bat:
                teams.add(row.team_bat)
            if row.team_bowl:
                teams.add(row.team_bowl)
            if row.team_bat:
                innings_teams[row.inns] = row.team_bat
        
        teams = list(teams)
        if len(teams) < 2:
            logger.warning(f"Match {match_id}: Could not determine both teams")
            return None
        
        team1 = innings_teams.get(1, teams[0])
        team2 = [t for t in teams if t != team1][0]
        
        toss_winner, toss_decision = self._parse_toss_field(first_row.toss, team1, team2)
        
        from services.competition_normalizer import (
            is_international as resolve_is_international,
            normalize_competition,
            resolve_event_name,
        )

        fmt = getattr(first_row, 'format', None) or 'T20'
        gender = getattr(first_row, 'gender', None) or 'male'
        tournament = getattr(first_row, 'tournament', None)
        trophy_name = getattr(first_row, 'trophy_name', None)

        # competition is the coarse bucket you filter by; event_name is the specific event.
        # The ODI feed leaves competition empty for bilateral series and puts the name in
        # tournament, so reading competition alone would produce an empty bucket -- which
        # satisfies NOT NULL but breaks every filter and the international check below.
        competition = normalize_competition(first_row.competition, tournament, trophy_name, fmt)
        event_name = resolve_event_name(first_row.competition, tournament)

        teams_in_match = [team1, team2]
        match_type = (
            'international'
            if resolve_is_international(first_row.competition, teams_in_match, fmt)
            else 'league'
        )

        # Derive from the overs actually bowled. `over` is 0-indexed in this table, so add 1.
        # Rain-reduced games legitimately come in short, and Tests have no fixed length at all.
        max_over = max(
            (row.max_over_in_innings for row in rows if row.max_over_in_innings is not None),
            default=None,
        )
        overs = (max_over + 1) if max_over is not None else None

        # The feed leaves the winner blank or "-" for a tie, a no-result or a match it caught unfinished: no winner
        # (services/match_results.py records what happened from ESPN), never "-" as a team that won.
        # A match loaded while it was being played has the winner only on the balls added once it was over, so any row counts.
        winner = next((w for w in (clean_winner(row.winner) for row in reversed(rows)) if w), None)

        match_data = {
            'id': match_id,
            'date': first_row.match_date,
            'venue': first_row.ground,
            'city': first_row.country,
            'team1': team1,
            'team2': team2,
            'winner': winner,
            'toss_winner': toss_winner,
            'toss_decision': toss_decision,
            'competition': competition,
            'match_type': match_type,
            'overs': overs,
            'balls_per_over': 6,
            'event_name': event_name,
            'format': fmt,
            'gender': gender,
            'day_or_night': self._map_day_or_night(getattr(first_row, 'daynight', None)),
            'data_source': 'bbb',
        }
        
        if toss_winner and toss_decision:
            if toss_decision == 'bat':
                match_data['bat_first'] = toss_winner
                match_data['bowl_first'] = team2 if toss_winner == team1 else team1
            else:
                match_data['bowl_first'] = toss_winner
                match_data['bat_first'] = team2 if toss_winner == team1 else team1
            
            match_data['win_toss_win_match'] = (toss_winner == winner) if winner else None
            if winner:
                match_data['won_batting_first'] = match_data.get('bat_first') == winner
                match_data['won_fielding_first'] = match_data.get('bowl_first') == winner
        
        return match_data
    
    @staticmethod
    def _map_day_or_night(daynight: Optional[str]) -> Optional[str]:
        """Map the feed's daynight string onto the binary matches.day_or_night column.

        The column is populated today by an IPL-only heuristic that leaves it NULL for 92% of
        matches; the feed ships this as real data for every match.

        A day/night match is classed as 'night' because the second innings -- where dew and
        lights actually change how the game plays -- is under lights, which matches how IPL
        evening games are already classified. It is really a third category, so the raw value
        is kept in delivery_details.daynight and this mapping can be revisited without a reload.
        """
        if not daynight:
            return None
        value = str(daynight).strip().lower()
        if value in {'', '-'}:
            return None
        if 'day/night' in value or 'day-night' in value:
            return 'night'
        if 'night' in value:
            return 'night'
        if 'day' in value:
            return 'day'
        return None

    def _parse_toss_field(self, toss_str: str, team1: str, team2: str) -> Tuple[Optional[str], Optional[str]]:
        if not toss_str:
            return None, None
        toss_str = str(toss_str).strip()
        toss_winner, toss_decision = None, None
        
        if ',' in toss_str:
            parts = toss_str.split(',', 1)
            toss_winner = parts[0].strip()
            if len(parts) > 1:
                decision = parts[1].strip().lower()
                if 'bat' in decision:
                    toss_decision = 'bat'
                elif 'field' in decision or 'bowl' in decision:
                    toss_decision = 'field'
        elif toss_str == team1:
            toss_winner, toss_decision = toss_str, 'bat'
        elif toss_str == team2:
            toss_winner, toss_decision = toss_str, 'field'
        
        return toss_winner, toss_decision
    
    def create_matches_from_dd(self, limit: Optional[int] = None, batch_size: int = 100) -> Dict:
        session = self.SessionLocal()
        stats = {'processed': 0, 'created': 0, 'errors': 0, 'skipped_incomplete': 0}
        
        try:
            missing_ids = self.get_missing_match_ids(session, limit)
            logger.info(f"Found {len(missing_ids)} complete matches to create")
            if not missing_ids:
                return stats
            
            matches_to_insert = []
            for match_id in tqdm(missing_ids, desc="Extracting match data"):
                try:
                    match_data = self.extract_match_data_from_dd(session, match_id)
                    if match_data:
                        matches_to_insert.append(match_data)
                        stats['processed'] += 1
                    else:
                        stats['errors'] += 1
                except Exception as e:
                    logger.error(f"Error extracting match {match_id}: {e}")
                    stats['errors'] += 1
                
                if len(matches_to_insert) >= batch_size:
                    for m in matches_to_insert:
                        session.add(Match(**m))
                    session.flush()
                    stats['created'] += len(matches_to_insert)
                    matches_to_insert = []
            
            if matches_to_insert:
                for m in matches_to_insert:
                    session.add(Match(**m))
                session.flush()
                stats['created'] += len(matches_to_insert)
            
            session.commit()
            return stats
        except Exception as e:
            session.rollback()
            raise
        finally:
            session.close()


    def get_cricsheet_match_ids_to_upgrade(self, session: Session) -> List[str]:
        """Cricsheet-loaded matches (scripts/load_cricsheet.py) that delivery_details now has in
        full. get_missing_match_ids never returns them -- they are already in matches -- and the
        stats step skips any match with stats, so without this they would stay on basic data."""
        rows = session.execute(text("""
            SELECT m.id
            FROM matches m
            WHERE m.data_source = 'cricsheet'
              AND EXISTS (
                  SELECT 1 FROM delivery_details dd
                  WHERE dd.p_match = m.id AND dd.inns = 1
                  GROUP BY dd.p_match
                  HAVING MIN(dd.over) = 0
              )
            ORDER BY m.id
        """)).fetchall()
        return [r[0] for r in rows]

    def upgrade_cricsheet_matches(self) -> Dict:
        """Move Cricsheet-loaded matches onto the ball-by-ball data.

        Keeps the single matches row (so ELO, notes and packs that point at it survive), refreshes
        its fields from delivery_details and marks it 'bbb'; deletes the Cricsheet-derived stats so
        the stats step that follows rebuilds them, and the Cricsheet `deliveries` rows, which only
        existed to give the scorecard something to read.
        """
        session = self.SessionLocal()
        stats = {'upgraded': 0, 'errors': 0}
        try:
            for match_id in self.get_cricsheet_match_ids_to_upgrade(session):
                match_data = self.extract_match_data_from_dd(session, match_id)
                if not match_data:
                    stats['errors'] += 1
                    continue
                fields = {k: v for k, v in match_data.items() if k != 'id'}
                assignments = ', '.join(f"{k} = :{k}" for k in fields)
                session.execute(text(f"UPDATE matches SET {assignments} WHERE id = :id"), match_data)
                for table in ('batting_stats', 'bowling_stats', 'deliveries'):
                    session.execute(text(f"DELETE FROM {table} WHERE match_id = :id"), {'id': match_id})
                stats['upgraded'] += 1
                logger.info(f"Upgraded Cricsheet match {match_id} to ball-by-ball data")
            session.commit()
            return stats
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


def print_status(status: Dict):
    print("\n" + "=" * 60)
    print("DELIVERY_DETAILS SYNC STATUS")
    print("=" * 60)
    print(f"Total matches in delivery_details: {status['delivery_details_matches']:,}")
    print(f"  ✅ Complete (innings 1 starts at over 0): {status.get('complete_matches', 'N/A')}")
    print(f"  ⚠️  Incomplete (skipped): {status.get('incomplete_matches', 0)}")
    print(f"Records in matches table: {status['matches_table_count']:,}")
    print(f"Missing from matches (to sync): {status['missing_in_matches']:,}")
    print(f"Missing batting_stats: {status['missing_batting_stats']:,}")
    if status['sample_missing_ids']:
        print(f"\nSample missing match IDs: {status['sample_missing_ids'][:5]}")
    print("=" * 60)


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Sync from delivery_details')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--sync-matches', action='store_true')
    parser.add_argument('--sync-stats', action='store_true')
    parser.add_argument('--sync-all', action='store_true')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--confirm', action='store_true')
    args = parser.parse_args()
    
    syncer = DeliveryDetailsSync()
    status = syncer.check_sync_status()
    print_status(status)
    
    if args.check:
        return
    
    if not any([args.sync_matches, args.sync_stats, args.sync_all]):
        print("\nUse --sync-matches, --sync-stats, or --sync-all")
        return
    
    if not args.confirm:
        response = input("\nProceed? (y/N): ").strip().lower()
        if response not in ['y', 'yes']:
            print("Cancelled.")
            return
    
    if args.sync_matches or args.sync_all:
        print("\n🔄 Syncing matches...")
        result = syncer.create_matches_from_dd(limit=args.limit)
        print(f"✅ Created: {result['created']}, Errors: {result['errors']}")
    
    if args.sync_stats or args.sync_all:
        print("\n🔄 Syncing stats...")
        from sync_stats_from_dd import create_stats_from_delivery_details
        result = create_stats_from_delivery_details(limit=args.limit)
        print(f"✅ Batting: {result['batting_created']}, Bowling: {result['bowling_created']}")
    
    print("\n🎉 Done! Run: venue_standardization.py, fix_league_names.py, calculate_missing_elo.py")


if __name__ == "__main__":
    main()
