"""
Fill field_cells, field_pool and field_outs (migration 053): what each year's 150 busiest batters did, by kind of ball, for the Compare page.

Nightly: this year and last. --all: every year from 2014 (Tests) or 2015. Each year of each format and scope is replaced whole, in its own transaction.

Usage: python scripts/build_field_cells.py [--all] [--format TEST] [--dry-run]
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("USAGE_LOGGING", "0")
logging.basicConfig(level=logging.WARNING, format="%(message)s")
log = logging.getLogger("build_field_cells")
log.setLevel(logging.INFO)


def one(db, fmt: str, scope: str, y: int, dry: bool) -> int:
    from sqlalchemy import text

    from database import format_tables
    from services.compare_page import _OUT
    from services.sides_page import COLS, HOW, POOL, SUMS, columns, where_of

    c = columns(fmt)
    w = where_of(fmt, "all" if fmt == "TEST" else scope, y, y)
    p = {**w.params, "f": fmt, "s": scope, "y": y}
    how = " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in HOW.items())
    with format_tables(db, fmt):
        pids = [q[0] for q in db.execute(text(f"SELECT dd.p_bat FROM delivery_details dd WHERE {w.sql} AND dd.p_bat IS NOT NULL GROUP BY 1 ORDER BY COUNT(*) DESC, 1 LIMIT {POOL}"), w.params)]
        if dry or not pids:
            return len(pids)
        for t in ("field_cells", "field_pool", "field_outs"):
            db.execute(text(f"DELETE FROM public.{t} WHERE fmt = :f AND scope = :s AND y = :y"), {"f": fmt, "s": scope, "y": y})
        db.execute(text("INSERT INTO public.field_pool (fmt, scope, y, pid) SELECT :f, :s, :y, UNNEST(CAST(:pids AS bigint[]))"), {"f": fmt, "s": scope, "y": y, "pids": pids})
        cols = [k for k in COLS if k != "y"]
        n = db.execute(text(f"""INSERT INTO public.field_cells (fmt, scope, y, hand, {', '.join(cols)}, b, r, w, ss, f, n)
            SELECT :f, :s, :y, dd.bat_hand, {', '.join(c[k] for k in cols)}, {SUMS} FROM delivery_details dd
            WHERE {w.sql} AND dd.bat_hand IN ('RHB', 'LHB') AND dd.p_bat = ANY(:pids) GROUP BY {', '.join(str(i) for i in range(4, 5 + len(cols)))}"""), {**p, "pids": pids}).rowcount
        db.execute(text(f"""INSERT INTO public.field_outs (fmt, scope, y, hand, place, way, n)
            SELECT :f, :s, :y, dd.bat_hand, {c['place']}, CASE LOWER(dd.dismissal) {how} ELSE 'Other' END, COUNT(*) FROM delivery_details dd
            WHERE {w.sql} AND dd.bat_hand IN ('RHB', 'LHB') AND dd.p_bat = ANY(:pids) AND {_OUT} GROUP BY 4, 5, 6"""), {**p, "pids": pids})
    db.commit()
    return n


def main() -> int:
    from database import SessionLocal
    from services.sides_page import FIRST

    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--format", choices=("T20", "ODI", "TEST"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    today, total, bad = date.today().year, 0, 0
    db = SessionLocal()
    try:
        for fmt in ([args.format] if args.format else ["TEST", "ODI", "T20"]):
            for scope in ("strong",) if fmt == "TEST" else ("strong", "all"):
                for y in range(FIRST[fmt] if args.all else max(FIRST[fmt], today - 1), today + 1):
                    t = time.monotonic()
                    try:
                        n = one(db, fmt, scope, y, args.dry_run)
                    except Exception as exc:  # the year stays as it was; the rest still go
                        db.rollback()
                        bad += 1
                        log.warning("%s %s %s: failed: %r", fmt, scope, y, exc)
                        continue
                    total += n
                    log.info("%s %s %s: %s %s, %.1f s", fmt, scope, y, n, "batters" if args.dry_run else "rows", time.monotonic() - t)
    finally:
        db.close()
    log.info("%s in all", total)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
