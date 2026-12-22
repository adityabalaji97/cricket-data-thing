#!/usr/bin/env python3
"""
Backtest of the fantasy prices (FANTASY_PLAN.md F4; written up in docs/fantasy_prices.md): price everyone on what was known
at `--on`, then see what those prices bought in the year after.

    python scripts/analysis/fantasy_price_test.py history.json athletes.json --on 2026-01-01

history.json: player-matches as [match, date, competition, pid, team, impact, classic, balls faced, balls bowled].
athletes.json: {pid: {"position", "team"}} from ESPN. Needs no database.
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services import fantasy_prices as fp  # noqa: E402
from services.fantasy_rules import ROLES, SIZE, rules_for, validate  # noqa: E402

RULES = rules_for("year")


def corr(a, b):
    return float(np.corrcoef(a, b)[0, 1])


def random_team(rng, pool, by_role, spend):
    """A legal 11 the way a person might get one: a random shape, players drawn with a leaning to the dear, using most of
    the credits."""
    for _ in range(400):
        shape = {r: ROLES[r]["min"] for r in ROLES}
        while sum(shape.values()) < SIZE:
            r = rng.choice(list(ROLES))
            if shape[r] < ROLES[r]["max"]:
                shape[r] += 1
        team = []
        for r, k in shape.items():
            c = by_role[r]
            w = np.array([pool[p]["price"] - 4.5 for p in c]) ** 1.3
            team += list(rng.choice(c, size=k, replace=False, p=w / w.sum()))
        picked = [pool[p] for p in team]
        cost = sum(p["price"] for p in picked)
        if spend <= cost <= 100 and not validate(picked, RULES):
            return [p["id"] for p in picked]
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("history")
    ap.add_argument("athletes")
    ap.add_argument("--on", type=date.fromisoformat, default=date(2026, 1, 1))
    ap.add_argument("--teams", type=int, default=1000)
    args = ap.parse_args()
    athletes = {int(k): v for k, v in json.load(open(args.athletes)).items()}
    rows = [dict(zip(("match", "date", "competition", "pid", "team", "impact", "classic", "faced", "bowled"), r)) for r in json.load(open(args.history))]
    for r in rows:
        r["date"] = date.fromisoformat(r["date"])
    rows = [r for r in rows if r["impact"] is not None]  # a few early matches have no metrics
    before, after = [r for r in rows if r["date"] < args.on], [r for r in rows if r["date"] >= args.on]
    use = defaultdict(lambda: [0, 0, 0])
    for r in before:
        u = use[r["pid"]]
        u[0], u[1], u[2] = u[0] + 1, u[1] + r["faced"], u[2] + r["bowled"]
    got = defaultdict(lambda: [0, 0.0, 0.0])
    for r in after:
        g = got[r["pid"]]
        g[0], g[1], g[2] = g[0] + 1, g[1] + r["impact"], g[2] + r["classic"]
    roles = {p: fp.role_for(athletes.get(p, {}).get("position"), *u) for p, u in use.items()}
    print(f"priced on {args.on} from {len(before):,} player-matches; judged on {len(after):,} after it")

    def draft(rows_):  # the plan's first formula
        s = defaultdict(lambda: [0, 0.0])
        for r in rows_:
            if (args.on - r["date"]).days <= 365:
                s[r["pid"]][0] += 1
                s[r["pid"]][1] += r["impact"]
        return {p: i * m / (m + 15) + 2 * m for p, (m, i) in s.items()}

    exp = fp.expected(before, args.on)
    lists = {"first draft": draft(before)}
    for c in (0.0, 1.0, 2.0, 3.0):
        lists[f"this model, {c:g} a match"] = {p: e["matches"] * (e["rate"] + c) for p, e in exp.items() if e["matches"]}
    for name, values in lists.items():
        price = fp.prices(values, roles)
        pool = {p: {"id": p, "name": str(p), "role": roles[p], "price": v, "side": athletes.get(p, {}).get("team") or f"?{p}", "overseas": False}
                for p, v in price.items()}
        by_role = {r: [p for p in pool if roles[p] == r] for r in ROLES}
        P = np.array(list(pool))
        cost, imp, cl, m = (np.array(x, float) for x in zip(*[(price[p], got[p][1], got[p][2], got[p][0]) for p in P]))
        rng = np.random.default_rng(7)
        teams = [t for t in (random_team(rng, pool, by_role, 95) for _ in range(args.teams)) if t]
        score = np.array([sum(got[p][1] for p in t) for t in teams])
        play = np.array([np.mean([got[p][0] for p in t]) for t in teams])
        # Is there an obvious team? The best 11 by our own expected Impact for the money, against the random ones.
        want = {p: exp[p]["matches"] * exp[p]["rate"] if p in exp else 0 for p in pool}
        best, left = [], 100.0
        shape = {"WK": 1, "BAT": 4, "AR": 2, "BOWL": 4}
        need = [r for r, k in shape.items() for _ in range(k)]
        for i, r in enumerate(need):
            room = left - 5.0 * (len(need) - i - 1)
            c = [p for p in by_role[r] if p not in best and pool[p]["price"] <= min(room, left / (len(need) - i) + 3)
                 and sum(pool[q]["side"] == pool[p]["side"] for q in best) < 5]
            pick = max(c, key=lambda p: want[p])
            best.append(pick)
            left -= pool[pick]["price"]
        obvious = sum(got[p][1] for p in best)
        # Sturdier than one team: of the random teams, the 50 our model liked best. How far do they beat the rest?
        liked = np.argsort([-sum(want[p] for p in t) for t in teams])[:50]
        dear, cheap = cost >= 9, cost <= 6
        print(f"\n{name}: {len(P)} players, {np.sum(cost >= 10)} at 10+, {np.mean(cost <= 5.5):.0%} at 5.5 or less")
        print(f"  price v Impact after {corr(cost, imp):+.2f}, v Impact per credit {corr(cost, imp / cost):+.2f}, v matches {corr(cost, m):+.2f}, v Classic {corr(cost, cl):+.2f}")
        print(f"  dear (9+): {imp[dear].mean():+.1f} Impact, {m[dear].mean():.0f} matches; cheap (6-): {imp[cheap].mean():+.1f}, {m[cheap].mean():.0f}")
        print(f"  {len(teams)} random legal teams: Impact {score.mean():+.0f} (sd {score.std():.0f}, best {score.max():+.0f}), {play.mean():.0f} matches a player")
        print(f"  the 50 the model liked best: {score[liked].mean():+.0f}, ahead of {np.mean([np.mean(score < s) for s in score[liked]]):.0%} on average")
        print(f"  the obvious team scored {obvious:+.0f}: ahead of {np.mean(score < obvious):.0%} of them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
