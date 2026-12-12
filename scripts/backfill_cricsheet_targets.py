#!/usr/bin/env python3
"""
One-off: fill cricsheet_innings_targets (migration 041) for men's T20s loaded before the loader kept them.

Cricsheet's files record each chase's target and the overs it was set over -- revised in a rain-hit game --
which the `deliveries` table cannot hold. The Primer scorer (compute_primer_metrics.py cricsheet) needs them
to score a shortened chase as the feed does. scripts/load_cricsheet.py writes them for every match it loads
from now on; this fills in the matches already in the database, the 2005-2014 ones above all.

    # The archives the 2005-2014 matches come from (cricsheet.org/downloads, ODC-By 1.0):
    python scripts/backfill_cricsheet_targets.py --zip t20s_male_json.zip ipl_male_json.zip bbl_male_json.zip \\
        cpl_male_json.zip bpl_male_json.zip ntb_male_json.zip ssm_male_json.zip            # report only
    python scripts/backfill_cricsheet_targets.py --zip ... --write
    python scripts/backfill_cricsheet_targets.py --zip ... --csv targets.csv                # to a file instead

Only ids already in `matches` as men's T20s are kept. Re-running is safe (upsert).
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.load_cricsheet import CricsheetMatch, innings_targets  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("targets")


def targets_from_zips(paths) -> list:
    rows = []
    for path in paths:
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                if not name.endswith(".json"):
                    continue
                match = CricsheetMatch(match_id=os.path.basename(name)[:-5], data=json.loads(zf.read(name)))
                rows.extend(innings_targets(match))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", nargs="+", required=True, help="Cricsheet JSON archives (local paths)")
    parser.add_argument("--write", action="store_true", help="upsert into cricsheet_innings_targets")
    parser.add_argument("--csv", help="write the rows to this CSV instead of the database")
    args = parser.parse_args()

    rows = targets_from_zips(args.zip)
    log.info("targets in the archives: %s", len(rows))
    from sqlalchemy import text

    from database import engine

    with engine.connect() as conn:
        known = {r[0] for r in conn.execute(text(
            "SELECT id FROM matches WHERE format = 'T20' AND gender = 'male' AND id = ANY(:ids)"
        ), {"ids": sorted({r["match_id"] for r in rows})})}
    rows = [r for r in rows if r["match_id"] in known]
    reduced = sum(1 for r in rows if r["target_balls"] != 120)
    log.info("for men's T20s in the database: %s (%s set over fewer than 20 overs)", len(rows), reduced)

    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["match_id", "innings", "target_runs", "target_balls"])
            w.writeheader()
            w.writerows(rows)
        log.info("wrote %s", args.csv)
        return
    if not args.write or not rows:
        return
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO cricsheet_innings_targets (match_id, innings, target_runs, target_balls)
            VALUES (:match_id, :innings, :target_runs, :target_balls)
            ON CONFLICT (match_id, innings) DO UPDATE
               SET target_runs = EXCLUDED.target_runs, target_balls = EXCLUDED.target_balls
        """), rows)
    log.info("upserted %s rows", len(rows))


if __name__ == "__main__":
    main()
