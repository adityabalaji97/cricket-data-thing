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
