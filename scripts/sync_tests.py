"""
Tests load a day at a time and end without the feed saying how (services/test_matches.py). Two jobs, both safe to rerun:

    python scripts/sync_tests.py --grown      # before the sync: Tests with balls their stats lack are cleared, so the
                                              # sync rebuilds them, and take the winner now in the file
    python scripts/sync_tests.py --results    # after it: draws, and declarations from Cricsheet
    python scripts/sync_tests.py --results --cricsheet tests_male_json.zip --all    # every Test (the first load)

Run with PGOPTIONS='-c search_path=tests,public', like every script that works on Tests: they have tables of their own
(migration 050). Add --dry-run to change nothing.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import zipfile
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

CRICSHEET = "https://cricsheet.org/downloads/tests_male_json.zip"
RECENT_DAYS = 45
TABLES = ["matches", "delivery_details", "batting_stats", "bowling_stats", "partnership_stands"]
RESULT_COLS = ("winner", "toss_winner", "toss_decision", "bat_first", "bowl_first", "win_toss_win_match",
               "won_batting_first", "won_fielding_first", "overs")

# Balls faced in the stats against balls bowled that weren't wides: the same number when the stats are of every ball.
GROWN = """
    SELECT m.id, d.balls, s.balls AS counted
    FROM matches m
    JOIN LATERAL (SELECT COUNT(*) FILTER (WHERE COALESCE(wide, 0) = 0) AS balls, MAX(winner) FILTER (WHERE winner !~ '^-*$') AS winner
                  FROM delivery_details WHERE p_match = m.id) d ON true
    JOIN LATERAL (SELECT COALESCE(SUM(balls_faced), 0) AS balls FROM batting_stats WHERE match_id = m.id) s ON true
    WHERE m.format = 'TEST' AND m.date >= current_date - CAST(:days AS int)
      AND (d.balls <> s.balls OR (m.winner IS NULL AND d.winner IS NOT NULL))
"""


def grown(engine, dry_run: bool, days: int = RECENT_DAYS) -> int:
    from sqlalchemy.orm import Session

    from sync_from_delivery_details import DeliveryDetailsSync

    with engine.connect() as conn:
        rows = conn.execute(text(GROWN), {"days": days}).all()
    print(f"{len(rows)} Tests grew since they were processed")
    sync = DeliveryDetailsSync()
    for match_id, balls, counted in rows:
        with Session(engine) as db:
            data = sync.extract_match_data_from_dd(db, match_id) or {}
        result = {c: data.get(c) for c in RESULT_COLS}
        print(f"  {match_id}: {counted} -> {balls} balls; winner now {result['winner']!r}")
        if dry_run or not data:
            continue
        with engine.begin() as conn:
            for table, col in (("batting_stats", "match_id"), ("bowling_stats", "match_id"), ("partnership_stands", "p_match")):
                conn.execute(text(f"DELETE FROM {table} WHERE {col} = :m"), {"m": match_id})
            conn.execute(text(f"UPDATE matches SET {', '.join(f'{c} = :{c}' for c in RESULT_COLS)} WHERE id = :m"),
                         {**result, "m": match_id})
    return len(rows)


def settle_draws(engine, dry_run: bool) -> int:
    """Tests with no winner and no recorded result that must be over: draws. Newer ones are looked up on ESPN by the
    sync (services/match_results.py), so a Test still being played is never called drawn."""
    from services.test_matches import OVER_AFTER_DAYS

    where = """format = 'TEST' AND winner IS NULL AND date < current_date - CAST(:days AS int)
               AND (outcome IS NULL OR outcome::text = 'null' OR outcome->>'result' IS NULL)"""
    with engine.begin() as conn:
        if dry_run:
            n = conn.execute(text(f"SELECT COUNT(*) FROM matches WHERE {where}"), {"days": OVER_AFTER_DAYS}).scalar()
        else:
            n = conn.execute(text(f"""UPDATE matches SET outcome =
                (COALESCE(NULLIF(outcome::text, 'null'), '{{}}')::jsonb || '{{"result": "draw"}}'::jsonb)::json
                WHERE {where}"""), {"days": OVER_AFTER_DAYS}).rowcount
    print(f"{n} Tests with no winner recorded as draws")
    return n


def declarations(engine, dry_run: bool, every: bool, path=None) -> int:
    from services.test_matches import declared_from_cricsheet

    with engine.connect() as conn:
        wanted = [r[0] for r in conn.execute(text("""
            SELECT id FROM matches WHERE format = 'TEST' AND (:every OR date >= current_date - CAST(:days AS int))
              AND (outcome IS NULL OR outcome::jsonb->'declared' IS NULL)
              AND (winner IS NOT NULL OR outcome->>'result' IS NOT NULL)"""), {"every": every, "days": RECENT_DAYS})]
    if not wanted:
        print("declarations: nothing to look up")
        return 0
    if path:
        archive = zipfile.ZipFile(path)
    else:
        with urlopen(Request(CRICSHEET, headers={"User-Agent": "Mozilla/5.0"}), timeout=120) as resp:
            archive = zipfile.ZipFile(io.BytesIO(resp.read()))
    names = set(archive.namelist())
    updates = [{"id": m, "d": json.dumps({"declared": declared_from_cricsheet(json.loads(archive.read(f"{m}.json")))})}
               for m in wanted if f"{m}.json" in names]
    if updates and not dry_run:
        with engine.begin() as conn:
            conn.execute(text("""UPDATE matches SET outcome =
                (COALESCE(NULLIF(outcome::text, 'null'), '{}')::jsonb || CAST(:d AS jsonb))::json WHERE id = :id"""), updates)
    print(f"declarations: {len(updates)} of {len(wanted)} Tests found on Cricsheet")
    return len(updates)


def fielders(engine, dry_run: bool) -> int:
    """Who took the catches, stumpings and run-outs in Tests Cricsheet published lately (match_fielding, wicket_fielders)."""
    from sqlalchemy.orm import Session

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from load_cricsheet import CRICSHEET as SITE, NameResolver, read_archive, read_people_register, write_fielding

    matches = [m for m in read_archive(f"{SITE}/downloads/recently_added_30_male_json.zip") if m.info.get("match_type") == "Test"]
    if dry_run or not matches:
        print(f"fielders: {len(matches)} Tests on Cricsheet in the last 30 days")
        return 0
    register = read_people_register()
    with Session(engine) as db:
        rows = write_fielding(db, matches, NameResolver.build(db, matches, register), register)
        db.commit()
    print(f"fielders: {rows} rows from {len(matches)} Tests")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--grown", action="store_true")
    parser.add_argument("--results", action="store_true")
    parser.add_argument("--all", action="store_true", help="declarations for every Test, not just recent ones")
    parser.add_argument("--cricsheet", help="a tests_male_json.zip already on disk")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not (args.grown or args.results):
        parser.error("pick --grown or --results")

    from database import engine

    with engine.connect() as conn:
        if conn.execute(text("SELECT current_schema()")).scalar() != "tests":
            raise SystemExit("set PGOPTIONS='-c search_path=tests,public' first")
        extra = conn.execute(text("""SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'tests' AND c.relkind IN ('r', 'v', 'm') AND c.relname <> ALL(:ours)"""), {"ours": TABLES}).scalars().all()
        if extra:
            # A script run on the Test tables made its own copy of a shared table ("CREATE TABLE IF NOT EXISTS"): it hides
            # the real one from every Test query. An empty player_aliases did, and "V Kohli" had no Tests (26 Dec 2026).
            raise SystemExit(f"unexpected tables in the tests schema: {extra}. Make the script name public.<table>, then drop them.")
    if args.grown:
        grown(engine, args.dry_run)
    if args.results:
        settle_draws(engine, args.dry_run)
        declarations(engine, args.dry_run, args.all, args.cricsheet)
        try:
            fielders(engine, args.dry_run)
        except Exception as e:  # never blocks the Tests
            print(f"fielders not written: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
