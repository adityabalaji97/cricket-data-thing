#!/usr/bin/env python3
"""
Sync Stats from Delivery Details - Creates batting_stats/bowling_stats.

COLUMN MAPPING:
    p_match -> match_id, inns -> innings, bat -> batter, bowl -> bowler,
    team_bat -> batting_team, team_bowl -> bowling_team

FILTERS OUT: Incomplete matches (where innings 1 doesn't start at over 0)
"""

import logging
from typing import Dict, List, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session
from tqdm import tqdm
from database import get_database_connection
from models import BattingStats, BowlingStats
from fantasy_points_v2 import FantasyPointsCalculator

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class StatsFromDeliveryDetails:
    POWERPLAY_END = 6
    MIDDLE_END = 15
    # The ball-by-ball feed spells LBW out ("leg before wicket"); Cricsheet writes "lbw". Missing
    # the long form dropped every LBW from bowling_stats (scripts/backfill_bowler_wickets.py).
    BOWLER_WICKETS = ['bowled', 'caught', 'lbw', 'leg before wicket', 'caught and bowled', 'stumped', 'hit wicket']
    
    def __init__(self):
        self.engine, self.SessionLocal = get_database_connection()
        self.fantasy_calculator = FantasyPointsCalculator()
    
    def get_matches_needing_stats(self, session: Session, limit: Optional[int] = None) -> List[str]:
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
            INNER JOIN matches m ON dd.p_match = m.id
            LEFT JOIN batting_stats bs ON dd.p_match = bs.match_id
            WHERE bs.match_id IS NULL
            ORDER BY dd.p_match
        """
        if limit:
            query += f" LIMIT {limit}"
        result = session.execute(text(query))
        return [row[0] for row in result.fetchall()]
    
    def get_match_deliveries(self, session: Session, match_id: str) -> List[Dict]:
        query = text("""
            SELECT p_match as match_id, inns as innings, over, ball,
                   bat as batter, bowl as bowler, p_bat as batter_pid, p_bowl as bowler_pid,
                   team_bat as batting_team, team_bowl as bowling_team,
                   score, batruns, outcome, out, bat_out, dismissal, noball, wide, byes, legbyes,
                   p_out, non_striker, format, gender
            FROM delivery_details
            WHERE p_match = :match_id
            ORDER BY inns, over, ball
        """)
        result = session.execute(query, {'match_id': match_id})
        columns = result.keys()
        return [dict(zip(columns, row)) for row in result.fetchall()]
    
    @staticmethod
    def _phase_ranges(deliveries: List[Dict]):
        """Phase boundaries for this match's format, as (column_prefix, start, end_exclusive).

        The pp_/middle_/death_ columns are positional phase 1/2/3 rather than literally
        powerplay/middle/death -- format_config supplies the over ranges and the display labels
        (see MULTI_FORMAT_PLAN.md decision D3). For men's T20 this reproduces the previously
        hardcoded [(0, 6), (6, 15), (15, 99)] exactly.
        """
        from services.analytics_common import phase_bounds

        fmt = (deliveries[0].get('format') if deliveries else None) or 'T20'
        gender = (deliveries[0].get('gender') if deliveries else None) or 'male'
        phases = phase_bounds(fmt, gender)

        column_prefixes = ['pp', 'middle', 'death']
        ranges = []
        for index, phase in enumerate(phases):
            # The final phase stays unbounded, as the old literal 99 was: Test innings have no
            # fixed length, and an over beyond the nominal end must still be counted somewhere.
            is_last = index == len(phases) - 1
            end = 10_000 if is_last or phase.end_over is None else phase.end_over + 1
            ranges.append((column_prefixes[index], phase.start_over, end))
        return ranges

    def calculate_batting_stats(self, match_id: str, innings: int, batter: str, deliveries: List[Dict]) -> BattingStats:
        batter_dels = [d for d in deliveries if d['innings'] == innings and d['batter'] == batter]
        if not batter_dels:
            return None
        
        stats = BattingStats(
            match_id=match_id, innings=innings, striker=batter,
            batting_team=batter_dels[0]['batting_team'],
            # The player's id (PLAYER_IDS_PLAN.md): Cricsheet-converted balls have none.
            pid=next((d.get('batter_pid') for d in batter_dels if d.get('batter_pid')), None),
        )
        
        stats.runs = sum(d['batruns'] or 0 for d in batter_dels)
        stats.balls_faced = len([d for d in batter_dels if not d['wide']])
        # Out at either end: his own wicket as striker, or a run-out (or retired out) backing up on someone else's ball.
        ns_outs = [d for d in deliveries if d['innings'] == innings and d['batter'] != batter
                   and self._nonstriker_dismissed(d, stats.pid)]
        stats.wickets = sum(1 for d in batter_dels if self._batter_dismissed(d)) + len(ns_outs)
        stats.dots = sum(1 for d in batter_dels if (d['batruns'] or 0) == 0 and not d['wide'])
        stats.ones = sum(1 for d in batter_dels if (d['batruns'] or 0) == 1)
        stats.twos = sum(1 for d in batter_dels if (d['batruns'] or 0) == 2)
        stats.threes = sum(1 for d in batter_dels if (d['batruns'] or 0) == 3)
        stats.fours = sum(1 for d in batter_dels if (d['batruns'] or 0) == 4)
        stats.sixes = sum(1 for d in batter_dels if (d['batruns'] or 0) == 6)
        
        if stats.balls_faced > 0:
            stats.strike_rate = (stats.runs * 100.0) / stats.balls_faced
        
        # Phase stats
        for phase, start, end in self._phase_ranges(deliveries):
            phase_dels = [d for d in batter_dels if start <= d['over'] < end]
            setattr(stats, f'{phase}_runs', sum(d['batruns'] or 0 for d in phase_dels))
            balls = len([d for d in phase_dels if not d['wide']])
            setattr(stats, f'{phase}_balls', balls)
            setattr(stats, f'{phase}_dots', sum(1 for d in phase_dels if (d['batruns'] or 0) == 0 and not d['wide']))
            setattr(stats, f'{phase}_wickets', sum(1 for d in phase_dels if self._batter_dismissed(d))
                    + sum(1 for d in ns_outs if start <= d['over'] < end))
            setattr(stats, f'{phase}_boundaries', sum(1 for d in phase_dels if (d['batruns'] or 0) in [4, 6]))
            if balls > 0:
                setattr(stats, f'{phase}_strike_rate', (getattr(stats, f'{phase}_runs') * 100.0) / balls)
        
        # Batting position - based on entry order
        innings_dels = [d for d in deliveries if d['innings'] == innings]
        first_ball = min(batter_dels, key=lambda x: (x['over'], x['ball']))
        
        # Count unique batters who batted before this one
        prior_batters = set()
        for d in innings_dels:
            if (d['over'], d['ball']) < (first_ball['over'], first_ball['ball']):
                prior_batters.add(d['batter'])
        stats.batting_position = len(prior_batters) + 1
        
        # Entry point
        stats.entry_overs = first_ball['over'] + (first_ball['ball'] / 6.0)
        prior_dels = [d for d in innings_dels 
                      if (d['over'], d['ball']) < (first_ball['over'], first_ball['ball'])]
        stats.entry_runs = sum(d['score'] or 0 for d in prior_dels)
        stats.entry_balls = len([d for d in prior_dels if not d['wide']])
        
        # Team comparison
        other_dels = [d for d in innings_dels if d['batter'] != batter]
        stats.team_runs_excl_batter = sum(d['score'] or 0 for d in other_dels)
        stats.team_balls_excl_batter = len([d for d in other_dels if not d['wide']])
        if stats.team_balls_excl_batter > 0:
            stats.team_sr_excl_batter = (stats.team_runs_excl_batter * 100.0) / stats.team_balls_excl_batter
            if stats.strike_rate:
                stats.sr_diff = stats.strike_rate - stats.team_sr_excl_batter
        
        self._stamp_format(stats, deliveries)
        if self._fantasy_applies(deliveries):
            stats.fantasy_points = self._calculator_for(deliveries).calculate_batting_points(stats)
        return stats

    @staticmethod
    def _truthy(value) -> bool:
        """Interpret delivery_details' string booleans.

        `out` and `bat_out` are VARCHAR holding the strings 'true' and 'false', not booleans, so
        testing them directly is always true -- 'false' is a non-empty string -- which counts
        every single ball as a wicket.

        The comparison is case-insensitive because the two sides of the pipeline disagree: the
        source CSVs write Python-style 'True'/'False' while the loaded table holds lowercase
        'true'/'false'. A plain `== 'true'` works against the database and silently returns
        nothing when run against a CSV.
        """
        return str(value).strip().lower() == 'true' if value is not None else False

    @classmethod
    def _is_out(cls, delivery: Dict) -> bool:
        """Whether a wicket fell on this delivery, whoever was dismissed."""
        return cls._truthy(delivery.get('out'))

    @classmethod
    def _batter_dismissed(cls, delivery: Dict) -> bool:
        """Whether the *striker* was the player dismissed on this delivery.

        A wicket on a ball this batter faced is not necessarily this batter's wicket: the
        non-striker can be run out at the bowler's end.

        `bat_out` is the only signal that works across all three feeds. The obvious alternative,
        `p_out == p_bat`, agrees with it for ODIs and Tests but is broken in the T20 feed, where
        the two id columns never match on any of the 7,961 wicket balls in the sample -- using it
        would credit T20 batters with zero dismissals.

        Note `bat_out` is not a dismissal flag on its own: outside wicket balls it is 'true' on
        almost every delivery in the ODI and Test feeds. It only carries meaning together with
        `out`, hence the conjunction.
        """
        return cls._truthy(delivery.get('out')) and cls._truthy(delivery.get('bat_out'))

    #: Rows with a dismissal field on which nobody is out (services/metrics/sql_defs.NON_DISMISSALS).
    NON_DISMISSALS = ('retired not out (hurt)', 'retired hurt', 'not out')

    @classmethod
    def _nonstriker_dismissed(cls, delivery: Dict, pid) -> bool:
        """Whether the batter with this id was dismissed at the non-striker's end on this delivery (someone else's
        ball). `p_out` names the dismissed player on every non-striker dismissal in both feeds (measured 5 Nov 2026:
        T20 4,815 of 4,815, ODI 1,752 of 1,754); without an id there's nothing reliable to match on, so no.
        services/nonstriker_outs.py does the same for the query builder."""
        return (pid is not None and delivery.get('p_out') == pid and cls._truthy(delivery.get('out'))
                and not cls._truthy(delivery.get('bat_out'))
                and str(delivery.get('dismissal') or '').strip().lower() not in cls.NON_DISMISSALS)

    @staticmethod
    def _stamp_format(stats, deliveries: List[Dict]) -> None:
        """Denormalize format/gender onto the stats row so it can be filtered without a join."""
        if deliveries:
            stats.format = deliveries[0].get('format') or 'T20'
            stats.gender = deliveries[0].get('gender') or 'male'

    # Fantasy rulesets that are actually implemented. format_config declares 'odi' for men's
    # ODIs, but that is a statement of intent for a later chunk, not a promise that a calculator
    # exists -- so the gate below keys off this registry rather than off the declared name.
    IMPLEMENTED_FANTASY_RULESETS = {'t20', 'odi'}

    def _calculator_for(self, deliveries: List[Dict]):
        """The scoring calculator matching these deliveries' format.

        Cached per (format, gender). Previously a single T20 calculator was used for every
        row, which is how an ODI innings would have been scored on T20 bands -- 25 a wicket
        instead of 30, a dot worth a point instead of a third of one.
        """
        from fantasy_points_odi import get_calculator

        fmt = (deliveries[0].get('format') if deliveries else None) or 'T20'
        gender = (deliveries[0].get('gender') if deliveries else None) or 'male'
        key = (fmt.upper(), gender)
        if not hasattr(self, '_calculator_cache'):
            self._calculator_cache = {}
        if key not in self._calculator_cache:
            self._calculator_cache[key] = get_calculator(fmt, gender)
        return self._calculator_cache[key]

    @classmethod
    def _fantasy_applies(cls, deliveries: List[Dict]) -> bool:
        """Whether fantasy points can be computed correctly for this format.

        FantasyPointsCalculator is calibrated entirely for T20 -- strike-rate bands around
        130/150/170, economy bands 5 to 12, 18-to-24-ball bowling caps. Applied to an ODI it
        inflates every number; applied to a Test it is meaningless. Where no implemented ruleset
        matches, the column is left NULL rather than filled with a plausible-looking wrong value.
        """
        from format_config import get_format

        fmt = (deliveries[0].get('format') if deliveries else None) or 'T20'
        gender = (deliveries[0].get('gender') if deliveries else None) or 'male'
        ruleset = get_format(fmt, gender).fantasy_ruleset
        return ruleset in cls.IMPLEMENTED_FANTASY_RULESETS

    @staticmethod
    def _bowler_runs(d: Dict) -> int:
        """Runs charged to the bowler on one ball: the ball's total less byes and leg-byes.

        `score` already includes wide and no-ball runs, so adding `wide`/`noball` again (as this
        used to) counted them twice; byes and leg-byes are never the bowler's.
        """
        return (d['score'] or 0) - (d.get('byes') or 0) - (d.get('legbyes') or 0)

    @staticmethod
    def _bowler_dot(d: Dict) -> bool:
        """A dot for the bowler: nothing off the bat on a legal ball (byes/leg-byes still count)."""
        return (d['batruns'] or 0) == 0 and not d['wide'] and not d['noball']

    def calculate_bowling_stats(self, match_id: str, innings: int, bowler: str, deliveries: List[Dict]) -> BowlingStats:
        bowler_dels = [d for d in deliveries if d['innings'] == innings and d['bowler'] == bowler]
        if not bowler_dels:
            return None
        
        stats = BowlingStats(
            match_id=match_id, innings=innings, bowler=bowler,
            bowling_team=bowler_dels[0]['bowling_team'],
            pid=next((d.get('bowler_pid') for d in bowler_dels if d.get('bowler_pid')), None),
        )
        
        legal_balls = len([d for d in bowler_dels if not d['wide'] and not d['noball']])
        stats.overs = legal_balls / 6
        stats.runs_conceded = sum(self._bowler_runs(d) for d in bowler_dels)
        stats.wickets = sum(1 for d in bowler_dels if self._is_out(d) and d['dismissal'] and
                          d['dismissal'].lower() in [w.lower() for w in self.BOWLER_WICKETS])
        stats.dots = sum(1 for d in bowler_dels if self._bowler_dot(d))
        stats.fours_conceded = sum(1 for d in bowler_dels if (d['batruns'] or 0) == 4)
        stats.sixes_conceded = sum(1 for d in bowler_dels if (d['batruns'] or 0) == 6)
        stats.extras = sum((d['wide'] or 0) + (d['noball'] or 0) for d in bowler_dels)
        
        if stats.overs > 0:
            stats.economy = stats.runs_conceded / stats.overs
        
        # Bowling order - based on when they first bowled
        innings_dels = [d for d in deliveries if d['innings'] == innings]
        first_ball = min(bowler_dels, key=lambda x: (x['over'], x['ball']))
        
        prior_bowlers = set()
        for d in innings_dels:
            if (d['over'], d['ball']) < (first_ball['over'], first_ball['ball']):
                prior_bowlers.add(d['bowler'])
        stats.bowling_position = len(prior_bowlers) + 1
        
        # Phase stats
        for phase, start, end in self._phase_ranges(deliveries):
            phase_dels = [d for d in bowler_dels if start <= d['over'] < end]
            legal = len([d for d in phase_dels if not d['wide'] and not d['noball']])
            setattr(stats, f'{phase}_overs', legal / 6)
            runs = sum(self._bowler_runs(d) for d in phase_dels)
            setattr(stats, f'{phase}_runs', runs)
            setattr(stats, f'{phase}_wickets', sum(1 for d in phase_dels if self._is_out(d) and d['dismissal'] and
                          d['dismissal'].lower() in [w.lower() for w in self.BOWLER_WICKETS]))
            setattr(stats, f'{phase}_dots', sum(1 for d in phase_dels if self._bowler_dot(d)))
            setattr(stats, f'{phase}_boundaries', sum(1 for d in phase_dels if (d['batruns'] or 0) in [4, 6]))
            if legal > 0:
                setattr(stats, f'{phase}_economy', runs / (legal / 6))
        
        # Team comparison
        other_dels = [d for d in innings_dels if d['bowler'] != bowler]
        stats.team_runs_excl_bowler = sum(self._bowler_runs(d) for d in other_dels)
        other_legal = len([d for d in other_dels if not d['wide'] and not d['noball']])
        stats.team_overs_excl_bowler = other_legal / 6
        if stats.team_overs_excl_bowler > 0:
            stats.team_economy_excl_bowler = stats.team_runs_excl_bowler / stats.team_overs_excl_bowler
            if stats.economy:
                stats.economy_diff = stats.economy - stats.team_economy_excl_bowler
        
        self._stamp_format(stats, deliveries)
        if self._fantasy_applies(deliveries):
            stats.fantasy_points = self._calculator_for(deliveries).calculate_bowling_points(stats)
        return stats

    def process_match_stats(self, session: Session, match_id: str) -> Dict:
        deliveries = self.get_match_deliveries(session, match_id)
        return self.write_stats_for_deliveries(session, match_id, deliveries)

    def write_stats_for_deliveries(self, session: Session, match_id: str, deliveries: List[Dict]) -> Dict:
        """Add batting/bowling_stats rows for one match built from delivery dicts in this module's
        shape (see get_match_deliveries). Shared with scripts/load_cricsheet.py, which converts
        Cricsheet balls into the same shape so both sources use one set of stat definitions."""
        if not deliveries:
            return {'batting': 0, 'bowling': 0}

        batting_count, bowling_count = 0, 0
        
        # Two innings, four in a Test. Not "every innings we have": a T20's third and fourth are Super Overs.
        from format_config import get_format

        innings_count = get_format(deliveries[0].get('format'), deliveries[0].get('gender')).innings_count
        for innings in range(1, innings_count + 1):
            innings_dels = [d for d in deliveries if d['innings'] == innings]
            if not innings_dels:
                continue
            
            batters = set(d['batter'] for d in innings_dels if d['batter'])
            bowlers = set(d['bowler'] for d in innings_dels if d['bowler'])
            
            for batter in batters:
                try:
                    bat_stats = self.calculate_batting_stats(match_id, innings, batter, deliveries)
                    if bat_stats:
                        session.add(bat_stats)
                        batting_count += 1
                except Exception as e:
                    logger.warning(f"Batting stats error {batter}: {e}")
            
            for bowler in bowlers:
                try:
                    bowl_stats = self.calculate_bowling_stats(match_id, innings, bowler, deliveries)
                    if bowl_stats:
                        session.add(bowl_stats)
                        bowling_count += 1
                except Exception as e:
                    logger.warning(f"Bowling stats error {bowler}: {e}")
        
        return {'batting': batting_count, 'bowling': bowling_count}


def create_stats_from_delivery_details(limit: Optional[int] = None, batch_size: int = 50) -> Dict:
    processor = StatsFromDeliveryDetails()
    session = processor.SessionLocal()
    stats = {'matches_processed': 0, 'batting_created': 0, 'bowling_created': 0, 'errors': 0}
    
    try:
        match_ids = processor.get_matches_needing_stats(session, limit)
        logger.info(f"Found {len(match_ids)} complete matches needing stats")
        
        for i, match_id in enumerate(tqdm(match_ids, desc="Processing stats")):
            try:
                result = processor.process_match_stats(session, match_id)
                stats['batting_created'] += result['batting']
                stats['bowling_created'] += result['bowling']
                stats['matches_processed'] += 1
                if (i + 1) % batch_size == 0:
                    session.commit()
            except Exception as e:
                logger.error(f"Error {match_id}: {e}")
                stats['errors'] += 1
                session.rollback()
        
        session.commit()
        return stats
    finally:
        session.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    
    result = create_stats_from_delivery_details(limit=args.limit)
    print(f"\n✅ Done! Batting: {result['batting_created']}, Bowling: {result['bowling_created']}")
