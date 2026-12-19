"""The Lineup Lab's data (/team-builder): every IPL 2027 squad with each player's phase numbers, and the IPL baselines the
page scores a lineup against. The browser does the scoring (src/utils/lineupModel.js), so a swap or a drag costs nothing here.

The model, in one paragraph. Every men's T20 ball since 2024 in the strong competitions (T20Is only between full members)
counts. A player's runs per ball in each phase are rated against par in the competition and phase each ball came from
(e = the balls times that competition-phase's average), so 140 in the Blast and 160 in the IPL can mean the same thing,
and the page puts the ratio on the IPL's scale with K balls of par mixed in (small samples lean towards par). Batting: a
slot's runs are its usual IPL balls in each over (occ, by batting position) times the batter's rate against that slot's
par. Bowling: six times the bowler's rate against the IPL's par for the phase, per over. The page recentres on the mean
of the ten default XIIs, so the headline reads "runs a match against the average IPL 2027 side".

What counts, and how hard each rating leans on par, was chosen by a test (LINEUP_LAB_PLAN.md, "How the model was
tested"): ratings built on data before IPL 2025 and 2026 against what happened in those seasons. A batter's dismissals
count (each at WICKET_RUNS for its phase); a bowler's wickets don't (they didn't repeat from one season to the next).

Who bowls: the page's default plan predicts the captain from each player's usage (his overs per innings and the phases
he bowls, every complete innings with a known XI since 2024) and the real spreads of IPL innings (templates).

Five grouped queries, each one pass over the window; cached per data version (the nightly load bumps it) and warmed by
scripts/warm_lineup_lab.py, so no visitor waits on a cold build.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "data/lineup/ipl_2027_xii.json"
BUILD_VERSION = "2026-12-19a"  # bump when the JSON's shape or rules change (it is part of the cache key)

SINCE = "2024-01-01"
STRONG = ("IPL", "T20I", "BBL", "PSL", "SA20", "ILT20", "CPL", "MLC", "T20 Blast", "SMAT", "Super Smash", "LPL", "BPL")
FULL_MEMBERS = ("India", "Australia", "England", "South Africa", "New Zealand", "Pakistan", "Sri Lanka", "West Indies",
                "Bangladesh", "Afghanistan", "Zimbabwe", "Ireland")
SPIN = ("SLA", "LBG", "LWS", "OB", "LB", "OB/LB", "RM/OB", "LBG/OB")
PHASES = ("pp", "mid", "death")
CLEAN = "regexp_replace(regexp_replace(display_name, E'\\u00a0', ' ', 'g'), ' {2,}', ' ', 'g')"  # services/auctions.py
# What a wicket costs the batting side, by phase: IPL first innings 2024-26, the runs still to come regressed on wickets
# down at the start of each over, averaged over the phase's overs.
WICKET_RUNS = {"pp": 17.0, "mid": 8.3, "death": 2.3}
# The same fit on the 328 first innings of T20Is between full members since SINCE (19 Dec 2026; bootstrap 90% ranges
# 7.1-17.4, 3.1-7.0, 0.7-2.2): lower-scoring sides have fewer runs to lose.
T20I_WICKET_RUNS = {"pp": 12.5, "mid": 5.3, "death": 1.5}

# One CTE every query shares: the window, a competition without its year ("CPL 2024" -> "CPL"), the phase, and the flags.
WINDOW = f"""
    WITH w AS (
        SELECT id, p_match, inns, over, p_bat, p_bowl, p_out, team_bowl, batruns, bowlruns, out, dismissal,
               regexp_replace(competition, ' [0-9]{{4}}$', '') AS comp,
               CASE WHEN over <= 5 THEN 'pp' WHEN over <= 14 THEN 'mid' ELSE 'death' END AS ph,
               COALESCE(wide, 0) = 0 AS faced,
               COALESCE(wide, 0) = 0 AND COALESCE(noball, 0) = 0 AS legal,
               LOWER(COALESCE(out, '')) = 'true' AND COALESCE(dismissal, '') !~* 'run out|retired|obstruct' AS wkt,
               LOWER(COALESCE(out, '')) = 'true' AND p_out = p_bat AND COALESCE(dismissal, '') !~* 'retired' AS dis
        FROM delivery_details
        WHERE format = 'T20' AND gender = 'male' AND match_date >= '{SINCE}'
          AND regexp_replace(competition, ' [0-9]{{4}}$', '') = ANY(:strong)
          AND (regexp_replace(competition, ' [0-9]{{4}}$', '') <> 'T20I'
               OR (team_bat = ANY(:full) AND team_bowl = ANY(:full)))
    )"""


def _params(**kw) -> Dict[str, Any]:
    return {"strong": list(STRONG), "full": list(FULL_MEMBERS), **kw}


def _squads(db) -> Dict[str, Dict[str, Any]]:
    from services.ipl_squads import squad
    from services.squad_view import TEAMS

    return {c: {"name": v["name"], "players": list(squad(db, c).values())} for c, v in TEAMS.items()}


def base(db, home: str = "IPL") -> Dict[str, Any]:
    """The home competition's baselines (the IPL's, or T20Is between full members): balls faced per innings by batting position x over (occ), par runs per ball by position and
    phase (posrpb), by phase (batrpb), conceded per legal ball by phase (bowl_rpb) and per over (conc_over)."""
    q = WINDOW + """,
    ipl AS (SELECT * FROM w WHERE comp = :home),
    pos AS (SELECT p_match, inns, p_bat, RANK() OVER (PARTITION BY p_match, inns ORDER BY MIN(id)) AS pos
            FROM ipl WHERE faced GROUP BY p_match, inns, p_bat)
    SELECT pos.pos, ipl.over, COUNT(*) AS b, SUM(ipl.batruns) AS r
    FROM ipl JOIN pos USING (p_match, inns, p_bat) WHERE ipl.faced AND pos.pos <= 11 GROUP BY 1, 2"""
    rows = db.execute(text(q), _params(home=home)).fetchall()
    meta = db.execute(text(WINDOW + """
        SELECT COUNT(DISTINCT (p_match, inns)) AS n FROM w WHERE comp = :home"""), _params(home=home)).scalar()
    overs = db.execute(text(WINDOW + """
        SELECT over, ph, COUNT(DISTINCT (p_match, inns)) AS n, SUM(bowlruns) AS r, COUNT(*) FILTER (WHERE legal) AS b
        FROM w WHERE comp = :home GROUP BY 1, 2"""), _params(home=home)).fetchall()

    n = float(meta or 1)
    occ = [[0.0] * 20 for _ in range(11)]
    pb: Dict[str, List[float]] = {}
    ph_bat: Dict[str, List[float]] = {}
    for pos, over, b, r in rows:
        if over is None or not 0 <= over < 20:
            continue
        occ[pos - 1][over] = round(b / n, 4)
        ph = "pp" if over <= 5 else "mid" if over <= 14 else "death"
        k = f"{pos}|{ph}"
        pb.setdefault(k, [0, 0])
        pb[k][0] += b
        pb[k][1] += r
        ph_bat.setdefault(ph, [0, 0])
        ph_bat[ph][0] += b
        ph_bat[ph][1] += r
    conc, bowl = {}, {}
    for over, ph, n_inns, r, b in overs:
        if over is None or not 0 <= over < 20:
            continue
        conc[str(over)] = round(r / n_inns, 3)
        bowl.setdefault(ph, [0, 0])
        bowl[ph][0] += b
        bowl[ph][1] += r
    return {
        "occ": occ,
        "posrpb": {k: round(r / b, 4) for k, (b, r) in pb.items() if b},
        "batrpb": {k: round(r / b, 4) for k, (b, r) in ph_bat.items() if b},
        "bowl_rpb": {k: round(r / b, 4) for k, (b, r) in bowl.items() if b},
        "conc_over": conc,
        "innings": int(n),
    }


def players(db, pids: List[int], home: str = "IPL") -> Dict[int, Dict[str, Any]]:
    """Each player's phase numbers since 2024, all strong competitions: bat[ph] = [balls, runs, outs, expected runs],
    dis[ph] = [outs, expected outs] and bowl[ph] = [legal balls, runs, dots, wickets, expected runs], where expected =
    each ball at its competition-phase par; how often he bats in each position; his bowling style and batting hand.
    Also returns the home competition's dismissals per ball faced by phase (the par the page rates outs against)."""
    bat = db.execute(text(WINDOW + """
        SELECT p_bat, comp, ph, COUNT(*) AS b, SUM(batruns) AS r, COUNT(*) FILTER (WHERE dis) AS o
        FROM w WHERE faced AND p_bat IS NOT NULL GROUP BY 1, 2, 3"""), _params()).fetchall()
    bowl = db.execute(text(WINDOW + """
        SELECT p_bowl, comp, ph, COUNT(*) FILTER (WHERE legal) AS b, SUM(bowlruns) AS r,
               COUNT(*) FILTER (WHERE legal AND bowlruns = 0) AS d, COUNT(*) FILTER (WHERE wkt) AS wk
        FROM w WHERE p_bowl IS NOT NULL GROUP BY 1, 2, 3"""), _params()).fetchall()

    # Par for each competition and phase, from every player's balls (the whole window, not just the squads).
    cb: Dict[tuple, List[float]] = {}
    for _, comp, ph, b, r, o in bat:
        cb.setdefault((comp, ph), [0, 0, 0])
        cb[(comp, ph)][0] += b
        cb[(comp, ph)][1] += r
        cb[(comp, ph)][2] += o
    cw: Dict[tuple, List[float]] = {}
    for _, comp, ph, b, r, _d, _w in bowl:
        cw.setdefault((comp, ph), [0, 0])
        cw[(comp, ph)][0] += b
        cw[(comp, ph)][1] += r
    cbat = {k: r / b for k, (b, r, _o) in cb.items() if b}
    cout = {k: o / b for k, (b, _r, o) in cb.items() if b}
    cbowl = {k: r / b for k, (b, r) in cw.items() if b}

    want = set(pids)
    out: Dict[int, Dict[str, Any]] = {p: {"bat": {}, "dis": {}, "bowl": {}, "pos": {}} for p in want}
    for pid, comp, ph, b, r, o in bat:
        if pid not in want:
            continue
        x = out[pid]["bat"].setdefault(ph, [0, 0, 0, 0.0])
        x[0] += b
        x[1] += r
        x[2] += o
        x[3] += b * cbat.get((comp, ph), 0)
        y = out[pid]["dis"].setdefault(ph, [0, 0.0])
        y[0] += o
        y[1] += b * cout.get((comp, ph), 0)
    for pid, comp, ph, b, r, d, wk in bowl:
        if pid not in want:
            continue
        x = out[pid]["bowl"].setdefault(ph, [0, 0, 0, 0, 0.0])
        x[0] += b
        x[1] += r
        x[2] += d
        x[3] += wk
        x[4] += b * cbowl.get((comp, ph), 0)
    for p in out.values():
        for side in ("bat", "bowl"):
            for v in p[side].values():
                v[-1] = round(v[-1], 1)
        for v in p["dis"].values():
            v[-1] = round(v[-1], 2)

    if want:
        pos = db.execute(text(WINDOW + """,
            f AS (SELECT p_match, inns, p_bat, RANK() OVER (PARTITION BY p_match, inns ORDER BY MIN(id)) AS pos
                  FROM w WHERE faced GROUP BY p_match, inns, p_bat)
            SELECT p_bat, LEAST(pos, 11), COUNT(*) FROM f WHERE p_bat = ANY(:p) GROUP BY 1, 2"""),
                         _params(p=list(want))).fetchall()
        for pid, k, c in pos:
            out[pid]["pos"][str(k)] = int(c)
        looks = db.execute(text("""
            SELECT pid, MAX(style) AS style, MAX(kind) AS kind, MAX(hand) AS hand FROM (
                SELECT p_bowl AS pid, MODE() WITHIN GROUP (ORDER BY bowl_style) AS style,
                       MODE() WITHIN GROUP (ORDER BY bowl_kind) AS kind, NULL AS hand
                FROM delivery_details WHERE p_bowl = ANY(:p) AND match_date >= '2022-01-01' GROUP BY 1
                UNION ALL
                SELECT p_bat, NULL, NULL, MODE() WITHIN GROUP (ORDER BY bat_hand)
                FROM delivery_details WHERE p_bat = ANY(:p) AND match_date >= '2022-01-01' GROUP BY 1) x
            GROUP BY pid"""), {"p": list(want)}).fetchall()
        for pid, style, kind, hand in looks:
            out[pid]["style"] = style or ""
            out[pid]["spin"] = (style or "") in SPIN or (kind or "").lower().startswith("spin")
            out[pid]["hand"] = (hand or "")[:3]
    dis_rate = {ph: round(cout.get((home, ph), 0), 5) for ph in PHASES}
    return out, dis_rate


def usage(db, pids: List[int], home: str = "IPL", known: Dict[tuple, List[int]] = None):
    """How each player is used, and how sides in the home competition share out their overs. From every complete innings
    (all 20 overs) with a known XI since SINCE: use[pid] = {k: [elsewhere, home] counts of innings in which he bowled 0..4
    overs, ph: [elsewhere, home] overs by phase}; prior = the share of all XI players' innings at 0..4 overs; templates = per
    complete home innings, which bowler (numbered 0.. in order of appearance) bowled each over. In T20Is a complete innings
    counts as a template even without a known XI (Afghanistan's recent XIs aren't recorded): a spread doesn't need one.
    known: XIs to use where match_players has none, {(match id, team): [pid, ...]} (the T20I XIs rebuilt from the ball by
    ball, so Afghanistan's players have T20I usage too)."""
    rows = db.execute(text(WINDOW + """
        SELECT p_match, inns, comp, MIN(team_bowl), over, p_bowl, COUNT(*) FROM w
        WHERE over BETWEEN 0 AND 19 AND inns IN (1, 2) AND p_bowl IS NOT NULL GROUP BY 1, 2, 3, 5, 6"""),
                      _params()).fetchall()
    inns: Dict[tuple, Dict[str, Any]] = {}
    most: Dict[tuple, int] = {}
    for m, i, comp, team, over, pb, n in rows:
        x = inns.setdefault((m, i), {"comp": comp, "team": team, "ov": [None] * 20})
        if n > most.get((m, i, over), 0):  # a change of bowler mid-over: the one who bowled most of it
            most[(m, i, over)] = n
            x["ov"][over] = pb
    full = {k: v for k, v in inns.items() if all(o is not None for o in v["ov"])}
    xis = db.execute(text("""
        SELECT mp.match_id, mp.team, mp.player FROM match_players mp WHERE mp.match_id = ANY(:m)"""),
                     {"m": sorted({str(m) for m, _ in full})}).fetchall()
    names = dict(db.execute(text("""
        SELECT name, MIN(pid) FROM (
            SELECT bat AS name, p_bat AS pid FROM delivery_details WHERE match_date >= :since AND p_bat IS NOT NULL
            UNION ALL SELECT bowl, p_bowl FROM delivery_details WHERE match_date >= :since AND p_bowl IS NOT NULL) x
        GROUP BY name"""), {"since": SINCE}).fetchall())
    side: Dict[tuple, List[Any]] = {}
    for m, team, player in xis:
        side.setdefault((str(m), team), []).append(names.get(player))
    for k, xi in (known or {}).items():
        side.setdefault(k, list(xi))

    want = set(pids)
    use: Dict[int, Dict[str, Any]] = {}
    prior = [0] * 5
    templates = []
    for (m, i), x in sorted(full.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        ipl = 1 if x["comp"] == home else 0
        xi = side.get((str(m), x["team"]))
        if not xi or not all(xi):  # an unknown XI, or a player we can't place: his zeros would be lost
            if ipl and home != "IPL":
                ids0: Dict[int, int] = {}
                templates.append([ids0.setdefault(p, len(ids0)) for p in x["ov"]])
            continue
        cnt: Dict[int, List[int]] = {}
        for o, p in enumerate(x["ov"]):
            cnt.setdefault(p, [0, 0, 0])[0 if o <= 5 else 1 if o <= 14 else 2] += 1
        for p in xi:
            c = cnt.get(p, [0, 0, 0])
            k = min(4, sum(c))
            prior[k] += 1
            if p in want:
                u = use.setdefault(p, {"k": [[0] * 5, [0] * 5], "ph": [[0] * 3, [0] * 3]})
                u["k"][ipl][k] += 1
                for j in range(3):
                    u["ph"][ipl][j] += c[j]
        if ipl:
            ids: Dict[int, int] = {}
            templates.append([ids.setdefault(p, len(ids)) for p in x["ov"]])
    total = sum(prior) or 1
    return use, [round(y / total, 4) for y in prior], templates


def defaults() -> Dict[str, Dict[str, Any]]:
    with open(DEFAULTS) as f:
        return json.load(f)


def _fill(rows: List[Dict[str, Any]], xi: List[str], sub):
    """A default XII that lost a player (traded, released, renamed) is topped up from the squad: the busiest players by
    balls since SINCE, four overseas at most, until there are 11 and a 12th."""
    os_ = {r["n"]: r["os"] for r in rows}
    balls = {r["n"]: sum(v[0] for side in ("bat", "bowl") for v in r[side].values()) for r in rows}
    xi = list(xi)
    for r in sorted(rows, key=lambda r: -balls[r["n"]]):
        if len(xi) >= 11 and sub:
            break
        n = r["n"]
        if n in xi or n == sub or (os_[n] and sum(os_[x] for x in xi + ([sub] if sub else [])) >= 4):
            continue
        if len(xi) < 11:
            xi.append(n)
        else:
            sub = n
    return xi, sub


# The T20I sides (LINEUP_LAB_PLAN.md L8): the twelve full members. A side's pool is everyone who has played a T20I for it
# since the 2024 World Cup; its default XI is its most-picked players lately, in their usual order. No impact sub.
NATIONS = {"IND": "India", "AUS": "Australia", "ENG": "England", "SA": "South Africa", "NZ": "New Zealand",
           "PAK": "Pakistan", "SL": "Sri Lanka", "WI": "West Indies", "BAN": "Bangladesh", "AFG": "Afghanistan",
           "ZIM": "Zimbabwe", "IRE": "Ireland"}
CYCLE = "2024-07-01"  # the day after the 2024 World Cup final
# Picking the default XI, a match counts half as much for each year it is old. Checked by eye on the twelve sides (19 Dec):
# a 180-day half-life picks the second-string sides of the latest tours (Australia's Harper, Chaudhary and Davies), a year
# picks the World Cup sides. Readers can change it; it's a starting point, not a prediction.
HALF_LIFE_DAYS = 365


def _nations(db) -> tuple:
    """Every T20I XI each full member has fielded since CYCLE, newest first: [(date, [(pid, name), ...] in batting order)],
    and the same XIs by (match id, team) as pids.
    From match_players where the XI is recorded; otherwise (Afghanistan's recent matches, for one) from the ball by ball:
    the batters in the order they came in, then those who only bowled."""
    full = list(NATIONS.values())
    ms = db.execute(text("""
        SELECT id, date FROM matches WHERE format = 'T20' AND gender = 'male' AND match_type = 'international'
          AND competition = 'T20I' AND date >= :c AND (team1 = ANY(:fm) OR team2 = ANY(:fm))"""),
                    {"c": CYCLE, "fm": full}).fetchall()
    when = {str(m): d for m, d in ms}
    ids = sorted(when)
    listed = db.execute(text("""
        SELECT match_id, team, position, pid, player FROM match_players WHERE match_id = ANY(:m) AND team = ANY(:fm)"""),
                        {"m": ids, "fm": full}).fetchall()
    balls = db.execute(text("""
        SELECT p_match, team_bat, p_bat, MIN(bat) AS name, MIN(id) AS first FROM delivery_details
        WHERE p_match = ANY(:m) AND team_bat = ANY(:fm) AND p_bat IS NOT NULL GROUP BY 1, 2, 3
        UNION ALL
        SELECT p_match, team_bowl, p_bowl, MIN(bowl), NULL FROM delivery_details
        WHERE p_match = ANY(:m) AND team_bowl = ANY(:fm) AND p_bowl IS NOT NULL GROUP BY 1, 2, 3"""),
                      {"m": ids, "fm": full}).fetchall()
    seen: Dict[tuple, Dict[int, tuple]] = {}
    for m, team, pid, name, first in balls:
        x = seen.setdefault((str(m), team), {})
        old = x.get(pid)
        x[pid] = (name, first if first is not None else (old[1] if old else None))
    names = dict(db.execute(text(f"""SELECT pid, {CLEAN} FROM player_identity WHERE pid = ANY(:p)"""),
                            {"p": sorted({int(p) for x in seen.values() for p in x} | {int(r[3]) for r in listed if r[3]})}).fetchall())
    xis: Dict[tuple, List[tuple]] = {}
    for m, team, pos, pid, player in sorted(listed, key=lambda r: (str(r[0]), r[1], r[2] or 99)):
        if not pid:  # an unplaced name: take the id he played under in this match, if the name matches
            pid = next((p for p, (n, _f) in seen.get((str(m), team), {}).items() if n == player), None)
        if pid:
            xis.setdefault((str(m), team), []).append((int(pid), names.get(int(pid)) or player))
    for (m, team), x in seen.items():
        if (m, team) in xis:
            continue
        order = sorted(x.items(), key=lambda kv: (kv[1][1] is None, kv[1][1] or 0))
        xis[(m, team)] = [(int(p), names.get(int(p)) or n) for p, (n, _f) in order]
    out: Dict[str, Dict[str, Any]] = {}
    for code, team in NATIONS.items():
        games = sorted(((when[m], xi) for (m, t), xi in xis.items() if t == team), key=lambda g: g[0], reverse=True)
        out[code] = {"name": team, "games": games}
    return out, {k: [p for p, _n in xi] for k, xi in xis.items()}


def _pick(games: List[tuple]) -> tuple:
    """A side's pool and default XI from its T20Is, newest first: the eleven most picked (each match weighted by its age,
    HALF_LIFE_DAYS), in their usual order (their average place in the batting order, weighted the same way)."""
    w: Dict[int, float] = {}
    at: Dict[int, float] = {}
    caps: Dict[int, int] = {}
    last: Dict[int, str] = {}
    name: Dict[int, str] = {}
    newest = games[0][0] if games else None
    for d, xi in games:
        f = 0.5 ** ((newest - d).days / HALF_LIFE_DAYS)
        for j, (pid, n) in enumerate(xi):
            w[pid] = w.get(pid, 0) + f
            at[pid] = at.get(pid, 0) + f * (j + 1)
            caps[pid] = caps.get(pid, 0) + 1
            last.setdefault(pid, str(d))
            name.setdefault(pid, n)
    top = sorted(w, key=lambda p: -w[p])[:11]
    xi = sorted(top, key=lambda p: at[p] / w[p])
    pool = [{"pid": p, "name": name[p], "caps": caps[p], "last": last[p]} for p in sorted(w, key=lambda p: -w[p])]
    return pool, [name[p] for p in xi]


def build_t20i(db) -> Dict[str, Any]:
    """The T20I sides: the same shape as build(), on T20I baselines (between full members), with an XI and no sub."""
    sides, known = _nations(db)
    picked = {c: _pick(v["games"]) for c, v in sides.items()}
    pids = sorted({p["pid"] for pool, _ in picked.values() for p in pool})
    stats, dis_rate = players(db, pids, home="T20I")
    use, use_prior, templates = usage(db, pids, home="T20I", known=known)
    teams = {}
    for code, (pool, xi) in picked.items():
        if len(xi) < 11:
            continue
        rows = []
        for p in pool:
            s_ = stats.get(p["pid"]) or {}
            rows.append({"n": p["name"], "pid": p["pid"], "os": False, "caps": p["caps"], "last": p["last"],
                         "hand": s_.get("hand", ""), "style": s_.get("style", ""), "spin": bool(s_.get("spin")),
                         "bat": s_.get("bat", {}), "dis": s_.get("dis", {}), "bowl": s_.get("bowl", {}),
                         "pos": s_.get("pos", {}), "use": use.get(p["pid"])})
        teams[code] = {"name": sides[code]["name"], "squad": rows, "xi": xi, "sub": None}
    b = base(db, home="T20I")
    b.update({"dis_rate": dis_rate, "wicket_runs": T20I_WICKET_RUNS, "use_prior": use_prior, "templates": templates})
    return {"build": BUILD_VERSION, "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "since": SINCE,
            "comp": "t20i", "cycle": CYCLE, "base": b, "teams": teams}


def build(db) -> Dict[str, Any]:
    sq = _squads(db)
    pids = sorted({p["pid"] for t in sq.values() for p in t["players"] if p.get("pid")})
    stats, dis_rate = players(db, pids)
    use, use_prior, templates = usage(db, pids)
    xii = defaults()
    teams = {}
    for code, t in sq.items():
        rows = []
        for p in t["players"]:
            s = stats.get(p.get("pid")) or {}
            rows.append({"n": p["name"], "pid": p.get("pid"), "os": bool(p.get("overseas")),
                         "hand": s.get("hand", ""), "style": s.get("style", ""), "spin": bool(s.get("spin")),
                         "bat": s.get("bat", {}), "dis": s.get("dis", {}), "bowl": s.get("bowl", {}),
                         "pos": s.get("pos", {}), "use": use.get(p.get("pid"))})
        names = {r["n"] for r in rows}
        d = xii.get(code, {})
        xi = [n for n in d.get("xi", []) if n in names]
        sub = d.get("sub") if d.get("sub") in names and d.get("sub") not in xi else None
        xi, sub = _fill(rows, xi, sub)
        teams[code] = {"name": t["name"], "squad": rows, "xi": xi, "sub": sub}
    b = base(db)
    b.update({"dis_rate": dis_rate, "wicket_runs": WICKET_RUNS, "use_prior": use_prior, "templates": templates})
    return {"build": BUILD_VERSION, "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "since": SINCE,
            "base": b, "teams": teams}


def get_page(db, wait: bool = False, comp: str = "ipl") -> Dict[str, Any]:
    """The page data for the current data version and squad moves (a new trade rebuilds it), or PageBuilding while a cold
    build runs (wait=True: the nightly warm job). comp="t20i": the T20I sides."""
    from services.page_builds import get_or_build
    from services.query_cache import data_version

    if comp == "t20i":
        return get_or_build(db, {"kind": "lineup_lab_t20i", "v": 2, "build": BUILD_VERSION, "dv": data_version(db)}, build_t20i, wait=wait)

    moves = db.execute(text("SELECT COALESCE(MAX(id), 0), MAX(created_at) FROM squad_moves WHERE league = 'ipl'")).fetchone()
    key = {"kind": "lineup_lab", "build": BUILD_VERSION, "dv": data_version(db), "moves": [moves[0], str(moves[1])]}
    return get_or_build(db, key, build, wait=wait)
