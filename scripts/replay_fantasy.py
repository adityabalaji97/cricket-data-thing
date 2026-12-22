#!/usr/bin/env python3
"""
Play a past month of the year game with made-up people, twice (FANTASY_PLAN.md F8). Real matches, points and start times;
every person picks an 11, sets captains, reorders and makes transfers through the same functions the site uses, day by day.
The two runs must give the same table, and every total must match a separate, plain calculation written here from the rules.
Everything happens in a transaction that is rolled back. Local database only.

    python scripts/sync_fantasy_fixtures.py --from 2025-12-31 --to 2026-02-01
    python scripts/replay_fantasy.py --month 2026-01 --people 20
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def play(connection, first: date, last: date, people: int, seed: int):
    """One run: ([(team, impact, classic)] best first, what happened, a list of mismatches)."""
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from services import fantasy_captains as caps
    from services import fantasy_leagues as leagues
    from services import fantasy_teams as teams
    from services.fantasy_rules import can_add, rules_for

    db, rng = Session(bind=connection, join_transaction_mode="create_savepoint"), random.Random(seed)
    rules = rules_for("year")
    # The month ends the game: what these players did after it isn't part of the replay.
    db.execute(text("""DELETE FROM fantasy_points p WHERE COALESCE((SELECT match_day FROM fantasy_fixtures f WHERE f.match_id = p.match_id),
        p.match_date) > :last"""), {"last": last})
    pool = [{"id": p["id"], "name": p["name"], "role": p["role"], "price": p["price"], "side": p["country"], "overseas": False} for p in teams.players(db)]
    starts = defaultdict(list)
    for match, at, day in db.execute(text("SELECT match_id, starts_at, match_day FROM fantasy_fixtures")):
        starts[day].append((match, at))
    points = defaultdict(dict)
    for match, pid, on, impact, classic in db.execute(text("SELECT match_id, pid, match_date, impact, classic FROM fantasy_points WHERE match_date BETWEEN :a AND :b"),
                                                      {"a": first - timedelta(days=2), "b": last + timedelta(days=2)}):
        points[pid][match] = (on, float(impact or 0), float(classic))
    day_of = {m: d for d, ms in starts.items() for m, _ in ms}
    at = {m: t for ms in starts.values() for m, t in ms}

    def eleven(keep=()):
        picked = [p for p in pool if p["id"] in keep]
        for p in rng.sample(pool, len(pool)):
            if len(picked) == 11:
                break
            if can_add(p, picked, pool, rules)["ok"]:
                picked.append(p)
        return [p["id"] for p in picked] if len(picked) == 11 else None

    users, did = [], defaultdict(int)
    for i in range(people):
        users.append(db.execute(text("INSERT INTO users (email) VALUES (:e) RETURNING id"), {"e": f"replay{i}@example.com"}).scalar())
    league = leagues.create(db, users[0], "Replay", "Team 0")
    code = db.execute(text("SELECT code FROM fantasy_leagues WHERE id = :l"), {"l": league}).scalar()
    held, order, chosen = {}, {}, {}   # this script's own notes, for the plain calculation
    price = {p["id"]: p["price"] for p in pool}

    def join(i, on):
        while not teams.team(db, users[i], on):
            ids = eleven()
            if ids:
                teams.save(db, users[i], ids, on)
        begins = max(first, on + timedelta(days=1))
        held[i] = [(p, begins, None) for p in teams.team(db, users[i], on)["players"]]

    late = set(range(people - people // 4, people))
    for i in range(people):
        if i:
            leagues.join(db, users[i], code, f"Team {i}")
        if i not in late:
            join(i, first - timedelta(days=2))

    day = first
    while day <= last:
        morning = datetime.combine(day, time(0, 30), tzinfo=teams.IST).astimezone(timezone.utc)
        for i in range(people):
            if i in late and i not in held and rng.random() < 0.1:
                join(i, day)
                did["joined late"] += 1
            if i not in held or min(s[1] for s in held[i]) > day:
                continue
            now = morning + timedelta(hours=rng.random() * 23)
            mine = [p for p, a, b in held[i] if a <= day and (b is None or b >= day)]
            if rng.random() < 0.5:
                pid = rng.choice(mine)
                try:
                    caps.choose(db, users[i], day, pid, now)
                    chosen[(i, day)] = (pid, now)
                    did["captains"] += 1
                except teams.TeamError:
                    did["captains too late"] += 1
            if rng.random() < 0.08:
                new = rng.sample(mine, 11)
                applies = caps.save_order(db, users[i], new, now)
                order.setdefault(i, []).append((applies, new))
                did["orders"] += 1
            if rng.random() < 0.12:
                want = eleven(set(rng.sample(mine, 11 - rng.choice([1, 1, 2, 4]))))
                if want:
                    try:
                        teams.save(db, users[i], want, day)
                        held[i] = [(p, a, day if b is None and p not in want else b) for p, a, b in held[i]] + [(p, day + timedelta(days=1), None) for p in want if p not in mine]
                        did["transfers"] += len(set(want) - set(mine))
                    except teams.TeamError:
                        did["transfers refused"] += 1
        day += timedelta(days=1)

    # The plain calculation: each day, each of the 11's matches that day; one player's added again.
    table, wrong = leagues.table(db, users[0], league)["table"], []
    for i in range(people):
        impact = classic = 0.0
        day = first
        while day <= last and i in held:
            here = [p for p, a, b in held[i] if a <= day and (b is None or day <= b)]
            got = {p: [(m, x, c) for m, (on, x, c) in points[p].items() if day_of.get(m, on) == day] for p in here}
            got = {p: ms for p, ms in got.items() if ms}
            captain = None
            if (i, day) in chosen:
                pid, when = chosen[(i, day)]
                times = [at[m] for m, _, _ in got.get(pid, []) if m in at]
                if pid in got and (not times or when < min(times)):
                    captain = pid
            if captain is None and got:
                ranks = [o for since, o in order.get(i, []) if since <= day]
                ranked = [p for p in (ranks[-1] if ranks else []) if p in here]
                ranked += sorted((p for p in here if p not in ranked), key=lambda p: (-price[p], p))
                captain = next(p for p in ranked if p in got)
            for p, ms in got.items():
                times = 2 if p == captain else 1
                impact += times * sum(x for _, x, _ in ms)
                classic += times * sum(c for _, _, c in ms)
            day += timedelta(days=1)
        row = next(r for r in table if r["team_name"] == f"Team {i}")
        if abs(row["impact"] - impact) > 0.06 or abs(row["classic"] - classic) > 0.01:
            wrong.append((f"Team {i}", row["impact"], round(impact, 2), row["classic"], classic))
    db.close()
    return [(r["team_name"], r["rank"], r["impact"], r["classic"], r["played"]) for r in table], dict(did), wrong


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--month", default="2026-01")
    ap.add_argument("--people", type=int, default=20)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    if "localhost" not in os.environ.get("DATABASE_URL", ""):
        print("local database only: export DATABASE_URL=postgresql://localhost:5432/hindsight_local")
        return 2
    first = date.fromisoformat(args.month + "-01")
    last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)

    # The game's first day, moved before anything reads it.
    from services import fantasy_teams
    fantasy_teams.STARTS = first
    from database import engine

    runs = []
    for _ in range(2):
        connection = engine.connect()
        outer = connection.begin()
        try:
            runs.append(play(connection, first, last, args.people, args.seed))
        finally:
            outer.rollback()
            connection.close()
    table, did, wrong = runs[0]
    for row in table[:5]:
        print("  ", row)
    print(f"{args.month}: {args.people} people, {sum(r[4] for r in table)} player-days; {did}")
    print("the same table twice:", runs[0] == runs[1], "| totals that differ from the plain calculation:", len(wrong))
    for w in wrong[:10]:
        print("  ", w)
    return 0 if runs[0] == runs[1] and not wrong else 1


if __name__ == "__main__":
    sys.exit(main())
