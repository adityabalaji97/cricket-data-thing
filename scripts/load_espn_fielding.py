#!/usr/bin/env python3
"""
Fielding from ESPN's scorecards for counted matches Cricsheet hasn't got (FANTASY_PLAN.md F2). Cricsheet publishes no
Afghanistan matches, and lags the feed for others; ESPN's match and player ids are the ones we use, and it marks
substitutes. Rows go into match_fielding under 'espn:<pid>'; when Cricsheet does publish the match, its rows replace them
(scripts/load_cricsheet.write_fielding). A scorecard whose catches, stumpings and run-outs don't match our ball-by-ball
is left alone. Nightly, between the Cricsheet step and the fantasy points.

    python scripts/load_espn_fielding.py --dry-run
    python scripts/load_espn_fielding.py
    python scripts/load_espn_fielding.py --compare 40   # ESPN against Cricsheet on matches we have; writes nothing
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

# The number before /summary is a league, but any works: the event decides.
SUMMARY = "https://site.web.api.espn.com/apis/site/v2/sports/cricket/8048/summary?event={}"
CREDITS = ("catches", "stumpings", "run_outs_direct", "run_outs_shared")


def fetch(match_id: str) -> Dict[str, Any]:
    request = urllib.request.Request(SUMMARY.format(match_id), headers={
        "User-Agent": "Mozilla/5.0 (compatible; CricketDataThing/1.0)", "Accept-Encoding": "gzip"})
    for wait in (2, 6, None):  # ESPN answers 502 now and then
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read()
                return json.loads(gzip.decompress(body) if response.headers.get("Content-Encoding") == "gzip" else body)
        except urllib.error.HTTPError as e:
            if e.code < 500 or wait is None:
                raise
            time.sleep(wait)


def parse(card: Dict[str, Any]) -> tuple:
    """(rows, wickets): everyone who played with what he did in the field, and the count of caught, stumped and run out."""
    rows: Dict[int, Dict[str, Any]] = {}
    outs: List[Dict[str, Any]] = []
    for side in card.get("rosters") or []:
        for p in side.get("roster") or []:
            for inns in p.get("linescores") or []:
                if inns.get("period") in (1, 2):  # not super overs
                    out = ((inns.get("statistics") or {}).get("batting") or {}).get("outDetails")
                    if out:
                        outs.append(out)
            if p.get("starter") or p.get("subbedIn"):
                pid = int(p["athlete"]["id"])
                rows[pid] = {"pid": pid, "team": side["team"]["displayName"], "player": p["athlete"]["displayName"],
                             **{c: 0 for c in CREDITS}}
    wickets: Counter = Counter()
    for out in outs:
        card_text = (out.get("dismissalCard") or "").lower().replace(" ", "")
        fielders = [f for f in out.get("fielders") or []]
        ids = list(dict.fromkeys(int(f["athlete"]["id"]) for f in fielders if not int(f.get("isSubstitute") or 0)))
        if card_text in ("c&b", "candb"):
            kind, credit, ids = "caught", "catches", [int(out["bowler"]["id"])]
        elif card_text == "c":
            kind, credit = "caught", "catches"
        elif card_text == "st":
            kind, credit = "stumped", "stumpings"
        elif card_text == "runout":
            kind, credit = "run out", "run_outs_direct" if len(fielders) == 1 else "run_outs_shared"
        else:
            continue
        wickets[kind] += 1
        for pid in ids:
            if pid in rows:
                rows[pid][credit] += 1
    return list(rows.values()), wickets


def ball_wickets(db, match_id: str) -> Counter:
    from sqlalchemy import text

    return Counter({r[0]: r[1] for r in db.execute(text("""
        SELECT LOWER(dismissal), COUNT(*) FROM delivery_details WHERE p_match = :m AND inns IN (1, 2) AND LOWER(out) = 'true'
          AND LOWER(dismissal) IN ('caught', 'stumped', 'run out') GROUP BY 1"""), {"m": match_id})})


def problem(rows: List[Dict[str, Any]], wickets: Counter, balls: Counter) -> str:
    """Why a scorecard can't be used, or ''."""
    sides = Counter(r["team"] for r in rows)
    if len(sides) != 2 or min(sides.values()) < 11:
        return f"XIs incomplete ({dict(sides)})"
    return "" if wickets == balls else f"ESPN has {dict(wickets)}, our balls {dict(balls)}"


def write(db, match_id: str, rows: List[Dict[str, Any]]) -> None:
    from sqlalchemy import text

    from load_cricsheet import canonical_team

    names = {r[0]: r[1] for r in db.execute(text("SELECT pid, display_name FROM player_identity WHERE pid = ANY(:p)"),
                                            {"p": [r["pid"] for r in rows]})}
    db.execute(text("DELETE FROM match_fielding WHERE match_id = :m"), {"m": match_id})
    db.execute(text(f"""INSERT INTO match_fielding (match_id, cricsheet_id, pid, team, player, {', '.join(CREDITS)})
        VALUES (:m, :c, :pid, :team, :player, {', '.join(':' + c for c in CREDITS)})"""),
               [{**r, "m": match_id, "c": f"espn:{r['pid']}", "team": canonical_team(r["team"]),
                 "player": names.get(r["pid"], r["player"])} for r in rows])


def compare(db, n: int) -> int:
    from sqlalchemy import text

    ids = [r[0] for r in db.execute(text("""SELECT match_id FROM (SELECT DISTINCT match_id FROM fantasy_points
        WHERE classic_complete) x WHERE NOT EXISTS (SELECT 1 FROM match_fielding f WHERE f.match_id = x.match_id AND
        f.cricsheet_id LIKE 'espn:%') ORDER BY md5(match_id) LIMIT :n"""), {"n": n})]
    players = differ = refused = 0
    for m in ids:
        try:
            rows, wickets = parse(fetch(m))
        except Exception as e:
            print(f"  {m}: {type(e).__name__}: {e}")
            refused += 1
            continue
        why = problem(rows, wickets, ball_wickets(db, m))
        if why:
            refused += 1
            print(f"  {m}: would be refused: {why}")
            continue
        ours = {r["pid"]: tuple(r[c] for c in CREDITS) for r in db.execute(text(
            "SELECT * FROM match_fielding WHERE match_id = :m"), {"m": m}).mappings()}
        espn = {r["pid"]: tuple(r[c] for c in CREDITS) for r in rows}
        for pid in sorted(set(ours) | set(espn), key=str):
            players += 1
            if ours.get(pid) != espn.get(pid):
                differ += 1
                print(f"  {m} {pid}: Cricsheet {ours.get(pid)}, ESPN {espn.get(pid)}")
        time.sleep(0.3)
    print(f"{len(ids)} matches, {refused} refused; {players} players compared, {differ} differ")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--compare", type=int, metavar="N")
    args = parser.parse_args()

    from sqlalchemy import text

    from database import SessionLocal
    from services.fantasy_scoring import matches_to_score

    db = SessionLocal()
    try:
        if args.compare:
            return compare(db, args.compare)
        todo = [m["id"] for m in matches_to_score(db)]
        have = {r[0] for r in db.execute(text("SELECT DISTINCT match_id FROM match_fielding WHERE match_id = ANY(:i)"), {"i": todo})}
        todo = [m for m in todo if m not in have]
        done = 0
        for m in todo:
            try:
                rows, wickets = parse(fetch(m))
                why = problem(rows, wickets, ball_wickets(db, m))
                if why:
                    print(f"  {m}: left alone: {why}")
                    continue
                if not args.dry_run:
                    write(db, m, rows)
                    db.commit()
                done += 1
            except Exception as e:  # one bad scorecard never stops the rest
                db.rollback()
                print(f"  {m}: {type(e).__name__}: {e}")
            time.sleep(0.3)
        print(f"ESPN fielding: {done} of {len(todo)} matches {'would be ' if args.dry_run else ''}filled")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
