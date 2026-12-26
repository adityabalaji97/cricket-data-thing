"""
Load ALL columns from a ball-by-ball CSV into the delivery_details table.
Handles duplicates by only inserting new rows based on (p_match, inns, over, ball).

--format and --gender are required: each source file holds exactly one format, and the flag is
authoritative. Format is never inferred from the data -- `max_balls` is 0 for a third of ODI
matches, varies within a match, and does not exist at all in the Test feed.

Usage:
    python scripts/load_delivery_details_full.py --csv data/slices/odi_slice.csv \
        --format ODI --gender male
    python scripts/load_delivery_details_full.py --csv /path/to/t20_bbb.csv \
        --format T20 --gender male --dry-run

The database URL comes from --db-url or $DATABASE_URL.
"""

import csv
import io
import os
import sys
import argparse
import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Share of balls past the format's over cap that indicates a genuinely wrong file rather than
# stray bad rows. One in a hundred is far above any real anomaly rate and far below what a
# format mismatch would produce.
OVER_CAP_BREACH_LIMIT = 0.01

# Database columns typed INTEGER/SMALLINT that the source may present as decimals.
INTEGER_COLUMNS = [
    'control', 'wagon_x', 'wagon_y', 'wagon_zone',
    'day', 'session', 'trail_by', 'lead_by',
]

# Column mapping from CSV names to DB names
COL_MAP = {
    'p_match': 'p_match',
    'inns': 'inns',
    'bat': 'bat',
    'p_bat': 'p_bat',
    'team_bat': 'team_bat',
    'bowl': 'bowl',
    'p_bowl': 'p_bowl',
    'team_bowl': 'team_bowl',
    'ball': 'ball',
    'ball_id': 'ball_id',
    'outcome': 'outcome',
    'score': 'score',
    'out': 'out',
    'dismissal': 'dismissal',
    'p_out': 'p_out',
    'over': 'over',
    'noball': 'noball',
    'wide': 'wide',
    'byes': 'byes',
    'legbyes': 'legbyes',
    'cur_bat_runs': 'cur_bat_runs',
    'cur_bat_bf': 'cur_bat_bf',
    'cur_bowl_ovr': 'cur_bowl_ovr',
    'cur_bowl_wkts': 'cur_bowl_wkts',
    'cur_bowl_runs': 'cur_bowl_runs',
    'inns_runs': 'inns_runs',
    'inns_wkts': 'inns_wkts',
    'inns_balls': 'inns_balls',
    'inns_runs_rem': 'inns_runs_rem',
    'inns_balls_rem': 'inns_balls_rem',
    'inns_rr': 'inns_rr',
    'inns_rrr': 'inns_rrr',
    'target': 'target',
    'max_balls': 'max_balls',
    'date': 'match_date',
    'year': 'year',
    'ground': 'ground',
    'country': 'country',
    'winner': 'winner',
    'toss': 'toss',
    'competition': 'competition',
    'bat_hand': 'bat_hand',
    'bowl_style': 'bowl_style',
    'bowl_kind': 'bowl_kind',
    'batruns': 'batruns',
    'ballfaced': 'ballfaced',
    'bowlruns': 'bowlruns',
    'bat_out': 'bat_out',
    'wagonX': 'wagon_x',
    'wagonY': 'wagon_y',
    'wagonZone': 'wagon_zone',
    'line': 'line',
    'length': 'length',
    'shot': 'shot',
    'control': 'control',
    'predscore': 'pred_score',
    'wprob': 'win_prob',

    # Source columns preserved by migration 002. Not every file has every one of these -- the
    # Test feed has no `rain`, the limited-overs feeds have no `day`/`session` -- and load_csv
    # keeps only the mapped columns that are actually present, so absence is fine.
    'tournament': 'tournament',
    'season': 'season',
    'trophy_name': 'trophy_name',
    'daynight': 'daynight',
    'rain': 'rain',
    'day': 'day',
    'session': 'session',
    'trail_by': 'trail_by',
    'lead_by': 'lead_by',
}


def get_engine(db_url):
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    return create_engine(db_url)


def get_existing_keys(engine, fmt=None, gender=None):
    """Fetch existing (p_match, inns, over, ball) combinations, for one format when given: a match is in one format, and
    every ball of every format is millions of keys held in memory for nothing."""
    print("Fetching existing delivery keys from database...")
    
    query, params = "SELECT p_match, inns, over, ball FROM delivery_details", {}
    if fmt:
        query += " WHERE format = :fmt AND gender = :gender"
        params = {"fmt": fmt, "gender": gender or "male"}
    
    with engine.connect() as conn:
        result = conn.execute(text(query), params)
        existing = set()
        count = 0
        for row in result:
            # Create tuple key: (p_match as string, inns, over, ball)
            existing.add((str(row[0]), int(row[1]), int(row[2]), int(row[3])))
            count += 1
            if count % 500000 == 0:
                print(f"  Loaded {count:,} existing keys...", end='\r')
        
        print(f"  Found {len(existing):,} existing deliveries in database")
        return existing


def copy_value(value):
    """One value as COPY should read it: the feed's booleans lowercase, as the table holds them, and whole numbers without
    the ".0" pandas gives a column with gaps, which an integer column would refuse."""
    if isinstance(value, (bool, np.bool_)):
        return 'true' if value else 'false'
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return int(value)
    return value


def copy_rows(table, conn, keys, data_iter):
    """A pandas to_sql method that uses COPY, for a first load of millions of balls (INSERT takes most of an hour)."""
    buffer = io.StringIO()
    csv.writer(buffer).writerows([copy_value(v) for v in row] for row in data_iter)
    buffer.seek(0)
    columns = ', '.join(f'"{k}"' for k in keys)
    with conn.connection.cursor() as cursor:
        cursor.copy_expert(f'COPY {table.name} ({columns}) FROM STDIN WITH CSV', buffer)


def crease_columns(csv_path):
    """The non-striker and both hands for every ball of a file, by the rules of scripts/add_left_right_columns.py, one row
    per CSV row. That script fills them with four UPDATEs after the load, which on a first load of millions of balls
    rewrites every row four times: hours of work, and several GB of dead rows on a database with a 10 GB cap."""
    df = pd.read_csv(csv_path, usecols=['p_match', 'inns', 'over', 'ball', 'bat', 'bat_hand'], low_memory=False)
    df['bat'] = df['bat'].map(clean_name)
    df['bat_hand'] = df['bat_hand'].str.upper()
    df['bat_hand'] = df['bat_hand'].where(df['bat_hand'].isin(['RHB', 'LHB']))
    df = df.sort_values(['p_match', 'inns', 'over', 'ball'])
    innings = [df['p_match'], df['inns']]
    before, after = df.groupby(innings)['bat'].shift(1), df.groupby(innings)['bat'].shift(-1)
    # Whoever faced the ball before, or failing that the ball after, when it was someone else.
    partner = before.where(before.notna() & (before != df['bat']))
    partner = partner.fillna(after.where(after.notna() & (after != df['bat'])))
    for fill in ('ffill', 'bfill'):  # then the last one known in the innings, then the next
        carried = getattr(partner.groupby(innings), fill)()
        partner = partner.fillna(carried.where(carried != df['bat']))
    hands = df.dropna(subset=['bat_hand']).groupby('bat')['bat_hand'].agg(lambda h: h.mode().iat[0])
    out = pd.DataFrame({'non_striker': partner, 'striker_batter_type': df['bat_hand'],
                        'non_striker_batter_type': partner.map(hands)}, index=df.index)
    out['crease_combo'] = out['striker_batter_type'] + '_' + out['non_striker_batter_type']
    return out.sort_index()


#: Only the batter facing can be out these ways.
STRIKER_ONLY = {'bowled', 'caught', 'leg before wicket', 'lbw', 'stumped', 'hit wicket'}


def striker_out(df):
    """bat_out (whether the batter who fell was the one facing) for the Test feed, whose own column says no on nine
    wickets in ten: Joe Root averaged 412. p_out names the batter out and is right in every format."""
    wicket = df['out'].astype(str).str.lower() == 'true'
    same = df['p_out'].notna() & (pd.to_numeric(df['p_out'], errors='coerce') == pd.to_numeric(df['p_bat'], errors='coerce'))
    striker = same | df['dismissal'].astype(str).str.lower().isin(STRIKER_ONLY)
    return df['bat_out'].where(~wicket, striker)


def clean_name(value):
    """A player's name with single plain spaces: the feed sometimes sends a non-breaking or a double space ("Raj Bawa"
    with U+00A0), which no typed search matches (migration 039 cleaned the rows already stored)."""
    return ' '.join(value.replace('\u00a0', ' ').split()) if isinstance(value, str) else value


def load_csv(csv_path, engine, chunk_size=50000, dry_run=False, existing_keys=None,
             fmt="T20", gender="male", use_copy=False):
    """Load CSV into delivery_details, skipping duplicates.

    Every row is stamped with `fmt`/`gender` from the caller's flags rather than anything
    derived from the data. `max_balls` looks like a format signal but is not one: it is 0 for
    a third of ODI matches, varies within a single match, and the Test feed omits it entirely.
    """
    from format_config import effective_over_max, get_format
    from services.competition_normalizer import normalize_competition

    spec = get_format(fmt, gender)
    with engine.connect() as conn:
        in_test_tables = conn.execute(text("SELECT current_schema()")).scalar() == 'tests'
    if in_test_tables != (spec.format == 'TEST'):
        raise SystemExit("ABORTING: Tests go in the Test tables and nothing else does (migration 050). For a Test file, "
                         "run with PGOPTIONS='-c search_path=tests,public'; for any other, without it.")
    over_cap = effective_over_max(spec)

    print(f"\nLoading from {csv_path} as {spec.label} (format={spec.format}, gender={spec.gender})...")
    crease = crease_columns(csv_path) if use_copy else None
    total_in_csv = 0
    total_skipped = 0
    total_inserted = 0
    max_over_seen = -1
    over_cap_breaches = 0
    total_rows_seen = 0

    for i, chunk in enumerate(pd.read_csv(csv_path, chunksize=chunk_size, low_memory=False)):
        total_in_csv += len(chunk)

        # Rename columns
        chunk = chunk.rename(columns=COL_MAP)

        # Keep only mapped columns that exist
        cols_to_keep = [c for c in COL_MAP.values() if c in chunk.columns]
        df = chunk[cols_to_keep].copy()

        # Convert p_match to string
        df['p_match'] = df['p_match'].astype(str)

        for name_col in ('bat', 'bowl', 'non_striker'):
            if name_col in df.columns:
                df[name_col] = df[name_col].map(clean_name)

        if crease is not None:
            df = df.join(crease)  # by row number in the file, which chunks keep

        # Fix over numbering: new dataset is 1-indexed, existing is 0-indexed
        df['over'] = df['over'] - 1

        # The one guard the --format flag cannot provide: if the file really is another format
        # (a rotated Dropbox secret pasted into the wrong slot), the overs give it away.
        #
        # Proportional, not absolute. Real data contains rare anomalies -- one 2005 ODI in this
        # feed has an innings recorded out to 51 overs -- and an absolute check turns 11 balls
        # in 1.6 million into a hard abort. A genuinely mismatched file would put a large
        # fraction of its balls past the cap, not a handful.
        overs_numeric = pd.to_numeric(df['over'], errors='coerce')
        chunk_max_over = overs_numeric.max()
        if pd.notna(chunk_max_over):
            max_over_seen = max(max_over_seen, int(chunk_max_over))
        over_cap_breaches += int((overs_numeric > over_cap).sum())
        total_rows_seen += len(df)

        breach_share = over_cap_breaches / total_rows_seen if total_rows_seen else 0
        if breach_share > OVER_CAP_BREACH_LIMIT:
            raise SystemExit(
                f"ABORTING: {over_cap_breaches:,} of {total_rows_seen:,} balls "
                f"({breach_share:.1%}) are past over {over_cap}, the maximum for {spec.label}. "
                f"This file does not look like {spec.format} data — check that --format matches "
                f"the source before loading."
            )

        # The Test feed writes day and session as 0 where it doesn't know them (most Tests before 2002).
        for column in ('day', 'session'):
            if column in df.columns:
                df[column] = df[column].where(df[column] != 0)

        # The Test feed has a few thousand balls with "lhb" and "ob", which no filter on LHB or OB would find.
        for column in ('bat_hand', 'bowl_style'):
            if column in df.columns:
                df[column] = df[column].map(lambda v: v.upper() if isinstance(v, str) else v)

        if spec.format == 'TEST':
            df['bat_out'] = striker_out(df)

        # Stamp the format from the flags, not from the data.
        df['format'] = spec.format
        df['gender'] = spec.gender

        # Normalise competition to the same bucket the matches table uses. Without this the two
        # disagree -- matches.competition says 'ODI' while delivery_details keeps the raw series
        # name or NULL -- and the query builder's league filter, which reads delivery_details,
        # matches nothing for any format whose feed does not already ship normalised values.
        # The raw series name is not lost: it stays in the `tournament` column.
        if 'competition' in df.columns:
            source_cols = [c for c in ('competition', 'tournament', 'trophy_name') if c in df.columns]
            # Blanks as '': NaN is not equal to itself, so a blank competition (half the Test file) couldn't be looked up.
            named = df[source_cols].fillna('')
            triples = named.drop_duplicates()
            mapping = {}
            for row in triples.itertuples(index=False):
                values = dict(zip(source_cols, row))
                mapping[tuple(row)] = normalize_competition(
                    values.get('competition'),
                    values.get('tournament'),
                    values.get('trophy_name'),
                    spec.format,
                )
            df['competition'] = [
                mapping[tuple(r)] for r in named.itertuples(index=False)
            ]
        
        # Filter out existing records if we have existing keys
        if existing_keys:
            # Create key column for filtering
            df['_key'] = list(zip(
                df['p_match'].astype(str),
                df['inns'].astype(int),
                df['over'].astype(int),
                df['ball'].astype(int)
            ))
            
            before_filter = len(df)
            df = df[~df['_key'].isin(existing_keys)]
            df = df.drop(columns=['_key'])
            
            skipped = before_filter - len(df)
            total_skipped += skipped
        
        if len(df) == 0:
            print(f"  Chunk {i+1}: All {chunk_size} rows already exist, skipping...", end='\r')
            continue
        
        # Replace "-" with None in all columns (CSV uses "-" for missing numeric values)
        df = df.replace('-', None)

        # Handle NaN
        df = df.where(pd.notnull(df), None)

        # Coerce the integer-typed columns.
        #
        # The feed writes these as decimals ("322.0", "1.0"), and pandas widens a column to
        # float64 as soon as one value in the chunk is missing. Postgres then rejects "322.0"
        # for an INTEGER column. This bit the load 97% of the way in: early chunks had no wagon
        # data at all, so the column arrived as nulls and inserted fine, and only later chunks
        # carried real values.
        # Build an object-dtype column explicitly. Assigning the result of .apply() is not
        # enough: pandas re-infers a column of ints and Nones back to float64, so the coercion
        # silently undoes itself in exactly the chunks that have missing values.
        for column in INTEGER_COLUMNS:
            if column in df.columns:
                numeric = pd.to_numeric(df[column], errors='coerce')
                df[column] = pd.Series(
                    [int(value) if pd.notna(value) else None for value in numeric],
                    index=df.index,
                    dtype=object,
                )
        
        if dry_run:
            total_inserted += len(df)
            print(f"  [DRY RUN] Chunk {i+1}: Would insert {len(df):,} new rows", end='\r')
        else:
            # Insert
            df.to_sql('delivery_details', engine, if_exists='append', index=False,
                      method=copy_rows if use_copy else 'multi')
            total_inserted += len(df)
            print(f"  Chunk {i+1}: Inserted {len(df):,} new rows (total: {total_inserted:,})", end='\r')
    
    print(f"\n")
    print(f"  Highest over seen: {max_over_seen} (cap for {spec.label}: {over_cap})")
    if over_cap_breaches:
        print(f"  NOTE: {over_cap_breaches:,} ball(s) past the cap — below the "
              f"{OVER_CAP_BREACH_LIMIT:.0%} mismatch threshold, so treated as data anomalies.")
    return {
        'total_in_csv': total_in_csv,
        'total_skipped': total_skipped,
        'total_inserted': total_inserted,
        'max_over_seen': max_over_seen,
    }


def main():
    parser = argparse.ArgumentParser(description='Load full CSV to delivery_details')
    parser.add_argument('--csv', required=True, help='Path to the ball-by-ball CSV')
    parser.add_argument('--format', required=True, dest='fmt', choices=['T20', 'ODI', 'TEST'],
                        help='Cricket format held in this file. Authoritative - never inferred.')
    parser.add_argument('--gender', required=True, choices=['male', 'female'],
                        help='Gender held in this file')
    parser.add_argument('--db-url', help='Database URL (or set DATABASE_URL env var)')
    parser.add_argument('--dry-run', action='store_true', help='Show what would be inserted without making changes')
    parser.add_argument('--copy', action='store_true', help='Load with COPY: for the first load of a whole format')
    parser.add_argument('--force', action='store_true', help='Skip duplicate checking (faster but may create duplicates)')
    args = parser.parse_args()
    
    # Get database URL
    db_url = args.db_url or os.environ.get('DATABASE_URL')
    if not db_url:
        print("ERROR: Database URL required. Use --db-url or set DATABASE_URL environment variable.")
        sys.exit(1)
    
    engine = get_engine(db_url)
    db_display = db_url.split('@')[1] if '@' in db_url else 'localhost'
    print(f"Connecting to: {db_display}")
    
    if args.dry_run:
        print("\n*** DRY RUN MODE - No changes will be made ***\n")
    
    # Get existing keys unless --force is used
    existing_keys = None
    if not args.force:
        existing_keys = get_existing_keys(engine, args.fmt, args.gender)
    else:
        print("WARNING: --force mode - skipping duplicate check!")
    
    # Load CSV
    results = load_csv(args.csv, engine, dry_run=args.dry_run, existing_keys=existing_keys,
                       fmt=args.fmt, gender=args.gender, use_copy=args.copy)
    
    # Print summary
    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"  Total rows in CSV:  {results['total_in_csv']:,}")
    print(f"  Rows skipped (dupe): {results['total_skipped']:,}")
    print(f"  Rows {'would insert' if args.dry_run else 'inserted'}:  {results['total_inserted']:,}")
    
    if args.dry_run:
        print("\n*** DRY RUN COMPLETE - No changes were made ***")


if __name__ == "__main__":
    main()
