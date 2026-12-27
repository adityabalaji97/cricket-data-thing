"""
Give every match its ground's one name (ground_names.py), in matches.venue and delivery_details.ground, Tests included.
The two tables disagree for some matches: the match's own venue, with its city, decides for both.

    python scripts/fix_ground_names.py                          # shows the changes, writes nothing
    python scripts/fix_ground_names.py --write --undo old.csv   # saves the old names first
    python scripts/fix_ground_names.py --restore old.csv        # puts them back
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

from ground_names import ground_name, same_ground  # noqa: E402

SCHEMAS = ("public", "tests")


def write(conn, schema, rows):
    """rows: (match id, venue, ground)."""
    conn.execute(text("CREATE TEMP TABLE new_ground (id text PRIMARY KEY, venue text, ground text) ON COMMIT DROP"))
    conn.execute(text("INSERT INTO new_ground SELECT * FROM unnest(CAST(:i AS text[]), CAST(:v AS text[]), CAST(:g AS text[]))"),
                 {"i": [r[0] for r in rows], "v": [r[1] for r in rows], "g": [r[2] for r in rows]})
    m = conn.execute(text(f"""UPDATE {schema}.matches m SET venue = n.venue FROM new_ground n
                              WHERE m.id = n.id AND m.venue IS DISTINCT FROM n.venue""")).rowcount
    d = conn.execute(text(f"""UPDATE {schema}.delivery_details d SET ground = n.ground FROM new_ground n
                              WHERE d.p_match = n.id AND d.ground IS DISTINCT FROM n.ground""")).rowcount
    conn.execute(text("DROP TABLE new_ground"))
    return m, d


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--undo", help="CSV to save the old names in (required with --write; must not exist)")
    parser.add_argument("--restore", help="a CSV saved by --undo")
    args = parser.parse_args()

    from database import engine

    if args.restore:
        old = list(csv.DictReader(open(args.restore)))
        with engine.begin() as conn:
            for schema in SCHEMAS:
                print(schema, write(conn, schema, [(r["id"], r["venue"] or None, r["ground"] or None) for r in old if r["schema"] == schema]))
        return 0
    if args.write and (not args.undo or os.path.exists(args.undo)):
        parser.error("--write needs --undo with a new file")

    with engine.begin() as conn:  # one transaction: every table changes, or none
        saved, changes = [], {}
        for schema in SCHEMAS:
            rows = conn.execute(text(f"""
                SELECT m.id, m.venue, m.city, d.ground FROM {schema}.matches m
                LEFT JOIN (SELECT p_match, MIN(ground) AS ground FROM {schema}.delivery_details GROUP BY 1) d ON d.p_match = m.id
                WHERE m.venue IS NOT NULL""")).all()
            todo, moved, unsure = [], Counter(), Counter()
            for r in rows:
                name = ground_name(r.venue, r.city)
                ground = name if r.ground is not None else None
                if ground and not same_ground(name, r.ground, r.city):  # two different grounds: which is right isn't known
                    unsure[f"{r.venue} / {r.ground}"] += 1
                    continue
                if name != r.venue or ground != r.ground:
                    todo.append((r.id, name, ground))
                    saved.append((schema, r.id, r.venue, r.ground))
                    moved[(name, r.venue if name != r.venue else f"{r.ground} [ball data only]")] += 1
            changes[schema] = todo
            print(f"\n{schema}: {len(todo)} matches change")
            for (name, old), n in sorted(moved.items()):
                print(f"  {name} <- {old}: {n}")
            for pair, n in sorted(unsure.items()):
                print(f"  LEFT ALONE, the tables name two grounds: {pair}: {n}")
        if args.write:
            with open(args.undo, "w", newline="") as f:
                csv.writer(f).writerows([("schema", "id", "venue", "ground"), *saved])
            for schema, todo in changes.items():
                print(schema, "matches, balls updated:", write(conn, schema, todo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
