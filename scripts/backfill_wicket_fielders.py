#!/usr/bin/env python3
"""
Who took every catch, stumping and run-out in the matches we hold, from Cricsheet's archive of men's matches: match_fielding
(042) and wicket_fielders (051), every format. A match's rows are replaced, so it is safe to run again.

    python scripts/backfill_wicket_fielders.py --zip all_male_json.zip --dry-run
    python scripts/backfill_wicket_fielders.py --zip all_male_json.zip
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import zipfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
logging.disable(logging.INFO)

BATCH = 400


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", required=True, help="https://cricsheet.org/downloads/all_male_json.zip, saved to disk")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    from sqlalchemy import text

    from database import SessionLocal, format_tables
    from load_cricsheet import CricsheetMatch, NameResolver, read_people_register, write_fielding

    register = read_people_register()
    archive = zipfile.ZipFile(args.zip)
    names = {n[:-5] for n in archive.namelist() if n.endswith(".json")}
    db, done = SessionLocal(), Counter()
    for tests in (False, True):
        with format_tables(db, "TEST" if tests else "T20"):
            ours = sorted(names & set(db.execute(text("SELECT id FROM matches")).scalars()))
            for i in range(0, len(ours), BATCH):
                batch = [CricsheetMatch(m, json.loads(archive.read(f"{m}.json"))) for m in ours[i:i + BATCH]]
                done["Tests" if tests else "T20s and ODIs"] += len(batch)
                if not args.dry_run:
                    done["rows"] += write_fielding(db, batch, NameResolver.build(db, batch, register), register)
                    db.commit()
    print(dict(done), "(dry run)" if args.dry_run else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
