"""
Two sides of the same question (GET /sides-page, /sides-behind): one batter in two or three spells, or two batters over the same years.

A spell runs between two days; the field is kept by the year, so a ball is set against the field of the year it was bowled in, whichever spell it falls in.

Everything is set against "the field": the year's 150 busiest batters who bat the same way round, on the same balls. For a result (runs, outs) that is the
same year, country (Tests) and part of the innings, against pace or against spin; for a share (of lengths, lines, shots, areas), the same year and country
against the same type of bowler. Where the field faced under 300 such balls the country goes, then the part of the innings. The field's counts are kept in
field_cells (scripts/build_field_cells.py); a batter who is in the field is taken out of his own.

A node is a set of filters, "kind=pace|length=GOOD_LENGTH": for each side [balls, runs, outs, squares, the field's runs and outs on the same balls, the
field's balls counted as the side's, the field's squares], the field's results null where it is thin; behind a row, in Tests and ODIs, the path's own ends with
[his false shots, the field's playing the same shots], in a hundred. With under 6 balls a side is [1 or 0, the field's
balls] and nothing more (services/tracking_guard.py). What the page says about them is worked out in src/components/look/rows.js.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import numpy as np
from sqlalchemy import text

from services.compare_page import _OUT, PHASE, Where, names_of, scope_of
from services.matchup_page import TYPES
from services.query_dimensions import COUNTRY
from services.shot_families import FAMILIES
from services.tracking_guard import MIN_GROUP_BALLS

VERSION = "s7"
FIRST = {"T20": 2015, "ODI": 2015, "TEST": 2014}   # line, length and shot are tagged from here
POOL = 150
CONTROL = 30                                       # balls with control marked, to speak of false shots
ENOUGH, YEAR_ENOUGH = 300, 50                      # balls the field needs: in one place, and over a whole year
PHASES = {"T20": ("powerplay", "middle", "death"), "ODI": ("powerplay", "middle", "death"), "TEST": ("new", "old")}
DIMS = ("kind", "type", "phase", "length", "line", "shot", "zone")
BASE = ("y", "place", "phase", "kind", "type")
COLS = (*BASE, "length", "line", "shot", "zone")
HOW = {"lbw": "LBW", "leg before wicket": "LBW", "run out": "Run out", "caught": "Caught", "bowled": "Bowled", "stumped": "Stumped"}


# -- the counts -----------------------------------------------------------------------------------------------------------

def columns(fmt: str) -> Dict[str, str]:
    """Each cut of a ball as SQL over delivery_details dd."""
    types = " ".join(f"WHEN dd.bowl_style IN ({', '.join(repr(s) for s in names)}) THEN '{k}'" for k, (_, names) in TYPES.items() if names)
    fam = {k: names for k, (_, names) in FAMILIES.items()}
    if fmt != "T20":  # a push and a block weren't told apart before 2018
        fam["DEFENCE"] = fam["DEFENCE"] + fam.pop("WORK_PUSH")
    shots = " ".join(f"WHEN dd.shot IN ({', '.join(repr(s) for s in names)}) THEN '{k}'" for k, names in fam.items())
    return {"y": "dd.year::int", "place": f"COALESCE({COUNTRY}, '')" if fmt == "TEST" else "COALESCE(dd.competition, '')" if fmt == "T20" else "''", "phase": PHASE[fmt],
            "kind": "SPLIT_PART(LOWER(dd.bowl_kind), ' ', 1)", "type": f"CASE {types} END", "length": "dd.length",
            "line": "CASE WHEN dd.line IN ('WIDE_OUTSIDE_OFFSTUMP', 'OUTSIDE_OFFSTUMP') THEN 'OFF' WHEN dd.line = 'ON_THE_STUMPS' THEN 'STUMPS' WHEN dd.line IN ('DOWN_LEG', 'WIDE_DOWN_LEG') THEN 'LEG' END",
            "shot": f"CASE {shots} END", "zone": "CASE WHEN dd.wagon_zone BETWEEN 1 AND 8 THEN CASE WHEN dd.bat_hand = 'LHB' THEN 9 - dd.wagon_zone::int ELSE dd.wagon_zone::int END END"}


SUMS = f"COUNT(*)::int AS b, SUM(COALESCE(dd.batruns, 0))::int AS r, SUM({_OUT}::int)::int AS w, SUM(COALESCE(dd.batruns, 0) ^ 2)::int AS ss, (COUNT(dd.control) - COALESCE(SUM(dd.control), 0))::int AS f, COUNT(dd.control)::int AS n"
B, R, W, SS, F, N = -6, -5, -4, -3, -2, -1          # where each count is, from the end of a row: balls, runs, outs, squares, false shots, balls with control marked
FACED = "COALESCE(dd.wide, 0) = 0 AND SPLIT_PART(LOWER(dd.bowl_kind), ' ', 1) IN ('pace', 'spin')"


def _q(db, fmt: str, sql: str, /, **p) -> List[Any]:
    from database import format_tables

    with format_tables(db, fmt):
        return db.execute(text(sql), p).fetchall()


def where_of(fmt: str, scope: str, start: int, end: int) -> Where:
    """scope: 'strong', 'all' or a T20 competition."""
    return scope_of(fmt, scope, start, f"{end}-12-31").add(FACED)


Day = Union[int, str]   # a whole year, or a day: "2025-05-23"


def first_day(d: Day) -> str:
    return d if isinstance(d, str) else f"{d}-01-01"


def last_day(d: Day) -> str:
    return d if isinstance(d, str) else f"{d}-12-31"


def before(d: Day) -> Day:
    """The year, or the day, before."""
    return d - 1 if isinstance(d, int) else (date.fromisoformat(d) - timedelta(days=1)).isoformat()


def cuts_of(spans: Sequence[Tuple[Day, Day]]) -> List[str]:
    """The days on which a spell starts, or is over, but for the first and last year's ends: what the balls have to be counted apart by."""
    years = [first_day(d)[:4] for q in spans for d in q]
    ends = {first_day(a) for a, _ in spans} | {(date.fromisoformat(last_day(z)) + timedelta(days=1)).isoformat() for _, z in spans}
    return sorted(ends - {f"{min(years)}-01-01", f"{int(max(years)) + 1}-01-01"})


def faced(db, fmt: str, scope: str, pids: Sequence[int], start: int, end: int, path: Optional[Dict[str, str]] = None, by: Sequence[str] = COLS, cuts: Sequence[str] = ()) -> List[List[Tuple]]:
    """One batter's balls within a path, a list for each stretch between cuts (days), counted by COLS, or by the first of them: [(*by, b, r, w, ss, f, n)]."""
    c, w = {**columns(fmt), **({} if fmt == "TEST" else {"place": "''"})}, where_of(fmt, scope, start, end).add("dd.p_bat = ANY(:me)", me=list(pids))
    for k, v in (path or {}).items():
        w = w.add(f"{c[k]} = :v_{k}", **{f"v_{k}": int(v) if k == "zone" else v})
    part = "+".join(["0", *(f"(dd.match_date >= :cut{i})::int" for i in range(len(cuts)))])
    out: List[List[Tuple]] = [[] for _ in range(len(cuts) + 1)]
    for q in _q(db, fmt, f"SELECT {part} AS part, {', '.join(f'{c[k]} AS {k}' for k in by)}, {SUMS} FROM delivery_details dd WHERE {w.sql} GROUP BY {', '.join(str(i + 1) for i in range(len(by) + 1))}", **w.params, **{f"cut{i}": d for i, d in enumerate(cuts)}):
        out[q[0]].append(tuple(q[1:]))
    return out


def span_of(fmt: str, scope: str, spans: Sequence[Tuple[Day, Day]]) -> Where:
    """Every ball from the first day of the spells to the last."""
    return scope_of(fmt, scope, min(first_day(a) for a, _ in spans), max(last_day(z) for _, z in spans)).add(FACED)


def kept(scope: str) -> Tuple[str, Optional[str]]:
    """Where a scope's field is kept: which counts, and the competition to pick out of them."""
    return (scope, None) if scope in ("strong", "all") else ("all" if scope == "T20I" else "strong", scope)  # 'strong' T20Is are the top sides' only


# -- a side against the field --------------------------------------------------------------------------------------------

class Sides:
    """The sides and the field around them, within a path. sides: [(pids, first, last)], years or days, of one batter or of two; hands: each side's."""

    def __init__(self, db, fmt: str, scope: str, sides: Sequence[Tuple[Sequence[int], Day, Day]], hands: Sequence[str], path: Sequence[Tuple[str, str]] = ()):
        self.db, self.fmt, self.hands, self.path = db, fmt, list(hands), dict(path)
        self.keep, self.comp = ("strong", None) if fmt == "TEST" else kept(scope)  # every Test is kept as one
        spans = [(s[1], s[2]) for s in sides]
        self.start, self.end = (f(int(first_day(d)[:4]) for q in spans for d in q) for f in (min, max))
        people = {tuple(s[0]): h for s, h in zip(sides, hands)}
        cuts = cuts_of(spans)
        full = {p: faced(db, fmt, scope, p, self.start, self.end, self.path, cuts=cuts) for p in people}
        # Every ball by place and type of bowling too: what the sides met, which the field is made to have met.
        whole = full if not self.path else {p: faced(db, fmt, scope, p, self.start, self.end, None, BASE, cuts) for p in people}
        starts = [f"{self.start}-01-01", *cuts]
        part = lambda lists, a, z: [q for d, rows in zip(starts, lists) if first_day(a) <= d <= last_day(z) for q in rows]  # noqa: E731
        self.rows = [part(full[tuple(p)], a, z) for p, a, z in sides]
        self.met = [part(whole[tuple(p)], a, z) for p, a, z in sides]
        # A batter who is in the field himself is taken out of his own, in the years he is: so his figures are the same whoever he is set beside.
        inside = defaultdict(set)
        for y, pid in db.execute(text("SELECT y, pid FROM field_pool WHERE fmt = :f AND scope = :s AND pid = ANY(:p) AND y BETWEEN :a AND :z"), {"f": fmt, "s": self.keep, "p": [i for p in people for i in p], "a": self.start, "z": self.end}):
            inside[pid].add(y)
        years = {p: set().union(*(inside[i] for i in p)) for p in people}
        self.who = [tuple(s[0]) for s in sides]
        self.out_of_field = {p: [q for rows in full[p] for q in rows if q[0] in years[p]] for p in people}
        self.out_of_whole = {p: [q for rows in whole[p] for q in rows if q[0] in years[p]] for p in people}
        self._lean: Optional[List[Any]] = None

    def field(self, sets: Sequence[Sequence[str]], whole: bool = False) -> List[Dict[Tuple[str, ...], List[Tuple]]]:
        """Each side's field: those who bat the way he does, but for himself."""
        of = {h: self._field(sets, whole, h) for h in dict.fromkeys(self.hands)}
        mine = {p: self._without(of[h], (self.out_of_whole if whole else self.out_of_field)[p]) for p, h in zip(self.who, self.hands)}
        return [mine[p] for p in self.who]

    def _without(self, field: Dict[Tuple[str, ...], Dict[Tuple, Tuple]], rows: List[Tuple]) -> Dict[Tuple[str, ...], List[Tuple]]:
        ix = {c: COLS.index(c) for c in COLS}
        out = {}
        for s, cells in field.items():
            his: Dict[Tuple, List[int]] = defaultdict(lambda: [0] * 6)
            for q in rows:
                at = his[(*q[:len(BASE)], *(q[ix[c]] for c in s))]
                for i in range(6):
                    at[i] += q[B + i]
            left = ((k, [max(0, v[i] - his[k][i]) for i in range(6)] if k in his else v) for k, v in cells.items())
            out[s] = [(*k, *v) for k, v in left if v[0]]
        return out

    def _field(self, sets: Sequence[Sequence[str]], whole: bool, hand: str) -> Dict[Tuple[str, ...], Dict[Tuple, Tuple]]:
        """The field's counts within the path (or of every ball), split by year, place, phase, kind and type (BASE), and by each of sets, which name further cuts: {set: [(*BASE, *cuts, b, r, w, ss, f, n)]}."""
        cuts = list(dict.fromkeys(c for s in sets for c in s))
        base, path = BASE, {} if whole else self.path
        where = ["fmt = :f", "scope = :s", "hand = :h", "y BETWEEN :a AND :z", *(["place = :comp"] if self.comp else []), *(f"{k} = :v_{k}" for k in path)]
        params = {"f": self.fmt, "s": self.keep, "h": hand, "a": self.start, "z": self.end, **({"comp": self.comp} if self.comp else {}), **{f"v_{k}": int(v) if k == "zone" else v for k, v in path.items()}}
        place = {} if self.fmt == "TEST" else {"place": "''::text"}  # a T20's competition is kept to choose by, not to match on
        cols = ", ".join(f"{place.get(c, c)} AS {c}" for c in (*base, *cuts))
        got = tuple(c for c in base if c not in place)
        sql = f"SELECT GROUPING({', '.join(cuts) or 'y'}) AS g, {cols}, SUM(b)::int, SUM(r)::int, SUM(w)::int, SUM(ss)::int, SUM(f)::int, SUM(n)::int FROM field_cells WHERE {' AND '.join(where)} GROUP BY GROUPING SETS ({', '.join('(' + ', '.join((*got, *s)) + ')' for s in sets)})"
        of = {sum(1 << (len(cuts) - 1 - i) for i, c in enumerate(cuts) if c not in s): tuple(s) for s in sets}
        out: Dict[Tuple[str, ...], Dict[Tuple, Tuple]] = {tuple(s): {} for s in sets}
        nb = len(base)
        for q in self.db.execute(text(sql), params):
            s = of[int(q[0])]
            at = [1 + nb + cuts.index(c) for c in s]
            out[s][(*q[1:1 + nb], *(q[i] for i in at))] = tuple(q[1 + nb + len(cuts):])
        return out

    def lean(self) -> List[Any]:
        """For each side, a weight for a ball of the field's by (year, place, type), so that the field meets the same bowlers in the same places; and one by (year, type) for where the field is thin."""
        if self._lean is None:
            self._lean = []
            for rows, field in zip(self.met, self.field([()], whole=True)):
                fine, wide = defaultdict(int), defaultdict(int)
                for y, place, _, kind, kt, b, *_ in field[()]:
                    fine[(y, place, kt or kind)] += b
                    wide[(y, kt or kind)] += b
                mine, a, z = defaultdict(int), {}, defaultdict(float)
                for q in rows:
                    mine[(q[0], q[1], q[4] or q[3])] += q[B]
                for (y, place, t), n in mine.items():
                    if fine[(y, place, t)] >= ENOUGH:
                        a[(y, place, t)] = n / fine[(y, place, t)]
                    elif wide[(y, t)]:
                        z[(y, t)] += n / wide[(y, t)]
                self._lean.append((a, dict(z)))
        return self._lean

    def side(self, i: int, rows: List[Tuple], cell: List[Tuple]) -> List[Any]:
        """One side of a node, from its own rows and its field's for the same filters."""
        a, wide = self.lean()[i]
        share = round(sum(q[B] * (a.get((q[0], q[1], q[4] or q[3]), 0) + wide.get((q[0], q[4] or q[3]), 0)) for q in cell), 1)
        b = sum(q[B] for q in rows)
        if b < MIN_GROUP_BALLS:
            return [int(b > 0), share]
        grids: List[Dict[Tuple, List[int]]] = [{}, {}, {}]
        for y, place, phase, kind, _, *n in cell:
            for g, k in zip(grids, ((y, place, phase, kind), (y, place, kind), (y, kind))):
                at = g.setdefault(k, [0, 0, 0, 0])
                for x in range(4):
                    at[x] += n[B + x]
        r, w, ss = (sum(q[x] for q in rows) for x in (R, W, SS))
        got, er, ew, es, years = 0, 0.0, 0.0, 0.0, set()
        for q in rows:
            y, place, phase, kind, n = q[0], q[1], q[2], q[3], q[B]
            years.add((y, kind))
            for g, k, least in zip(grids, ((y, place, phase, kind), (y, place, kind), (y, kind)), (ENOUGH, ENOUGH, YEAR_ENOUGH)):
                f = g.get(k)
                if f and f[0] >= least:
                    got += n
                    er, ew, es = er + n * f[1] / f[0], ew + n * f[2] / f[0], es + n * f[3] / f[0]
                    break
        good = got >= 0.8 * b and sum(grids[2].get(k, [0])[0] for k in years) >= ENOUGH
        up = b / got if good else 0
        return [b, r, w, ss, *((round(er * up, 1), round(ew * up, 2)) if good else (None, None)), share, round(es * up) if good else None]

    def misses(self, rows: List[Tuple], cell: List[Tuple]) -> Optional[List[float]]:
        """False shots as a share of balls, and what the field's would be playing the same shots in the same year: [his, the field's]. A batter who leaves more plays
        fewer, so the shots have to match. cell: the field's rows by shot."""
        shot = COLS.index("shot")
        grid: Dict[Tuple, List[int]] = defaultdict(lambda: [0, 0])
        for q in cell:
            at = grid[(q[0], q[3], q[len(BASE)])]
            at[0], at[1] = at[0] + q[F], at[1] + q[N]
        known, got, due = sum(q[N] for q in rows), 0, 0.0
        for q in rows:
            f, n = grid.get((q[0], q[3], q[shot]), (0, 0))
            if n >= CONTROL:
                got, due = got + q[N], due + q[N] * f / n
        if known < CONTROL or got < 0.8 * known:
            return None
        return [round(100 * sum(q[F] for q in rows) / known, 1), round(100 * due / got, 1)]

    def nodes(self, sets: Sequence[Sequence[str]], control: bool = False) -> Dict[str, List[List[Any]]]:
        """Every node inside the path, by each of sets, over all and in each part of the innings. control: the path's own nodes end with its false shots (misses), or null."""
        here = self.path
        ix = {c: COLS.index(c) for c in COLS}
        extra, each = {s: tuple(c for c in s if c not in BASE) for s in map(tuple, sets)}, range(len(self.rows))
        field = self.field(list(dict.fromkeys([*extra.values(), *([("shot",)] if control else [])])))
        out: Dict[str, List[List[Any]]] = {}
        for s in sets:
            by: Dict[Tuple, Tuple[List[List[Tuple]], List[List[Tuple]]]] = defaultdict(lambda: ([[] for _ in each], [[] for _ in each]))
            for i, rows in enumerate(self.rows):
                for q in rows:
                    v = tuple(q[ix[c]] for c in s)
                    if all(x is not None for x in v):
                        by[v][0][i].append(q)
            at = [BASE.index(c) if c in BASE else len(BASE) + extra[tuple(s)].index(c) for c in s]
            for i, its in enumerate(field):
                for q in its[extra[tuple(s)]]:
                    v = tuple(q[x] for x in at)
                    if all(x is not None for x in v):
                        by[v][1][i].append(q)
            for v, (mine, cells) in by.items():
                key = {**{k: x for k, x in here.items() if not (k == "kind" and "type" in s)}, **dict(zip(s, v))}
                for ph in ("", *(PHASES[self.fmt] if "phase" not in key else ())):
                    m = [[q for q in rows if q[2] == ph] for rows in mine] if ph else mine
                    if not any(m):
                        continue
                    node = [self.side(i, m[i], [q for q in cells[i] if q[2] == ph] if ph else cells[i]) for i in each]
                    if control and not s:
                        for i in each:
                            if len(node[i]) > 2:
                                node[i].append(self.misses(m[i], [q for q in field[i][("shot",)] if not ph or q[2] == ph]))
                    out["|".join(sorted(f"{k}={x}" for k, x in {**key, **({"phase": ph} if ph else {})}.items()))] = node
        return out


# -- the page -------------------------------------------------------------------------------------------------------------

def more_of(s: Sides, nodes: Dict[str, Any], bar: float) -> List[List[List[Any]]]:
    """What each side is given more often than other batters are by the same type of bowler: [[type, length, line, [balls, usual] for each side]], most extra balls first.
    Full tosses are left out: they are mistakes, not plans."""
    ix = {c: COLS.index(c) for c in COLS}
    of = []
    for its in s.field([("length", "line")]):
        grids: List[Dict[Tuple, Dict[Any, int]]] = [defaultdict(lambda: defaultdict(int)) for _ in range(3)]
        for y, place, phase, _, t, length, line, b, *_ in its[("length", "line")]:
            if t and length and line:
                for g, k in zip(grids, ((y, place, phase, t), (y, phase, t), (y, t))):
                    g[k][(length, line)] += b
        of.append((grids, [{k: sum(v.values()) for k, v in g.items()} for g in grids]))
    each = range(len(s.rows))
    due, got = [defaultdict(float) for _ in each], [defaultdict(int) for _ in each]
    for i, own in enumerate(s.rows):
        met = defaultdict(int)
        for q in own:
            t, length, line = q[ix["type"]], q[ix["length"]], q[ix["line"]]
            if t and length and line:
                met[(q[0], q[1], q[2], t)] += q[len(COLS)]
                got[i][(t, length, line)] += q[len(COLS)]
        for (y, place, phase, t), n in met.items():
            for g, total, k in zip(*of[i], ((y, place, phase, t), (y, phase, t), (y, t))):
                if total.get(k, 0) >= ENOUGH:
                    for cut, b in g[k].items():
                        due[i][(t, *cut)] += n * b / total[k]
                    break
    out = []
    for i in each:
        top = [(k, n) for k, n in got[i].items() if k[1] != "FULL_TOSS" and n >= MIN_GROUP_BALLS and due[i][k] and n >= 1.15 * due[i][k] and (n - due[i][k]) / math.sqrt(due[i][k]) / 1.5 >= bar]
        top.sort(key=lambda q: due[i][q[0]] - q[1])
        out.append([[*k, *([got[j][k] if got[j][k] >= MIN_GROUP_BALLS else int(got[j][k] > 0), round(due[j][k], 1)] for j in each)] for k, _ in top[:5]])
    return out


def known(db, fmt: str, scope: str, pids: Sequence[int], spans: Sequence[Tuple[Day, Day]]) -> Dict[str, Any]:
    """The rest of what changed, for one batter: times out by way and where the catches went in each spell, and his places in the order."""
    w = span_of(fmt, scope, spans)
    got = _q(db, fmt, f"""SELECT dd.match_date, SPLIT_PART(LOWER(dd.bowl_kind), ' ', 1), LOWER(dd.dismissal), dd.wagon_x::int, dd.wagon_y::int FROM delivery_details dd
        WHERE {w.sql} AND dd.p_bat = ANY(:me) AND {_OUT}""", **w.params, me=list(pids))
    ways, caught = [defaultdict(int) for _ in spans], [[] for _ in spans]
    for d, kind, how, x, wy in got:
        for i, (a, z) in enumerate(spans):
            if first_day(a) <= d <= last_day(z):
                ways[i][HOW.get(how, "Other")] += 1
                if how == "caught" and x and wy:
                    caught[i].append([kind, x, wy])
    return {"ways": [dict(q) for q in ways], "caught": caught}


def places(db, fmt: str, scope: str, pids: Sequence[int], spans: Sequence[Tuple[Day, Day]]) -> List[Dict[str, int]]:
    """Innings by place in the order, from who faced a ball first."""
    w = span_of(fmt, scope, spans)
    rows = _q(db, fmt, f"""WITH mine AS (SELECT DISTINCT dd.p_match AS m, dd.inns AS i, dd.match_date AS d FROM delivery_details dd WHERE {w.sql} AND dd.p_bat = ANY(:me)),
        seen AS (SELECT a.p_match AS m, a.inns AS i, a.p_bat AS pid, MIN(a.over * 100 + a.ball) AS at FROM delivery_details a JOIN mine ON mine.m = a.p_match AND mine.i = a.inns GROUP BY 1, 2, 3),
        r AS (SELECT m, i, pid, RANK() OVER (PARTITION BY m, i ORDER BY at, pid) AS n FROM seen)
        SELECT mine.d, CASE WHEN r.n <= 2 THEN 'open' WHEN r.n <= 4 THEN '3 or 4' ELSE '5 or lower' END, COUNT(*) FROM r JOIN mine USING (m, i) WHERE r.pid = ANY(:me) GROUP BY 1, 2""", **w.params, me=list(pids))
    out = [defaultdict(int) for _ in spans]
    for d, k, n in rows:
        for i, (a, z) in enumerate(spans):
            if first_day(a) <= d <= last_day(z):
                out[i][k] += int(n)
    return [dict(q) for q in out]


def career(s: Sides, i: int, rows: List[Tuple]) -> Dict[str, Any]:
    """Year by year against pace and spin: {year: [[kind, balls, runs, outs, squares, the field's runs, outs and squares]]}."""
    grid = defaultdict(list)
    for q in s.field([()])[i][()]:
        grid[(q[0], q[3])].append(q)
    mine = defaultdict(list)
    for q in rows:
        mine[(q[0], q[3])].append(q)
    out: Dict[str, Any] = defaultdict(list)
    for (y, kind), own in sorted(mine.items()):
        b, r, w, ss, er, ew, _, es = (s.side(i, own, grid[(y, kind)]) + [None] * 8)[:8]
        if ss is not None and er is not None:
            out[str(y)].append([kind, b, r, w, ss, er, ew, es])
    return dict(out)


OUT_COSTS = {"TEST": 0.30, "T20": 0.0, "ODI": 0.0}   # runs an out is worth, as src/components/look/rows.js prices it (30 runs), a ball counting 1
APART, SHUFFLES, PAIR_SHUFFLES, SURE = 12, 2000, 600, 0.01   # matches either side of a break; how many orders are tried, and the share of them that may break as clearly


def form(s: Sides, db, fmt: str, scope: str, pids: Sequence[int]) -> List[List[Any]]:
    """One batter's whole career by match: [[day, balls, runs, outs, the field's runs, the field's outs]], the field's on the same kind of balls that year."""
    c = {**columns(fmt), **({} if fmt == "TEST" else {"place": "''"})}
    w = where_of(fmt, scope, FIRST[fmt], date.today().year).add("dd.p_bat = ANY(:me)", me=list(pids))
    keys = ("y", "place", "phase", "kind")
    rows = _q(db, fmt, f"SELECT dd.match_date, dd.p_match, {', '.join(f'{c[k]} AS {k}' for k in keys)}, COUNT(*)::int, SUM(COALESCE(dd.batruns, 0))::int, SUM({_OUT}::int)::int FROM delivery_details dd WHERE {w.sql} GROUP BY 1, 2, 3, 4, 5, 6 ORDER BY 1, 2", **w.params)
    grids: List[Dict[Tuple, List[int]]] = [defaultdict(lambda: [0, 0, 0]) for _ in range(3)]
    for y, place, phase, kind, _, b, r, k, *_ in s.field([()])[0][()]:
        for g, at in zip(grids, ((y, place, phase, kind), (y, place, kind), (y, kind))):
            g[at][0], g[at][1], g[at][2] = g[at][0] + b, g[at][1] + r, g[at][2] + k
    out: Dict[Tuple[str, Any], List[Any]] = {}
    for d, m, y, place, phase, kind, b, r, k in rows:
        for g, at, least in zip(grids, ((y, place, phase, kind), (y, place, kind), (y, kind)), (ENOUGH, ENOUGH, YEAR_ENOUGH)):
            n = g.get(at)
            if n and n[0] >= least:
                q = out.setdefault((d, m), [d, 0, 0, 0, 0.0, 0.0])
                for i, v in enumerate((b, r, k, b * n[1] / n[0], b * n[2] / n[0])):
                    q[i + 1] += v
                break
    return [[*q[:4], round(q[4], 1), round(q[5], 2)] for q in out.values()]


def breaks(matches: Sequence[Sequence[Any]], fmt: str) -> List[str]:
    """Where a batter became better or worse, if he did: the first day of up to two new spells. The best place to cut his matches in two, then the clearer best place to
    cut either half, each kept only if the same matches in a shuffled order hardly ever (1 in 100) cut as cleanly somewhere. So it allows for having looked everywhere.
    A rise that is lost again hides from one cut, so where there is none the best two at once are tried, by the same rule."""
    b = np.array([q[1] for q in matches], float)
    v = np.array([q[2] - q[4] - 100 * OUT_COSTS[fmt] * (q[3] - q[5]) for q in matches], float)

    def best(v, b):
        """The clearest cut of each row of v and b: (how clear, where)."""
        cv, cb = np.cumsum(v, axis=-1), np.cumsum(b, axis=-1)
        at = slice(APART - 1, v.shape[-1] - APART)
        x, n = cv[..., at], cb[..., at]
        y, m = cv[..., -1:] - x, cb[..., -1:] - n
        z = np.abs(y / m - x / n) / np.sqrt(1 / n + 1 / m)
        return z.max(axis=-1), z.argmax(axis=-1) + APART

    def cut(lo: int, hi: int):
        if hi - lo < 2 * APART:
            return None
        z, at = best(v[lo:hi], b[lo:hi])
        rng = np.random.default_rng(1)
        order = rng.permuted(np.tile(np.arange(lo, hi), (SHUFFLES, 1)), axis=1)
        return (float(z), lo + int(at)) if (best(v[order], b[order])[0] >= z).mean() <= SURE else None

    def pair(v, b):
        """The clearest two cuts at once of one row: (how clear, the first, the second)."""
        cv, cb = np.append(0, np.cumsum(v)), np.append(0, np.cumsum(b))
        x, n, xn, nn = cv[i], cb[i], cv[-1], cb[-1]
        y, m = cv[j] - x, cb[j] - n
        z = x * x / n + y * y / m + (xn - x - y) ** 2 / (nn - n - m)
        k = int(z.argmax())
        return z[k], int(i[k]), int(j[k])

    if len(b) < 2 * APART:
        return []
    one = cut(0, len(b))
    if not one:
        i, j = np.triu_indices(len(b) + 1, APART)
        keep = (i >= APART) & (j <= len(b) - APART)
        i, j = i[keep], j[keep]
        if not len(i):
            return []
        z, *at = pair(v, b)
        rng, as_clear = np.random.default_rng(1), 0
        for _ in range(PAIR_SHUFFLES):
            o = rng.permutation(len(b))
            as_clear += pair(v[o], b[o])[0] >= z
            if as_clear > SURE * PAIR_SHUFFLES:
                return []
        return [matches[k][0] for k in at]
    more = [q for q in (cut(0, one[1]), cut(one[1], len(b))) if q]
    return sorted({matches[i][0] for i in (one[1], *([max(more)[1]] if more else []))})


PAGE_SETS = ((), ("kind",), ("type",), ("phase",), ("kind", "length"), ("kind", "line"), ("kind", "shot"), ("zone",), ("kind", "zone"), ("type", "length", "line"))


def way(rows: Iterable[Sequence[Any]]) -> str:
    """The way a batter stands, from [(hand, …, balls)]."""
    n = defaultdict(int)
    for q in rows:
        n[q[0]] += q[-1]
    return max(n, key=n.get) if n and max(n, key=n.get) in ("RHB", "LHB") else "RHB"


def default_split(years: Sequence[int]) -> Optional[int]:
    """Where one batter is cut when nobody says: his last three years played in, against everything before."""
    return max(years) - 2 if years and min(years) < max(years) - 2 else None


def days_of(split: Optional[str]) -> List[Day]:
    """'2020', '2025-05-23' or two of them with a comma: the first year or day of each spell after the first. ValueError for anything else."""
    out: List[Day] = [int(d) if len(d) == 4 and d.isdigit() else date.fromisoformat(d).isoformat() for d in (split or "").split(",") if d]
    if len(out) > 2 or any(not 2014 <= int(first_day(d)[:4]) <= 2100 for d in out):
        raise ValueError("not a split")
    return out


def spells(played: Sequence[str], split: Sequence[Day], since: Optional[Day]) -> Optional[List[Tuple[Day, Day]]]:
    """One batter's spells, from the days he played on (in order): whole years where only years were asked for, else days. None when there is nothing before to set him against."""
    years = sorted({int(d[:4]) for d in played})
    if all(isinstance(d, int) for d in (*split, *([since] if since else []))):
        at: List[Day] = sorted({d for d in split if years[0] < d <= years[-1]}) or [d for d in [default_split(years)] if d]
        start: Day = then_from(years, at[0], since) if at else 0
        end: Day = years[-1]
    else:
        at = sorted({first_day(d) for d in split if played[0] < first_day(d) <= played[-1]}) or [first_day(d) for d in [default_split(years)] if d]
        start = next((d for d in played if since and first_day(since) <= d < at[0]), played[0]) if at else 0
        end = played[-1]
    at = [d for d in at if first_day(d) > first_day(start)]
    return list(zip([start, *at], [*map(before, at), end])) if at else None


def build(db, a: str, b: Optional[str], fmt: str, scope: str, since: Optional[Day], split: Optional[str]) -> Dict[str, Any]:
    """b: another batter, over the years from since; left out, a is set against himself either side of split (days_of)."""
    from services.query_builder_v2 import _player_ids

    names = [a, *([b] if b else [])]
    ids = [_player_ids([n], db) or [-1] for n in names]
    shown = [names_of(db, i[:1]).get(i[0]) or n for i, n in zip(ids, names)]
    last = date.today().year
    first = max(int(since or 0), FIRST[fmt]) if b else FIRST[fmt]  # one batter's years are all found, and since is where "then" starts
    out: Dict[str, Any] = {"version": VERSION, "format": fmt, "scope": scope, "names": shown}
    who = [_q(db, fmt, f"SELECT dd.bat_hand, dd.year::int, COUNT(*) FROM delivery_details dd WHERE {w.sql} AND dd.p_bat = ANY(:me) GROUP BY 1, 2", **w.params, me=i) for i in ids for w in [where_of(fmt, scope, first, last)]]
    years = [sorted({y for _, y, _ in q}) for q in who]
    if not all(years):
        return {**out, "missing": [n for n, y in zip(shown, years) if not y]}
    hands = [way(q) for q in who]
    if b:
        spans = [(first, last)] * 2
        sides = [(ids[0], first, last), (ids[1], first, last)]
    else:
        w = where_of(fmt, scope, first, last)
        played = [q[0] for q in _q(db, fmt, f"SELECT DISTINCT dd.match_date FROM delivery_details dd WHERE {w.sql} AND dd.p_bat = ANY(:me) ORDER BY 1", **w.params, me=ids[0])]
        out.update(career=[years[0][0], years[0][-1]], days=[played[0], played[-1]])
        spans = spells(played, days_of(split), since)
        if not spans:
            return {**out, "short": True}
        sides = [(ids[0], *q) for q in spans]
    s = Sides(db, fmt, scope, sides, hands if b else hands * len(sides))
    nodes = s.nodes(PAGE_SETS)
    more = more_of(s, nodes, 2 if fmt == "ODI" else 1)
    wanted = {"|".join(sorted((f"type={t}", f"length={length}", f"line={line}"))) for side in more for t, length, line, *_ in side}
    nodes = {k: v for k, v in nodes.items() if k.count("=") < 3 or k in wanted}
    rest = [known(db, fmt, scope, i, spans) for i in ids]
    outs = db.execute(text(f"SELECT hand, y, way, SUM(n)::int FROM field_outs WHERE fmt = :f AND scope = :s {'AND place = :c' if s.comp else ''} AND y BETWEEN :a AND :z GROUP BY 1, 2, 3"),
                      {"f": fmt, "s": s.keep, "a": s.start, "z": s.end, **({"c": s.comp} if s.comp else {})}).fetchall()
    own = [defaultdict(int) for _ in s.rows]
    for i, rows in enumerate(s.rows):
        for q in rows:
            own[i][q[0]] += q[len(COLS) + 2]
    usual = []
    for i in range(len(s.rows)):  # the field's ways out, a year counting by how often the side was out in it
        total, t = defaultdict(int), defaultdict(float)
        his = [q[1:] for q in outs if q[0] == s.hands[i]]
        for y, _, n in his:
            total[y] += n
        for y, how, n in his:
            if own[i].get(y):
                t[how] += own[i][y] * n / total[y]
        usual.append({k: round(v, 1) for k, v in t.items()})
    if b:
        ways, caught = [q["ways"][i] for i, q in enumerate(rest)], [q["caught"][i] for i, q in enumerate(rest)]
        years_of = [career(s, i, rows) for i, rows in enumerate(s.rows)]
    else:
        ways, caught = rest[0]["ways"], rest[0]["caught"]
        years_of = [career(s, 0, [q for rows in s.rows for q in rows])]
        whole = s if (s.start, s.end) == (years[0][0], years[0][-1]) else Sides(db, fmt, scope, [(ids[0], years[0][0], years[0][-1])], hands)
        out["form"] = form(whole, db, fmt, scope, ids[0])
        out["breaks"] = breaks(out["form"], fmt)
        out["order"] = places(db, fmt, scope, ids[0], spans)
    return {**out, "hands": s.hands, "sides": [list(q) for q in spans], "years": years_of, "nodes": nodes, "more": more, "ways": ways, "usual_ways": usual, "caught": caught}


def then_from(years: Sequence[int], cut: int, since: Optional[int]) -> int:
    """The first year of "then": the one asked for, where he played between it and the cut, else his first."""
    return next((y for y in years if since and since <= y < cut), years[0])


def parse_path(path: str) -> List[Tuple[str, str]]:
    """'kind=pace|length=GOOD_LENGTH' as pairs; ValueError for anything that isn't one of the cuts and its values."""
    shots = set(FAMILIES)
    ok = {"kind": {"pace", "spin"}, "type": {k for k, (_, n) in TYPES.items() if n}, "phase": {p for v in PHASES.values() for p in v}, "length": {"FULL", "GOOD_LENGTH", "SHORT_OF_A_GOOD_LENGTH", "SHORT", "YORKER", "FULL_TOSS"},
          "line": {"OFF", "STUMPS", "LEG"}, "shot": shots, "zone": {str(z) for z in range(1, 9)}}
    out = [tuple(p.split("=", 1)) for p in path.split("|") if p]
    if not out or len(out) > 5 or len({q[0] for q in out}) < len(out) or any(len(q) != 2 or q[1] not in ok.get(q[0], ()) for q in out):
        raise ValueError("not a path")
    return out  # type: ignore[return-value]


def spans_of(years: str) -> List[List[Day]]:
    """'2014-2019,2020-2026' or '2016-04-11:2025-05-22,…', two at a time or three, as each side's first and last; ValueError for anything else."""
    out: List[List[Day]] = []
    for q in years.split(","):
        ends = q.split(":") if ":" in q else q.split("-")
        span: List[Day] = [d for e in ends for d in days_of(e)]
        if len(span) != 2 or len({type(d) for d in span}) > 1 or first_day(span[0]) > last_day(span[1]):
            raise ValueError("years")
        out.append(span)
    if len(out) > 3:
        raise ValueError("years")
    return out


def behind_sets(path: Iterable[Tuple[str, str]]) -> List[Tuple[str, ...]]:
    """What a path can be cut by next: three filters deep, and one more for a bowler, a length and a line. The part of the innings comes on top."""
    have = {k for k, _ in path}
    deep = have - {"phase"}
    spot = {"length", "line"} <= deep and deep & {"kind", "type"} and len(deep) == 3
    if len(deep) >= 3 and not spot:
        return [()]
    return [(), *((k,) for k in DIMS if k not in have and k != "phase" and not (k == "kind" and "type" in have))]


def build_behind(db, a: str, b: Optional[str], fmt: str, scope: str, spans: Sequence[Sequence[Day]], path: str) -> Dict[str, Any]:
    """The nodes behind a row: the path itself and everything one cut further, over all and in each part of the innings."""
    from services.query_builder_v2 import _player_ids

    ids = [_player_ids([n], db) or [-1] for n in (a, *([b] if b else []))]
    sides = [(ids[i if b else 0], *q) for i, q in enumerate(spans)]
    w = span_of(fmt, scope, spans)
    hands = [way(_q(db, fmt, f"SELECT dd.bat_hand, COUNT(*) FROM delivery_details dd WHERE {w.sql} AND dd.p_bat = ANY(:me) GROUP BY 1", **w.params, me=i)) for i in ids]
    pairs = parse_path(path)
    s = Sides(db, fmt, scope, sides, hands if b else hands * len(sides), pairs)
    return {"version": VERSION, "path": path, "nodes": s.nodes(behind_sets(pairs), control=fmt != "T20")}  # T20s' marking of control changed over the years


def get_page(db, a: str, b: Optional[str] = None, fmt: str = "T20", scope: str = "strong", since: Optional[Day] = None, split: Optional[str] = None) -> Dict[str, Any]:
    from services.page_builds import get_or_build

    key = {"kind": "sides_page", "v": VERSION, "a": a.strip(), "b": (b or "").strip(), "fmt": fmt, "scope": "all" if fmt == "TEST" else scope, "since": since, "split": None if b else ",".join(str(d) for d in days_of(split)) or None}
    return get_or_build(db, key, lambda s: build(s, key["a"], key["b"] or None, fmt, key["scope"], key["since"], key["split"]), patience=12)


def get_behind(db, a: str, b: Optional[str], fmt: str, scope: str, spans: Sequence[Sequence[Day]], path: str) -> Dict[str, Any]:
    from services.query_cache import cached_run

    path = "|".join(sorted(path.split("|")))
    scope = "all" if fmt == "TEST" else scope
    key = {"kind": "sides_behind", "v": VERSION, "a": a.strip(), "b": (b or "").strip(), "fmt": fmt, "scope": scope, "spans": [list(q) for q in spans], "path": path}
    return cached_run(db, key, lambda: build_behind(db, key["a"], key["b"] or None, fmt, scope, spans, path))
