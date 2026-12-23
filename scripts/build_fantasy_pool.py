#!/usr/bin/env python3
"""
Who can be drafted for a tournament (table fantasy_pool, migrations 048 and 049). Filling it puts the tournament on offer.

    python scripts/build_fantasy_pool.py sa20-2027 [--dry-run]     # its squad file: data/squads/sa20_2027.json
    python scripts/build_fantasy_pool.py sa20-2026-practice        # everyone who played in it
    python scripts/build_fantasy_pool.py sa20-2027 --remove        # take it off offer; refused once a league has drafted

When a squad changes, edit the file and run it again. Until a league has drafted, the list is made afresh. After that a new
player is added and one who has left is marked `gone`; nobody's role, team or value changes, since squads and default lineups
rest on them.

`value` is the player's year-game price, only used to rank. A player with no price (no counted match in 2026) ranks after everyone
who has one.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

UNPRICED = 4.0  # prices start at 5.0


def from_file(db, t) -> List[Dict[str, Any]]:
    """The squad file's players. Raises if one has no role anywhere, is listed twice, or a team isn't spelt as in our matches."""
    from sqlalchemy import text

    teams = json.loads((ROOT / t.squads).read_text())["teams"]
    listed = [{"pid": p["pid"], "name": p["name"], "team": s["team"], "role": p.get("role")} for s in teams for p in s["players"]]
    twice = [p for p, n in Counter(r["pid"] for r in listed).items() if n > 1]
    known = {r[0]: (r[1], r[2]) for r in db.execute(text("""SELECT r.pid, r.role, f.price FROM player_roles r
        LEFT JOIN fantasy_prices f ON f.pid = r.pid AND f.game = 'year' WHERE r.pid = ANY(:p)"""), {"p": [r["pid"] for r in listed]})}
    for r in listed:
        role, price = known.get(r["pid"], (None, None))
        r["role"], r["value"] = role or r["role"], float(price or UNPRICED)
    nobody = [r["name"] for r in listed if not r["role"]]
    sides = {r[0] for r in db.execute(text("SELECT DISTINCT team1 FROM matches WHERE competition = :c"), {"c": t.competition})}
    wrong = [s["team"] for s in teams if s["team"] not in sides]
    if twice or nobody or wrong:
        raise SystemExit(f"Listed twice: {twice}. No role: {nobody}. Team not in our matches: {wrong}.")
    return listed


def from_matches(db, t) -> List[Dict[str, Any]]:
    from sqlalchemy import text

    return [{**dict(r), "value": float(r["value"])} for r in db.execute(text("""
        SELECT DISTINCT ON (p.pid) p.pid, r.name, r.role, p.team, COALESCE(f.price, 5.0) AS value
        FROM fantasy_points p JOIN player_roles r USING (pid) LEFT JOIN fantasy_prices f ON f.pid = p.pid AND f.game = 'year'
        WHERE p.competition = :c AND p.match_date BETWEEN :a AND :b ORDER BY p.pid, p.match_date DESC"""),
                                                                          {"c": t.competition, "a": t.weeks[0][0], "b": t.weeks[-1][1]}).mappings()]


def save(db, key: str, rows: List[Dict[str, Any]], drafted: bool) -> Dict[str, List[str]]:
    """Names added, gone, back and (before anybody has drafted) replaced wholesale."""
    from sqlalchemy import text

    had = {r["pid"]: dict(r) for r in db.execute(text("SELECT pid, name, gone FROM fantasy_pool WHERE game = :g"), {"g": key}).mappings()}
    now = {r["pid"]: r for r in rows}
    said = {"new": [r["name"] for p, r in now.items() if p not in had], "gone": [r["name"] for p, r in had.items() if p not in now and not r["gone"]],
            "back": [r["name"] for p, r in had.items() if p in now and r["gone"]]}
    if drafted:
        db.execute(text("UPDATE fantasy_pool SET gone = NOT (pid = ANY(:p)) WHERE game = :g"), {"g": key, "p": list(now)})
        rows = [r for r in rows if r["pid"] not in had]
    else:
        db.execute(text("DELETE FROM fantasy_pool WHERE game = :g"), {"g": key})
    if rows:
        db.execute(text("INSERT INTO fantasy_pool (game, pid, name, role, team, value) VALUES (:game, :pid, :name, :role, :team, :value)"),
                   [{**r, "game": key} for r in rows])
    return said


def main() -> int:
    from sqlalchemy import text

    from database import SessionLocal
    from services.fantasy_tournaments import TOURNAMENTS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tournament", choices=list(TOURNAMENTS))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args()
    t = TOURNAMENTS[args.tournament]
    db = SessionLocal()
    try:
        drafted = bool(db.execute(text("SELECT 1 FROM fantasy_drafts d JOIN fantasy_leagues l ON l.id = d.league_id WHERE l.season = :g LIMIT 1"),
                                  {"g": t.key}).scalar())
        if args.remove and drafted:
            print("A league has already drafted from this list, so it stays.")
            return 1
        rows = [] if args.remove else from_file(db, t) if t.squads else from_matches(db, t)
        print(f"{len(rows)} players: {dict(Counter(r['role'] for r in rows))}, {dict(Counter(r['team'] for r in rows))}")
        print(f"without a price: {', '.join(r['name'] for r in rows if r['value'] == UNPRICED) or 'nobody'}")
        print(f"a league has drafted: {'yes, so only new and gone players change' if drafted else 'no'}")
        for what, names in save(db, t.key, rows, drafted).items():
            print(f"{what}: {', '.join(names) if len(names) <= 30 else len(names)}")
        if args.dry_run:
            db.rollback()
        else:
            db.commit()
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
