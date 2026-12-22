"""Fantasy roles and prices (services/fantasy_prices.py)."""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from services import fantasy_prices as fp
from services.fantasy_scoring import COUNTED_LEAGUES

ON = date(2027, 1, 1)


@pytest.mark.parametrize("label,counts,role", [
    ("Wicketkeeper batter", (48, 988, 0, 40), "WK"),
    ("Wicketkeeper batter", (45, 649, 51, 3), "BAT"),     # Stubbs: labelled a keeper, rarely keeps
    ("Top-order batter", (12, 288, 0, 9), "WK"),          # Raghuvanshi: kept in 9 of 12
    ("Batting allrounder", (51, 832, 108, 0), "BAT"),     # Abhishek Sharma: two balls a match
    ("Batting allrounder", (41, 581, 497, 0), "AR"),
    ("Bowling allrounder", (53, 219, 1243, 0), "BOWL"),   # Narine: faces four balls a match
    ("Bowling allrounder", (55, 430, 1156, 0), "AR"),
    ("Bowler", (50, 115, 988, 0), "BOWL"),
    ("Unknown", (10, 20, 200, 0), "BOWL"), ("Unknown", (10, 200, 0, 0), "BAT"), (None, (10, 200, 150, 0), "AR"),
    ("Bowler", (1, 0, 0, 0), "BOWL"), ("Opening batter", (1, 0, 6, 0), "BAT"), ("Allrounder", (2, 0, 0, 0), "AR"),
])
def test_roles(label, counts, role):
    assert fp.role_for(label, *counts) == role


@pytest.mark.parametrize("mine,labels,role", [
    ("BAT", ("Wicketkeeper batter", "WK-Batter", "wicket-keeper"), "WK"),   # Phil Salt
    ("BOWL", ("Bowling allrounder", "Allrounder", "all-rounder"), "AR"),    # Sunil Narine
    ("BAT", ("Allrounder", None, None), "BAT"),                             # Mark Chapman: ESPN alone, and he doesn't bowl
    ("BAT", ("Batting allrounder", "Allrounder", "batter"), "BAT"),         # somebody agrees with us
    ("AR", ("Middle-order batter", "Bowler", None), "AR"),                  # the others disagree with each other
    ("BOWL", ("Unknown", None, None), "BOWL"),
])
def test_outside_sources_settle_a_role(mine, labels, role):
    assert fp.settle(mine, labels) == role


def _rows(pid, n, impact, competition="T20I", ago=30):
    return [{"pid": pid, "date": ON - timedelta(days=ago + i % 300), "competition": competition, "impact": impact} for i in range(n)]


def test_a_short_hot_streak_is_not_believed():
    e = fp.expected(_rows(1, 5, 20) + _rows(2, 40, 8), ON)
    assert e[1]["rate"] < e[2]["rate"]


def test_the_same_form_is_worth_the_same_whatever_the_league():
    """Two players equally far above their own league's level differ only by what their league gives."""
    e = fp.expected(_rows(1, 42, fp.LEAGUE["IPL"] + 6, "IPL") + _rows(2, 42, fp.LEAGUE["Super Smash"] + 6, "Super Smash"), ON)
    assert e[2]["rate"] - e[1]["rate"] == pytest.approx(fp.LEAGUE["Super Smash"] - fp.LEAGUE["IPL"], abs=0.02)


def test_every_counted_competition_has_a_level():
    assert set(fp.LEAGUE) == {*COUNTED_LEAGUES, "T20I"}


def test_old_matches_and_unmeasured_ones():
    assert fp.expected(_rows(1, 5, 9, ago=1200), ON) == {}
    assert fp.expected([{**r, "impact": None} for r in _rows(1, 5, 9)], ON) == {}
    assert fp.expected(_rows(1, 5, 9, ago=0)[:1], ON - timedelta(days=5)) == {}  # nothing from after the day


def test_prices():
    roles = {p: "BAT" if p < 200 else "WK" for p in range(260)}
    price = fp.prices({p: float(p) for p in range(260)}, roles)
    assert price[199] == price[259] == fp.DEAREST and price[0] == price[200] == fp.CHEAPEST  # ranked within the role
    assert all(v * 2 == int(v * 2) for v in price.values())
    assert [price[p] for p in range(200)] == sorted(price[p] for p in range(200))
    assert fp.prices({1: 5.0}, {1: "AR"}) == {1: fp.DEAREST}


def test_credits_bind():
    """On the committed player facts the cheapest and dearest 11 straddle 100 credits, as the plan wants."""
    roles = {p: r for p, r in enumerate(["WK"] * 119 + ["BAT"] * 356 + ["AR"] * 238 + ["BOWL"] * 463)}
    price = sorted(fp.prices({p: float(p) for p in roles}, roles).values())
    assert sum(price[:11]) == 55 and sum(price[-11:]) > 130


def test_player_facts_file():
    facts = json.loads((Path(__file__).resolve().parents[1] / "data/fantasy/players.json").read_text())
    assert len(facts) > 1100 and all(f.get("country") for f in facts.values())
    assert facts["494230"]["country"] == "Pakistan"  # Asif Ali
