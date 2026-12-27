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


def player(db, name: str, fmt: str = "T20") -> Optional[Dict[str, Any]]:
    """A fielder's counts, year by year, and where the catches were taken (not those as a substitute, which no record counts)."""
    pid = _pid(db, name)
    if pid is None:
        return None
    years = db.execute(text(f"""
        SELECT EXTRACT(YEAR FROM m.date)::int AS year, COUNT(*) AS matches, SUM(f.catches) AS catches, SUM(f.stumpings) AS stumpings,
               SUM(f.run_outs_direct) + SUM(f.run_outs_shared) AS run_outs
        FROM match_fielding f JOIN matches m ON m.id = f.match_id WHERE f.pid = :p AND {_pin(fmt)}
        GROUP BY 1 ORDER BY 1"""), {"p": pid}).mappings().all()
    if not years:
        return None
    spots = db.execute(text(f"""
        SELECT dd.wagon_x AS x, dd.wagon_y AS y, {BAND_SQL} AS band, COUNT(*) AS n
        FROM wicket_fielders w JOIN delivery_details dd ON dd.p_match = w.match_id AND dd.inns = w.inns AND dd.p_out = w.out_pid
        WHERE w.pid = :p AND w.kind = 'caught' AND NOT w.substitute AND dd.dismissal = 'caught' AND dd.format = :f AND {_SPOT}
        GROUP BY 1, 2, 3"""), {"p": pid, "f": fmt}).mappings().all()
    plotted = sum(s["n"] for s in spots)
    bands = {k: sum(s["n"] for s in spots if s["band"] == k) for k, _ in BANDS}
    total = {k: sum(int(y[k]) for y in years) for k in ("matches", "catches", "stumpings", "run_outs")}
    return {
        "player": db.execute(text("SELECT display_name FROM player_identity WHERE pid = :p"), {"p": pid}).scalar() or name,
        **total, "per_match": round(total["catches"] / total["matches"], 2), "keeper": _kept(total["stumpings"], total["catches"], total["matches"]),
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
