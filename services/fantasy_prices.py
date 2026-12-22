"""
Roles and prices for the fantasy game (FANTASY_PLAN.md F4). Pure functions: scripts/build_fantasy_prices.py feeds and stores
them, scripts/analysis/fantasy_price_test.py is the backtest behind the numbers here (docs/fantasy_prices.md).

Role: what he does in counted matches, starting from ESPN's label. Price: what he should be worth next year, ranked within
his role. Three things the 2024-26 data says, which the first draft of the formula didn't have:

  * Impact is slow to show skill. One match varies by 13.5 runs and players truly differ by about 2, so a record counts for
    half only after 42 matches (the draft: 15).
  * The same player's Impact depends on the league: 2.1 a match lower in the IPL, 2.9 higher in the Super Smash. Compared
    without that, a good IPL season prices below an ordinary Blast one.
  * Matches played carries over from year to year far better than Impact does, and captains and Classic both reward playing.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any, Dict, Iterable, List, Optional

#: Impact a match in each competition, against the same players elsewhere (2024-26).
LEAGUE = {"IPL": -2.1, "T20I": -0.7, "PSL": -0.7, "ILT20": -0.4, "SA20": -0.4, "BBL": -0.3, "MLC": 0.1, "LPL": 0.3, "CPL": 0.9,
          "T20 Blast": 1.9, "BPL": 2.5, "Super Smash": 2.9}
HALF_BELIEVED = 42            # matches before his own record counts for half
YEARS = (1.0, 0.5, 0.25)      # weight of the last 12 months, the 12 before, and the 12 before that
MATCHES = (0.61, 0.17, 0.83)  # next year's matches = 0.61 x last 12 months + 0.17 x the 12 before + 0.83
PER_MATCH = 2.0               # what turning up is worth, in Impact: captaincy, Classic, and a spot that isn't empty
CHEAPEST, DEAREST, CURVE = 5.0, 12.5, 3.2

ROLES = ("WK", "BAT", "AR", "BOWL")


def role_for(label: Optional[str], matches: int, faced: int, bowled: int, kept: int = 0, stumpings: int = 0) -> str:
    """WK, BAT, AR or BOWL. `label` is ESPN's position; the rest is his counted matches: balls faced and bowled, matches
    he kept wicket in."""
    label = (label or "").lower()
    n = max(matches, 1)
    bat, bowl = faced / n, bowled / n
    if kept / n >= 0.3 or ("wicketkeeper" in label and (matches < 5 or stumpings) and not bowled):
        return "WK"
    if matches < 5 and label not in ("", "unknown"):  # too little to overrule the label
        return "AR" if "allrounder" in label else "BOWL" if "bowler" in label else "BAT"
    if "bowler" in label and "allrounder" not in label:
        return "AR" if bat >= 9 and bowl >= 9 else "BOWL"
    if bowl >= 9 and bat >= 5:
        # A specialist who bats at eight faces a few balls too: all-rounders carry the label, or bat properly.
        return "AR" if "allrounder" in label or bat >= 9 else "BOWL"
    if bowl >= 9:
        return "BOWL"
    if bowl >= 5 and ("allrounder" in label or bat >= 9):
        return "AR"
    return "BAT" if bat >= bowl else "BOWL"


#: How each outside source names the four roles (ESPN's labels by the words in them, longest first).
OUTSIDE = {"wicketkeeper": "WK", "wicket-keeper": "WK", "wk-batter": "WK", "allrounder": "AR", "all-rounder": "AR", "bowler": "BOWL",
           "batter": "BAT"}


def outside_role(label: Optional[str]) -> Optional[str]:
    label = (label or "").lower()
    return next((role for word, role in OUTSIDE.items() if word in label), None)


def settle(role: str, labels: Iterable[Optional[str]]) -> str:
    """The role to use, given what others call him (ESPN, the IPL auction lists, the IPL fantasy site). Two or more who
    agree, with nobody backing ours, win: that is how people know him (Phil Salt is a keeper to everyone, though he kept
    in 2 of 33). One label alone doesn't outvote what he does."""
    said = [r for r in map(outside_role, labels) if r]
    return said[0] if len(said) >= 2 and len(set(said)) == 1 else role


def expected(rows: Iterable[Dict[str, Any]], on: date) -> Dict[int, Dict[str, float]]:
    """{pid: {matches, impact, value}} for the year after `on`. `rows` are player-matches before it: pid, date,
    competition, impact."""
    got = defaultdict(lambda: {"m": [0, 0, 0], "sum": 0.0, "n": 0.0, "mix": 0.0})
    for r in rows:
        ago = (on - r["date"]).days // 365
        if not 0 <= ago < 3 or r["impact"] is None:
            continue
        g, level = got[r["pid"]], LEAGUE[r["competition"]]
        g["m"][ago] += 1
        g["sum"] += YEARS[ago] * (float(r["impact"]) - level)
        g["n"] += YEARS[ago]
        g["mix"] += YEARS[ago] * level
    out = {}
    for pid, g in got.items():
        matches = MATCHES[0] * g["m"][0] + MATCHES[1] * g["m"][1] + MATCHES[2] if g["m"][0] + g["m"][1] else 0.0
        rate = g["sum"] / (g["n"] + HALF_BELIEVED) + g["mix"] / g["n"]
        out[pid] = {"matches": round(matches, 1), "rate": round(rate, 2), "impact": round(matches * rate, 1),
                    "value": matches * (rate + PER_MATCH)}
    return out


def prices(values: Dict[int, float], roles: Dict[int, str]) -> Dict[int, float]:
    """{pid: price} to the nearest half credit, by rank of value within each role."""
    by_role: Dict[str, List[int]] = defaultdict(list)
    for pid in values:
        by_role[roles[pid]].append(pid)
    out = {}
    for pids in by_role.values():
        pids.sort(key=lambda p: (values[p], -p))
        for i, pid in enumerate(pids):
            share = i / (len(pids) - 1) if len(pids) > 1 else 1.0
            out[pid] = int((CHEAPEST + (DEAREST - CHEAPEST) * share ** CURVE) * 2 + 0.5) / 2
    return out
