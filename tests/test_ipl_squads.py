"""IPL squads with the moves since the last auction (services/ipl_squads.py)."""
from services import ipl_squads as S


def test_a_two_way_trade_is_one_deal(monkeypatch):
    rows = [
        {"id": 1, "deal": "pbks-mi-1", "player_name": "Hardik Pandya", "pid": 1, "from_team": "MI", "to_team": "PBKS",
         "price_lakh": 1635, "kind": "trade", "state": "reported", "source": "reports", "announced": None},
        {"id": 2, "deal": "pbks-mi-1", "player_name": "Arshdeep Singh", "pid": 2, "from_team": "PBKS", "to_team": "MI",
         "price_lakh": 1800, "kind": "trade", "state": "reported", "source": "reports", "announced": None},
    ]
    monkeypatch.setattr(S, "moves", lambda db, code, season=2027, as_of=None, reported=True: rows if reported else [])
    d = S.deals(None, "PBKS")
    assert d == [{"other": "MI", "ins": ["Hardik Pandya"], "outs": ["Arshdeep Singh"], "state": "reported",
                  "source": "reports", "when": None}]
    assert S.deals(None, "PBKS", reported=False) == []


class _DB:
    """Answers squad()'s queries: the last auction's lots, then _lot / _overseas lookups by pid."""

    def __init__(self, lots, past=None):
        self.lots, self.past = lots, past or {}

    def execute(self, sql, params=None):
        q = str(sql)
        outer = self

        class R:
            def mappings(self):
                return self

            def all(self):
                return outer.lots

            def first(self):
                return outer.past.get(params["p"])

            def scalar(self):
                row = outer.past.get(params["p"])
                return row and row.get("country")
        return R()


def _move(i, name, pid, frm, to, kind, price=None):
    return {"id": i, "deal": None, "player_name": name, "pid": pid, "from_team": frm, "to_team": to,
            "price_lakh": price, "kind": kind, "state": "confirmed", "source": "t", "announced": None}


def test_auction_buys_releases_and_a_retained_replacement(monkeypatch):
    lots = [{"name": "Shimron Hetmyer", "pid": 1, "role": "Batter", "price_lakh": 1100, "overseas": True},
            {"name": "Riyan Parag", "pid": 2, "role": "Batter", "price_lakh": 1400, "overseas": False}]
    rows = [_move(1, "Shimron Hetmyer", 1, "RR", None, "released"),
            _move(2, "Riyan Parag", 2, None, "RR", "retained", 1400),
            _move(3, "Dasun Shanaka", 3, None, "RR", "retained"),      # a 2026 replacement signing: no lot that year
            _move(4, "Nahid Rana", 4, None, "RR", "bought", 1500),     # overseas from his past lot's country
            _move(5, "Sonny Baker", 1600154, None, "RR", "bought", 2400),  # no past lot: the 2027 list's country
            _move(6, "Uncapped Newcomer", None, None, "RR", "bought", 30)]  # no id at all: kept, Indian
    monkeypatch.setattr(S, "moves", lambda db, code, season=2027, as_of=None, reported=True: rows)
    monkeypatch.setattr(S, "_list_countries", lambda: {1600154: "England"})
    db = _DB(lots, past={3: {"role": "All-rounder", "price_lakh": 75, "overseas": True, "country": "Sri Lanka"},
                         4: {"role": "Bowler", "price_lakh": None, "overseas": True, "country": "Bangladesh"}})
    sq = S.squad(db, "RR")
    assert "Shimron Hetmyer" not in sq
    assert sq["Riyan Parag"]["retained"] and sq["Riyan Parag"]["price"] == 14
    assert sq["Dasun Shanaka"]["retained"] and sq["Dasun Shanaka"]["overseas"]
    assert sq["Nahid Rana"]["overseas"] and sq["Nahid Rana"]["price"] == 15
    assert sq["Sonny Baker"]["overseas"] and sq["Sonny Baker"]["price"] == 24
    assert not sq["Uncapped Newcomer"]["overseas"] and sq["Uncapped Newcomer"]["pid"] is None


def test_after_the_auction_only_its_unsold_can_be_signed(monkeypatch):
    class DB:
        def __init__(self, bought):
            self.bought = bought

        def execute(self, sql, params=None):
            q = str(sql)
            rows = ["Riley Meredith", "Dan Lawrence"] if "ANY(:p)" in q else ["Liam Livingstone", "Dan Lawrence"]  # the list; last year's pool
            return type("R", (), {"scalar": lambda _: self.bought, "scalars": lambda s: s, "all": lambda _: rows})()

    monkeypatch.setattr(S, "_list_countries", lambda: {1: "Australia", 2: "England"})
    monkeypatch.setattr(S, "squad", lambda db, c, season: {"Dan Lawrence": {}} if c == "KKR" else {})
    assert S.available(DB(68)) == {"Riley Meredith"}       # Livingstone retired and never entered; Lawrence was bought
    assert S.available(DB(0)) == {"Liam Livingstone"}      # before the auction: last year's unsold and the released
