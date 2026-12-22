#!/usr/bin/env python3
"""
Fantasy points for counted matches (services/fantasy_scoring.py, table fantasy_points, migration 042). Nightly, after the
Primer metrics, Cricsheet and player-id steps: matches of the last 7 days, and any still short of Impact or fielding.
A second run changes nothing.

    python scripts/build_fantasy_points.py --dry-run
    python scripts/build_fantasy_points.py                # nightly
    python scripts/build_fantasy_points.py --every        # all of them, frozen ones too (after a rule change)
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
BATCH = 50


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--since", type=date.fromisoformat, help="only matches from this day (YYYY-MM-DD)")
    parser.add_argument("--every", action="store_true", help="rescore every counted match, frozen or not")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    from database import SessionLocal
    from services.fantasy_scoring import matches_to_score, save, score_matches

    db = SessionLocal()
    try:
        matches = matches_to_score(db, every=args.every, **({"since": args.since} if args.since else {}))
        changed = rows = no_impact = no_fielding = 0
        for i in range(0, len(matches), BATCH):
            part = matches[i:i + BATCH]
            scored = score_matches(db, [m["id"] for m in part])
            rows += sum(map(len, scored.values()))
            no_impact += sum(rs[0]["impact"] is None for rs in scored.values() if rs)
            no_fielding += sum(not rs[0]["classic_complete"] for rs in scored.values() if rs)
            if not args.dry_run:
                changed += save(db, part, scored)
                db.commit()
        print(f"fantasy points: {len(matches)} matches, {rows} players; {'dry run' if args.dry_run else f'{changed} rows changed'}"
              f"; waiting for Impact: {no_impact}, for fielding: {no_fielding}")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
