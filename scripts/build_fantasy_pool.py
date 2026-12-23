#!/usr/bin/env python3
"""
Who can be drafted for a tournament (table fantasy_pool, migration 048). Filling it puts the tournament on offer.

    python scripts/build_fantasy_pool.py sa20-2026-practice [--dry-run]     # everyone who played in it
    python scripts/build_fantasy_pool.py sa20-2026-practice --remove        # take it off offer; refused once a league uses it

Players and teams come from the matches themselves, so this only fits a tournament already played; real squads are F11.
`value` is the player's year-game price, only used to rank. Never changes a tournament a league has drafted from.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    from sqlalchemy import text

    from database import SessionLocal
    from services.fantasy_tournaments import TOURNAMENTS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tournament", choices=[t.key for t in TOURNAMENTS.values() if t.practice])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args()
    t = TOURNAMENTS[args.tournament]
    db = SessionLocal()
    try:
        if db.execute(text("""SELECT 1 FROM fantasy_drafts d JOIN fantasy_leagues l ON l.id = d.league_id WHERE l.season = :g LIMIT 1"""), {"g": t.key}).scalar():
            print("A league has already drafted from this list, so it stays as it is.")
            return 1
        rows = [] if args.remove else [dict(r) for r in db.execute(text("""
            SELECT DISTINCT ON (p.pid) :g AS game, p.pid, p.team, COALESCE(f.price, 5.0) AS value, r.role
            FROM fantasy_points p JOIN player_roles r USING (pid) LEFT JOIN fantasy_prices f ON f.pid = p.pid AND f.game = 'year'
            WHERE p.competition = :c AND p.match_date BETWEEN :a AND :b ORDER BY p.pid, p.match_date DESC"""),
                                                                  {"g": t.key, "c": t.competition, "a": t.weeks[0][0], "b": t.weeks[-1][1]}).mappings()]
        print(f"{len(rows)} players: {dict(Counter(r['role'] for r in rows))}, {dict(Counter(r['team'] for r in rows))}")
        if args.dry_run:
            return 0
        db.execute(text("DELETE FROM fantasy_pool WHERE game = :g"), {"g": t.key})
        if rows:
            db.execute(text("INSERT INTO fantasy_pool (game, pid, team, value) VALUES (:game, :pid, :team, :value)"), rows)
        db.commit()
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
