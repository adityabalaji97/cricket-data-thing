"""Build the Lineup Lab's data (services/lineup_lab.py) into the query cache for today's data version.

  python scripts/warm_lineup_lab.py                  # warm (the nightly refresh-delivery-details workflow runs this)
  python scripts/warm_lineup_lab.py --out FILE.json  # build and write a file instead (no cache write)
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
    a = ap.parse_args()
    from database import SessionLocal
    from services import lineup_lab

    db = SessionLocal()
    t = time.time()
    try:
        data = lineup_lab.build(db) if a.out else lineup_lab.get_page(db, wait=True)
    finally:
        db.close()
    teams = data["teams"]
    print(f"lineup lab: {len(teams)} sides, {sum(len(t['squad']) for t in teams.values())} players, "
          f"{len(json.dumps(data)) // 1024} KB, {time.time() - t:.0f}s")
    if a.out:
        with open(a.out, "w") as f:
            json.dump(data, f)


if __name__ == "__main__":
    main()
