"""
The Matchups page (GET /matchup-page): any batting side of a contest against any bowling side. A side is a player, a team, a
hand or a kind of bowling, in one format, and optionally one competition, host country, length of ball and first year.

One scan a frame, with GROUPING SETS, rather than a query a card:
  mine    the matchup itself, split every way the cards need;
  a, b    what each side is used to, the comparison the matchup is read against;
  pool    everyone (same hand, for one batter) facing that bowling: his place among the sixty who have faced most of it;
  ground  what everyone does off each square and into each area, which colours the pitch and the wheel.
Frames other than `mine` are shared by many matchups, so each is cached on its own.

Rules: balls exclude wides; runs are off the bat; wickets are the bowler's. Run-outs, at either end, are added when the bowling
is a whole side, and never against a bowler or a kind of bowling. Line, length, shot, area and control only for groups of
MIN_GROUP_BALLS balls or more (services/tracking_guard.py). T20s before 2015 have no tracking and sit in another table: only a
batter against a bowler reaches back to them, for totals, years and dismissals.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import text

from services.matchup import _shot_mix
from services.metrics.sql_defs import BOWLER_WICKET_TYPES, NON_DISMISSALS
from services.query_dimensions import COUNTRY
from services.shot_families import family_case_sql
from services.tracking_guard import MIN_GROUP_BALLS

VERSION = "p1"
TRACKED_FROM = 2015
FIRST_YEAR = {"T20": 2005, "ODI": 1992, "TEST": 1999}
TYPES: Dict[str, Tuple[str, Tuple[str, ...]]] = {  # key -> (kind, the feed's styles); the kinds themselves have no styles
    "pace": ("pace bowler", ()), "spin": ("spin bowler", ()),
    "rap": ("pace bowler", ("RF", "RFM", "RMF", "RM")), "lap": ("pace bowler", ("LF", "LFM", "LMF", "LM")),
    "off": ("spin bowler", ("OB",)), "leg": ("spin bowler", ("LB", "LBG")),
    "sla": ("spin bowler", ("SLA",)), "lws": ("spin bowler", ("LWS",)),
}
LENGTHS = ("SHORT", "SHORT_OF_A_GOOD_LENGTH", "GOOD_LENGTH", "FULL", "YORKER", "FULL_TOSS")
POOL, POOL_MIN = 60, 30
EVERYONE = ("all", "shot", "cell", "zone", "bat")
PAIR_MIN = {"T20": 18, "ODI": 30, "TEST": 30}
PRIOR_AVERAGE = {"ODI": 30.0, "TEST": 25.0}  # what a batter with few outs is pulled towards, by PRIOR_OUTS
PRIOR_OUTS = 10
SHOW = 7                 # the edge lists show this many each way
CELL_BASE = 60           # balls everyone needs on a square before it colours anything
LINES_MAX = 2500         # more boundaries than this say nothing as lines
HOW = {"lbw": "LBW", "leg before wicket": "LBW"}


@dataclass(frozen=True)
class Ask:
    fmt: str = "T20"
    bat: Optional[str] = None
    bat_team: Optional[str] = None
    bat_hand: Optional[str] = None
    bowl: Optional[str] = None
    bowl_team: Optional[str] = None
    bowl_type: Optional[str] = None
    league: Optional[str] = None
    country: Optional[str] = None
    length: Optional[str] = None
    since: Optional[int] = None      # None: every year for a batter against a bowler, else TRACKED_FROM
    squads: bool = False             # the two IPL sides' players today, for any side
    end: Optional[str] = None        # last day, for scripts/check_matchups.py: a check needs figures that stand still

    @property
    def pair(self) -> bool:
        return bool(self.bat and self.bowl)

    @property
    def first(self) -> int:
        if self.since:
            return max(self.since, FIRST_YEAR[self.fmt] if self.pair or self.fmt != "T20" else TRACKED_FROM)
        return FIRST_YEAR[self.fmt] if self.pair else TRACKED_FROM


@dataclass
class Where:
    """A WHERE clause being put together: SQL pieces and their parameters."""
    parts: List[str] = field(default_factory=list)
    params: Dict[str, Any] = field(default_factory=dict)

    def add(self, sql: str, **params) -> "Where":
        return Where([*self.parts, sql], {**self.params, **params})

    @property
    def sql(self) -> str:
        return " AND ".join(self.parts)


def _r(v: Any, dp: int = 1) -> Optional[float]:
    return None if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else round(float(v), dp)


# -- the two sides -------------------------------------------------------------------------------------------------------

class Sides:
    """The matchup's scope and sides as conditions, with names looked up once."""

    def __init__(self, db, ask: Ask):
        from services.query_builder_v2 import _player_ids
        from services.teams import get_all_team_name_variations

        self.db, self.ask, self.t20 = db, ask, ask.fmt == "T20"
        self.ids = {k: (_player_ids([n], db) or [-1]) if n else None for k, n in (("bat", ask.bat), ("bowl", ask.bowl))}
        self.names = {k: list({t, *get_all_team_name_variations(t)}) if t else None for k, t in (("bat", ask.bat_team), ("bowl", ask.bowl_team))}
        self.squad = {"bat": None, "bowl": None}
        if ask.squads:
            from services.ipl_squads import squad
            from services.squad_view import code_for
            for k, t in (("bat", ask.bat_team), ("bowl", ask.bowl_team)):
                code = code_for(t) if t else None
                if code:
                    self.squad[k] = [p["pid"] for p in squad(db, code).values() if p.get("pid")] or [-1]

    def scope(self, *, country: bool = True, length: bool = True, league: bool = True, wides: bool = False) -> Where:
        a = self.ask
        w = Where(["dd.gender = 'male'", "dd.format = :fmt", "dd.match_date >= :start"], {"fmt": a.fmt, "start": f"{max(a.first, TRACKED_FROM) if self.t20 else a.first}-01-01"})
        if a.end:
            w = w.add("dd.match_date <= :end", end=a.end)
        if not wides:
            w = w.add("COALESCE(dd.wide, 0) = 0")
        if league and a.league:
            w = w.add("dd.competition = :league", league=a.league)
        if country and a.country:
            w = w.add(f"{COUNTRY} = :country", country=a.country)
        if length and a.length:
            w = w.add("dd.length = :length", length=a.length)
        return w

    def batting(self, w: Where, *, player: bool = True, team: bool = True, hand: bool = True) -> Where:
        a = self.ask
        if player and a.bat:
            w = w.add("dd.p_bat = ANY(:bat_ids)", bat_ids=self.ids["bat"])
        if team and self.squad["bat"]:
            w = w.add("dd.p_bat = ANY(:bat_squad)", bat_squad=self.squad["bat"])
        elif team and self.names["bat"]:
            w = w.add("dd.team_bat = ANY(:bat_teams)", bat_teams=self.names["bat"])
        if hand and a.bat_hand:
            w = w.add("dd.bat_hand = :bat_hand", bat_hand=a.bat_hand)
        return w

    def bowling(self, w: Where, *, player: bool = True, team: bool = True, kind: bool = True) -> Where:
        a = self.ask
        if player and a.bowl:
            w = w.add("dd.p_bowl = ANY(:bowl_ids)", bowl_ids=self.ids["bowl"])
        if team and self.squad["bowl"]:
            w = w.add("dd.p_bowl = ANY(:bowl_squad)", bowl_squad=self.squad["bowl"])
        elif team and self.names["bowl"]:
            w = w.add("dd.team_bowl = ANY(:bowl_teams)", bowl_teams=self.names["bowl"])
        return self.typed(w, a.bowl_type) if kind and a.bowl_type else w

    @staticmethod
    def typed(w: Where, key: str) -> Where:
        kind, styles = TYPES[key]
        return w.add("dd.bowl_style = ANY(:styles)", styles=list(styles)) if styles else w.add("dd.bowl_kind = :kind", kind=kind)


# -- scans ---------------------------------------------------------------------------------------------------------------

_LIST = ", ".join(f"'{t}'" for t in BOWLER_WICKET_TYPES)
_OUT = f"(LOWER(dd.out) = 'true' AND LOWER(dd.dismissal) IN ({_LIST}))"
_RUN_OUT = "LOWER(dd.out) = 'true' AND LOWER(dd.dismissal) LIKE 'run out%'"
SPLITS = {  # split -> its columns
    "all": (), "cell": ("line", "length"), "zone": ("zone",), "shot": ("shot",), "year": ("year",), "how": ("how",), "hand": ("hand",),
    "kind": ("kind",), "style": ("style",), "bat": ("bat",), "bowl": ("bowl",), "pair": ("bat", "bowl"), "country": ("country",), "league": ("league",), "length": ("length",),
}
COLUMNS = {
    "line": "dd.line", "length": "dd.length", "shot": family_case_sql("dd.shot"), "year": "dd.year::int", "hand": "dd.bat_hand",
    # an area by the batter's side, as a right-hander's: the feed numbers areas by their place on the plot
    "zone": "CASE WHEN dd.bat_hand = 'LHB' AND dd.wagon_zone BETWEEN 1 AND 8 THEN 9 - dd.wagon_zone ELSE dd.wagon_zone END",
    "how": f"CASE WHEN {_OUT} THEN LOWER(dd.dismissal) END", "kind": "dd.bowl_kind", "style": "dd.bowl_style", "bat": "dd.p_bat", "bowl": "dd.p_bowl",
    "country": COUNTRY, "league": "dd.competition",
}


def scan(db, fmt: str, w: Where, splits: Sequence[str], metrics: bool = True) -> Dict[str, List[Dict[str, Any]]]:
    """{split: rows}, each row its columns and b, r, w, dots, bounds, fours, sixes, ctl, ctln, sd and, for T20s, the Primer's."""
    from database import format_tables

    cols = list(dict.fromkeys(c for s in splits for c in SPLITS[s]))
    metrics = metrics and fmt == "T20"
    primer = ", SUM(bm.impact::float8) AS im, SUM(bm.raa::float8) AS raa, SUM(bm.waa::float8) AS waa, SUM(bm.wpa::float8) AS wpa, COUNT(bm.impact) AS mb, STDDEV_SAMP(bm.impact::float8) AS sdi, STDDEV_SAMP(bm.raa::float8) AS sda" if metrics else ""
    inner = ", ".join(f"{COLUMNS[c]} AS {c}" for c in cols)
    sql = f"""
        WITH dd2 AS (SELECT {inner + ',' if inner else ''} dd.id, COALESCE(dd.batruns, 0) AS runs, {_OUT} AS wk, dd.control AS ctl, (COALESCE(dd.wagon_x, 0) > 0 OR COALESCE(dd.wagon_y, 0) > 0) AS spot
                     FROM delivery_details dd WHERE {w.sql})
        SELECT {'GROUPING(' + ', '.join(cols) + ') AS g,' if cols else '0 AS g,'} {', '.join(cols) + ',' if cols else ''}
               COUNT(*) AS b, SUM(runs) AS r, SUM(wk::int) AS w, SUM((runs = 0)::int) AS dots, SUM((runs >= 4)::int) AS bounds, SUM((runs BETWEEN 4 AND 5)::int) AS fours, SUM((runs >= 6)::int) AS sixes,
               SUM(ctl) AS ctl, COUNT(ctl) AS ctln, STDDEV_SAMP(runs::float8) AS sd, SUM((spot AND runs > 0)::int) AS placed, SUM((spot AND runs >= 4)::int) AS placed4{primer}
        FROM dd2 {'LEFT JOIN ball_metrics bm ON bm.delivery_id = dd2.id' if metrics else ''}
        GROUP BY GROUPING SETS ({', '.join('(' + ', '.join(SPLITS[s]) + ')' for s in splits)})"""
    with format_tables(db, fmt):
        rows = [dict(x) for x in db.execute(text(sql), w.params).mappings()]
    of = {sum(1 << (len(cols) - 1 - i) for i, c in enumerate(cols) if c not in SPLITS[s]): s for s in splits}
    out: Dict[str, List[Dict[str, Any]]] = {s: [] for s in splits}
    for x in rows:
        s = of[int(x.pop("g"))]
        if all(x[c] is not None for c in SPLITS[s]):
            out[s].append({k: (float(v) if k in ("ctl", "sd", "im", "raa", "waa", "wpa", "sdi", "sda") and v is not None else int(v) if k in ("b", "r", "w", "dots", "bounds", "fours", "sixes", "ctln", "placed", "placed4", "mb") and v is not None else v)
                           for k, v in x.items() if k in SPLITS[s] or k not in cols})
    return out


def shared_scan(db, fmt: str, w: Where, splits: Sequence[str]) -> Dict[str, List[Dict[str, Any]]]:
    """A scan many matchups ask for, kept on its own. Of a split by player only the busiest are kept."""
    from services.query_cache import cached_run

    def run():
        out = scan(db, fmt, w, splits)
        if "bat" in out:
            out["bat"] = sorted(out["bat"], key=lambda x: -x["b"])[:POOL]
        return out
    return cached_run(db, {"kind": "matchup_frame", "v": VERSION, "fmt": fmt, "where": w.sql, "p": repr(sorted(w.params.items())), "splits": list(splits)}, run)


def warm(db) -> int:
    """The widest frames, everyone against each kind of bowling in T20s, built after the nightly load rather than by a visitor."""
    n = 0
    for league in (None, "IPL"):
        for hand in ("RHB", "LHB"):
            for kind in TYPES:
                s = Sides(db, Ask("T20", bat="-", bowl_type=kind, league=league))
                shared_scan(db, "T20", s.bowling(s.scope().add("dd.bat_hand = :same_hand", same_hand=hand)), EVERYONE)
                n += 1
    return n


def run_outs(db, fmt: str, w: Where, ids: Optional[Sequence[int]] = None) -> int:
    """Run-outs in a scope, at either end; with ids, only those players'. The scope must not name the batter."""
    from database import format_tables

    w = w.add(_RUN_OUT)
    if ids:
        w = w.add("dd.p_out = ANY(:out_ids)", out_ids=list(ids))
    with format_tables(db, fmt):
        return int(db.execute(text(f"SELECT COUNT(*) FROM delivery_details dd WHERE {w.sql}"), w.params).scalar() or 0)


def names_of(db, pids: Sequence[int]) -> Dict[int, str]:
    if not pids:
        return {}
    return dict(db.execute(text("SELECT pid, display_name FROM player_identity WHERE pid = ANY(:p)"), {"p": list(set(pids))}).all())


# -- figures -------------------------------------------------------------------------------------------------------------

def line(x: Optional[Dict[str, Any]], ro: int = 0) -> Optional[Dict[str, Any]]:
    """One side's figures. ro: run-outs to count with the wickets."""
    if not x or not x["b"]:
        return None
    b, r, w = x["b"], x["r"] or 0, (x["w"] or 0) + ro
    out = {"b": b, "r": r, "w": w, "sr": _r(100 * r / b), "av": _r(r / w) if w else None, "bw": _r(b / w) if w else None,
           "dot": _r(100 * x["dots"] / b), "bd": _r(100 * x["bounds"] / b), "f": x["fours"], "s": x["sixes"], "sd": _r(x.get("sd"), 2),
           "fs": _r(100 * (1 - x["ctl"] / x["ctln"])) if (x.get("ctln") or 0) >= 30 and x["ctln"] > 0.5 * b else None}
    if x.get("im") is not None and x["mb"] > 0.6 * b:
        out.update(im=_r(x["im"]), raa=_r(x["raa"]), waa=_r(x["waa"], 2), wpa=_r(x["wpa"], 3), sdi=_r(x.get("sdi"), 2), sda=_r(x.get("sda"), 2))
    return out


def first(rows: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return rows[0] if rows else None


def biggest(rows: Sequence[Dict[str, Any]], key: str) -> Optional[str]:
    rows = [x for x in rows if x.get(key)]
    return max(rows, key=lambda x: x["b"])[key] if rows else None


def cells(rows: Sequence[Dict[str, Any]], least: int) -> List[List[Any]]:
    return [[x["line"], x["length"], x["b"], x["r"], x["w"]] for x in rows if x["b"] >= least]


def areas(rows: Sequence[Dict[str, Any]], least: int) -> List[List[int]]:
    return [[int(x["zone"]), x["b"], x["r"]] for x in rows if 1 <= int(x["zone"]) <= 8 and x["b"] >= least]


def by_type(styles: Sequence[Dict[str, Any]], kinds: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    """{type: {b, r, w, im}} from the splits by the feed's styles and kinds."""
    out = {}
    for key, (kind, names) in TYPES.items():
        rows = [x for x in styles if x["style"] in names] if names else [x for x in kinds if x["kind"] == kind]
        if rows:
            out[key] = {k: sum(x.get(k) or 0 for x in rows) for k in ("b", "r", "w", "im")}
    return out


def chance(w: int, x: float) -> float:
    """How often luck alone gives this many outs or more, or this few or fewer, when x are expected."""
    if x <= 0:
        return 1.0
    term, below = math.exp(-x), 0.0
    for k in range(w):
        below += term
        term *= x / (k + 1)
    return 1 - below if w >= x else below + term


def edge_list(rows: List[Dict[str, Any]], t20: bool, sdi: float) -> Dict[str, Any]:
    """Who comes out ahead, from the batter's side: the furthest each way, always with the surest each way (what a headline
    names). T20s: Impact and how far luck could move it (95%). Other formats: outs against the outs his average expects."""
    for x in rows:
        if t20:
            x["v"], x["e"] = x["im"] or 0.0, 1.96 * sdi * math.sqrt(x["b"])
            x["sure"] = abs(x["v"]) / x["e"]
        else:
            x["v"], x["e"], x["p"] = x["x"] - x["w"], None, chance(x["w"], x["x"])
            x["sure"] = 1 - x["p"]
    rows = sorted(rows, key=lambda x: -x["v"])
    shown = rows
    if len(rows) > 2 * SHOW:
        top, low = rows[:SHOW], rows[-SHOW:]
        for side, part in ((1, top), (-1, low)):
            best = max((x for x in rows if x["v"] * side > 0), key=lambda x: x["sure"], default=None)
            if best is not None and best not in part:
                part[-1 if side > 0 else 0] = best
        shown = sorted(top + low, key=lambda x: -x["v"])
    keep = ("bat", "bowl", "b", "r", "w")
    return {"n": len(rows), "rows": [{**{k: x[k] for k in keep if k in x}, "v": _r(x["v"], 2), "e": _r(x["e"], 1), "x": _r(x.get("x"), 2), "p": _r(x.get("p"), 4)} for x in shown]}


def usual_averages(db, s: Sides, pids: Sequence[int]) -> Dict[int, float]:
    """Each batter's average in this format over these years, in the host country when one is asked, pulled towards all he has
    done, itself pulled towards the format's prior."""
    from database import format_tables

    a = s.ask
    w = s.scope(country=False, length=False, league=False).add("dd.p_bat = ANY(:pids)", pids=list(pids))
    here = f"{COUNTRY} = :here" if a.country else "TRUE"
    with format_tables(db, a.fmt):
        rows = db.execute(text(f"""
            SELECT dd.p_bat, SUM(dd.batruns), SUM({_OUT}::int), COALESCE(SUM(dd.batruns) FILTER (WHERE {here}), 0), COALESCE(SUM({_OUT}::int) FILTER (WHERE {here}), 0)
            FROM delivery_details dd WHERE {w.sql} GROUP BY 1"""), {**w.params, **({"here": a.country} if a.country else {})}).all()
    out = {}
    for pid, r, wk, hr, hw in rows:
        av = ((r or 0) + PRIOR_OUTS * PRIOR_AVERAGE[a.fmt]) / ((wk or 0) + PRIOR_OUTS)
        out[pid] = float((hr + PRIOR_OUTS * av) / (hw + PRIOR_OUTS)) if a.country else float(av)
    return out


def edges(db, s: Sides, mine: Dict[str, Any], sdi: float) -> Dict[str, Any]:
    a = s.ask
    if a.pair:
        return {}
    pairs = [dict(x) for x in mine["pair"]]
    who = names_of(db, [x[k] for x in pairs for k in ("bat", "bowl")])
    if not s.t20:
        av = usual_averages(db, s, list({x["bat"] for x in pairs}))
        for x in pairs:
            x["x"] = x["r"] / av.get(x["bat"], PRIOR_AVERAGE[a.fmt])
    for x in pairs:
        x["bat"], x["bowl"] = who.get(x["bat"]), who.get(x["bowl"])
    pairs = [x for x in pairs if x["bat"] and x["bowl"]]

    def rolled(key: str) -> List[Dict[str, Any]]:
        sums: Dict[str, Dict[str, Any]] = {}
        for x in pairs:
            t = sums.setdefault(x[key], {key: x[key], "b": 0, "r": 0, "w": 0, "im": 0.0, "x": 0.0})
            for k in ("b", "r", "w", "im", "x"):
                t[k] += x.get(k) or 0
        return list(sums.values())

    least, out = PAIR_MIN[a.fmt], {}
    if not a.bat and not a.bowl:
        out["pairs"] = edge_list([x for x in pairs if x["b"] >= least], s.t20, sdi)
    if not a.bat:
        out["batters"] = edge_list([x for x in rolled("bat") if x["b"] >= least * (1 if a.bowl else 2)], s.t20, sdi)
    if not a.bowl:
        out["bowlers"] = edge_list([x for x in rolled("bowl") if x["b"] >= least * (1 if a.bat else 2)], s.t20, sdi)
    return {k: v for k, v in out.items() if len(v["rows"]) > 1}


def spots(db, s: Sides, total: Dict[str, Any]) -> Dict[str, Any]:
    """Where each scoring shot and catch went, on the feed's grid, as strings of five: x and y in base 36, then the runs. More
    than 400 scoring shots: the fours and sixes only. A side's left-handers are flipped."""
    from database import format_tables

    placed = total["placed"] or 0
    big = placed > 400
    out: Dict[str, Any] = {"ns": placed, "big": big}
    w = s.bowling(s.batting(s.scope())).add("(COALESCE(dd.wagon_x, 0) > 0 OR COALESCE(dd.wagon_y, 0) > 0)")
    x = "dd.wagon_x" if s.ask.bat or s.ask.bat_hand else "CASE WHEN dd.bat_hand = 'LHB' THEN 362 - dd.wagon_x ELSE dd.wagon_x END"
    base = "0123456789abcdefghijklmnopqrstuvwxyz"
    code = lambda v: base[max(0, min(1295, int(v or 0))) // 36] + base[max(0, min(1295, int(v or 0))) % 36]  # noqa: E731
    with format_tables(db, s.ask.fmt):
        if 5 <= placed and (total["placed4"] if big else placed) <= LINES_MAX:
            rows = db.execute(text(f"SELECT {x}, dd.wagon_y, dd.batruns, COUNT(*) FROM delivery_details dd WHERE {w.sql} AND dd.batruns {'>= 4' if big else '> 0'} GROUP BY 1, 2, 3"), w.params).all()
            out["shots"] = "".join((code(a) + code(b) + str(min(9, int(r)))) * n for a, b, r, n in rows)
        rows = db.execute(text(f"SELECT {x}, dd.wagon_y FROM delivery_details dd WHERE {w.sql} AND {_OUT} AND LOWER(dd.dismissal) = 'caught' LIMIT 400"), w.params).all()
    out["caught"] = len(rows)
    out["cat"] = [[int(a or 0), int(b or 0)] for a, b in rows] if len(rows) <= 60 else []
    return out


def early(db, ask: Ask) -> Optional[Dict[str, Any]]:
    """A batter against a bowler in T20s before 2015: another table, no tracking and no Primer figures."""
    from services.player_verdict import _query

    if not (ask.fmt == "T20" and ask.pair and ask.first < TRACKED_FROM) or ask.length or ask.country:
        return None
    pair = dict(batters=[ask.bat], bowlers=[ask.bowl], start_date=date(ask.first, 1, 1), end_date=date(TRACKED_FROM - 1, 12, 31), metrics_perspective="batting", **({"leagues": [ask.league]} if ask.league else {}))
    years = _query(db, "T20", group_by=["year"], **pair)
    if not years:
        return None
    how = _query(db, "T20", group_by=["dismissal"], **pair)
    return {"years": [{"year": int(y["year"]), "b": y["balls"] or 0, "r": y["runs"] or 0, "w": y["wickets"] or 0, "dots": y.get("dots") or 0, "fours": y.get("fours") or 0, "sixes": y.get("sixes") or 0} for y in years],
            "how": [{"how": (h["dismissal"] or "").lower(), "w": h["wickets"] or 0} for h in how if h.get("wickets")]}


def build(db, ask: Ask) -> Dict[str, Any]:
    s = Sides(db, ask)
    one, whole = bool(ask.bat), not (ask.bowl or ask.bowl_type)       # one batter; a whole side bowling
    scope = s.scope()
    w = s.bowling(s.batting(scope))
    mine = scan(db, ask.fmt, w, ["all", "cell", "zone", "shot", "year", "how", "hand", "kind", "style"] + ([] if ask.pair else ["pair"]))
    old = early(db, ask)
    total = first(mine["all"])
    who = {"bat": ask.bat, "bat_team": ask.bat_team, "bat_hand": ask.bat_hand, "bowl": ask.bowl, "bowl_team": ask.bowl_team, "bowl_type": ask.bowl_type}
    base = {"format": ask.fmt, "league": ask.league, "country": ask.country, "length": ask.length, "first": ask.first, "squads": ask.squads, **who, "version": VERSION}
    if (not total or not total["b"]) and not old:
        return {**base, "balls": 0}
    if not total or not total["b"]:
        total = {k: 0 for k in ("b", "r", "w", "dots", "bounds", "fours", "sixes", "ctln", "placed", "placed4", "mb")} | {"ctl": 0.0, "sd": None}

    hand, kind = ask.bat_hand or biggest(mine["hand"], "hand"), biggest(mine["kind"], "kind")
    handed = one or bool(ask.bat_hand)                                # everyone batting has the same hand
    counting = whole and not ask.bat_hand and not ask.length          # run-outs belong with the figures
    ro = run_outs(db, ask.fmt, s.bowling(s.batting(s.scope(wides=True), player=False)), s.ids["bat"]) if counting else 0
    o = line(total, ro)
    years = {y["year"]: [y["year"], y["b"], y["r"], y["w"]] for y in mine["year"]}
    how: Dict[str, int] = defaultdict(int)
    for h in mine["how"]:
        how[HOW.get(h["how"], h["how"].capitalize())] += h["w"]
    if old:
        for y in old["years"]:
            years[y["year"]] = [y["year"], y["b"], y["r"], y["w"]]
            for k in ("b", "r", "w", "dots", "fours", "sixes"):
                total[k] += y[k]
            total["bounds"] += y["fours"] + y["sixes"]
        for h in old["how"]:
            how[HOW.get(h["how"], h["how"].capitalize())] += h["w"]
        rated = {k: o[k] for k in ("im", "raa", "waa", "wpa", "sdi", "sda") if o and k in o}
        o = {**line({**total, "im": None}, ro), **rated}
    if ro:
        how["Run out"] = ro
    n: Dict[str, Any] = {**base, "balls": o["b"], "o": o, "since": min(years) if years else ask.first, "until": max(years) if years else ask.first, "hand": hand if handed else None,
                         "rated_from": TRACKED_FROM if old and "im" in o else None, "ro": 1 if counting else 0, "years": [years[y] for y in sorted(years)],
                         "outs": sorted(([k, v] for k, v in how.items() if v), key=lambda q: -q[1]),
                         "lh": _r(100 * sum(x["b"] for x in mine["hand"] if x["hand"] == "LHB") / max(1, total["b"]), 0)}
    if one and o["b"] < MIN_GROUP_BALLS:
        return {**n, "thin": 1}

    # What each side is used to.
    open_scope = s.scope(length=False)
    kind_key = {"pace bowler": "pace", "spin bowler": "spin"}.get(kind or "")
    same = scope.add("dd.bat_hand = :same_hand", same_hand=hand) if handed and hand else scope
    a_where = b_where = None
    al = bl = None
    totals = ["all", "shot"]
    if ask.bat or ask.bat_team or ask.bat_hand:
        own = lambda sc: s.batting(sc, team=not one)  # noqa: E731  one batter's usual is his for any side
        if ask.bowl:
            a_where, al = (s.typed(own(open_scope), kind_key) if kind_key else own(open_scope)), kind_key or "everything"
        elif ask.length:
            a_where, al = s.bowling(own(open_scope)), "every ball"
        elif ask.bowl_type:
            a_where, al = own(open_scope), "everything"
        else:
            a_where, al = own(open_scope), "everyone"
    if ask.bowl:
        if one or ask.bat_team or s.squad["bat"]:
            b_where, bl = s.bowling(same), hand if handed and hand else "everyone"
        elif ask.bat_hand:
            b_where, bl = s.bowling(scope), "everyone"
        else:  # everyone against him: read against everyone facing that kind of bowling
            b_where, bl = (s.typed(scope, kind_key) if kind_key else scope), f"all {kind_key}" if kind_key else "all"
    elif ask.bowl_type and not (ask.bowl_team or s.squad["bowl"]):
        b_where, bl = s.bowling(same), f"field{hand}" if handed else "field"
    elif one and (ask.bat_team or s.squad["bat"]):
        b_where, bl = s.bowling(s.batting(scope, player=False)).add("NOT (dd.p_bat = ANY(:not_him))", not_him=s.ids["bat"]), "mates"
    elif one:
        b_where, bl = s.bowling(same), f"field{hand}"
    else:
        b_where, bl = s.bowling(scope), "everyone"

    seen: Dict[str, Dict[str, Any]] = {}

    def frame(where: Optional[Where], splits: Sequence[str] = EVERYONE) -> Optional[Dict[str, Any]]:
        """A frame's scan. Those of everyone's balls carry every split, since b, the ground and the pool are often the same balls."""
        if where is None:
            return None
        k = where.sql + repr(sorted(where.params.items()))
        if k not in seen:
            seen[k] = shared_scan(db, ask.fmt, where, splits)
        return seen[k]

    fa, fb = frame(a_where, totals), frame(b_where)
    away = {"a": False, "b": False}
    if ask.country and whole:  # a visiting side meets nobody else there: its usual is then what it does anywhere
        wide = s.scope(length=False, country=False)
        if al == "everyone" and fa and total["b"] > 0.8 * first(fa["all"])["b"]:
            a_where, al = s.batting(wide, team=not one), "anywhere"
            fa, away["a"] = frame(a_where, totals), True
        if bl == "everyone" and first(fb["all"]) and total["b"] > 0.8 * first(fb["all"])["b"]:
            b_where, bl = s.bowling(s.scope(country=False)), "anywhere"
            fb, away["b"] = frame(b_where), True
    ra = rb = 0
    if counting:
        plain = s.scope(wides=True, length=False, country=not away["a"])
        ra = run_outs(db, ask.fmt, s.batting(plain, player=False, team=not one), s.ids["bat"]) if fa else 0
        bowled = s.bowling(s.scope(wides=True, country=not away["b"]))
        rb = run_outs(db, ask.fmt, s.batting(bowled, player=False)) - ro if bl == "mates" else run_outs(db, ask.fmt, bowled) if not one else 0
    enough = lambda x: x if x and x["b"] >= 100 else None  # noqa: E731
    itself = lambda x: x is not None and x["b"] == o["b"]  # noqa: E731  the same balls again: nothing to read it against
    n["a"], n["b"], n["al"], n["bl"] = enough(line(first(fa["all"]), ra)) if fa else None, enough(line(first(fb["all"]), rb)) if fb else None, al, bl
    n["a"], n["b"] = None if itself(n["a"]) else n["a"], None if itself(n["b"]) else n["b"]

    shot_rows = lambda f: [{"shot_family": x["shot"], "balls": x["b"], "runs": x["r"], "wickets": x["w"]} for x in f["shot"]]  # noqa: E731
    if fa and fb:
        n["mix"] = _shot_mix(shot_rows(mine), shot_rows(fa), shot_rows(fb))
    n["cells"], n["tag"] = cells(mine["cell"], MIN_GROUP_BALLS), sum(x["b"] for x in mine["cell"])
    n["zones"] = areas(mine["zone"], MIN_GROUP_BALLS)
    n.update(spots(db, s, total))

    # What everyone does off the same square and into the same area, same-handed for one batter.
    if ask.bowl:
        g_where = s.typed(same, kind_key) if kind_key else same
    elif ask.bowl_type:
        g_where = s.typed(same, ask.bowl_type)
    else:
        g_where = same
    g = frame(g_where)
    n["ground"] = {"c": cells(g["cell"], CELL_BASE), "z": areas(g["zone"], CELL_BASE)}

    # His place among the sixty, same-handed, who have faced most of it.
    if one and hand and not ask.bowl and o["b"] >= 30:
        p = frame(s.bowling(same))["bat"]
        n["field"] = pool(db, s, [x for x in p if x["b"] >= POOL_MIN], total)
    sdi = (first(g["all"]) or {}).get("sdi") or 2.2
    n["sdi"] = _r(sdi, 2)
    if not ask.pair:
        n["edge"] = edges(db, s, mine, sdi)
    if not ask.bowl:
        t = by_type(mine["style"], mine["kind"])
        want = [k for k in t if not ask.bowl_type or (ask.bowl_type in ("pace", "spin") and TYPES[k][1] and TYPES[k][0] == TYPES[ask.bowl_type][0])]
        rows = [[k, int(t[k]["b"]), int(t[k]["r"]), int(t[k]["w"]), _r(t[k]["im"]) if s.t20 else None] for k in want if t[k]["b"] >= 30]
        if len(rows) > 1:
            n["types"] = rows
    return n


def pool(db, s: Sides, rows: List[Dict[str, Any]], total: Dict[str, Any]) -> Dict[str, Any]:
    ids, t20 = set(s.ids["bat"]), s.t20
    who = names_of(db, [x["bat"] for x in rows])
    out = []
    for x in rows + ([] if any(x["bat"] in ids for x in rows) else [{**total, "bat": s.ids["bat"][0]}]):
        me = x["bat"] in ids
        b, r, w = x["b"], x["r"], x["w"]
        row = {"n": s.ask.bat if me else who.get(x["bat"]), "b": b, "r": r, "w": w, "sr": _r(100 * r / b), "av": _r(r / w) if w else None, "bw": _r(b / w) if w else None, "top": x in rows}
        if me:
            row["me"] = True
            row.update(sd=_r(x.get("sd"), 2), sdi=_r(x.get("sdi"), 2), sda=_r(x.get("sda"), 2))
        if t20:
            m = max(1, x.get("mb") or 0)
            row.update(raa=_r(100 * (x.get("raa") or 0) / m), waa=_r(100 * (x.get("waa") or 0) / m, 2), im=_r(100 * (x.get("im") or 0) / m))
        if row["n"]:
            out.append(row)
    return {"rows": out, "floor": min((x["b"] for x in rows), default=0), "n": len(rows)}


# -- the choices ---------------------------------------------------------------------------------------------------------

def options(db, ask: Ask, side: str) -> Dict[str, Any]:
    """What can be chosen, with the balls each would leave: side=bat or bowl, that side opened out to its team (or everyone)
    against the other as it stands; side=more, the countries, competitions and lengths."""
    s = Sides(db, ask)
    if side == "bat":
        x = scan(db, ask.fmt, s.bowling(s.batting(s.scope(), player=False, hand=False)), ["all", "bat", "hand"], metrics=False)
        top = sorted(x["bat"], key=lambda q: -q["b"])[:40]
        who = names_of(db, [q["bat"] for q in top])
        return {"all": (first(x["all"]) or {"b": 0})["b"], "hands": {q["hand"]: q["b"] for q in x["hand"] if q["hand"] in ("LHB", "RHB")},
                "players": [[who[q["bat"]], q["b"]] for q in top if q["bat"] in who]}
    if side == "bowl":
        x = scan(db, ask.fmt, s.bowling(s.batting(s.scope()), player=False, kind=False), ["all", "bowl", "style", "kind"], metrics=False)
        top = sorted(x["bowl"], key=lambda q: -q["b"])[:40]
        who = names_of(db, [q["bowl"] for q in top])
        return {"all": (first(x["all"]) or {"b": 0})["b"], "types": {k: int(v["b"]) for k, v in by_type(x["style"], x["kind"]).items()},
                "players": [[who[q["bowl"]], q["b"]] for q in top if q["bowl"] in who]}
    out = {}
    for key, split, sc in (("countries", "country", s.scope(country=False)), ("lengths", "length", s.scope(length=False)), *((("leagues", "league", s.scope(league=False)),) if s.t20 else ())):
        rows = scan(db, ask.fmt, s.bowling(s.batting(sc)), [split], metrics=False)[split]
        out[key] = [[q[split], q["b"]] for q in sorted(rows, key=lambda q: -q["b"])[:25]]
    return out


def ask_from(fmt: str = "T20", **kw) -> Ask:
    """An Ask with spellings settled: team names as the data has them, so equal questions share a cache entry."""
    from services.team_page import canonical_team

    kw = {k: (v.strip() or None if isinstance(v, str) else v) for k, v in kw.items()}
    for k in ("bat_team", "bowl_team"):
        if kw.get(k):
            kw[k] = canonical_team(kw[k])
    if kw.get("squads"):
        kw["league"] = "IPL"
    return Ask(fmt=fmt, **kw)


def key_of(ask: Ask, **more) -> Dict[str, Any]:
    return {"kind": "matchup_page", "v": VERSION, **{k: str(v) for k, v in ask.__dict__.items() if v}, **more, **({"day": date.today()} if ask.squads else {})}


def get_page(db, ask: Ask) -> Dict[str, Any]:
    from services.page_builds import get_or_build

    return get_or_build(db, key_of(ask), lambda s: build(s, ask), patience=9)


def get_options(db, ask: Ask, side: str) -> Dict[str, Any]:
    from services.query_cache import cached_run

    return cached_run(db, key_of(ask, options=side), lambda: options(db, ask, side))


__all__ = ["Ask", "ask_from", "build", "options", "get_page", "get_options", "chance", "replace"]
