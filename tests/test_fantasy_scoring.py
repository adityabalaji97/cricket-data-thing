"""Fantasy points (services/fantasy_scoring.py) and the fielding they need (scripts/load_cricsheet.fielding_rows)."""
import os
import sys
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from fantasy_points_v2 import FantasyPointsCalculator
from load_cricsheet import CricsheetMatch, fielding_rows
from services.fantasy_scoring import COUNTED_LEAGUES, COUNTED_T20I_SIDES, matches_to_score, save, score_match, score_matches

LOCAL_DB = "localhost" in os.environ.get("DATABASE_URL", "")
A, B, C, X, Y = 1, 2, 3, 11, 12  # A, B, C bat; X, Y bowl


def ball(over=0, bat=A, bowl=X, runs=0, impact=0.0, inns=1, **kw):
    extra = kw.get("wide", 0) + kw.get("noball", 0) + kw.get("byes", 0) + kw.get("legbyes", 0)
    return {"inns": inns, "over": over, "p_bat": bat, "p_bowl": bowl, "p_out": None, "team_bat": "Bat", "team_bowl": "Bowl",
            "score": runs + extra, "batruns": runs, "wide": 0, "noball": 0, "byes": 0, "legbyes": 0, "out": "false",
            "dismissal": None, "impact": impact, **kw}


def fielder(pid, **kw):
    return {"pid": pid, "team": "Bowl", "catches": 0, "stumpings": 0, "run_outs_direct": 0, "run_outs_shared": 0, **kw}


def by_pid(rows):
    return {r["pid"]: r for r in rows}


def test_wides_cost_the_bowler_and_not_the_batter():
    r = by_pid(score_match([ball(impact=2.0, runs=4), ball(impact=1.25, wide=1), ball(impact=-0.5)], []))
    assert r[A]["impact"] == 1.5 and r[X]["impact"] == -2.75
    assert r[A]["breakdown"]["line"] == {"runs": 4, "balls": 2, "out": False}


def test_breakdown_adds_up_to_both_totals():
    balls = [ball(o, bat=A, bowl=X if o % 2 else Y, runs=(o * 7) % 7 % 5, impact=0.37 * o - 1, inns=1) for o in range(20) for _ in range(6)]
    balls += [ball(3, bat=X, bowl=A, runs=6, impact=3.333, inns=2)]
    for r in score_match(balls, [fielder(X, catches=3)]):
        parts = r["breakdown"]
        assert round(sum(parts["impact"].values()), 2) == r["impact"]
        assert sum(sum(p.values()) for p in parts["classic"].values()) == r["classic"]


def test_no_metrics_yet_is_no_impact_not_zero():
    rows = score_match([ball(impact=1.0), ball(impact=None)], [])
    assert all(r["impact"] is None and r["breakdown"]["impact"] == {} for r in rows)
    assert score_match([], []) == []


def test_classic_wicket_is_30_here_and_25_everywhere_else():
    assert FantasyPointsCalculator().WICKET_POINT == 25
    out = ball(out="true", dismissal="leg before wicket", p_out=A)
    r = by_pid(score_match([out], []))
    assert r[X]["breakdown"]["classic"]["bowling"] == {"wicket": 30, "dot": 1, "lbw_bowled": 8}
    assert r[A]["breakdown"]["classic"]["batting"] == {"duck": -2}


def test_a_run_out_is_the_dismissed_batters_and_nobodys_wicket():
    r = by_pid(score_match([ball(bat=B), ball(bat=A, out="true", dismissal="run out", p_out=B)], []))
    assert r[B]["breakdown"]["line"]["out"] and not r[A]["breakdown"]["line"]["out"]
    assert r[X]["breakdown"]["line"]["wickets"] == 0
    hurt = by_pid(score_match([ball(out="true", dismissal="retired not out (hurt)", p_out=A)], []))
    assert not hurt[A]["breakdown"]["line"]["out"]


@pytest.mark.parametrize("last,maiden", [(ball(), True), (ball(legbyes=1), True), (ball(runs=1), False), (ball(wide=1), False)])
def test_maidens(last, maiden):
    parts = by_pid(score_match([ball() for _ in range(5)] + [last], []))[X]["breakdown"]["classic"]["bowling"]
    assert parts.get("maiden", 0) == (12 if maiden else 0)


def test_fielding_and_players_who_only_fielded():
    rows = by_pid(score_match([ball()], [fielder(X, catches=3, run_outs_direct=1), fielder(99, stumpings=1, run_outs_shared=1), fielder(98)]))
    assert rows[X]["breakdown"]["classic"]["fielding"] == {"catch": 24, "catch_bonus": 4, "run_out_direct": 12}
    assert rows[99]["breakdown"]["classic"]["fielding"] == {"stumping": 12, "run_out_shared": 6}
    # Played, did nothing: a row with Impact 0 and only the points for playing.
    assert rows[98]["impact"] == 0 and rows[98]["classic"] == 4 and rows[98]["team"] == "Bowl"
    assert all(r["classic_complete"] for r in rows.values())
    assert not any(r["classic_complete"] for r in score_match([ball()], []))


def _cricsheet():
    def b(kind=None, *fielders, sub=()):
        d = {"batter": "Bat A", "bowler": "Bowl X", "non_striker": "Bat B", "runs": {"batter": 0, "extras": 0, "total": 0}}
        if kind:
            d["wickets"] = [{"kind": kind, "player_out": "Bat A",
                             "fielders": [{"name": f, **({"substitute": True} if f in sub else {})} for f in fielders]}]
        return d
    balls = [b(), b("caught", "Keep K"), b("caught and bowled"), b("stumped", "Keep K"), b("run out", "Bowl Y"),
             b("run out", "Bowl Y", "Keep K"), b("caught", "Sub S", sub=("Sub S",)), b("run out")]
    people = {n: n.lower().replace(" ", "") for n in ("Bat A", "Bat B", "Bowl X", "Bowl Y", "Keep K", "Sub S")}
    return CricsheetMatch("1", {"info": {"dates": ["2026-04-01"], "teams": ["Bat", "Bowl"], "registry": {"people": people},
                                         "players": {"Bat": ["Bat A", "Bat B"], "Bowl": ["Bowl X", "Bowl Y", "Keep K"]}},
                                "innings": [{"team": "Bat", "overs": [{"over": 0, "deliveries": balls}]}]})


def test_fielding_from_cricsheet():
    rows = {r["player"]: r for r in fielding_rows(_cricsheet(), lambda n: n, {"keepk": [500, 501], "bowlx": [7]}, balls={501: 90})}
    assert set(rows) == {"Bat A", "Bat B", "Bowl X", "Bowl Y", "Keep K"}  # everyone in the XIs, not the substitute
    got = {n: (r["catches"], r["stumpings"], r["run_outs_direct"], r["run_outs_shared"]) for n, r in rows.items()}
    assert got == {"Bat A": (0, 0, 0, 0), "Bat B": (0, 0, 0, 0), "Bowl X": (1, 0, 0, 0), "Bowl Y": (0, 0, 1, 1), "Keep K": (1, 1, 0, 1)}
    assert rows["Keep K"]["pid"] == 501 and rows["Bowl X"]["pid"] == 7 and rows["Bat A"]["pid"] is None


def _espn(*outs, starters=11):
    def person(i, out=None, period=1):
        return {"starter": True, "athlete": {"id": str(i), "displayName": f"P{i}"},
                "linescores": [{"period": period, "statistics": {"batting": {"outDetails": out}}}] if out else []}
    bat = [person(100 + i, outs[i] if i < len(outs) else None) for i in range(11)]
    bat.append({**person(150), "starter": False})  # named, didn't play
    return {"rosters": [{"team": {"displayName": "Bat"}, "roster": bat},
                        {"team": {"displayName": "Bowl"}, "roster": [person(200 + i) for i in range(starters)]}]}


def _out(card, *fielders, sub=(), bowler=200):
    return {"dismissalCard": card, "bowler": {"id": str(bowler)},
            "fielders": [{"athlete": {"id": str(f)}, "isSubstitute": int(f in sub)} for f in fielders]}


def test_fielding_from_espn():
    from load_espn_fielding import CREDITS, parse, problem

    card = _espn(_out("c", 201), _out("c & b"), _out("st", 202), _out("run out", 203), _out("run out", 203, 202),
                 _out("c", 999, sub=(999,)), _out("bowled"), _out("not out"))
    rows, wickets = parse(card)
    assert len(rows) == 22 and wickets == {"caught": 3, "stumped": 1, "run out": 2}
    got = {r["pid"]: tuple(r[c] for c in CREDITS) for r in rows if any(r[c] for c in CREDITS)}
    assert got == {200: (1, 0, 0, 0), 201: (1, 0, 0, 0), 202: (0, 1, 0, 1), 203: (0, 0, 1, 1)}
    assert problem(rows, wickets, wickets) == ""
    assert "our balls" in problem(rows, wickets, wickets + type(wickets)(caught=1))
    assert "XIs incomplete" in problem(*parse(_espn(starters=4)), {})


def test_two_ids_in_the_register():
    """One Cricsheet entry, two players (Asif Ali of Pakistan and of Bahrain): whoever is in the balls, else the better known."""
    pid = lambda **kw: next(r["pid"] for r in fielding_rows(_cricsheet(), lambda n: n, {"keepk": [500, 501]}, **kw)  # noqa: E731
                            if r["player"] == "Keep K")
    assert pid(balls={500: 40, 501: 3000}) == 501
    assert pid(in_match={500}, balls={500: 40, 501: 3000}) == 500


# ---- against the local database ---------------------------------------------------------------------------------------

@pytest.fixture
def db():
    if not LOCAL_DB:
        pytest.skip("needs the local database")
    from database import SessionLocal

    session = SessionLocal()
    if session.execute(text("SELECT to_regclass('fantasy_points')")).scalar() is None:
        session.close()
        pytest.skip("needs migration 042")
    yield session
    session.rollback()
    session.close()


def test_counted_matches(db):
    ms = matches_to_score(db, today=date(2026, 6, 30), every=True)
    assert {m["competition"] for m in ms} <= {*COUNTED_LEAGUES, "T20I"} and len(COUNTED_T20I_SIDES) == 12
    assert sum(m["competition"] == "IPL" for m in ms) == 74


def test_saving_twice_changes_nothing_and_corrections_do(db):
    ms = [m for m in matches_to_score(db, today=date(2026, 6, 30), every=True) if m["competition"] == "IPL"][:3]
    scored = score_matches(db, [m["id"] for m in ms])
    save(db, ms, scored)
    assert save(db, ms, scored) == 0
    first = scored[ms[0]["id"]]
    first[0] = {**first[0], "impact": first[0]["impact"] + 1}
    first.pop()
    assert save(db, ms, scored) == 2  # one corrected, one gone
    # A complete match leaves the nightly list once it is a week old.
    db.execute(text("UPDATE fantasy_points SET classic_complete = TRUE WHERE match_id = :m"), {"m": ms[1]["id"]})
    assert ms[1]["id"] not in {m["id"] for m in matches_to_score(db, today=date(2026, 6, 30))}
    assert ms[1]["id"] in {m["id"] for m in matches_to_score(db, today=ms[1]["date"])}
