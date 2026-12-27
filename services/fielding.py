"""
Fielding: who catches most, and where catches are taken.

Counts come from match_fielding (T20s from 2015, about four in five matches; no ODIs or Tests name the fielder). The spot
of a catch is the feed's wagon position on the wicket ball, in every format; for a T20 catch up to 2025 the older ball
table names the fielder, so the two together give a fielder's own map.

The grid is 0-363, a fixed view of the ground: its middle is 181,181, the boundary about 181 out, and the batter stands at
180,164 facing down the page. 0,0 means no position.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy import text

BAT = (180, 164)
KEEPER = 75    # behind the bat and this close: keeper, slips, gully
DEEP = 110     # catches fall in two groups in a T20, either side of this distance from the bat
MIN_KEPT = 5   # stumpings that make a player a keeper on the board
MAP_MIN = 5    # fewer catches with a spot than this is no map
BANDS = (("behind", "Behind the bat"), ("infield", "Infield"), ("deep", "In the deep"))

_R = f"SQRT(POWER(dd.wagon_x - {BAT[0]}, 2) + POWER(dd.wagon_y - {BAT[1]}, 2))"
BAND_SQL = f"(CASE WHEN dd.wagon_y <= {BAT[1]} AND {_R} <= {KEEPER} THEN 'behind' WHEN {_R} < {DEEP} THEN 'infield' ELSE 'deep' END)"
_SPOT = "(COALESCE(dd.wagon_x, 0) <> 0 OR COALESCE(dd.wagon_y, 0) <> 0)"


def _competition(alias: str = "m") -> str:
    from services.query_builder_v2 import competition_canonical_sql
    return competition_canonical_sql(f"{alias}.competition")


def _scope(league: Optional[str], since: Optional[date], params: Dict[str, Any]) -> str:
    where = ["m.format = 'T20'"]
    if league:
        where.append(f"{_competition()} = :league")
        params["league"] = league
    if since:
        where.append("m.date >= :since")
        params["since"] = since
    return " AND ".join(where)


def leaders(db, league: Optional[str] = None, since: Optional[date] = None, limit: int = 25) -> Dict[str, Any]:
    """Most catches, fielders and keepers apart."""
    params: Dict[str, Any] = {}
    rows = db.execute(text(f"""
        SELECT f.pid, COALESCE(MAX(i.display_name), MAX(f.player)) AS player, COUNT(*) AS matches, SUM(f.catches) AS catches,
               SUM(f.stumpings) AS stumpings, SUM(f.run_outs_direct) AS direct, SUM(f.run_outs_shared) AS shared
        FROM match_fielding f JOIN matches m ON m.id = f.match_id LEFT JOIN player_identity i ON i.pid = f.pid
        WHERE f.pid IS NOT NULL AND {_scope(league, since, params)}
        GROUP BY f.pid HAVING SUM(f.catches) > 0 ORDER BY SUM(f.catches) DESC, COUNT(*)"""), params).mappings().all()
    out = {"fielders": [], "keepers": []}
    for r in rows:
        side = out["keepers" if r["stumpings"] >= MIN_KEPT else "fielders"]
        if len(side) < limit:
            side.append({"player": r["player"], "matches": int(r["matches"]), "catches": int(r["catches"]), "stumpings": int(r["stumpings"]),
                         "run_outs": int(r["direct"]) + int(r["shared"]), "per_match": round(r["catches"] / r["matches"], 2)})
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
    """The player who has fielded in most matches under this name, by the site's spelling or an older one."""
    return db.execute(text("""
        SELECT f.pid FROM match_fielding f LEFT JOIN player_identity i ON i.pid = f.pid
        WHERE i.display_name = :n OR f.player = :n
           OR i.display_name = (SELECT alias_name FROM player_alias_unambiguous WHERE player_name = :n LIMIT 1)
        GROUP BY f.pid ORDER BY COUNT(*) DESC LIMIT 1"""), {"n": player}).scalar()


def player(db, name: str) -> Optional[Dict[str, Any]]:
    """A fielder's counts, year by year, and where the catches were taken."""
    pid = _pid(db, name)
    if pid is None:
        return None
    years = db.execute(text("""
        SELECT EXTRACT(YEAR FROM m.date)::int AS year, COUNT(*) AS matches, SUM(f.catches) AS catches, SUM(f.stumpings) AS stumpings,
               SUM(f.run_outs_direct) + SUM(f.run_outs_shared) AS run_outs
        FROM match_fielding f JOIN matches m ON m.id = f.match_id WHERE f.pid = :p AND m.format = 'T20'
        GROUP BY 1 ORDER BY 1"""), {"p": pid}).mappings().all()
    if not years:
        return None
    # A ball isn't numbered the same way in the two tables (wides), so catches pair up by their order within the over.
    # Only his matches, so a namesake elsewhere can't be mixed in.
    spots = db.execute(text(f"""
        WITH his AS (SELECT match_id FROM match_fielding WHERE pid = :p AND catches > 0),
        named AS (
            SELECT d.match_id, d.innings, d.over, d.fielder, ROW_NUMBER() OVER (PARTITION BY d.match_id, d.innings, d.over ORDER BY d.ball, d.id) AS k,
                   COUNT(*) OVER (PARTITION BY d.match_id, d.innings, d.over) AS n
            FROM deliveries d JOIN his ON his.match_id = d.match_id WHERE d.wicket_type IN ('caught', 'caught and bowled')
        ), seen AS (
            SELECT dd.p_match, dd.inns, dd.over, dd.wagon_x, dd.wagon_y, {BAND_SQL} AS band, {_SPOT} AS has_spot,
                   ROW_NUMBER() OVER (PARTITION BY dd.p_match, dd.inns, dd.over ORDER BY dd.ball_id, dd.id) AS k,
                   COUNT(*) OVER (PARTITION BY dd.p_match, dd.inns, dd.over) AS n
            FROM delivery_details dd JOIN his ON his.match_id = dd.p_match WHERE LOWER(dd.dismissal) IN ('caught', 'caught and bowled')
        )
        SELECT s.wagon_x AS x, s.wagon_y AS y, s.band, COUNT(*) AS n
        FROM named d JOIN seen s ON s.p_match = d.match_id AND s.inns = d.innings AND s.over = d.over AND s.k = d.k AND s.n = d.n
        LEFT JOIN player_alias_unambiguous a ON a.player_name = d.fielder
        WHERE s.has_spot AND COALESCE(a.alias_name, d.fielder) IN (
            SELECT display_name FROM player_identity WHERE pid = :p UNION SELECT player FROM match_fielding WHERE pid = :p)
        GROUP BY 1, 2, 3"""), {"p": pid}).mappings().all()
    plotted = sum(s["n"] for s in spots)
    bands = {k: sum(s["n"] for s in spots if s["band"] == k) for k, _ in BANDS}
    total = {k: sum(int(y[k]) for y in years) for k in ("matches", "catches", "stumpings", "run_outs")}
    return {
        "player": db.execute(text("SELECT display_name FROM player_identity WHERE pid = :p"), {"p": pid}).scalar() or name,
        **total, "per_match": round(total["catches"] / total["matches"], 2), "keeper": total["stumpings"] >= MIN_KEPT,
        "since": int(years[0]["year"]), "years": [{k: int(v) for k, v in y.items()} for y in years],
        "map": {"points": [{"x": int(s["x"]), "y": int(s["y"]), "n": int(s["n"])} for s in spots], "plotted": plotted,
                "bands": {k: round(100 * v / plotted) for k, v in bands.items()}} if plotted >= MAP_MIN else None,
    }
