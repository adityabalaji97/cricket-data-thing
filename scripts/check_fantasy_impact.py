#!/usr/bin/env python3
"""
Fantasy Impact against the connector's, for every player in every match of a season: services/fantasy_scoring on one side,
the query builder (what query_cricket_data runs) on the other, batting and bowling apart. Reads only; needs no fantasy
tables, so it can run against production before they exist. Exit 1 on any difference.

    python scripts/check_fantasy_impact.py --league IPL --year 2026
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["QUERY_CACHE"] = "0"  # compare fresh numbers, and write nothing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--league", default="IPL")
    parser.add_argument("--year", type=int, default=2026)
    args = parser.parse_args()

    from sqlalchemy import text

    from database import SessionLocal
    from services.competition_aliases import variants_for
    from services.fantasy_scoring import match_balls, score_match
    from services.query_builder_v2 import run_deliveries_query

    db = SessionLocal()
    start, end = date(args.year, 1, 1), date(args.year, 12, 31)
    ids = [r[0] for r in db.execute(text("""SELECT id FROM matches WHERE competition = ANY(:c) AND date BETWEEN :a AND :b
        AND format = 'T20' AND gender = 'male' ORDER BY id"""), {"c": variants_for(args.league), "a": start, "b": end})]
    ours = {(m, r["pid"]): r["breakdown"]["impact"] for m, balls in match_balls(db, ids).items() for r in score_match(balls, [])}
    bad = compared = 0
    for part, col, group in (("batting", "bat", "batter"), ("bowling", "bowl", "bowler")):
        # The connector names players; the id behind each name in each match comes from the same balls.
        pid = {(r[0], r[1]): r[2] for r in db.execute(text(f"""
            SELECT DISTINCT dd.p_match, COALESCE(am.canonical_name, dd.{col}), dd.p_{col} FROM delivery_details dd
            LEFT JOIN player_alias_map am ON am.name_key = LOWER(dd.{col}) WHERE dd.p_match = ANY(:ids)
            UNION SELECT DISTINCT dd.p_match, pi.display_name, pi.pid FROM delivery_details dd
            JOIN player_identity pi ON pi.pid = dd.p_{col} WHERE dd.p_match = ANY(:ids)"""), {"ids": ids})}
        theirs = {}
        for i in range(0, len(ids), 40):
            for r in run_deliveries_query(db, fmt="T20", gender="male", leagues=[args.league], include_international=False,
                                          start_date=start, end_date=end, match_ids=ids[i:i + 40], group_by=["match_id", group],
                                          limit=10000)["data"]:
                theirs[(r["match_id"], pid.get((r["match_id"], r[group]), r[group]))] = r["impact"]
        mine = {k: v[part] for k, v in ours.items() if part in v}
        for key in sorted(set(mine) | set(theirs), key=str):
            compared += 1
            a, b = mine.get(key), theirs.get(key)
            if a is None and b is None:
                continue
            if a is None or b is None or abs(a - b) > 0.0051:
                bad += 1
                print(f"  {part} {key}: fantasy {a}, connector {b}")
        print(f"{part}: {len(mine)} player-matches here, {len(theirs)} in the connector")
    print(f"{args.league} {args.year}: {len(ids)} matches, {compared} figures compared, {bad} differ")
    db.close()
    return 1 if bad or not compared else 0


if __name__ == "__main__":
    sys.exit(main())
