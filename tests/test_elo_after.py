"""Ratings after a match (services/elo.py), and one rating stream per format (elo_update_service.py). No database."""
from datetime import date
from types import SimpleNamespace

import pytest

from elo_calculator import ELOCalculator
from elo_update_service import ELOUpdateService
from scripts.recompute_elo import recompute
from services.elo import K_FACTOR, elo_after, elo_after_sql


@pytest.mark.parametrize("mine,other,winner", [(1500, 1500, "A"), (1765, 1579, "A"), (1300, 1705, "B"), (1512, 1488, None)])
def test_after_a_match_is_what_the_next_one_starts_from(mine, other, winner):
    c = ELOCalculator()
    c.team_ratings = {"A": mine, "B": other}
    _, _, a, b = c.update_ratings("A", "B", winner)
    score = 0.5 if winner is None else float(winner == "A")
    assert (elo_after(mine, other, score), elo_after(other, mine, 1 - score)) == (a, b)
    assert c.k_factor == K_FACTOR


def test_the_sql_names_the_right_sides():
    sql = elo_after_sql(2)
    assert sql.startswith("(m.team2_elo + ") and "winner = m.team2 THEN 1.0" in sql and "(m.team1_elo - m.team2_elo)" in sql


def test_new_matches_start_from_ratings_in_their_own_format(monkeypatch):
    service, asked = ELOUpdateService(), []
    monkeypatch.setattr(service, "_load_existing_team_ratings", lambda session, before, fmt=None, gender="male": asked.append((fmt, gender)))
    monkeypatch.setattr(service, "_commit_elo_updates", lambda session, updates: len(updates))
    m = SimpleNamespace(id="1", date=date(2026, 12, 22), team1="Sri Lanka", team2="India", winner="India", match_type="international")
    service.calculate_elo_for_chronological_matches([m], None, fmt="T20", gender="male")
    assert asked == [("T20", "male")]


def test_a_recompute_chains_the_matches():
    m = lambda i, winner: SimpleNamespace(id=i, team1="A", team2="B", winner=winner, match_type="league")  # noqa: E731
    values, final = recompute([m("1", "A"), m("2", "B"), m("3", None)])
    assert values[0] == ("1", 1500, 1500) and values[1] == ("2", 1516, 1484)
    assert final["A"] + final["B"] == 3000
