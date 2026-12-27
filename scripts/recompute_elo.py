"""
Work out every stored Elo again, one format at a time, and show what changes. matches.team1_elo / team2_elo are the ratings
going INTO each match. Needed once (27 Dec 2026): since 2007 a side's T20 rating sometimes restarted from its ODI one
(elo_update_service loaded the latest rating in any format), and the error carried into every later match.

    python scripts/recompute_elo.py                     # shows the changes, writes nothing
    python scripts/recompute_elo.py --write --undo old_elo.csv    # saves the old values first
    python scripts/recompute_elo.py --restore old_elo.csv         # puts them back

Tests are rated in tables of their own and aren't touched.
"""
from __future__ import annotations

import argparse
import csv
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

FORMATS = ("T20", "ODI")


def recompute(rows):
    """[(id, team1_elo, team2_elo)] for one format's matches in order, and each side's rating after its last."""
    from elo_calculator import ELOCalculator

    calculator, out = ELOCalculator(), []
    for r in rows:
        before1, before2, _, _ = calculator.update_ratings(r.team1, r.team2, r.winner, r.match_type)
        out.append((r.id, before1, before2))
    return out, calculator.team_ratings


def write(conn, values) -> int:
    conn.execute(text("CREATE TEMP TABLE new_elo (id text PRIMARY KEY, e1 int, e2 int) ON COMMIT DROP"))
    conn.execute(text("INSERT INTO new_elo SELECT * FROM unnest(CAST(:i AS text[]), CAST(:a AS int[]), CAST(:b AS int[]))"),
                 {"i": [v[0] for v in values], "a": [v[1] for v in values], "b": [v[2] for v in values]})
    return conn.execute(text("""UPDATE matches m SET team1_elo = n.e1, team2_elo = n.e2 FROM new_elo n
        WHERE m.id = n.id AND (m.team1_elo, m.team2_elo) IS DISTINCT FROM (n.e1, n.e2)""")).rowcount


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--undo", help="CSV to save the old values in (required with --write; must not exist)")
    parser.add_argument("--restore", help="a CSV saved by --undo")
    args = parser.parse_args()
    logging.getLogger("elo_calculator").setLevel(logging.ERROR)

    from database import engine

    if args.restore:
        rows = [(r["id"], int(r["team1_elo"]) if r["team1_elo"] else None, int(r["team2_elo"]) if r["team2_elo"] else None)
                for r in csv.DictReader(open(args.restore))]
        with engine.begin() as conn:
            print(f"{write(conn, rows)} matches put back")
        return 0
    if args.write and (not args.undo or os.path.exists(args.undo)):
        parser.error("--write needs --undo with a new file")

    with engine.begin() as conn:  # one transaction: both formats change, or neither
        if args.write:
            conn.execute(text("LOCK TABLE matches IN SHARE ROW EXCLUSIVE MODE"))  # no match can be added meanwhile
        new, old = [], []
        for fmt in FORMATS:
            rows = conn.execute(text("""SELECT id, team1, team2, winner, match_type, team1_elo, team2_elo FROM matches
                WHERE format = :f AND gender = 'male' ORDER BY date, id"""), {"f": fmt}).all()
            values, _ = recompute(rows)
            changed = [abs(v[1] - r.team1_elo) for r, v in zip(rows, values) if r.team1_elo is not None and v[1] != r.team1_elo]
            print(f"{fmt}: {len(rows)} matches, {len(changed)} with a new first-side rating, by up to {max(changed, default=0)}")
            new += values
            old += [(r.id, r.team1_elo, r.team2_elo) for r in rows]
        if args.write:
            with open(args.undo, "w", newline="") as f:
                csv.writer(f).writerows([("id", "team1_elo", "team2_elo"), *old])
            print(f"{write(conn, new)} matches updated; old values in {args.undo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
