"""
Fielding: who catches most, and where catches are taken, in every format.

Counts come from match_fielding and who took each catch from wicket_fielders, both Cricsheet's; it covers about four in
five of our matches. The spot of a catch is the feed's wagon position on the wicket ball (Tests and ODIs from 2005, T20s
from 2015).

The grid is 0-363, a fixed view of the ground: its middle is 181,181, the boundary about 181 out, and the batter stands at
180,164 facing down the page. 0,0 means no position.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import text

from models import INTERNATIONAL_TEAMS_RANKED

BAT = (180, 164)
KEEPER = 75    # behind the bat and this close: keeper, slips, gully
DEEP = 110     # catches fall in two groups in a T20, either side of this distance from the bat
MIN_KEPT = 5   # stumpings that make a player a keeper on the board; so do two catches a match (Buttler: 1 stumping in 57 Tests)
MAP_MIN = 5    # fewer catches with a spot than this is no map
BANDS = (("behind", "Behind the bat"), ("infield", "Infield"), ("deep", "In the deep"))

_R = f"SQRT(POWER(dd.wagon_x - {BAT[0]}, 2) + POWER(dd.wagon_y - {BAT[1]}, 2))"
BAND_SQL = f"(CASE WHEN dd.wagon_y <= {BAT[1]} AND {_R} <= {KEEPER} THEN 'behind' WHEN {_R} < {DEEP} THEN 'infield' ELSE 'deep' END)"
_SPOT = "(COALESCE(dd.wagon_x, 0) <> 0 OR COALESCE(dd.wagon_y, 0) <> 0)"


def _competition(alias: str = "m") -> str:
    from services.query_builder_v2 import competition_canonical_sql
    return competition_canonical_sql(f"{alias}.competition")


def _pin(fmt: str) -> str:
    """The format's matches: Tests have tables of their own, which format_tables puts first."""
    return {"TEST": "m.format = 'TEST'", "ODI": "m.format = 'ODI'"}.get(fmt, "m.format = 'T20'")


def _kept(stumpings: int, catches: int, matches: int) -> bool:
    return stumpings >= MIN_KEPT or catches >= 2 * matches


def leaders(db, fmt: str = "T20", league: Optional[str] = None, limit: int = 25) -> Dict[str, Any]:
    """Most catches, fielders and keepers apart, and how much of the format has fielding."""
    params: Dict[str, Any] = {"league": league} if league else {}
    scope = _pin(fmt) + (f" AND {_competition()} = :league" if league else "")
    rows = db.execute(text(f"""
        SELECT f.pid, COALESCE(MAX(i.display_name), MAX(f.player)) AS player, COUNT(*) AS matches, SUM(f.catches) AS catches,
               SUM(f.stumpings) AS stumpings, SUM(f.run_outs_direct) + SUM(f.run_outs_shared) AS run_outs
        FROM match_fielding f JOIN matches m ON m.id = f.match_id LEFT JOIN player_identity i ON i.pid = f.pid
        WHERE f.pid IS NOT NULL AND {scope}
        GROUP BY f.pid HAVING SUM(f.catches) > 0 ORDER BY SUM(f.catches) DESC, COUNT(*)"""), params).mappings().all()
    held, named, first = db.execute(text(f"""
        SELECT COUNT(*), COUNT(f.match_id), MIN(EXTRACT(YEAR FROM m.date)) FILTER (WHERE f.match_id IS NOT NULL)
        FROM matches m LEFT JOIN (SELECT DISTINCT match_id FROM match_fielding) f ON f.match_id = m.id WHERE {scope}"""), params).one()
    out: Dict[str, Any] = {"fielders": [], "keepers": [], "since": int(first) if first else None,
                           "coverage": round(100 * named / held) if held else 0}
    for r in rows:
        side = out["keepers" if _kept(r["stumpings"], r["catches"], r["matches"]) else "fielders"]
        if len(side) < limit:
            side.append({"player": r["player"], "matches": int(r["matches"]), "catches": int(r["catches"]), "stumpings": int(r["stumpings"]),
                         "run_outs": int(r["run_outs"]), "per_match": round(r["catches"] / r["matches"], 2)})
    return out


def leagues(db) -> List[str]:
    return list(db.execute(text(f"""
        SELECT {_competition()} AS c FROM (SELECT DISTINCT match_id FROM match_fielding) f JOIN matches m ON m.id = f.match_id
        WHERE m.format = 'T20' GROUP BY 1 HAVING COUNT(*) >= 100 ORDER BY COUNT(*) DESC""")).scalars())


def by_format(db) -> List[Dict[str, Any]]:
    """Where catches are taken in each format: the share behind the bat, in the infield and in the deep."""
    out = []
    for fmt, table, pin in (("TEST", "tests.delivery_details", "TRUE"), ("ODI", "delivery_details", "dd.format = 'ODI'"),
                            ("T20", "delivery_details", "dd.format = 'T20' AND dd.gender = 'male'")):
        counts = dict(db.execute(text(f"""SELECT {BAND_SQL} AS b, COUNT(*) FROM {table} dd
            WHERE {pin} AND dd.dismissal = 'caught' AND {_SPOT} GROUP BY 1""")).fetchall())
        total = sum(counts.values())
        if total:
            out.append({"format": fmt, "catches": total, **{k: round(100 * counts.get(k, 0) / total) for k, _ in BANDS}})
    return out


def _pid(db, player: str) -> Optional[int]:
    """The player the site calls this; else the one who has fielded in most matches under it, or under an older spelling."""
    return db.execute(text("""
        SELECT f.pid FROM match_fielding f LEFT JOIN player_identity i ON i.pid = f.pid
        WHERE i.display_name = :n OR f.player = :n
           OR i.display_name = (SELECT alias_name FROM player_alias_unambiguous WHERE player_name = :n LIMIT 1)
        GROUP BY f.pid ORDER BY BOOL_OR(i.display_name = :n) DESC NULLS LAST, COUNT(*) DESC LIMIT 1"""), {"n": player}).scalar()


def player(db, name: str, fmt: str = "T20", comp: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """A fielder's counts, year by year, and where the catches were taken (not those as a substitute, which no record counts)."""
    pid = _pid(db, name)
    if pid is None:
        return None
    more: Dict[str, Any] = {}
    scope = _scope(comp, more) if comp else _pin(fmt)
    since = start_year(db, comp) if comp else None
    if since:
        scope, more["from"] = f"{scope} AND m.date >= make_date(:from, 1, 1)", since
    years = db.execute(text(f"""
        SELECT EXTRACT(YEAR FROM m.date)::int AS year, COUNT(*) AS matches, SUM(f.catches) AS catches, SUM(f.stumpings) AS stumpings,
               SUM(f.run_outs_direct) + SUM(f.run_outs_shared) AS run_outs
        FROM match_fielding f JOIN matches m ON m.id = f.match_id WHERE f.pid = :p AND {scope}
        GROUP BY 1 ORDER BY 1"""), {"p": pid, **more}).mappings().all()
    if not years:
        return None
    spots = db.execute(text(f"""
        SELECT dd.wagon_x AS x, dd.wagon_y AS y, {BAND_SQL} AS band, COUNT(*) AS n
        FROM wicket_fielders w JOIN delivery_details dd ON dd.p_match = w.match_id AND dd.inns = w.inns AND dd.p_out = w.out_pid
        JOIN matches m ON m.id = w.match_id AND {scope}
        WHERE w.pid = :p AND w.kind = 'caught' AND NOT w.substitute AND dd.dismissal = 'caught' AND dd.format = :f AND {_SPOT}
        GROUP BY 1, 2, 3"""), {"p": pid, "f": fmt, **more}).mappings().all()
    plotted = sum(s["n"] for s in spots)
    bands = {k: sum(s["n"] for s in spots if s["band"] == k) for k, _ in BANDS}
    total = {k: sum(int(y[k]) for y in years) for k in ("matches", "catches", "stumpings", "run_outs")}
    return {
        "player": db.execute(text("SELECT display_name FROM player_identity WHERE pid = :p"), {"p": pid}).scalar() or name,
        **total, "per_match": round(total["catches"] / total["matches"], 2), "keeper": is_keeper(fmt, total["matches"], total["catches"], total["stumpings"], bands["behind"], plotted),
        "since": int(years[0]["year"]), "years": [{k: int(v) for k, v in y.items()} for y in years],
        "map": {"points": [{"x": int(s["x"]), "y": int(s["y"]), "n": int(s["n"])} for s in spots], "plotted": plotted,
                "bands": {k: round(100 * v / plotted) for k, v in bands.items()}} if plotted >= MAP_MIN else None,
    }


def names(db, fmt: str = "ALL", at_least: int = 5) -> List[str]:
    """Fielders with a few dismissals to their name, most first: the query builder's list."""
    pin = "" if fmt == "ALL" else f"AND EXISTS (SELECT 1 FROM matches m WHERE m.id = w.match_id AND {_pin(fmt)})"
    return list(db.execute(text(f"""
        SELECT COALESCE(i.display_name, MAX(w.player)) FROM wicket_fielders w LEFT JOIN player_identity i ON i.pid = w.pid
        WHERE w.pid IS NOT NULL AND w.n = 1 {pin} GROUP BY w.pid, i.display_name HAVING COUNT(*) >= :n ORDER BY COUNT(*) DESC"""),
                           {"n": at_least}).scalars())


# --- the Fielding page: one competition's boards -------------------------------------------------------------------------
TOP = 10
BUSY = 0.25   # a rate needs this share of the matches of the tenth-busiest fielder
INTERNATIONAL = {"T20I": "T20", "ODI": "ODI", "TEST": "TEST"}
VERSION = "f5"


def is_keeper(fmt: str, matches: int, catches: int, stumpings: int, behind: int, spots: int) -> bool:
    """A keeper, or a part-time one (Buttler in the IPL). Where catches were taken tells best: De Villiers kept wicket in the IPL
    now and then, with a fifth of his catches behind the bat. In ODIs a slip has as many there, so it takes a stumping too."""
    if catches >= 2 * matches:
        return True
    if fmt == "TEST":  # slips take theirs behind the bat
        return stumpings >= 2
    if fmt == "T20" and stumpings >= max(2, matches / 20):  # positions start in 2015, so earlier keeping shows only here (McCullum)
        return True
    if spots >= 8:
        share = behind / spots
        return share >= 0.3 and stumpings >= 1 or fmt == "T20" and share >= 0.4
    return stumpings >= 1 and stumpings >= matches / 30


NAMED = 87   # a board starts in the first year from which this many matches in 100 name their fielders


def _ranked(comp: str, p: Dict[str, Any]) -> str:
    """T20Is and ODIs rank full members' players, so it is their matches that must be complete."""
    if comp not in ("T20I", "ODI"):
        return ""
    p["full"] = INTERNATIONAL_TEAMS_RANKED[:12]
    return " AND (m.team1 = ANY(:full) OR m.team2 = ANY(:full))"


def start_year(db, comp: str) -> Optional[int]:
    """Early years are patchy (Dravid has 12 Tests before 2006), and a total over them is nobody's record."""
    p: Dict[str, Any] = {}
    scope = _scope(comp, p) + _ranked(comp, p)
    rows = db.execute(text(f"""
        SELECT EXTRACT(YEAR FROM m.date)::int AS y, COUNT(*) AS held, COUNT(f.match_id) AS named
        FROM matches m LEFT JOIN (SELECT DISTINCT match_id FROM match_fielding) f ON f.match_id = m.id
        WHERE {scope} GROUP BY 1 ORDER BY 1"""), p).all()
    for i, r in enumerate(rows):
        held, named = sum(q.held for q in rows[i:]), sum(q.named for q in rows[i:])
        if 100 * r.named >= (NAMED - 7) * r.held and 100 * named >= NAMED * held:
            return int(r.y)
    return int(next((r.y for r in rows if r.named), 0)) or None


def _scope(comp: str, p: Dict[str, Any]) -> str:
    """The matches of a competition: T20Is, ODIs and Tests between any two countries, or one league."""
    if comp in ("ODI", "TEST"):
        return _pin(comp)
    p["comp"] = comp
    return f"{_pin('T20')} AND {_competition()} = :comp"


def boards(db, comp: str) -> Optional[Dict[str, Any]]:
    """Who takes most catches in a competition, in all and a match, who runs most out, the keepers, and who is best behind the bat,
    in the infield and in the deep."""
    p: Dict[str, Any] = {}
    since = start_year(db, comp)
    fmt, scope = INTERNATIONAL.get(comp, "T20"), _scope(comp, p) + _ranked(comp, p)
    if since:
        scope, p["from"] = f"{scope} AND m.date >= make_date(:from, 1, 1)", since
    rows = db.execute(text(f"""
        SELECT f.pid, COALESCE(MAX(i.display_name), MAX(f.player)) AS player, COUNT(*) AS matches, SUM(f.catches) AS catches,
               SUM(f.stumpings) AS stumpings, SUM(f.run_outs_direct) AS direct, SUM(f.run_outs_shared) AS shared, MAX(m.date) AS last
        FROM match_fielding f JOIN matches m ON m.id = f.match_id LEFT JOIN player_identity i ON i.pid = f.pid
        WHERE f.pid IS NOT NULL AND {scope} GROUP BY f.pid"""), p).mappings().all()
    if not rows:
        return None
    held, named, first = db.execute(text(f"""
        SELECT COUNT(*), COUNT(f.match_id), MIN(EXTRACT(YEAR FROM m.date)) FILTER (WHERE f.match_id IS NOT NULL)
        FROM matches m LEFT JOIN (SELECT DISTINCT match_id FROM match_fielding) f ON f.match_id = m.id WHERE {scope}"""), p).one()
    people = [{"player": r["player"], "matches": int(r["matches"]), "catches": int(r["catches"]), "stumpings": int(r["stumpings"]),
               "run_outs": int(r["direct"] + r["shared"]), "direct": int(r["direct"]), "per_match": round(r["catches"] / r["matches"], 2),
               "pid": r["pid"]} for r in rows]
    spots = db.execute(text(f"""
        SELECT w.pid, {BAND_SQL} AS band, COUNT(*) AS n
        FROM wicket_fielders w JOIN matches m ON m.id = w.match_id
        JOIN delivery_details dd ON dd.p_match = w.match_id AND dd.inns = w.inns AND dd.p_out = w.out_pid
        WHERE w.kind = 'caught' AND NOT w.substitute AND w.pid IS NOT NULL AND dd.dismissal = 'caught' AND {_SPOT} AND {scope}
        GROUP BY 1, 2"""), p).mappings().all()
    behind, plotted = {}, {}
    for r in spots:
        plotted[r["pid"]] = plotted.get(r["pid"], 0) + r["n"]
        if r["band"] == "behind":
            behind[r["pid"]] = r["n"]
    for q in people:
        q["keeper"] = is_keeper(fmt, q["matches"], q["catches"], q["stumpings"], behind.get(q["pid"], 0), plotted.get(q["pid"], 0))
    if comp in ("T20I", "ODI"):  # a hundred countries play T20Is: the boards are the full members' players, all their matches counted
        home = dict(db.execute(text(f"""SELECT f.pid, BOOL_OR(f.team = ANY(:full)) FROM match_fielding f JOIN matches m ON m.id = f.match_id
            WHERE f.pid IS NOT NULL AND {scope} GROUP BY f.pid"""), p).fetchall())
        people = [q for q in people if home.get(q["pid"])]
    field = [q for q in people if not q["keeper"]]
    busiest = sorted((q["matches"] for q in field), reverse=True)[:10]
    least = max(5, round(BUSY * busiest[-1])) if busiest else 5
    who = {q["pid"]: q for q in people}
    where = {}
    for k, _ in BANDS:
        best = sorted((s for s in spots if s["band"] == k and s["pid"] in who and not who[s["pid"]]["keeper"]), key=lambda s: -s["n"])[:TOP]
        where[k] = [{"player": who[s["pid"]]["player"], "n": int(s["n"]), "matches": who[s["pid"]]["matches"]} for s in best]
    counted = {k: sum(int(s["n"]) for s in spots if s["band"] == k) for k, _ in BANDS}
    total = sum(counted.values())

    def top(pool, key):
        return [{k: v for k, v in q.items() if k not in ("pid", "keeper")} for q in sorted(pool, key=key)[:TOP]]
    return {
        "version": VERSION, "in": comp, "format": fmt, "since": since or (int(first) if first else None), "matches": int(named),
        "coverage": round(100 * named / held) if held else 0, "least": least,
        "catches": top(field, lambda q: (-q["catches"], q["matches"])),
        "rate": top([q for q in field if q["matches"] >= least], lambda q: (-q["catches"] / q["matches"], -q["matches"])),
        "run_outs": top(field, lambda q: (-q["run_outs"], q["matches"])),
        "keepers": top([q for q in people if q["keeper"]], lambda q: (-(q["catches"] + q["stumpings"]), q["matches"])),
        "where": where, "spots": total, "share": {k: round(100 * v / total) for k, v in counted.items()} if total else None,
    }


def get_boards(db, comp: str) -> Optional[Dict[str, Any]]:
    from database import format_tables
    from services.query_cache import cached_run

    with format_tables(db, INTERNATIONAL.get(comp, "T20")):
        return cached_run(db, {"kind": "fielding_boards", "v": VERSION, "in": comp}, lambda: boards(db, comp) or {}) or None
