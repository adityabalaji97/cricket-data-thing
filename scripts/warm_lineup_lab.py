"""Build the Lineup Lab's data (services/lineup_lab.py) into the query cache for today's data version.

  python scripts/warm_lineup_lab.py                  # warm (the nightly refresh-delivery-details workflow runs this)
  python scripts/warm_lineup_lab.py --out FILE.json  # build and write FILE.ipl.json and FILE.t20i.json instead (no cache)
  python scripts/warm_lineup_lab.py --comp t20i      # one of the two
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("USAGE_LOGGING", "0")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--comp", choices=("ipl", "t20i"), help="one build only (default: both)")
    a = ap.parse_args()
    from database import SessionLocal
    from services import lineup_lab

    for comp in (a.comp,) if a.comp else ("ipl", "t20i"):  # one at a time: production has two workers
        db = SessionLocal()
        t = time.time()
        try:
            if a.out:
                data = lineup_lab.build_t20i(db) if comp == "t20i" else lineup_lab.build(db)
            else:
                data = lineup_lab.get_page(db, wait=True, comp=comp)
        finally:
            db.close()
        teams = data["teams"]
        print(f"lineup lab {comp}: {len(teams)} sides, {sum(len(t['squad']) for t in teams.values())} players, "
              f"{len(json.dumps(data)) // 1024} KB, {time.time() - t:.0f}s")
        if a.out:
            with open(a.out.replace(".json", f".{comp}.json"), "w") as f:
                json.dump(data, f)


if __name__ == "__main__":
    main()
