"""The /auction page's data (AUCTION_PAGE_PLAN.md A0): the official IPL 2027 auction list, joined to each player's numbers.

The list itself is a committed CSV (data/auction_raw/ipl/2027/auction_list.csv: parsed from the IPL's PDF and matched to our
player ids by hand where names differ). Everything else is built from the database, so the page refreshes every night with the
delivery load: build() is cached in query_cache under data_version (the nightly load bumps it), and the workflow warms it
(scripts/build_auction_page.py --warm) so no visitor waits for a cold build.

Two batched queries for all ~220 matched players (batting, bowling: by competition and year since 2022), plus one read of
auction_lots. Never one query per player: production has two web workers.

Descriptive only: no value / steal labels, no predicted prices. Rates need MIN_BALLS; below it the page shows counts.
"""
import csv
import time
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
LIST_CSV = ROOT / "data/auction_raw/ipl/2027/auction_list.csv"
PURSES_CSV = ROOT / "data/auction_raw/ipl/2027/purses.csv"
AUCTION_DATE = "2026-12-16"
BUILD_VERSION = "2026-12-03b"  # bump when the JSON's shape or rules change (it is part of the cache key)

SINCE = 2024            # "T20s since 2024": the main window
SINCE_WIDE = 2022       # players with nothing since 2024 widen to this (the scope label says so)
SMAT_YEAR = 2026
SMAT = "Syed Mushtaq Ali Trophy"
MIN_BALLS = 60          # a rate (SR, economy, dot %) needs this many balls; below it, counts only
MIN_DISMISSALS = 3      # batting average
MIN_WICKETS = 8         # balls per wicket
DOT_TRAIT_BALLS = 240   # the one validated trait: a pacer with 40%+ dot balls
DOT_TRAIT_PCT = 40.0
RANK_MIN_BALLS = {"recent": 300, "smat": 120}  # Impact ranking: balls faced + bowled in the scope

# Indian state associations in the list -> the side's name in our data. Keralam is how the feed names Kerala from 2026.
ASSOC = {
    "ACA": "Andhra", "BCA": "Baroda", "BICA": "Bihar", "CAB": "Bengal", "CAM": "Mizoram", "CAP": "Puducherry",
    "CAU": "Uttarakhand", "CSCSCA": "Chhattisgarh", "DDCA": "Delhi", "GCA": "Goa", "GUCA": "Gujarat", "HCA": "Haryana",
    "HPCA": "Himachal Pradesh", "HYCA": "Hyderabad", "JKCA": "Jammu & Kashmir", "JSCA": "Jharkhand", "KCA": "Kerala",
    "KSCA": "Karnataka", "MACA": "Maharashtra", "MCA": "Mumbai", "MPCA": "Madhya Pradesh", "OCA": "Odisha",
    "PCA": "Punjab", "RCA": "Rajasthan", "RSPB": "Railways", "SCA": "Saurashtra", "TNCA": "Tamil Nadu",
    "UPCA": "Uttar Pradesh", "UTCA": "Chandigarh", "VCA": "Vidarbha", "JKSA": "Jammu & Kashmir",
}
SET_LABEL = {"BA": "Batters", "AL": "All-rounders", "WK": "Wicketkeepers", "FA": "Fast bowlers", "SP": "Spinners"}
ROLE = {"BATTER": "bat", "ALL-ROUNDER": "ar", "WICKETKEEPER": "wk", "BOWLER": "bowl"}


def read_list() -> List[Dict[str, str]]:
    with open(LIST_CSV, newline="") as f:
        return list(csv.DictReader(f))


def read_purses() -> List[Dict[str, Any]]:
    with open(PURSES_CSV, newline="") as f:
        return [{"team": r["team"], "purse_cr": float(r["purse_cr"]), "slots": int(r["slots"]),
                 "overseas_slots": int(r["overseas_slots"])} for r in csv.DictReader(f)]


def set_label(code: str) -> str:
    """'UFA2' -> 'Uncapped fast bowlers 2'."""
    uncapped = code.startswith("U")
    core = code[1:] if uncapped else code
    kind, n = core[:2], core[2:]
    label = SET_LABEL.get(kind, kind)
    return f"{'Uncapped ' + label.lower() if uncapped else 'Capped ' + label.lower()} {n}".strip()


def is_pace(style: str) -> bool:
    s = (style or "").lower()
    return "fast" in s or "medium" in s


def _sum(rows: List[Dict[str, Any]], keys=("balls", "runs", "wickets", "dots", "boundaries", "impact", "innings_count")):
    out = {k: 0.0 for k in keys}
    for r in rows:
        for k in keys:
            out[k] += r.get(k) or 0
    return out


def bat_line(rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not rows:
        return None
    t = _sum(rows)
    balls, runs, outs = int(t["balls"]), int(t["runs"]), int(t["wickets"])
    if not balls:
        return None
    line = {"inns": int(t["innings_count"]), "runs": runs, "balls": balls, "outs": outs, "impact": round(t["impact"], 1)}
    if balls >= MIN_BALLS:
        line.update(sr=round(100 * runs / balls, 1), dot_pct=round(100 * t["dots"] / balls, 1),
                    bnd_pct=round(100 * t["boundaries"] / balls, 1))
        if outs >= MIN_DISMISSALS:
            line["avg"] = round(runs / outs, 1)
    return line


def bowl_line(rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not rows:
        return None
    t = _sum(rows)
    balls, runs, wkts = int(t["balls"]), int(t["runs"]), int(t["wickets"])
    if not balls:
        return None
    line = {"inns": int(t["innings_count"]), "balls": balls, "runs": runs, "wkts": wkts, "impact": round(t["impact"], 1)}
    if balls >= MIN_BALLS:
        line.update(econ=round(6 * runs / balls, 2), dot_pct=round(100 * t["dots"] / balls, 1))
        if wkts >= MIN_WICKETS:
            line["bpw"] = round(balls / wkts, 1)
    return line


def by_comp(bat: List[Dict[str, Any]], bowl: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Per competition in the window, biggest first: balls faced, runs, balls bowled, wickets."""
    comps: Dict[str, Dict[str, Any]] = {}
    for r in bat:
        c = comps.setdefault(r["competition"], {"comp": r["competition"], "bat_balls": 0, "runs": 0, "bowl_balls": 0, "wkts": 0})
        c["bat_balls"] += int(r.get("balls") or 0)
        c["runs"] += int(r.get("runs") or 0)
    for r in bowl:
        c = comps.setdefault(r["competition"], {"comp": r["competition"], "bat_balls": 0, "runs": 0, "bowl_balls": 0, "wkts": 0})
        c["bowl_balls"] += int(r.get("balls") or 0)
        c["wkts"] += int(r.get("wickets") or 0)
    return sorted(comps.values(), key=lambda c: -(c["bat_balls"] + c["bowl_balls"]))


def scope_block(bat: List[Dict[str, Any]], bowl: List[Dict[str, Any]], label: str, role: str = "ar") -> Optional[Dict[str, Any]]:
    """One scope's lines. The ranking reads the role's own discipline: batters and keepers on their batting, bowlers on their
    bowling, all-rounders on both, so a batter's few overs don't decide where he ranks ("impact" / "balls" below)."""
    b, w = bat_line(bat), bowl_line(bowl)
    if not b and not w:
        return None
    parts = [b] if role in ("bat", "wk") else [w] if role == "bowl" else [b, w]
    balls = sum((x or {}).get("balls", 0) for x in parts)
    impact = round(sum((x or {}).get("impact", 0) for x in parts), 1)
    return {"label": label, "bat": b, "bowl": w, "balls": balls, "impact": impact,
            "on": "batting" if role in ("bat", "wk") else "bowling" if role == "bowl" else "bat and ball",
            "impact_per_100": round(100 * impact / balls, 1) if balls else None}


def player_entry(row: Dict[str, str], bat: List[Dict[str, Any]], bowl: List[Dict[str, Any]], lots: List[Dict[str, Any]]) -> Dict[str, Any]:
    """One list row: who he is (from the list), and his numbers in each scope the page shows."""
    overseas = row["country"] != "India"
    recent_bat = [r for r in bat if int(r["year"]) >= SINCE]
    recent_bowl = [r for r in bowl if int(r["year"]) >= SINCE]
    since = SINCE
    if not recent_bat and not recent_bowl:
        recent_bat, recent_bowl, since = bat, bowl, SINCE_WIDE
    smat_bat = [r for r in bat if r["competition"] == SMAT and int(r["year"]) == SMAT_YEAR]
    smat_bowl = [r for r in bowl if r["competition"] == SMAT and int(r["year"]) == SMAT_YEAR]
    role = ROLE.get(row["role"], "ar")
    recent = scope_block(recent_bat, recent_bowl, f"T20s since {since}", role)
    smat = scope_block(smat_bat, smat_bowl, f"SMAT {SMAT_YEAR}", role)
    if recent:
        recent["comps"] = by_comp(recent_bat, recent_bowl)
    pace = is_pace(row["bowl"])
    trait = None
    w = (recent or {}).get("bowl") or {}
    if pace and w.get("balls", 0) >= DOT_TRAIT_BALLS and w.get("dot_pct", 0) >= DOT_TRAIT_PCT:
        trait = "dot40"
    status = row["status"].lower()
    # Uncapped players lead with this season's SMAT (current form); everyone else with the bigger window.
    lead = "smat" if status == "uncapped" and smat else ("recent" if recent else None)
    return {
        "sr": int(row["sr"]), "set": row["set"], "name": row["name"], "db_name": row["db_name"] or None,
        "country": row["country"], "overseas": overseas, "assoc": row["assoc"] or None,
        "state": ASSOC.get(row["assoc"]) if row["assoc"] else None, "age": int(row["age"]),
        "role": ROLE.get(row["role"], row["role"].lower()), "bat_hand": row["bat"] or None, "bowl_style": row["bowl"] or None,
        "pace": pace, "status": status, "base_lakh": int(row["reserve_lakh"]), "ipl26": row["ipl2026"] or None,
        "has_data": bool(recent or smat), "lead": lead, "smat": smat, "recent": recent, "trait": trait, "lots": lots,
    }


def _variants(db, pids: List[int]) -> Dict[str, int]:
    """Every name each player's balls carry since SINCE_WIDE (the feed sometimes shortens one: "Aman Hakim Khan" is "Aman Khan" in
    SMAT 2026), name -> pid. A name two of our players share is dropped, so nobody gets another player's balls."""
    rows = db.execute(text(f"""
        SELECT p_bat, bat FROM delivery_details WHERE p_bat = ANY(:p) AND match_date >= '{SINCE_WIDE}-01-01' GROUP BY 1, 2
        UNION SELECT p_bowl, bowl FROM delivery_details WHERE p_bowl = ANY(:p) AND match_date >= '{SINCE_WIDE}-01-01' GROUP BY 1, 2"""),
                      {"p": pids}).fetchall()
    owners: Dict[str, set] = {}
    for pid, name in rows:
        if name:
            owners.setdefault(name, set()).add(int(pid))
    return {n: next(iter(o)) for n, o in owners.items() if len(o) == 1}


def _query(db, names: List[str], who: str) -> Dict[str, List[Dict[str, Any]]]:
    from services.query_builder_v2 import run_deliveries_query

    key = "batters" if who == "batter" else "bowlers"
    res = run_deliveries_query(db, **{key: names}, group_by=[who, "competition", "year"],
                               metrics_perspective="batting" if who == "batter" else "bowling", fmt="T20",
                               include_international=False, leagues=[], start_date=date(SINCE_WIDE, 1, 1),
                               end_date=date.today(), limit=10000)
    out: Dict[str, List[Dict[str, Any]]] = {}
    for r in res["data"]:
        if r.get(who):
            out.setdefault(r[who], []).append(r)
    return out


def _lots(db, pids: List[int]) -> Dict[int, List[Dict[str, Any]]]:
    from services.auctions import TEAMS

    rows = db.execute(text("""
        SELECT pid, year, status, team, base_lakh, price_lakh, bids FROM auction_lots
        WHERE tournament = 'ipl' AND pid = ANY(:p) ORDER BY year DESC"""), {"p": pids}).fetchall()
    out: Dict[int, List[Dict[str, Any]]] = {}
    for pid, y, s, t, b, p, n in rows:
        out.setdefault(int(pid), []).append({"year": y, "status": s, "team": t, "team_name": TEAMS.get(t or ""),
                                             "base_lakh": float(b) if b is not None else None,
                                             "price_lakh": float(p) if p is not None else None, "bids": n})
    return out


def impact_rank(players: List[Dict[str, Any]], scope: str) -> List[int]:
    """List serial numbers in Impact order for one scope ('recent' | 'smat'), players with RANK_MIN_BALLS only."""
    ok = [p for p in players if (p.get(scope) or {}).get("balls", 0) >= RANK_MIN_BALLS[scope]
          and (scope != "recent" or p["recent"]["label"].endswith(str(SINCE)))]
    if scope == "smat":  # one season: totals, as in the SMAT round-ups
        return [p["sr"] for p in sorted(ok, key=lambda p: -p[scope]["impact"])]
    # three seasons: per 100 balls, or the most-capped players win on volume alone
    return [p["sr"] for p in sorted(ok, key=lambda p: -p[scope]["impact"] / p[scope]["balls"])]


def build(db) -> Dict[str, Any]:
    rows = read_list()
    variants = _variants(db, [int(r["pid"]) for r in rows if r["pid"]])
    names = sorted({r["db_name"] for r in rows if r["db_name"]} | set(variants))
    bat = _query(db, names, "batter")
    bowl = _query(db, names, "bowler")
    pids = [int(r["pid"]) for r in rows if r["pid"]]
    lots = _lots(db, pids)
    last = dict(db.execute(text("SELECT pid, last_date FROM player_identity WHERE pid = ANY(:p)"), {"p": pids}).fetchall())

    def by_pid(found: Dict[str, List[Dict[str, Any]]], pid: int, db_name: str) -> List[Dict[str, Any]]:
        return [r for n, rs in found.items() if (variants.get(n) == pid or n == db_name) for r in rs]

    players = []
    for r in rows:
        pid = int(r["pid"]) if r["pid"] else None
        p = player_entry(r, by_pid(bat, pid, r["db_name"]) if pid else [], by_pid(bowl, pid, r["db_name"]) if pid else [],
                         lots.get(pid, []) if pid else [])
        p["last_played"] = str(last[pid])[:4] if pid and last.get(pid) else None
        players.append(p)
    sets, seen = [], set()
    for p in players:
        if p["set"] not in seen:
            seen.add(p["set"])
            sets.append({"code": p["set"], "label": set_label(p["set"]), "count": sum(q["set"] == p["set"] for q in players)})
    return {
        "build": BUILD_VERSION, "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "auction_date": AUCTION_DATE,
        "rules": {"min_balls": MIN_BALLS, "min_dismissals": MIN_DISMISSALS, "min_wickets": MIN_WICKETS,
                  "dot_trait": {"balls": DOT_TRAIT_BALLS, "pct": DOT_TRAIT_PCT}, "rank_min_balls": RANK_MIN_BALLS},
        "sets": sets, "players": players, "purses": read_purses(),
        "rank": {"recent": impact_rank(players, "recent"), "smat": impact_rank(players, "smat")},
    }


# ---- serving: cached per data_version, built in the background one page at a time (services/page_builds.py)


def get_page(db, wait: bool = False) -> Dict[str, Any]:
    """The page data for the current data version, or PageBuilding while a cold build runs (wait=True: the nightly warm job).
    data_version is in the key too, so the in-process copy page_builds keeps can't outlive a nightly load."""
    from services.page_builds import get_or_build
    from services.query_cache import data_version

    return get_or_build(db, {"kind": "auction_page", "build": BUILD_VERSION, "dv": data_version(db)}, build, wait=wait)
