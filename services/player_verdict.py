"""The data behind a player profile's first screen (VERDICT_SCREEN_PLAN.md, chunk V2).

One call returns both roles, built for a phone screenshot that answers "is the hype fair?":
season rows (wins added by season), phase rows, peer strips (the player's rank among comparable
players, with the peer distribution as quantiles), and the last 8 matches with runs above par.

Everything runs through run_deliveries_query, so each piece sits in the query result cache
(keyed by data_version). Peer pools are shared by every player in the same format, scope and
window, so the first profile after a data load warms them for all the others. The assembled
summary is cached the same way.

Decisions (VERDICT_SCREEN_PLAN.md):
* D1 peers: "strong" = major leagues + T20Is between top-12 sides (T20); ODIs between top-12
  sides. Against every side the ODI pool fills with associates (the cheapest ODI bowlers since
  2023 are from Namibia, Oman, Nepal and the USA).
* D2 the season metric is wins added (WPA); bowling Impact is too noisy to rank bowlers on.
* D3 form is the last 8 games in the format, whatever the scope, so the chips stay current.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from services.query_builder_v2 import run_deliveries_query
from services.query_cache import cached_run

# Peer pools carry their own version, so a change to the summary's wording doesn't throw away the pools (career pools
# take minutes to build and are only built nightly).
POOL_VERSION = "v5"
SUMMARY_VERSION = "v9"  # v2: dynamic peer floors, identity, verdict line; v3: floors per season, 2+ seasons;
# v4: all-rounders must qualify in both roles, the verdict claims from the main role; v5: identity from indexed lookups; v6: finer verdict ranks

STRONG_T20_LEAGUES = [
    "IPL", "BBL", "PSL", "CPL", "SA20", "T20 Blast", "ILT20", "MLC", "BPL", "LPL", "Super Smash",
]
TOP_TEAMS = 12

# Years of data the first screen covers when no dates are given (from 1 January).
DEFAULT_YEARS = {"T20": 2, "ODI": 3, "TEST": 4}
# The peer pool's floor follows each season (services/qualification.py): 40% of the median balls of that season's
# regulars, never below 120, cleared in at least two seasons of the window. Players under PREFILTER_BALLS in a season
# can't move that median much and would make the pool query too big, so they're dropped first.
PREFILTER_BALLS = 30
# A role counts from this many balls in the window.
ROLE_MIN_BALLS = 60
# The second role makes the player an all-rounder when he does it in this share of the innings he
# plays his main role in, with at least SECOND_ROLE_MIN_BALLS. Balls alone misjudge it: Jansen faced
# a quarter of the balls he bowled, but batted in 60% as many innings.
SECOND_ROLE_SHARE = 0.4
SECOND_ROLE_MIN_BALLS = 120
FORM_GAMES = 8
FORM_LOOKBACK_DAYS = 548
QUANTILES = 50

# (key, label, lower_is_better)
STRIPS = {
    "T20": {
        "bowl": [("wpa", "Wins added", False), ("dot_percentage", "Dot balls %", False),
                 ("economy", "Economy", True), ("balls_per_dismissal", "Balls per wicket", True)],
        "bat": [("wpa", "Wins added", False), ("strike_rate", "Strike rate", False),
                ("average", "Average", False)],
    },
    "ODI": {
        "bowl": [("balls_per_dismissal", "Balls per wicket", True), ("dot_percentage", "Dot balls %", False),
                 ("economy", "Economy", True)],
        "bat": [("strike_rate", "Strike rate", False), ("average", "Average", False)],
    },
    # The first of a Test role's measures is the one the verdict leads with (verdict_line).
    "TEST": {
        "bowl": [("average", "Average", True), ("balls_per_dismissal", "Balls per wicket", True), ("economy", "Economy", True)],
        "bat": [("average", "Average", False), ("balls_per_dismissal", "Balls per dismissal", False), ("strike_rate", "Strike rate", False)],
    },
}

ROW_FIELDS = [
    "balls", "runs", "wickets", "innings_count", "strike_rate", "average", "balls_per_dismissal",
    "dot_percentage", "economy", "wpa", "impact_per_innings", "raa", "raa_per_100",
]

ROLES = {
    "bowl": {"group": "bowler", "filter": "bowlers", "perspective": "bowling", "opponent": "batting_team", "own": "bowling_team"},
    "bat": {"group": "batter", "filter": "batters", "perspective": "batting", "opponent": "bowling_team", "own": "batting_team"},
}


# "Career": everything since 2015, when Impact, win probability and ball tracking start (VERDICT_SCREEN_PLAN.md V10).
CAREER_START = date(2015, 1, 1)
TEST_CAREER_START = date(1999, 1, 1)  # the Tests we hold: average and balls per wicket need no tracking
PERIODS = ("recent", "career")


def default_window(fmt: str, today: Optional[date] = None, period: str = "recent") -> tuple[date, date]:
    today = today or date.today()
    if period == "career":
        return (TEST_CAREER_START if fmt == "TEST" else CAREER_START), today
    return date(today.year - DEFAULT_YEARS[fmt], 1, 1), today


class PoolsCold(RuntimeError):
    """A career peer pool isn't built yet. They're built nightly (scripts/warm_verdict.py): over eleven seasons a cold
    build can outrun Heroku's 30-second request limit, so a profile request never builds one."""


def scope_params(fmt: str, scope: str) -> Dict[str, Any]:
    """Competition filters for the peer pool and the player's own numbers."""
    if fmt == "T20":
        if scope == "strong":
            return {"leagues": STRONG_T20_LEAGUES, "include_international": True, "top_teams": TOP_TEAMS}
        # Every men's T20: no leagues and include_international off (True with no leagues would be
        # internationals only).
        return {"leagues": [], "include_international": False}
    if scope == "strong":
        return {"include_international": True, "top_teams": TOP_TEAMS}
    return {"include_international": True}


def scope_label(fmt: str, scope: str) -> str:
    if fmt == "TEST":
        return "All Tests"
    if scope != "strong":
        return "All T20s" if fmt == "T20" else "All ODIs"
    if fmt == "T20":
        return "Major leagues + T20Is between top-12 sides"
    return "ODIs between top-12 sides"


def _num(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _with_economy(row: Dict[str, Any]) -> Dict[str, Any]:
    balls, runs = _num(row.get("balls")), _num(row.get("runs"))
    if "economy" not in row or row.get("economy") is None:
        row["economy"] = round(runs * 6 / balls, 2) if balls and runs is not None else None
    return row


def _slim(row: Dict[str, Any], extra: List[str]) -> Dict[str, Any]:
    _with_economy(row)
    out = {k: row.get(k) for k in extra}
    for k in ROW_FIELDS:
        v = row.get(k)
        out[k] = round(v, 3) if isinstance(v, float) else v
    return out


def quantiles(values: List[float], n: int = QUANTILES) -> List[float]:
    """n+1 evenly spaced quantiles of the sorted values (nearest rank), for drawing the peer strip."""
    vals = sorted(values)
    if not vals:
        return []
    if len(vals) == 1:
        return [vals[0]]
    return [vals[round(i * (len(vals) - 1) / n)] for i in range(n + 1)]


def rank_among(values: List[float], value: float, lower_is_better: bool) -> int:
    """1 = best. Ties share the better rank."""
    better = sum(1 for v in values if (v < value if lower_is_better else v > value))
    return better + 1


def classify_roles(overall: Dict[str, Dict[str, Any]]) -> tuple[Optional[str], bool]:
    """(main role, all-rounder?) from each role's overall row: the main role is the one with more
    innings; the player is an all-rounder when the other role clears SECOND_ROLE_SHARE of those
    innings and SECOND_ROLE_MIN_BALLS."""
    if not overall:
        return None, False
    innings = {role: (row.get("innings_count") or 0) for role, row in overall.items()}
    primary = max(innings, key=lambda role: (innings[role], (overall[role].get("balls") or 0)))
    other = next((role for role in overall if role != primary), None)
    if other is None:
        return primary, False
    allrounder = (
        innings[other] >= SECOND_ROLE_SHARE * innings[primary]
        and (overall[other].get("balls") or 0) >= SECOND_ROLE_MIN_BALLS
    )
    return primary, allrounder


def _query(db, fmt: str, **params) -> List[Dict[str, Any]]:
    result = run_deliveries_query(db, fmt=fmt, limit=10000, **params)
    rows = list((result or {}).get("data") or [])
    if fmt == "TEST":  # the bowling average, which bowling rows leave out
        for row in rows:
            if row.get("average") is None and row.get("wickets"):
                row["average"] = round((row.get("runs") or 0) / row["wickets"], 2)
    return rows


def _peer_pool(db, fmt: str, role: str, window: Dict[str, Any], scope: Dict[str, Any],
               build: bool = True) -> Dict[str, Any]:
    """The role's qualified players in the window, trimmed to the strip metrics, with the floor that qualified
    them. Cached on its own: every player in the same format, scope and window shares it."""
    from services.qualification import qualifying_players

    r = ROLES[role]
    keys = [k for k, _, _ in STRIPS[fmt][role]]

    def run() -> Dict[str, Any]:
        base = dict(metrics_perspective=r["perspective"], min_balls=PREFILTER_BALLS, **window, **scope)
        seasons = _query(db, fmt, group_by=[r["group"], "year"], **base)
        q = qualifying_players(seasons, r["group"])
        rows = [_with_economy(row) for row in _query(db, fmt, group_by=[r["group"]], **base)]
        keep = [{"name": row.get(r["group"]), **{k: _num(row.get(k)) for k in keys}}
                for row in rows if row.get(r["group"]) in q["players"]]
        low, high = min(q["floors"].values(), default=0), max(q["floors"].values(), default=0)
        floor_text = f"{low}+" if low == high else f"{low}–{high}+"
        label = (f"{floor_text} balls in {q['seasons_needed']}+ seasons" if q["seasons_needed"] > 1
                 else f"{floor_text} balls")
        return {"min_balls": low, "floors": q["floors"], "seasons_needed": q["seasons_needed"],
                "floor_label": label, "players": keep}

    key = {"kind": "verdict_peer_pool", "v": POOL_VERSION, "fmt": fmt, "role": role, **window, **scope}
    if not build:
        from services.query_cache import cached_get
        hit = cached_get(db, key)
        if hit is None:
            raise PoolsCold(f"{fmt} {role} pool for {window} not built yet")
        return hit
    return cached_run(db, key, run)


def _peer_strips(db, fmt: str, role: str, window: Dict[str, Any], scope: Dict[str, Any],
                 me: Dict[str, Any], build: bool = True) -> Dict[str, Any]:
    r = ROLES[role]
    pool = _peer_pool(db, fmt, role, window, scope, build)
    peers = pool["players"]
    name = me.get(r["group"])
    qualified = any(p["name"] == name for p in peers)
    strips = []
    for key, label, lower in STRIPS[fmt][role]:
        value = _num(me.get(key))
        values = [p[key] for p in peers if p.get(key) is not None]
        if value is None or not values:
            continue
        others = values if qualified else values + [value]
        strips.append({
            "key": key,
            "label": label,
            "lower_is_better": lower,
            "value": round(value, 3),
            "rank": rank_among(others, value, lower),
            "n": len(others),
            "median": quantiles(values, 2)[1] if len(values) > 1 else values[0],
            "quantiles": [round(v, 3) for v in quantiles(values)],
        })
    return {"qualified": qualified, "min_balls": pool["min_balls"], "floors": pool["floors"],
            "seasons_needed": pool["seasons_needed"], "floor_label": pool["floor_label"],
            "pool": len(peers), "metrics": strips}


def _role_block(db, fmt: str, role: str, player: str, window: Dict[str, Any],
                scope: Dict[str, Any], build_pools: bool = True) -> Optional[Dict[str, Any]]:
    r = ROLES[role]
    base = {r["filter"]: [player], "metrics_perspective": r["perspective"], **window, **scope}
    overall_rows = _query(db, fmt, group_by=[r["group"]], **base)
    if not overall_rows:
        return None
    me = _with_economy(max(overall_rows, key=lambda row: row.get("balls") or 0))
    if (me.get("balls") or 0) < ROLE_MIN_BALLS:
        return None
    years = sorted(_query(db, fmt, group_by=["year"], **base), key=lambda row: row.get("year") or 0)
    phases = _query(db, fmt, group_by=["phase"], **base)
    peers = _peer_strips(db, fmt, role, window, scope, me, build_pools)
    pool_names = [p["name"] for p in _peer_pool(db, fmt, role, window, scope, build_pools)["players"]]
    split_pool = _split_pool(db, fmt, role, window, scope, pool_names, build_pools)
    return {
        "name": me.get(r["group"]),
        "standouts": standouts(split_pool, role, me.get(r["group"]), fmt) if peers["qualified"] else [],
        "overall": _slim(me, []),
        "seasons": [_slim(row, ["year"]) for row in years],
        "phases": [_slim(row, ["phase"]) for row in phases],
        "peers": peers,
    }


def _form(db, fmt: str, player: str, end: date, since: Optional[date] = None) -> Dict[str, Any]:
    """Last FORM_GAMES matches in the format, bat and ball joined, whatever the scope (D3)."""
    # Career: his last games whenever they were (a retired player's last 18 months are empty).
    window = {"start_date": since or end - timedelta(days=FORM_LOOKBACK_DAYS), "end_date": end}
    every = scope_params(fmt, "all")
    games: Dict[str, Dict[str, Any]] = {}
    for role in ("bowl", "bat"):
        r = ROLES[role]
        rows = _query(
            db, fmt, group_by=["match_id", "match_date", "competition", "batting_team", "bowling_team"],
            **{r["filter"]: [player]}, metrics_perspective=r["perspective"], **window, **every,
        )
        for row in rows:
            game = games.setdefault(str(row.get("match_id")), {
                "match_id": row.get("match_id"),
                "date": str(row.get("match_date")),
                "competition": row.get("competition"),
                "team": row.get(r["own"]),
                "opponent": row.get(r["opponent"]),
            })
            game[role] = {
                "balls": row.get("balls"), "runs": row.get("runs"), "wickets": row.get("wickets"),
                "raa": row.get("raa"), "wpa": row.get("wpa"),
            }
    recent = sorted(games.values(), key=lambda g: g["date"])[-FORM_GAMES:]
    for game in recent:
        raas = [game[k]["raa"] for k in ("bowl", "bat") if k in game and game[k]["raa"] is not None]
        game["raa"] = round(sum(raas), 2) if raas else None
    return {"games": recent, "team": recent[-1]["team"] if recent else None}


STYLE_WORDS = {
    "RF": "right-arm fast", "RFM": "right-arm fast-medium", "RMF": "right-arm medium-fast", "RM": "right-arm medium",
    "LF": "left-arm fast", "LFM": "left-arm fast-medium", "LMF": "left-arm medium-fast", "LM": "left-arm medium",
    "OB": "off-spin", "LB": "leg-spin", "LBG": "leg-spin", "SLA": "left-arm orthodox", "LWS": "left-arm wrist spin",
}
METRIC_WORDS = {"wpa": "wins added", "dot_percentage": "dot balls", "economy": "economy",
                "balls_per_dismissal": "balls per wicket", "strike_rate": "strike rate", "average": "average"}


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _signed(v: float) -> str:
    if round(v, 1) == 0:
        return "0.0"  # no sign on a value that rounds to zero ("−0.0")
    return f"{v:+.1f}".replace("-", "\u2212")


def _identity(db, fmt: str, player: str, name: str, roles: Dict[str, Any], window: Dict[str, Any]) -> Dict[str, Any]:
    """National side (else main team), bowling style, batting hand and usual batting position, from indexed lookups
    on the player's own rows. (Query-builder scans over the whole window, three per summary, were part of what stalled
    the site on 29 Oct 2026 when several cold summaries built at once.)"""
    from sqlalchemy import text
    from services.player_aliases import get_player_names

    out: Dict[str, Any] = {"side": None, "bowling_style": None, "bat_hand": None, "batting_position": None}
    try:
        names = list({*(get_player_names(player, db).get("all_names") or []), player, name})
        out["side"] = db.execute(text(
            "SELECT main_side FROM player_identity WHERE name = :n ORDER BY balls DESC LIMIT 1"), {"n": name}).scalar()
        start = str(window.get("start_date") or "2000-01-01")
        mode = lambda sql: db.execute(text(sql), {"names": names, "fmt": fmt, "start": start}).scalar()  # noqa: E731
        if "bowl" in roles:
            style = mode("""SELECT bowl_style FROM (SELECT bowl_style FROM delivery_details
                            WHERE bowl = ANY(:names) AND format = :fmt AND bowl_style IS NOT NULL
                            AND match_date >= :start ORDER BY match_date DESC LIMIT 2000) x
                            GROUP BY 1 ORDER BY count(*) DESC LIMIT 1""")
            out["bowling_style"] = STYLE_WORDS.get(style, style) if style else None
        if "bat" in roles:
            out["bat_hand"] = mode("""SELECT bat_hand FROM (SELECT bat_hand FROM delivery_details
                                      WHERE bat = ANY(:names) AND format = :fmt AND bat_hand IS NOT NULL
                                      AND match_date >= :start ORDER BY match_date DESC LIMIT 2000) x
                                      GROUP BY 1 ORDER BY count(*) DESC LIMIT 1""")
            out["batting_position"] = mode("""SELECT batting_position FROM batting_stats
                                              WHERE striker = ANY(:names) AND format = :fmt AND batting_position IS NOT NULL
                                              AND match_id IN (SELECT id FROM matches WHERE date >= CAST(:start AS date))
                                              GROUP BY 1 ORDER BY count(*) DESC LIMIT 1""")
    except Exception:
        db.rollback()
    return out


# The verdict's precision (the user, 30 Oct 2026: 6th of 331 read "Top 10%", which undersold a top-2% bowler). The top
# ten get their exact rank; beyond that the nearest of these steps.
# ---- standouts: where a player ranks highest on informative splits (by phase, v pace/spin, v left/right-handers) ----
# Only stable, skill-like measures (strike rate and boundary % for batters; economy, dot % and false shots forced for
# bowlers; balls per wicket only on big samples): wins added and Impact barely repeat from one half of a season to
# the other (3 Nov 2026 test), so they describe value, not skill, and stay in the headline only.
SPLIT_VERSION = "s2"
SPLIT_DIMS = {"bat": ["phase", "bowl_kind"], "bowl": ["phase", "bat_hand"]}
SPLIT_WORDS = {"powerplay": "in the powerplay", "middle": "in the middle overs", "death": "at the death",
               "pace bowler": "against pace", "spin bowler": "against spin",
               "RHB": "to right-handers", "LHB": "to left-handers",
               "new_ball": "with the new ball", "old_ball": "with the old ball", "second_new_ball": "with the second new ball"}
# (key, words, lower_is_better, min balls in the split, format)
SPLIT_METRICS = {
    "bat": [("strike_rate", "strike rate", False, 120, "int"), ("boundary_percentage", "boundary %", False, 120, "pct")],
    "bowl": [("economy", "economy", True, 120, "dec1"), ("dot_percentage", "dot %", False, 120, "pct"),
             ("false_shot_percentage", "false shots forced", False, 120, "pct"),
             ("balls_per_dismissal", "balls per wicket", True, 300, "int")],
}
# Tests: the average, on enough balls for it to hold still.
TEST_SPLIT_METRICS = {"bat": [("average", "average", False, 500, "int")],
                      "bowl": [("average", "average", True, 600, "int"), ("balls_per_dismissal", "balls per wicket", True, 600, "int")]}
STANDOUT_TOP = 0.10   # a split counts only in the top 10% of its pool
STANDOUT_MIN_POOL = 20
STANDOUTS_MAX = 2


def _split_rows(row: Dict[str, Any]) -> Dict[str, Any]:
    out = {"balls": _num(row.get("balls")) or 0}
    for key in ("strike_rate", "boundary_percentage", "dot_percentage", "balls_per_dismissal"):
        out[key] = _num(row.get(key))
    runs, balls = _num(row.get("runs")), _num(row.get("balls"))
    out["economy"] = 6 * runs / balls if runs is not None and balls else None
    out["average"] = _num(row.get("average"))
    ctl, cov = _num(row.get("control_percentage")), _num(row.get("control_coverage_pct"))
    out["false_shot_percentage"] = 100 - ctl if ctl is not None and (cov or 0) >= 80 else None
    return out


def _split_pool(db, fmt: str, role: str, window: Dict[str, Any], scope: Dict[str, Any], players: List[str],
                build: bool = True) -> Optional[Dict[str, Any]]:
    """Every qualified player's rows by phase and by the second split (pace/spin, or right/left-handed batters).
    Cached on its own key; None when it isn't built yet and building isn't allowed (the line then has no standouts)."""
    if fmt not in ("T20", "TEST"):
        return None
    r = ROLES[role]
    key = {"kind": "verdict_split_pool", "v": SPLIT_VERSION, "fmt": fmt, "role": role, **window, **scope}

    def run() -> Dict[str, Any]:
        keep = set(players)
        out: Dict[str, Dict[str, Dict[str, Any]]] = {}
        base = dict(metrics_perspective=r["perspective"], min_balls=PREFILTER_BALLS, **window, **scope)
        for dim in SPLIT_DIMS[role]:
            for row in _query(db, fmt, group_by=[r["group"], dim], **base):
                name, value = row.get(r["group"]), row.get(dim)
                if name in keep and value in SPLIT_WORDS:
                    out.setdefault(f"{dim}:{value}", {})[name] = _split_rows(row)
        return {"splits": out}

    if not build:
        from services.query_cache import cached_get
        return cached_get(db, key)
    return cached_run(db, key, run)


def standouts(pool: Optional[Dict[str, Any]], role: str, name: str, fmt: str = "T20") -> List[Dict[str, Any]]:
    """The player's best splits: top 10% of a pool of 20+, ranked by how high he sits, at most one per split."""
    if not pool:
        return []
    found = []
    for split, rows in pool["splits"].items():
        me = rows.get(name)
        if not me:
            continue
        for key, words, lower, min_balls, fmt_ in (TEST_SPLIT_METRICS if fmt == "TEST" else SPLIT_METRICS)[role]:
            value = me.get(key)
            if value is None or me["balls"] < min_balls:
                continue
            values = [row[key] for row in rows.values() if row.get(key) is not None and row["balls"] >= min_balls]
            if len(values) < STANDOUT_MIN_POOL:
                continue
            rank = rank_among(values, value, lower)
            share = rank / len(values)
            if share <= STANDOUT_TOP:
                found.append({"split": split, "where": SPLIT_WORDS[split.split(":", 1)[1]], "key": key, "words": words,
                              "value": round(value, 2), "format": fmt_, "rank": rank, "n": len(values),
                              "share": round(share, 4)})
    best: Dict[str, Dict[str, Any]] = {}
    for f in sorted(found, key=lambda f: (f["share"], f["rank"])):
        best.setdefault(f["split"], f)
    return sorted(best.values(), key=lambda f: (f["share"], f["rank"]))[:STANDOUTS_MAX]


def _standout_text(f: Dict[str, Any]) -> str:
    value = (f"{f['value']:.0f}" if f["format"] == "int" else f"{f['value']:.0f}%" if f["format"] == "pct"
             else f"{f['value']:.1f}")
    step = next((x for x in TOP_STEPS if 100 * f["share"] <= x), None)
    rank = (f"best of {f['n']}" if f["rank"] == 1 else f"{_ordinal(f['rank'])} of {f['n']}" if f["rank"] <= EXACT_RANKS
            else f"top {step}%")
    return f"{f['words']} {f['where']} ({value}, {rank})"


EXACT_RANKS = 10
TOP_STEPS = (1, 2, 3, 5, 10, 15, 20, 25, 30, 40, 50)


def verdict_line(summary: Dict[str, Any], with_standouts: bool = True) -> Optional[str]:
    """One or two plain sentences from the ranks and the seasons (VERDICT_SCREEN_PLAN.md D4, first version).

    The claim is the player's best rank among his peers (a rank in the top 3, else the top 10% or 25%, else the
    rank itself). The second sentence is a swing of at least one win added between his last two seasons in his
    main role (T20 only, where wins added exist)."""
    roles = summary.get("roles") or {}
    cands = []
    # The claim comes from the main role (a part-timer's few lucky wickets made Rachin Ravindra "1st for balls per
    # wicket"); an all-rounder's other role counts too.
    primary = summary.get("primary_role")
    for role, block in roles.items():
        if not block["peers"]["qualified"] or (role != primary and not summary.get("allrounder")):
            continue
        # A Test verdict is the average: "12th of 60 for strike rate" isn't what makes a Test batter.
        for m in block["peers"]["metrics"][:1 if summary.get("format") == "TEST" else None]:
            cands.append((m["rank"] / m["n"], m["rank"], role, m))
    if not cands:
        return None
    share, rank, role, m = min(cands, key=lambda c: (c[0], c[1]))
    words = METRIC_WORDS.get(m["key"], m["label"].lower())
    step = next((x for x in TOP_STEPS if 100 * share <= x), None)
    if rank == 1:
        claim = f"Best of {m['n']} for {words}"
    elif rank <= EXACT_RANKS:
        claim = f"{_ordinal(rank)} of {m['n']} for {words}"
    elif step:
        claim = f"Top {step}% for {words}"
    else:
        claim = f"{_ordinal(rank)} of {m['n']} for {words}"
    if summary.get("allrounder"):
        claim += " with the ball" if role == "bowl" else " with the bat"
    claim += "."  # the window and scope sit on the chip beside it
    picks = []
    for r_ in ([primary] + ([r for r in roles if r != primary] if summary.get("allrounder") else [])):
        block = roles.get(r_) or {}
        if block.get("peers", {}).get("qualified"):
            # An all-rounder gets one from each role, a specialist up to two from his own.
            picks += (block.get("standouts") or [])[: 1 if summary.get("allrounder") else STANDOUTS_MAX]
    if picks and with_standouts:
        claim += " Stands out for " + " and ".join(_standout_text(f) for f in picks) + "."
    seasons = [r for r in (roles.get(primary) or {}).get("seasons", []) if r.get("wpa") is not None]
    if summary.get("has_wins_added") and len(seasons) >= 2:
        a, b = seasons[-2], seasons[-1]
        if abs(b["wpa"] - a["wpa"]) >= 1.0:
            claim += f" {_signed(a['wpa'])} wins added in {a['year']}, {_signed(b['wpa'])} in {b['year']}."
    return claim


# The verdict as one stat per row (PROFILE_SIMPLIFY_PLAN.md: user, 3 Nov 2026): rank | short description, each
# fitting one line at phone width. Short words for the splits keep "Boundary %, middle overs · 30%" on one line.
SHORT_WHERE = {"in the powerplay": "powerplay", "in the middle overs": "middle overs", "at the death": "death",
               "against pace": "v pace", "against spin": "v spin", "to right-handers": "v right-handers",
               "to left-handers": "v left-handers",
               "with the new ball": "new ball", "with the old ball": "old ball", "with the second new ball": "second new ball"}
SHORT_WORDS = {"false shots forced": "false shots"}


def _rank_text(rank: int, n: int, share: float) -> str:
    if rank == 1:
        return "Best"
    if rank <= EXACT_RANKS:
        return f"{_ordinal(rank)} of {n}"
    step = next((x for x in TOP_STEPS if 100 * share <= x), None)
    return f"Top {step}%" if step else f"{_ordinal(rank)} of {n}"


def verdict_rows(summary: Dict[str, Any]) -> List[Dict[str, Any]]:
    """[{rank, what, lead}]: the headline rank first, then each standout."""
    head = verdict_line(summary, with_standouts=False)
    if not head:
        return []
    claim = head.split(".")[0]
    rank, _, what = claim.partition(" for ")
    what = what.replace(" with the bat", " (bat)").replace(" with the ball", " (ball)")
    rows = [{"rank": rank, "what": what[:1].upper() + what[1:], "lead": True}]
    roles = summary.get("roles") or {}
    primary = summary.get("primary_role")
    for r_ in ([primary] + ([r for r in roles if r != primary] if summary.get("allrounder") else [])):
        block = roles.get(r_) or {}
        if not block.get("peers", {}).get("qualified"):
            continue
        for f in (block.get("standouts") or [])[: 1 if summary.get("allrounder") else STANDOUTS_MAX]:
            value = (f"{f['value']:.0f}%" if f["format"] == "pct" else f"{f['value']:.1f}" if f["format"] == "dec1"
                     else f"{f['value']:.0f}")
            words = SHORT_WORDS.get(f["words"], f["words"])
            rows.append({"rank": _rank_text(f["rank"], f["n"], f["share"]), "lead": False,
                         "what": f"{words[:1].upper() + words[1:]}, {SHORT_WHERE.get(f['where'], f['where'])} · {value}"})
    return rows


def build_summary(db, player: str, fmt: str = "T20", scope: str = "strong",
                  start_date: Optional[date] = None, end_date: Optional[date] = None,
                  period: str = "recent", build_pools: bool = True) -> Dict[str, Any]:
    from database import format_tables

    with format_tables(db, fmt):  # Tests have tables of their own
        return _build_summary(db, player, fmt, scope, start_date, end_date, period, build_pools)


def _build_summary(db, player: str, fmt: str, scope: str, start_date: Optional[date], end_date: Optional[date],
                   period: str, build_pools: bool) -> Dict[str, Any]:
    default_start, default_end = default_window(fmt, period=period)
    start, end = start_date or default_start, end_date or default_end
    window = {"start_date": start, "end_date": end}
    params = scope_params(fmt, scope)

    roles = {role: _role_block(db, fmt, role, player, window, params, build_pools) for role in ("bowl", "bat")}
    roles = {k: v for k, v in roles.items() if v}
    primary, allrounder = classify_roles(
        {role: block["overall"] for role, block in roles.items()}
    )
    # The innings share alone made bowlers who bat at 9-10 all-rounders (Shaheen Afridi, Cummins, Harshit Rana in the
    # 50-player review): the second role must also be one he's a regular in, i.e. qualify for its own peer pool.
    other = next((r for r in roles if r != primary), None)
    if allrounder and other and not roles[other]["peers"]["qualified"]:
        allrounder = False

    name = next((block["name"] for block in roles.values() if block.get("name")), player)
    form = _form(db, fmt, player, end, start if period == "career" else None)
    summary = {
        "player": name,
        "format": fmt,
        "scope": scope,
        "scope_label": scope_label(fmt, scope),
        "window": {"start_date": start.isoformat(), "end_date": end.isoformat()},
        "primary_role": primary,
        "allrounder": allrounder,
        "latest_team": form["team"],
        "roles": roles,
        "form": form["games"],
        "has_wins_added": fmt == "T20",
        "period": period,
        "version": SUMMARY_VERSION,
    }
    summary["identity"] = _identity(db, fmt, player, name, roles, window) if roles else {}
    summary["verdict"] = verdict_line(summary)
    # Link previews draw the line large on a 1200x630 image: they take the headline without the standouts.
    summary["verdict_headline"] = verdict_line(summary, with_standouts=False)
    summary["verdict_rows"] = verdict_rows(summary)
    return summary


# Cold builds run one at a time per web process (two per dyno): each is a dozen heavy queries, and a few at once took
# both workers and the database pool, so every request on the site timed out for minutes (29 Oct 2026). A request that
# can't start within BUILD_WAIT_SECONDS is told the server is busy instead of queueing; the profile falls back to its
# plain header. Cached summaries never wait.
import threading  # noqa: E402

_BUILD_SLOT = threading.BoundedSemaphore(1)
BUILD_WAIT_SECONDS = 20


class SummaryBusy(RuntimeError):
    pass


def get_summary(db, player: str, fmt: str = "T20", scope: str = "strong",
                start_date: Optional[date] = None, end_date: Optional[date] = None,
                period: str = "recent", build_pools: Optional[bool] = None) -> Dict[str, Any]:
    """build_summary through the persistent result cache (fresh after every data load)."""
    from services.query_cache import cached_get

    key = {"kind": "player_verdict", "v": SUMMARY_VERSION, "player": player.strip().lower(),
           "fmt": fmt, "scope": scope, "start_date": start_date, "end_date": end_date, "period": period}
    if build_pools is None:  # career pools come from the nightly warm, never a profile request
        build_pools = period != "career"
    if end_date is None:
        # A default window ends today; key it by day so it rolls over.
        key["day"] = date.today()
    hit = cached_get(db, key)
    if hit is not None:
        return hit
    # Give the connection back before waiting: a request queued here held one "idle in transaction", and a handful of
    # those emptied the pool (the 29 Oct outage).
    db.rollback()
    if not _BUILD_SLOT.acquire(timeout=BUILD_WAIT_SECONDS):
        raise SummaryBusy("another player summary is being built")
    try:
        return cached_run(db, key, lambda: build_summary(db, player, fmt, scope, start_date, end_date, period, build_pools))
    finally:
        _BUILD_SLOT.release()
