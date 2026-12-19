"""The Lineup Lab's data (services/lineup_lab.py): a default XII that lost players is topped up legally."""
from services.lineup_lab import _fill


def _p(n, os=False, balls=100):
    return {"n": n, "os": os, "bat": {"pp": [balls, 0, 0, 0.0]}, "bowl": {}}


def test_fill_tops_up_to_eleven_and_a_twelfth_with_four_overseas_at_most():
    rows = [_p(f"I{i}", balls=50 + i) for i in range(8)] + [_p(f"O{i}", os=True, balls=500 + i) for i in range(6)]
    xi, sub = _fill(rows, ["I0", "O0", "O1"], None)
    assert len(xi) == 11 and sub and sub not in xi
    assert sum(1 for n in xi + [sub] if n.startswith("O")) == 4
    assert xi[:3] == ["I0", "O0", "O1"]


def test_fill_keeps_a_whole_default():
    rows = [_p(f"P{i}") for i in range(14)]
    xi = [f"P{i}" for i in range(11)]
    assert _fill(rows, xi, "P11") == (xi, "P11")


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


class _FakeDb:
    """Answers usage()'s three queries in order: overs by bowler, the playing XIs, and names to ids."""

    def __init__(self, *answers):
        self.answers = list(answers)

    def execute(self, *_a, **_k):
        return _Rows(self.answers.pop(0))


def test_usage_counts_each_xi_players_overs_including_the_ones_who_did_not_bowl():
    from services.lineup_lab import usage

    pattern = [0, 1, 0, 1, 2, 1, 3, 4, 3, 4, 3, 4, 2, 3, 4, 0, 2, 0, 1, 2]
    overs = [("m1", 1, "IPL", "Side", o, 100 + b, 6) for o, b in enumerate(pattern)]
    overs.append(("m1", 1, "IPL", "Side", 3, 104, 1))  # a ball from someone else mid-over: the over stays with its bowler
    xi = [("m1", "Side", f"P{i}") for i in range(11)]
    names = [(f"P{i}", 100 + i) for i in range(11)]
    use, prior, templates = usage(_FakeDb(overs, xi, names), [100, 105])
    assert use[100]["k"][1] == [0, 0, 0, 0, 1] and use[100]["ph"][1] == [2, 0, 2]
    assert use[105]["k"][1] == [1, 0, 0, 0, 0]  # in the XI, didn't bowl: a zero, which is what makes it a usage record
    assert prior == [round(6 / 11, 4), 0, 0, 0, round(5 / 11, 4)]
    assert templates == [pattern]


def test_pick_takes_the_most_picked_eleven_in_their_usual_order_and_old_matches_fade():
    from datetime import date

    from services.lineup_lab import _pick

    regulars = [(i, f"R{i}") for i in range(11)]
    tour = [(i, f"R{i}") for i in range(6)] + [(100 + i, f"T{i}") for i in range(5)]  # five rested for a late tour
    old = [(date(2026, 2, 7 + k), regulars) for k in range(8)]  # a World Cup ten months ago
    late = [(date(2026, 12, 1 + k), tour) for k in range(3)]
    pool, xi = _pick(late + old)
    assert xi == [f"R{i}" for i in range(11)]  # 8 matches ten months old (0.56 each) outweigh 3 new ones
    assert {p["name"] for p in pool} == {f"R{i}" for i in range(11)} | {f"T{i}" for i in range(5)}
    assert next(p for p in pool if p["name"] == "T0")["caps"] == 3
    pool, xi = _pick(late * 4 + old)  # twelve new matches: the new men are in
    assert "T0" in xi and xi.index("R0") == 0
