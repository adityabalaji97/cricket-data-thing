#!/usr/bin/env python3
"""
Start times of the matches the fantasy game counts (table fantasy_fixtures, migration 047), from ESPN's daily schedule. Its
event ids are ours. Nightly: yesterday to two weeks ahead, so a moved match moves and a cancelled one goes.

    python scripts/sync_fantasy_fixtures.py --dry-run
    python scripts/sync_fantasy_fixtures.py
    python scripts/sync_fantasy_fixtures.py --from 2026-01-01 --to 2026-12-22   # past matches, for the replay
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

URL = "https://site.api.espn.com/apis/personalized/v2/scoreboard/header?sport=cricket&region=in&lang=en&dates={}"
AHEAD = 14

#: ESPN's name for each league, exactly: "Women's Premier League" and "Indian Street Premier League" aren't ours.
LEAGUES = {
    "Indian Premier League": "IPL", "Big Bash League": "BBL", "Pakistan Super League": "PSL", "Caribbean Premier League": "CPL",
    "SA20": "SA20", "International League T20": "ILT20", "Major League Cricket": "MLC", "Bangladesh Premier League": "BPL",
    "Lanka Premier League": "LPL", "Twenty20 Cup (England)": "T20 Blast",
    "New Zealand Domestic Twenty20": "Super Smash",
}
#: Sides ESPN names differently from matches.team1/team2 (checked on all 580 counted matches of 2026).
SIDES = {"Dambulla Sixers": "Dambulla Thunders"}
MENS_T20I = "3"


def fetch(day: date) -> List[Dict[str, Any]]:
    """The day's events, each with its league's name. Raises if ESPN won't answer."""
    for wait in (2, 6, None):
        try:
            req = urllib.request.Request(URL.format(day.strftime("%Y%m%d")), headers={
                "User-Agent": "Mozilla/5.0 (compatible; CricketDataThing/1.0)", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=30) as res:
                body = res.read()
            data = json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)
            return [{**e, "league": lg.get("name")} for s in data.get("sports") or [] for lg in s.get("leagues") or [] for e in lg.get("events") or []]
        except Exception:
            if wait is None:
                raise
            time.sleep(wait)


def fixture(event: Dict[str, Any], canonical=lambda name: name) -> Optional[Dict[str, Any]]:
    """A fantasy_fixtures row, or None when the game doesn't count the match or ESPN hasn't settled its sides or time."""
    from services.fantasy_scoring import COUNTED_T20I_SIDES
    from services.fantasy_teams import IST

    sides = [canonical(SIDES.get(name, name)) for name in (c.get("displayName") or (c.get("team") or {}).get("displayName") or "" for c in event.get("competitors") or [])]
    if len(sides) != 2 or any(not s or s.upper() in ("TBC", "TBA") for s in sides) or not event.get("date"):
        return None
    competition = LEAGUES.get(event.get("league") or "")
    if not competition:
        if str((event.get("class") or {}).get("internationalClassId")) != MENS_T20I or not set(sides) <= set(COUNTED_T20I_SIDES):
            return None
        competition = "T20I"
    starts = datetime.fromisoformat(event["date"].replace("Z", "+00:00")).astimezone(timezone.utc)
    return {"match_id": str(event["id"]), "starts_at": starts, "match_day": starts.astimezone(IST).date(), "competition": competition,
            "team1": sides[0], "team2": sides[1]}


def save(db, rows: List[Dict[str, Any]], complete_from: Optional[date] = None, complete_to: Optional[date] = None) -> tuple:
    """(changed, dropped). Matches still to come between the two days that ESPN no longer lists are dropped; one that has
    points is never touched."""
    from sqlalchemy import text

    changed = 0
    if rows:
        cols = {"match_id": "text", "starts_at": "timestamptz", "match_day": "date", "competition": "text", "team1": "text", "team2": "text"}
        data = [c for c in cols if c != "match_id"]
        changed = db.execute(text(f"""INSERT INTO fantasy_fixtures AS f ({', '.join(cols)})
            SELECT * FROM unnest({', '.join(f'CAST(:{c} AS {t}[])' for c, t in cols.items())})
            ON CONFLICT (match_id) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in data)}, updated_at = now()
            WHERE ({', '.join(f'f.{c}' for c in data)}) IS DISTINCT FROM ({', '.join(f'EXCLUDED.{c}' for c in data)})"""),
                             {c: [r[c] for r in rows] for c in cols}).rowcount
    dropped = 0
    if complete_from and complete_to:
        dropped = db.execute(text("""DELETE FROM fantasy_fixtures f WHERE match_day BETWEEN :a AND :b AND starts_at > now()
            AND NOT match_id = ANY(:seen) AND NOT EXISTS (SELECT 1 FROM fantasy_points p WHERE p.match_id = f.match_id)"""),
                             {"a": complete_from, "b": complete_to, "seen": [r["match_id"] for r in rows]}).rowcount
    return changed, dropped


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="first", type=date.fromisoformat)
    ap.add_argument("--to", dest="last", type=date.fromisoformat)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    from database import SessionLocal
    from load_cricsheet import canonical_team
    from services.fantasy_teams import today

    first, last = args.first or today() - timedelta(days=1), args.last or today() + timedelta(days=AHEAD)
    rows, failed = {}, []
    for i in range((last - first).days + 1):
        day = first + timedelta(days=i)
        try:
            for e in fetch(day):
                f = fixture(e, canonical_team)
                if f:
                    rows[f["match_id"]] = f
        except Exception as e:
            failed.append(day)
            print(f"  {day}: {type(e).__name__}: {e}")
        time.sleep(0.2)
    print(f"{len(rows)} matches {first} to {last}: {dict(Counter(r['competition'] for r in rows.values()))}; days ESPN didn't answer: {len(failed)}")
    if not args.dry_run:
        db = SessionLocal()
        try:
            # Drop missing matches only when every day answered, and not at the ends: ESPN's days aren't IST days.
            sure = not failed and (last - first).days >= 3
            changed, dropped = save(db, list(rows.values()), first + timedelta(days=1) if sure else None, last - timedelta(days=1) if sure else None)
            db.commit()
            print(f"fixtures: {changed} changed, {dropped} dropped")
        finally:
            db.close()
    return 1 if failed and not rows else 0


if __name__ == "__main__":
    sys.exit(main())
