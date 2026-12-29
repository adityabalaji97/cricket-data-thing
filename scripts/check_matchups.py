#!/usr/bin/env python3
"""
Matchups figures that were checked by hand against the query builder (29 Dec 2026), with the last day fixed so new matches don't
move them. Read only; exits 1 when one has changed: a correction to old balls, or a rule that broke.

    python scripts/check_matchups.py            # the database in DATABASE_URL (or .env)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
END = "2026-12-28"


def main() -> int:
    from database import get_session
    from services.matchup_page import Ask, build

    db, bad = next(get_session()), 0

    def check(what, got, want, near=0.0):
        nonlocal bad
        ok = got is not None and abs(got - want) <= near
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {what}: {got} (checked: {want})")

    def total(what, d, b, r, w, im=None):
        for k, v in (("balls", b), ("runs", r), ("out", w)):
            check(f"{what}, {k}", d["o"][k[0] if k != "out" else "w"], v)
        if im is not None:
            check(f"{what}, Impact", d["o"]["im"], im, 0.2)

    total("Rohit v short pace, ODIs", build(db, Ask("ODI", bat="Rohit Sharma", bowl_type="pace", length="SHORT", end=END)), 471, 1272, 13)
    d = build(db, Ask("T20", bat="Virat Kohli", bowl_type="sla", league="IPL", end=END))
    total("Kohli v left-arm orthodox, IPL", d, 660, 763, 10, -94.1)
    check("Kohli v left-arm orthodox, IPL, RAA", d["o"]["raa"], -168.0, 0.2)
    top = [x for x in d["field"]["rows"] if x["top"]]
    me = next(x for x in top if x.get("me"))
    check("his place for RAA", 1 + sum(x["raa"] > me["raa"] for x in top), 58)
    check("his place for WAA", 1 + sum(x["waa"] > me["waa"] for x in top), 9)
    d = build(db, Ask("TEST", bat_team="India", bowl_team="Australia", country="India", end=END))
    total("India v Australia, Tests in India", d, 6709, 3189, 114)
    kohli = next(x for x in d["edge"]["pairs"]["rows"] if (x["bat"], x["bowl"]) == ("Virat Kohli", "Todd Murphy"))
    check("Kohli v Murphy, out", kohli["w"], 4)
    check("Kohli v Murphy, expected", kohli["x"], 1.58, 0.01)
    total("Dube v Bumrah, IPL", build(db, Ask("T20", bat="Shivam Dube", bowl="Jasprit Bumrah", league="IPL", since=2015, end=END)), 35, 23, 3, -32.3)
    print("all as checked" if not bad else f"{bad} changed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
