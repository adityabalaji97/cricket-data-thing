"""
Batter v bowler for the Compare page: every ball between two players, with pictures and context.

* the head-to-head numbers, Impact, runs above par and wins added (T20; ODIs have no par);
* each player's usual against the other's type, so the head-to-head reads against something: the batter against
  that kind of bowling (pace or spin), the bowler against that hand of batter;
* where the bowler pitched it to him (line and length), where he scored off him (each shot's spot, and wagon zones), where
  he was caught, the shots he plays to him against what each is used to, how he got out, and year by year.
Thirteen small grouped queries, each filtered to one or two players: about half a second together on production (timed
from a dyno, 5 Nov 2026), so it builds inside the request and is cached for the day. (From a laptop the same build takes
~50 s of network round trips to the database: not a guide to production.)
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from services.player_verdict import _num, _query
from services.query_cache import cached_run
from services.shot_families import FAMILIES
from services.tracking_guard import MIN_GROUP_BALLS, floor_groups

MATCHUP_VERSION = "m4"  # m4: where each scoring shot and catch went, the shots played; m3: line, length, zone and control only for 6 balls or more
START = date(1999, 1, 1)  # the first Tests; T20s and ODIs start later
KIND_WORDS = {"pace bowler": "pace", "spin bowler": "spin"}
HAND_WORDS = {"RHB": "right-handers", "LHB": "left-handers"}
HOW = {"lbw": "LBW", "leg before wicket": "LBW", "caught and bowled": "Caught and bowled", "hit wicket": "Hit wicket"}


def _false_shots(row: Dict[str, Any]) -> Optional[float]:
    c = _num(row.get("control_percentage"))
    return None if c is None else round(100 - c, 1)


def _line(row: Dict[str, Any]) -> Dict[str, Any]:
    balls = row.get("balls") or 0
    runs = row.get("runs") or 0
    return {
        "balls": balls, "runs": runs, "wickets": row.get("wickets") or 0, "innings": row.get("innings_count"),
        "strike_rate": _num(row.get("strike_rate")), "economy": round(runs * 6 / balls, 2) if balls else None,
        "average": round(runs / row["wickets"], 1) if row.get("wickets") else None,
        "dot_percentage": _num(row.get("dot_percentage")), "boundary_percentage": _num(row.get("boundary_percentage")),
        "false_shot_percentage": _false_shots(row) if balls >= MIN_GROUP_BALLS else None, "balls_per_dismissal": _num(row.get("balls_per_dismissal")),
        "fours": row.get("fours"), "sixes": row.get("sixes"),
        "impact": _num(row.get("impact")), "raa": _num(row.get("raa")), "raa_per_100": _num(row.get("raa_per_100")),
        "waa": _num(row.get("waa")), "wpa": _num(row.get("wpa")), "dots": row.get("dots"),
    }


def _tagged(db, fmt: str, group_by: List[str], **pair) -> List[Dict[str, Any]]:
    """A split by a licensed tracking column: groups under MIN_GROUP_BALLS balls are left out, as in the query builder."""
    return floor_groups(_query(db, fmt, group_by=group_by, **pair), group_by, {})[0]


def _spots(rows: List[Dict[str, Any]]) -> List[List[int]]:
    """[x, y, runs] for each scoring shot with a position, on the feed's grid (services/fielding.py). Two shots that share
    a spot come back as one row: the fours and sixes are counted, the rest shared out."""
    out = []
    for r in rows:
        x, y, balls, runs = int(r.get("wagon_x") or 0), int(r.get("wagon_y") or 0), r.get("balls") or 0, r.get("runs") or 0
        if not (x or y) or not runs:
            continue
        sixes, fours = r.get("sixes") or 0, r.get("fours") or 0
        rest, left = max(1, balls - fours - sixes), runs - 6 * sixes - 4 * fours
        out += [[x, y, 6]] * sixes + [[x, y, 4]] * fours
        out += [[x, y, left // rest + (1 if i < left % rest else 0)] for i in range(rest)] if left > 0 else []
    return [p for p in out if p[2] > 0]


SHOTS_MIN = 30  # tagged balls between them before the mix of shots says anything
USUAL_MIN = 200


def _shot_mix(pair: List[Dict[str, Any]], bat: List[Dict[str, Any]], bowl: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Share of balls by kind of shot: to each other, the batter's usual, and what the bowler usually faces. A shot under
    MIN_GROUP_BALLS between them has no share, runs or wickets, only that it is `under`. more: +1 or -1 where the pair's share is clearly off
    that usual (more than two standard errors, the pair's own balls left out of it), else 0."""
    counts = [{r["shot_family"]: r.get("balls") or 0 for r in rows if r.get("shot_family")} for rows in (pair, bat, bowl)]
    totals = [sum(c.values()) for c in counts]
    got = {r["shot_family"]: r for r in pair if r.get("shot_family") and (r.get("balls") or 0) >= MIN_GROUP_BALLS}
    if totals[0] < SHOTS_MIN or min(totals[1] - totals[0], totals[2] - totals[0]) < USUAL_MIN:
        return None
    rows = []
    for shot in FAMILIES:
        n = [c.get(shot, 0) for c in counts]
        share = [100 * n[i] / totals[i] for i in range(3)]
        if min(n[1:]) < MIN_GROUP_BALLS or max(share[1:] + ([share[0]] if n[0] >= MIN_GROUP_BALLS else [])) < 5:
            continue
        more = []
        for i in (1, 2):
            rest = totals[i] - totals[0]
            p = min(0.999, max(0.001, (n[i] - n[0]) / rest))
            z = (n[0] / totals[0] - p) / (p * (1 - p) * (1 / totals[0] + 1 / rest)) ** 0.5
            more.append(0 if abs(z) < 2 else 1 if z > 0 else -1)
        its = got.get(shot)
        rows.append({"shot": shot, "share": round(share[0], 1) if its else None, "balls": n[0] if its else None,
                     "runs": (its.get("runs") or 0) if its else None, "wickets": (its.get("wickets") or 0) if its else None,
                     "batter": round(share[1], 1), "bowler": round(share[2], 1), "more": more})
    return {"rows": rows, "balls": totals[0], "under": round(100 * MIN_GROUP_BALLS / totals[0], 1)} if rows else None


def _biggest(rows: List[Dict[str, Any]], key: str) -> Optional[str]:
    rows = [r for r in rows if r.get(key)]
    return max(rows, key=lambda r: r.get("balls") or 0)[key] if rows else None


def build_matchup(db, batter: str, bowler: str, fmt: str = "T20") -> Dict[str, Any]:
    end = date.today()
    pair = dict(batters=[batter], bowlers=[bowler], start_date=START, end_date=end, metrics_perspective="batting")
    overall = _query(db, fmt, group_by=["batter", "bowler"], **pair)
    if not overall:
        return {"batter": batter, "bowler": bowler, "format": fmt, "balls": 0}
    me = max(overall, key=lambda r: r.get("balls") or 0)
    names = {"batter": me.get("batter") or batter, "bowler": me.get("bowler") or bowler}

    types = _query(db, fmt, group_by=["bowl_kind", "bat_hand"], **pair)
    kind, hand = _biggest(types, "bowl_kind"), _biggest(types, "bat_hand")

    cells = [{"line": r["line"], "length": r["length"], "balls": r.get("balls") or 0, "runs": r.get("runs") or 0,
              "wickets": r.get("wickets") or 0, "strike_rate": _num(r.get("strike_rate"))}
             for r in _tagged(db, fmt, ["line", "length"], **pair) if r.get("line") and r.get("length")]
    zones = [{"zone": int(r["wagon_zone"]), "runs": r.get("runs") or 0, "balls": r.get("balls") or 0,
              "strike_rate": _num(r.get("strike_rate")) or 0}
             for r in _tagged(db, fmt, ["wagon_zone"], **pair)
             if r.get("wagon_zone") is not None and 1 <= int(r["wagon_zone"]) <= 8]
    shots = _spots(_query(db, fmt, group_by=["wagon_x", "wagon_y"], **pair))
    caught = _query(db, fmt, group_by=["wagon_x", "wagon_y"], dismissal=["caught"], **pair)
    catches = [[int(r["wagon_x"]), int(r["wagon_y"])] for r in caught if r.get("wagon_x") or r.get("wagon_y")
               for _ in range(r.get("wickets") or 0)]
    how: Dict[str, int] = {}
    for r in _query(db, fmt, group_by=["dismissal"], **pair):
        if r.get("dismissal") and r.get("wickets"):
            name = HOW.get(r["dismissal"].lower(), r["dismissal"].capitalize())
            how[name] = how.get(name, 0) + r["wickets"]
    outs = [{"how": k, "count": v} for k, v in sorted(how.items(), key=lambda kv: -kv[1])]
    years = sorted(({"year": r["year"], "balls": r.get("balls") or 0, "runs": r.get("runs") or 0,
                     "wickets": r.get("wickets") or 0, "strike_rate": _num(r.get("strike_rate"))}
                    for r in _query(db, fmt, group_by=["year"], **pair) if r.get("year")), key=lambda r: r["year"])

    # Their usual, against the other's type, over the same years: what the head-to-head is read against.
    first, last = (years[0]["year"], years[-1]["year"]) if years else (START.year, end.year)
    span = dict(start_date=date(first, 1, 1), end_date=end)
    bat_usual = bowl_usual = None
    if kind:
        rows = _query(db, fmt, group_by=["batter"], batters=[batter], bowl_kind=[kind], metrics_perspective="batting", **span)
        if rows:
            bat_usual = {"against": KIND_WORDS.get(kind, kind), **_line(max(rows, key=lambda r: r.get("balls") or 0))}
    if hand:
        rows = _query(db, fmt, group_by=["bowler"], bowlers=[bowler], bat_hand=hand, metrics_perspective="batting", **span)
        if rows:
            # Runs, dots and false shots off his bowling; Impact and par are the batters' side, so they're left off.
            line = _line(max(rows, key=lambda r: r.get("balls") or 0))
            bowl_usual = {"against": HAND_WORDS.get(hand, hand),
                          **{k: v for k, v in line.items() if k not in ("impact", "raa", "raa_per_100", "waa", "wpa")}}

    mix = None
    if kind and hand:
        by_shot = dict(group_by=["shot_family"], metrics_perspective="batting", **span)
        mix = _shot_mix(_query(db, fmt, batters=[batter], bowlers=[bowler], **by_shot),
                        _query(db, fmt, batters=[batter], bowl_kind=[kind], **by_shot),
                        _query(db, fmt, bowlers=[bowler], bat_hand=hand, **by_shot))

    return {
        **names, "format": fmt, "hand": hand, "bowl_kind": kind, "since": first, "until": last,
        "balls": me.get("balls") or 0, "overall": _line(me), "batter_usual": bat_usual, "bowler_usual": bowl_usual,
        "cells": cells, "zones": zones, "shots": shots, "catches": catches, "shot_mix": mix,
        "dismissals": outs, "years": years, "version": MATCHUP_VERSION,
    }


def get_matchup(db, batter: str, bowler: str, fmt: str = "T20") -> Dict[str, Any]:
    key = {"kind": "matchup", "v": MATCHUP_VERSION, "batter": batter.strip().lower(), "bowler": bowler.strip().lower(),
           "fmt": fmt, "day": date.today()}
    return cached_run(db, key, lambda: build_matchup(db, batter, bowler, fmt))
