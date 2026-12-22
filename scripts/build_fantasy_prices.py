#!/usr/bin/env python3
"""
Roles, countries and year-game prices (services/fantasy_prices.py; tables player_roles and fantasy_prices, migration 044)
for everyone who played a counted match in the 12 months before `--on`.

ESPN's label and national side, and how often he kept wicket, are kept in data/fantasy/players.json (committed), so a
rebuild asks ESPN only about new players. A role the owner has reviewed is never changed here.

    python scripts/build_fantasy_prices.py --on 2027-01-01 --dry-run --out review.json
    python scripts/build_fantasy_prices.py --on 2027-01-01 --season 2027
    python scripts/build_fantasy_prices.py --add-new --season 2027 --on-the-first   # nightly: on the 1st (IST), new players only

--add-new never changes a price or role already there: prices are fixed for the year (FANTASY_PLAN.md).
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SITE = ROOT / "data" / "ipl_2026_player_prices.json"  # the IPL fantasy site's list
FACTS = ROOT / "data" / "fantasy" / "players.json"
ATHLETE = "https://site.web.api.espn.com/apis/common/v3/sports/cricket/athletes/{}"


def ask_espn(pid: int):
    """{"label", "country"} from ESPN, or None."""
    for wait in (1, 4, None):
        try:
            req = urllib.request.Request(ATHLETE.format(pid), headers={
                "User-Agent": "Mozilla/5.0 (compatible; CricketDataThing/1.0)", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=25) as res:
                body = res.read()
            a = json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)["athlete"]
            return {"label": (a.get("position") or {}).get("name"), "country": (a.get("team") or {}).get("displayName")}
        except Exception as e:
            if wait is None:
                print(f"  {pid}: ESPN: {type(e).__name__}")
                return None
            time.sleep(wait)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--on", type=date.fromisoformat, default=date.today())
    ap.add_argument("--season", default=None, help="default: the year of --on")
    ap.add_argument("--game", default="year")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--add-new", action="store_true", help="only players with no price this season yet")
    ap.add_argument("--on-the-first", action="store_true", help="do nothing unless today is the 1st in India")
    ap.add_argument("--out", help="also write the list as JSON, dearest first")
    args = ap.parse_args()

    from sqlalchemy import text

    from database import SessionLocal
    from services import fantasy_prices as fp
    from services.fantasy_teams import today

    if args.on_the_first and today().day != 1:
        print("not the 1st: nothing to do")
        return 0
    from services.fantasy_scoring import match_balls, matches_to_score, score_match

    db = SessionLocal()
    facts = {int(k): v for k, v in json.loads(FACTS.read_text()).items()} if FACTS.exists() else {}
    matches = {m["id"]: m for m in matches_to_score(db, today=args.on - timedelta(days=1), since=args.on - timedelta(days=3 * 365), every=True)}
    rows, use, ids = [], defaultdict(Counter), list(matches)
    stumpings = {r[0]: r[1] for r in db.execute(text("""SELECT pid, SUM(stumpings) FROM match_fielding WHERE match_id = ANY(:m)
        GROUP BY 1"""), {"m": [i for i, m in matches.items() if (args.on - m["date"]).days <= 365]})}
    for i in range(0, len(ids), 60):
        for m, balls in match_balls(db, ids[i:i + 60]).items():
            for r in score_match(balls, []):
                rows.append({"pid": r["pid"], "date": matches[m]["date"], "competition": matches[m]["competition"], "impact": r["impact"]})
                if (args.on - matches[m]["date"]).days <= 365:
                    line = r["breakdown"]["line"]
                    use[r["pid"]].update(matches=1, faced=line.get("balls", 0), bowled=line.get("balls_bowled", 0))
    names = {r[0]: r[1] for r in db.execute(text("SELECT pid, display_name FROM player_identity WHERE pid = ANY(:p)"), {"p": list(use)})}
    new = [p for p in use if p not in facts]
    for p in new:
        got = ask_espn(p)
        if got:
            facts[p] = got
        time.sleep(0.2)
    settled = {}
    if db.execute(text("SELECT to_regclass('player_roles')")).scalar():
        settled = {r[0]: (r[1], r[2]) for r in db.execute(text("SELECT pid, role, country FROM player_roles WHERE reviewed"))}
    expected = fp.expected(rows, args.on)
    auction = {r[0]: r[1] for r in db.execute(text("SELECT DISTINCT ON (pid) pid, role FROM auction_lots WHERE pid = ANY(:p) "
                                                   "AND role IS NOT NULL ORDER BY pid, year DESC"), {"p": list(use)})}
    site = {p["name"]: p["role"] for p in json.loads(SITE.read_text())["players"]}
    changed = []
    role, country = {}, {}
    for p, u in use.items():
        f = facts.get(p, {})
        mine = fp.role_for(f.get("label"), u["matches"], u["faced"], u["bowled"], f.get("kept", 0), stumpings.get(p, 0))
        role[p], country[p] = settled.get(p) or (fp.settle(mine, (f.get("label"), auction.get(p), site.get(names.get(p)))), f.get("country"))
        if role[p] != mine:
            changed.append(f"{names.get(p, p)} {mine} to {role[p]}")
    price = fp.prices({p: expected[p]["value"] for p in use}, role)
    out = [{"pid": p, "name": names.get(p, str(p)), "role": role[p], "country": country[p], "price": price[p], "reviewed": p in settled,
            "label": facts.get(p, {}).get("label"), "kept": facts.get(p, {}).get("kept", 0), **dict(use[p]),
            "expected_matches": expected[p]["matches"], "expected_impact": expected[p]["impact"]} for p in use]
    out.sort(key=lambda r: (-r["price"], r["name"]))
    print(f"{len(out)} players ({len(new)} new to ESPN's file); roles {dict(Counter(role.values()))}; no country: {sum(not c for c in country.values())}")
    print(f"settled by outside sources: {len(changed)}: {', '.join(sorted(changed))}")
    cheap = [sorted(price[p] for p in use if role[p] == r) for r in fp.ROLES]
    print(f"dearest {out[0]['price']}, cheapest {out[-1]['price']}; at 5.0: {sum(r['price'] == 5 for r in out)}; {[len(c) for c in cheap]}")
    season = args.season or str(args.on.year)
    if args.add_new:
        priced = {r[0] for r in db.execute(text("SELECT pid FROM fantasy_prices WHERE game = :g AND season = :s"), {"g": args.game, "s": season})}
        out = [r for r in out if r["pid"] not in priced]
        print(f"new this time: {len(out)}: {', '.join(r['name'] + ' ' + str(r['price']) for r in out[:40])}")
    if args.out:
        Path(args.out).write_text(json.dumps(out))
    if not args.dry_run:
        FACTS.parent.mkdir(parents=True, exist_ok=True)
        FACTS.write_text(json.dumps({str(k): facts[k] for k in sorted(facts)}, separators=(",", ":")) + "\n")
        # One statement for each table, from arrays: a row at a time took ten minutes to Heroku (a round trip each).
        db.execute(text("""INSERT INTO player_roles AS t (pid, name, role, country, basis)
            SELECT pid, name, role, country, CAST(basis AS jsonb) FROM unnest(CAST(:pid AS bigint[]), CAST(:name AS text[]),
                CAST(:role AS text[]), CAST(:country AS text[]), CAST(:basis AS text[])) x(pid, name, role, country, basis)
            ON CONFLICT (pid) DO UPDATE SET name = EXCLUDED.name, basis = EXCLUDED.basis, updated_at = now(),
                role = CASE WHEN t.reviewed THEN t.role ELSE EXCLUDED.role END,
                country = CASE WHEN t.reviewed THEN t.country ELSE EXCLUDED.country END"""),
                   {**{c: [r[c] for r in out] for c in ("pid", "name", "role", "country")},
                    "basis": [json.dumps({k: r[k] for k in ("label", "matches", "faced", "bowled", "kept")}) for r in out]})
        if not args.add_new:
            db.execute(text("DELETE FROM fantasy_prices WHERE game = :g AND season = :s"), {"g": args.game, "s": season})
        db.execute(text("""INSERT INTO fantasy_prices (game, season, pid, price, basis)
            SELECT :g, :s, pid, price, CAST(basis AS jsonb)
            FROM unnest(CAST(:pid AS bigint[]), CAST(:price AS numeric[]), CAST(:basis AS text[])) x(pid, price, basis)"""),
                   {"g": args.game, "s": season, "pid": [r["pid"] for r in out], "price": [r["price"] for r in out],
                    "basis": [json.dumps({k: r[k] for k in ("expected_matches", "expected_impact")}) for r in out]})
        db.commit()
        print(f"written: {args.game} {season}")
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
