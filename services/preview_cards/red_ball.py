"""
Test-match preview cards. A Test asks different questions from a one-innings game: is there a result here, when does
batting get hard, pace or spin, what has been chased, and who does well in these conditions. Every card is formats=("TEST",)
and draws with visuals the other formats already have. Numbers come from the query builder where it can answer, so the
card's link reproduces them.

Ground cards count every Test at the ground in the preview's window (20 years by default: a ground hosts one a year).
"Conditions" cards use the country, not the ground, for the same reason.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import text

from services.preview_cards.copy import plural, short_venue, span
from services.preview_cards.spec import Card, CardSpec, Info, SampleRule
from services.test_matches import fourth_innings_target, result_text

FMT = ("TEST",)
RECENT_TESTS = 6          # a side's current players: anyone in its last six Tests
CONDITIONS_YEARS = 10     # how far back a player's or side's record in a country goes
SIDE_YEARS = 3            # how far back a side's record against pace and spin goes
MIN_BAT_BALLS, MIN_BOWL_BALLS = 200, 240
MIN_OUTS = 5              # an average from fewer dismissals is mostly not-outs
MIN_PAIR_BALLS = 60
TOP_ORDER = 7             # match-ups are about batters: a bowler getting tailenders out isn't one
ORDINAL = {"1": "first", "2": "second", "3": "third", "4": "fourth"}
KINDS = {"pace bowler": "Pace", "spin bowler": "Spin"}


def _q(ctx, **kw) -> List[Dict[str, Any]]:
    from services.query_builder_v2 import run_deliveries_query

    return run_deliveries_query(ctx.db, fmt="TEST", limit=2000, **kw)["data"]


def _memo(ctx, key: str, make):
    store = ctx.__dict__.setdefault("_red_ball", {})
    if key not in store:
        store[key] = make()
    return store[key]


def _back(ctx, years: int) -> date:
    return date((ctx.end or date.today()).year - years, 1, 1)


def _bars(rows, label: str, fmt: str = "int", width: int = 130) -> Dict[str, Any]:
    return {"metric": {"label": label, "format": fmt}, "label_width": width, "rows": rows}


def country(ctx) -> Optional[str]:
    return _memo(ctx, "country", lambda: ctx.db.execute(text(
        "SELECT city FROM matches WHERE venue = ANY(:v) AND city IS NOT NULL ORDER BY date DESC LIMIT 1"),
        {"v": ctx.venue_aliases}).scalar())


def country_ids(ctx, years: int = CONDITIONS_YEARS) -> List[str]:
    """Tests played in the ground's country."""
    return _memo(ctx, f"country_ids{years}", lambda: list(ctx.db.execute(text(
        "SELECT id FROM matches WHERE city = :c AND date >= :s AND (CAST(:e AS date) IS NULL OR date <= :e)"),
        {"c": country(ctx), "s": _back(ctx, years), "e": ctx.end}).scalars()))


def matches_of(ctx, where: str, params: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]:
    """Finished Tests, newest first, each with its innings: [{id, date, venue, teams, winner, outcome, innings: [...]}]."""
    rows = ctx.db.execute(text(f"""
        SELECT id, date, venue, city, team1, team2, winner, outcome FROM matches m
        WHERE (winner IS NOT NULL OR outcome->>'result' IS NOT NULL) AND (CAST(:end AS date) IS NULL OR date <= :end)
          AND {where} ORDER BY date DESC, id DESC LIMIT {int(limit)}"""), {**params, "end": ctx.end}).mappings().all()
    out = [{**dict(r), "outcome": r["outcome"] if isinstance(r["outcome"], dict) else {}, "innings": []} for r in rows]
    by_id = {m["id"]: m for m in out}
    for r in ctx.db.execute(text("""
            SELECT p_match, inns, MIN(team_bat) AS team, MAX(COALESCE(inns_runs, 0)) AS runs, MAX(COALESCE(inns_wkts, 0)) AS wickets
            FROM delivery_details WHERE p_match = ANY(:ids) GROUP BY 1, 2 ORDER BY 1, 2"""), {"ids": list(by_id)}):
        by_id[r.p_match]["innings"].append({"innings": int(r.inns), "team": r.team, "runs": int(r.runs), "wickets": int(r.wickets)})
    return [m for m in out if m["innings"]]


def ground_tests(ctx) -> List[Dict[str, Any]]:
    return _memo(ctx, "ground", lambda: matches_of(
        ctx, "venue = ANY(:v) AND (CAST(:s AS date) IS NULL OR date >= :s)", {"v": ctx.venue_aliases, "s": ctx.start}))


def _since(ctx, tests: Sequence[Dict[str, Any]]) -> str:
    """" since 2007": what a claim about a ground covers. We hold Tests from 1999, and a page's window may start later."""
    return f" since {ctx.start.year}" if ctx.start else " since 1999"


def _sample(ctx, n: int) -> str:
    return f"{plural(n, 'Test')} at {short_venue(ctx.venue)} · {span(ctx.start, ctx.end)}"


# -- the ground ------------------------------------------------------------------------------------

def results(ctx) -> Optional[Card]:
    tests = ground_tests(ctx)
    n = len(tests)
    if not n:
        return None
    first = sum(1 for m in tests if m["winner"] and m["winner"] == m["innings"][0]["team"])
    second = sum(1 for m in tests if m["winner"]) - first
    drawn = n - first - second
    if drawn == 0:
        lead = f"All {n} Tests here{_since(ctx, tests)} have had a winner" if n > 1 else f"The only Test here{_since(ctx, tests)} had a winner"
    elif drawn * 2 >= n:
        lead = f"{drawn} of {n} Tests here were drawn" if n > 1 else f"The only Test here{_since(ctx, tests)} was drawn"
    else:
        lead = f"{n - drawn} of {n} Tests here have had a winner"
    if n >= 5 and abs(first - second) >= 2:
        lead += f"; the side batting {'first' if first > second else 'second'} won {max(first, second)}"
    most = max(first, second, drawn)
    alone = [first, second, drawn].count(most) == 1  # nothing is highlighted in a tie
    rows = [{"name": name, "value": v, "highlight": alone and v == most}
            for name, v in (("Batted first, won", first), ("Batted second, won", second), ("Drawn", drawn))]
    return Card(
        id="test-results", chapter="ground", visual="metric_bars", title=lead, sample=_sample(ctx, n), n=n,
        payload={**_bars(rows, "Tests"), "first": first, "second": second, "drawn": drawn, "played": n},
        info=Info(what="How Tests at this ground have ended.",
                  how_to_read="Few Tests are played at any one ground, so read a small split as history rather than a rule."),
        query_url=ctx.query_url(args={"venue": ctx.venue, "start_date": ctx.start, "end_date": ctx.end, "group_by": ["match_outcome"], "fmt": "TEST"}),
        relevance=1.6)


def by_innings(ctx) -> Optional[Card]:
    args = {"venue": ctx.venue, "start_date": ctx.start, "end_date": ctx.end}
    rows = {int(r["innings"]): r for r in _q(ctx, group_by=["innings"], **args)}
    tests = ground_tests(ctx)
    if len(tests) < 3 or any(i not in rows for i in (1, 2, 3)):
        return None
    totals: Dict[int, List[int]] = {}
    for m in tests:
        for i in m["innings"]:
            totals.setdefault(i["innings"], []).append(i["runs"])
    names = {1: "1st innings", 2: "2nd innings", 3: "3rd innings", 4: "4th innings"}
    bars = [{"name": names[i], "value": round(float(rows[i]["average"]), 1),
             "detail": f"average total {round(sum(totals[i]) / len(totals[i]))}"}
            for i in sorted(rows) if i in names and rows[i].get("average") and totals.get(i)]
    if len(bars) < 3:
        return None
    best, worst = max(bars, key=lambda b: b["value"]), min(bars, key=lambda b: b["value"])
    worst["highlight"] = True
    # Against the first innings, the worst of the later ones: at Melbourne the third is harder than the fourth.
    a, z = bars[0], min(bars[1:], key=lambda b: b["value"])
    if z["value"] <= a["value"] * 0.8:
        title = f"Batting gets harder here: {a['value']:.0f} runs a wicket in the first innings, {z['value']:.0f} in the {ORDINAL[z['name'][0]]}"
    elif best["value"] - worst["value"] < 0.2 * best["value"]:
        title = "Batting stays about as good all match here"
    else:
        title = f"The {ORDINAL[best['name'][0]]} innings is the best time to bat here: {best['value']:.0f} runs a wicket"
    return Card(
        id="test-innings", chapter="ground", visual="metric_bars", title=title, help="Runs a wicket in each innings",
        sample=_sample(ctx, len(tests)), n=len(tests), payload=_bars(bars, "Runs a wicket", "dec1", 150),
        info=Info(what="How many runs each wicket has cost in each innings of a Test here, off the bat.",
                  how_to_read="A falling bar is a pitch that wears. The average total under each includes innings that were "
                              "declared or that ended with the match won, so runs a wicket is the fairer comparison."),
        query_url=ctx.query_url(args={**args, "group_by": ["innings"], "fmt": "TEST"}), relevance=1.5)


def pace_spin(ctx) -> Optional[Card]:
    args = {"venue": ctx.venue, "start_date": ctx.start, "end_date": ctx.end}
    rows = {KINDS[r["bowl_kind"]]: r for r in _q(ctx, group_by=["bowl_kind"], metrics_perspective="bowling", **args) if r["bowl_kind"] in KINDS}
    if len(rows) < 2 or min(r["wickets"] or 0 for r in rows.values()) < 5:
        return None
    wickets = sum(r["wickets"] for r in rows.values())
    balls = sum(r["balls"] for r in rows.values())
    share = {k: 100 * r["wickets"] / wickets for k, r in rows.items()}
    average = {k: r["runs"] / r["wickets"] for k, r in rows.items()}
    everywhere = {KINDS[r["bowl_kind"]]: r["wickets"] or 0
                  for r in _memo(ctx, "world", lambda: _q(ctx, group_by=["bowl_kind"], metrics_perspective="bowling", start_date=ctx.start, end_date=ctx.end))
                  if r["bowl_kind"] in KINDS}
    world = 100 * everywhere["Spin"] / max(1, sum(everywhere.values()))
    kind = "Spin" if share["Spin"] >= world else "Pace"
    usual = world if kind == "Spin" else 100 - world
    if abs(share[kind] - usual) < 6:
        title = f"Pace takes {share['Pace']:.0f}% of the wickets here, about the usual share"
    else:
        title = f"{kind} takes {share[kind]:.0f}% of the wickets here, against {usual:.0f}% in Tests everywhere"
    bars = [{"name": k, "value": round(average[k], 1), "highlight": average[k] == min(average.values()),
             "detail": f"{rows[k]['wickets']} wickets, {100 * rows[k]['balls'] / balls:.0f}% of overs"} for k in ("Pace", "Spin")]
    tests = len(ground_tests(ctx))
    return Card(
        id="test-pace-spin", chapter="ground", visual="metric_bars", title=title, help="Runs a wicket: lower is better for the bowlers",
        sample=_sample(ctx, tests), n=tests,
        payload={**_bars(bars, "Runs a wicket", "dec1", 150), "spin_share": round(share["Spin"]), "usual": round(world)},
        info=Info(what="What pace and spin have each taken here, and at what cost.",
                  how_to_read="The bars are the bowling average: runs for each wicket. The title compares the share of wickets "
                              "with every Test in the same years."),
        query_url=ctx.query_url(args={**args, "group_by": ["bowl_kind"], "fmt": "TEST"}),
        relevance=1.2 + min(abs(share[kind] - usual) / 40, 0.8))


def chases(ctx) -> Optional[Card]:
    done = []
    for m in ground_tests(ctx):
        target = fourth_innings_target(m["innings"])
        if target and target > 0:
            done.append({**m, "target": target, "last": m["innings"][3], "won": m["winner"] == m["innings"][3]["team"]})
    if len(done) < 2:
        return None
    won = [m for m in done if m["won"]]
    if won:
        top = max(won, key=lambda m: m["target"])
        title = f"The most chased to win here{_since(ctx, done)} is {top['target']}, by {top['last']['team']} in {top['date'].year}"
    else:
        title = f"Nobody has chased a target to win here{_since(ctx, done)}: 0 of {len(done)}"
    rows = [{"name": f"{m['last']['team']} {m['date'].year}", "value": m["target"], "highlight": m["won"],
             "detail": f"{'won' if m['won'] else 'drew' if not m['winner'] else 'lost'}: {m['last']['runs']}"
                       f"{'' if m['last']['wickets'] >= 10 else '/' + str(m['last']['wickets'])}"} for m in done[:7]]
    return Card(
        id="test-chases", chapter="ground", visual="metric_bars", title=title, help="The target set, and how the chase ended",
        sample=_sample(ctx, len(done)).replace("Tests at", "fourth innings at").replace("Test at", "fourth innings at"), n=len(done),
        payload={**_bars(rows, "Target", "int", 150), "best": max((m["target"] for m in won), default=None), "won": len(won), "of": len(done)},
        info=Info(what="Every fourth-innings chase here, latest first. Highlighted chases were won.",
                  how_to_read="A target nobody got near may be about how the match had gone rather than the pitch."),
        relevance=1.3)


def recent(ctx) -> Optional[Card]:
    tests = ground_tests(ctx)[:4]  # what fits on a card
    if not tests:
        return None
    return Card(
        id="test-recent", chapter="ground", visual="result_list",
        title=f"{tests[0]['innings'][0]['team']} v {_other(tests[0])} was the last Test here: {_ending(tests[0])}",
        sample=f"Last {plural(len(tests), 'Test')} at {short_venue(ctx.venue)}", n=len(tests), payload={"matches": [_line(m) for m in tests]},
        info=Info(what="The latest Tests at this ground. Tap one for its scorecard."), relevance=0.8)


def _other(m) -> str:
    return m["team2"] if m["team1"] == m["innings"][0]["team"] else m["team1"]


def _ending(m) -> str:
    said = result_text(m["winner"], m["outcome"], m["innings"])
    return "a draw" if said == "Match drawn" else said


def _line(m) -> Dict[str, Any]:
    from services.test_matches import innings_declared, side_line

    n = len(m["innings"])
    for k, i in enumerate(m["innings"]):
        i["declared"] = innings_declared(i["innings"], i["wickets"], k == n - 1, m["outcome"].get("declared"))
    sides = []
    for team in dict.fromkeys([*(i["team"] for i in m["innings"]), m["team1"], m["team2"]]):
        sides.append({"team": team, "score": side_line([i for i in m["innings"] if i["team"] == team]), "won": m["winner"] == team})
    return {"id": m["id"], "date": m["date"].isoformat(), "venue": short_venue(m["venue"]), "sides": sides,
            "result": result_text(m["winner"], m["outcome"], m["innings"])}


# -- the teams -------------------------------------------------------------------------------------

def _wld(tests: Sequence[Dict[str, Any]], names: Sequence[str]) -> Dict[str, int]:
    w = sum(1 for m in tests if m["winner"] in names)
    d = sum(1 for m in tests if not m["winner"])
    return {"won": w, "lost": len(tests) - w - d, "drawn": d, "played": len(tests)}


def _said(r: Dict[str, int]) -> str:
    return f"won {r['won']}, lost {r['lost']}, drew {r['drawn']}"


def head_to_head(ctx) -> Optional[Card]:
    a, b = ctx.team_names[ctx.t1], ctx.team_names[ctx.t2]
    tests = matches_of(ctx, "((team1 = ANY(:a) AND team2 = ANY(:b)) OR (team1 = ANY(:b) AND team2 = ANY(:a))) AND date >= :s",
                       {"a": a, "b": b, "s": _back(ctx, CONDITIONS_YEARS)})
    if not tests:
        return None
    r = _wld(tests, a)
    here = _wld([m for m in tests if m["city"] == country(ctx)], a)
    lead = f"{ctx.t1} lead {r['won']}–{r['lost']}" if r["won"] > r["lost"] else f"{ctx.t2} lead {r['lost']}–{r['won']}" if r["lost"] > r["won"] else f"Level at {r['won']}–{r['won']}"
    title = f"{lead} in their last {plural(len(tests), 'Test')}" + (f", with {r['drawn']} drawn" if r["drawn"] else "")
    rows = [{"name": f"{ctx.t1} won", "value": r["won"], "team": ctx.t1, "detail": f"{here['won']} in {country(ctx)}"},
            {"name": f"{ctx.t2} won", "value": r["lost"], "team": ctx.t2, "detail": f"{here['lost']} in {country(ctx)}"},
            {"name": "Drawn", "value": r["drawn"], "detail": f"{here['drawn']} in {country(ctx)}"}]
    return Card(
        id="head-to-head", chapter="teams", visual="metric_bars", title=title,
        sample=f"{plural(len(tests), 'Test')} · since {_back(ctx, CONDITIONS_YEARS).year}", n=len(tests),
        payload={**_bars(rows, "Tests", "int", 130), "stats": {"team1_wins": r["won"], "team2_wins": r["lost"], "draws": r["drawn"]}},
        info=Info(what="Every Test between the two sides in the last ten years, home and away, and how many were in this country."),
        relevance=1.5 + abs(r["won"] - r["lost"]) / len(tests))


def in_country(ctx) -> Optional[Card]:
    where = country(ctx)
    rows, records = [], {}
    for label, names in ctx.team_names.items():
        tests = matches_of(ctx, "city = :c AND (team1 = ANY(:n) OR team2 = ANY(:n)) AND date >= :s",
                           {"c": where, "n": names, "s": _back(ctx, CONDITIONS_YEARS)})
        if tests:
            r = records[label] = _wld(tests, names)
            rows.append({"name": label, "team": label, "value": round(100 * r["won"] / r["played"]), "detail": _said(r)})
    if len(rows) < 2:
        return None
    home = next((t for t, names in ctx.team_names.items() if where in names), None)
    away = next((t for t in records if t != home), None) if home else None
    if away:
        r = records[away]
        of = f"of {plural(r['played'], 'Test')}"
        record = f"won {r['won']} {of}" if r["won"] else f"not won any {of}"
        title = f"{away} have {record} in {where} since {_back(ctx, CONDITIONS_YEARS).year}"
    else:
        best = max(rows, key=lambda x: x["value"])
        title = f"{best['name']} have won {best['value']}% of their Tests in {where}"
    return Card(
        id="test-country", chapter="teams", visual="metric_bars", title=title, help="Share of Tests won in this country",
        sample=f"Tests in {where} · since {_back(ctx, CONDITIONS_YEARS).year} · any opponent", n=sum(r["played"] for r in records.values()),
        payload=_bars(rows, "Won", "pct0", 170),
        info=Info(what=f"Each side's record in Tests in {where} over the last ten years, against anyone."), relevance=1.6)


def rating(ctx) -> Optional[Card]:
    from services.elo import elo_after_sql

    series = {}
    for label, names in ctx.team_names.items():
        series[label] = [{"date": r.date.isoformat(), "elo": r.elo, "won": r.winner in names} for r in ctx.db.execute(text(f"""
            SELECT date, winner, CASE WHEN team1 = ANY(:n) THEN {elo_after_sql(1)} ELSE {elo_after_sql(2)} END AS elo FROM matches m
            WHERE (team1 = ANY(:n) OR team2 = ANY(:n)) AND date >= :s AND (CAST(:e AS date) IS NULL OR date <= :e)
              AND (winner IS NOT NULL OR outcome->>'result' IS NOT NULL) ORDER BY date, id"""),
            {"n": names, "s": _back(ctx, SIDE_YEARS), "e": ctx.end}) if r.elo]
    if any(len(s) < 3 for s in series.values()):
        return None
    (hi, hv), (lo, lv) = sorted(((t, s[-1]["elo"]) for t, s in series.items()), key=lambda x: -x[1])
    title = f"Evenly rated: {hi} {hv}, {lo} {lv}" if hv - lv < 15 else f"{hi} come in rated higher: {hv} to {lo}'s {lv}"
    return Card(
        id="rating", chapter="teams", visual="elo_lines", title=title, help="Test rating; higher is stronger",
        sample=f"Every Test for both sides since {_back(ctx, SIDE_YEARS).year}", n=sum(len(s) for s in series.values()),
        payload={"series": [{"team": t, "points": series[t]} for t in (ctx.t1, ctx.t2)]},
        info=Info(what="Each side's Elo rating after every Test.",
                  how_to_read="Elo rises after a win and falls after a defeat, by more when the result is a surprise. It takes no "
                              "account of who is at home.",
                  definitions=[("Elo", "A strength rating built from results alone, on Tests only.")]),
        relevance=1.0 + min((hv - lv) / 100.0, 1.0))


def form(ctx) -> Optional[Card]:
    lines, records = [], {}
    for label, names in ctx.team_names.items():
        tests = matches_of(ctx, "(team1 = ANY(:n) OR team2 = ANY(:n)) AND date >= :s", {"n": names, "s": _back(ctx, SIDE_YEARS)}, limit=5)
        if not tests:
            return None
        records[label] = _wld(tests, names)
        lines.append({"team": label, "matches": [_line(m) for m in tests],
                      "letters": ["W" if m["winner"] in names else "D" if not m["winner"] else "L" for m in reversed(tests)]})
    a, b = records[ctx.t1], records[ctx.t2]
    if a["won"] == b["won"]:
        title = f"Both sides have won {a['won']} of their last {min(a['played'], b['played'])} Tests"
    else:
        best, r = max(records.items(), key=lambda x: x[1]["won"])
        title = f"{best} come in with {r['won']} wins from their last {r['played']} Tests"
    rows = [{"name": x["team"], "team": x["team"], "value": records[x["team"]]["won"], "detail": f"{' '.join(x['letters'])}  (latest last)"} for x in lines]
    return Card(
        id="form", chapter="teams", visual="metric_bars", title=title, sample="Last 5 Tests each · any opponent, home or away",
        n=min(a["played"], b["played"]), payload={**_bars(rows, "Won", "int", 170), "wins": [a["won"], b["won"]], "played": [a["played"], b["played"]]},
        info=Info(what="Each side's last five Tests: W won, L lost, D drawn."), relevance=1.0 + abs(a["won"] - b["won"]) / 5)


def side_v_kind(ctx) -> Optional[Card]:
    since, rows, avg = _back(ctx, SIDE_YEARS), [], {}
    for label, names in ctx.team_names.items():
        for r in _q(ctx, batting_teams=list(names), group_by=["bowl_kind"], start_date=since, end_date=ctx.end):
            if r["bowl_kind"] in KINDS and (r["wickets"] or 0) >= 15:
                avg[label, KINDS[r["bowl_kind"]]] = r["runs"] / r["wickets"]
                rows.append({"name": f"{label} v {KINDS[r['bowl_kind']].lower()}", "team": label, "value": round(r["runs"] / r["wickets"], 1),
                             "detail": f"{r['wickets']} wickets lost", "k": (KINDS[r["bowl_kind"]], label != ctx.t1)})
    if len(rows) < 4:
        return None
    kind = max(("Pace", "Spin"), key=lambda k: abs(avg[ctx.t1, k] - avg[ctx.t2, k]))
    hi, lo = sorted((ctx.t1, ctx.t2), key=lambda t: -avg[t, kind])
    if avg[hi, kind] - avg[lo, kind] >= 4:
        title = f"{lo} lose a wicket every {avg[lo, kind]:.0f} runs against {kind.lower()}, {hi} every {avg[hi, kind]:.0f}"
    else:
        title = "Little between the two batting sides against pace or spin"
    rows.sort(key=lambda r: r.pop("k"))
    return Card(
        id="test-v-kind", chapter="teams", visual="metric_bars", title=title, help="Runs a wicket: higher is better for the batters",
        sample=f"All Tests since {since.year}, home and away", n=30, payload=_bars(rows, "Runs a wicket", "dec1", 160),
        info=Info(what="How many runs each side makes for every wicket it loses to pace and to spin.",
                  how_to_read="Home and away together, so it also reflects where each side has played."),
        relevance=1.2 + min(abs(avg[ctx.t1, kind] - avg[ctx.t2, kind]) / 20, 0.8))


# -- the players -----------------------------------------------------------------------------------

def squad(ctx) -> Dict[str, List[str]]:
    """Who has batted or bowled for each side in its last six Tests."""
    def make():
        out = {}
        for label, names in ctx.team_names.items():
            ids = list(ctx.db.execute(text("""SELECT id FROM matches WHERE (team1 = ANY(:n) OR team2 = ANY(:n))
                AND (CAST(:e AS date) IS NULL OR date <= :e) ORDER BY date DESC LIMIT :k"""), {"n": names, "e": ctx.end, "k": RECENT_TESTS}).scalars())
            out[label] = list(ctx.db.execute(text("""SELECT striker FROM batting_stats WHERE match_id = ANY(:i) AND batting_team = ANY(:n)
                UNION SELECT bowler FROM bowling_stats WHERE match_id = ANY(:i) AND bowling_team = ANY(:n)"""), {"i": ids, "n": names}).scalars())
        return out
    return _memo(ctx, "squad", make)


def _side(ctx, name: str) -> Optional[str]:
    return next((t for t, players in squad(ctx).items() if name in players), None)


def batters_here(ctx) -> Optional[Card]:
    where, ids = country(ctx), country_ids(ctx)
    names = [p for s in squad(ctx).values() for p in s]
    if not ids or not names:
        return None
    rows = [r for r in _q(ctx, batters=names, match_ids=ids, group_by=["batter"], min_balls=MIN_BAT_BALLS) if r.get("average") and (r["wickets"] or 0) >= MIN_OUTS and _side(ctx, r["batter"])]
    rows.sort(key=lambda r: -r["average"])
    if len(rows) < 3:
        return None
    pick = _both_sides(ctx, rows, "batter", 6)
    top = pick[0]
    bars = [{"name": r["batter"], "team": _side(ctx, r["batter"]), "value": round(r["average"], 1), "highlight": r is top,
             "detail": f"{r['runs']:,} runs, out {r['wickets']}"} for r in pick]
    return Card(
        id="test-batters", chapter="players", visual="metric_bars", title=f"{top['batter']} averages {top['average']:.0f} in Tests in {where}, the best on either side",
        help="Batting average in this country", sample=f"Tests in {where} since {_back(ctx, CONDITIONS_YEARS).year} · out {MIN_OUTS}+ times", n=len(rows),
        payload={**_bars(bars, "Average", "dec1", 160), "legend": [ctx.t1, ctx.t2]},
        info=Info(what=f"Batting averages in {where} for players in either side's last {RECENT_TESTS} Tests.",
                  how_to_read="A player who has rarely batted here won't appear; that is worth knowing too."), relevance=1.5)


def bowlers_here(ctx) -> Optional[Card]:
    where, ids = country(ctx), country_ids(ctx)
    names = [p for s in squad(ctx).values() for p in s]
    if not ids or not names:
        return None
    rows = [r for r in _q(ctx, bowlers=names, match_ids=ids, group_by=["bowler"], min_balls=MIN_BOWL_BALLS) if (r["wickets"] or 0) >= 5 and _side(ctx, r["bowler"])]
    for r in rows:
        r["avg"] = r["runs"] / r["wickets"]
    rows.sort(key=lambda r: r["avg"])
    if len(rows) < 3:
        return None
    pick = _both_sides(ctx, rows, "bowler", 6)
    top = pick[0]
    bars = [{"name": r["bowler"], "team": _side(ctx, r["bowler"]), "value": round(r["avg"], 1), "highlight": r is top,
             "detail": f"{r['wickets']} wickets"} for r in pick]
    return Card(
        id="test-bowlers", chapter="players", visual="metric_bars", title=f"{top['bowler']} takes a wicket every {top['avg']:.0f} runs in {where}",
        help="Bowling average in this country: lower is better", sample=f"Tests in {where} since {_back(ctx, CONDITIONS_YEARS).year} · 5+ wickets", n=len(rows),
        payload={**_bars(bars, "Average", "dec1", 160), "legend": [ctx.t1, ctx.t2]},
        info=Info(what=f"Bowling averages in {where} for players in either side's last {RECENT_TESTS} Tests."), relevance=1.5)


def _both_sides(ctx, rows: List[Dict[str, Any]], key: str, k: int) -> List[Dict[str, Any]]:
    """The best `k`, with at least two of each side when they have them: the visitors' best matter even if they rank low."""
    pick = rows[:k]
    for side in (ctx.t1, ctx.t2):
        mine = [r for r in rows if _side(ctx, r[key]) == side][:2]
        for r in mine:
            if r not in pick:
                spare = next((x for x in reversed(pick) if _side(ctx, x[key]) != side), None)
                if spare is not None:
                    pick.remove(spare)
                pick.append(r)
    return sorted(pick, key=rows.index)


def top_order(ctx) -> Dict[str, List[str]]:
    """The squad's batters: those whose usual place in the last SIDE_YEARS is in the top seven."""
    names = [p for s in squad(ctx).values() for p in s]
    usual = {r.striker for r in ctx.db.execute(text("""
        SELECT striker FROM batting_stats b JOIN matches m ON m.id = b.match_id WHERE striker = ANY(:n) AND m.date >= :s
        GROUP BY 1 HAVING percentile_cont(0.5) WITHIN GROUP (ORDER BY batting_position) <= :k"""),
        {"n": names, "s": _back(ctx, SIDE_YEARS), "k": TOP_ORDER})}
    return {side: [p for p in players if p in usual] for side, players in squad(ctx).items()}


def match_ups(ctx) -> Optional[Card]:
    s, batters = squad(ctx), top_order(ctx)
    rows = []
    for bat, bowl in ((ctx.t1, ctx.t2), (ctx.t2, ctx.t1)):
        if batters.get(bat) and s.get(bowl):
            rows += [{**r, "side": bowl} for r in _q(ctx, batters=batters[bat], bowlers=s[bowl], group_by=["batter", "bowler"], min_balls=MIN_PAIR_BALLS)]
    rows = [r for r in rows if (r["wickets"] or 0) >= 3]
    if len(rows) < 3:
        return None
    rows.sort(key=lambda r: (-(r["wickets"]), r["runs"] / r["wickets"]))
    rows = sorted(rows[:12], key=lambda r: r["runs"] / r["wickets"])[:6]
    top = rows[0]
    bars = [{"name": f"{r['bowler'].split()[-1]} v {r['batter'].split()[-1]}", "team": r["side"], "value": round(r["runs"] / r["wickets"], 1),
             "highlight": r is top, "detail": f"out {r['wickets']} times, {r['runs']} runs"} for r in rows]
    return Card(
        id="test-battles", chapter="players", visual="metric_bars",
        title=f"{top['bowler']} has got {top['batter']} {top['wickets']} times for {top['runs']} runs", help="Runs for each wicket: lower is better for the bowler",
        sample=f"Every Test meeting · {MIN_PAIR_BALLS}+ balls and 3+ wickets", n=len(rows),
        payload={**_bars(bars, "Runs a wicket", "dec1", 170), "legend": [ctx.t1, ctx.t2]},
        info=Info(what=f"The bowlers with the best record against a batter on the other side, from players in either side's last {RECENT_TESTS} Tests.",
                  how_to_read="Runs off that bowler for each time he got the batter out. Run-outs don't count, and tailenders are left out."), relevance=1.6)


_FLAT = dict(sample=SampleRule(flag_below=0), scale_by_sample=False)
RED_BALL_GROUND = (
    CardSpec("test-results", "ground", "Do Tests here have a winner?", results, formats=FMT, sample=SampleRule(flag_below=6), scale_by_sample=False),
    CardSpec("test-innings", "ground", "When does batting get hard here?", by_innings, formats=FMT, sample=SampleRule(flag_below=6), scale_by_sample=False),
    CardSpec("test-pace-spin", "ground", "Pace or spin here?", pace_spin, formats=FMT, sample=SampleRule(flag_below=6), scale_by_sample=False),
    CardSpec("test-chases", "ground", "What has been chased here?", chases, formats=FMT, sample=SampleRule(flag_below=5), scale_by_sample=False),
    CardSpec("test-recent", "ground", "What happened here lately?", recent, formats=FMT, **_FLAT),
)
RED_BALL = (
    *RED_BALL_GROUND,
    CardSpec("head-to-head", "teams", "Who wins when these two meet?", head_to_head, formats=FMT, **_FLAT),
    CardSpec("test-country", "teams", "How do they do in these conditions?", in_country, formats=FMT, **_FLAT),
    CardSpec("rating", "teams", "Who's stronger on current rating?", rating, formats=FMT, **_FLAT),
    CardSpec("form", "teams", "Who's in form?", form, formats=FMT, **_FLAT),
    CardSpec("test-v-kind", "teams", "How do they play pace and spin?", side_v_kind, formats=FMT, **_FLAT),
    CardSpec("test-batters", "players", "Which batters do well in these conditions?", batters_here, formats=FMT, **_FLAT),
    CardSpec("test-bowlers", "players", "Which bowlers do well in these conditions?", bowlers_here, formats=FMT, **_FLAT),
    CardSpec("test-battles", "players", "Which match-ups matter?", match_ups, formats=FMT, **_FLAT),
)
