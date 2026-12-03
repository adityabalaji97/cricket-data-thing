"""Build the /auction page's data (services/auction_page.py).

  python scripts/build_auction_page.py --out /tmp/auction.json   # build and write a file (no cache write)
  python scripts/build_auction_page.py --warm                     # build into query_cache for today's data_version

The nightly refresh-delivery-details workflow runs --warm as its last step, so the first visitor after a load gets a cached copy.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--warm", action="store_true")
    a = ap.parse_args()
    from database import SessionLocal
    from services import auction_page

    db = SessionLocal()
    t = time.time()
    try:
        data = auction_page.get_page(db, wait=True) if a.warm else auction_page.build(db)
    finally:
        db.close()
    ps = data["players"]
    print(f"auction page: {len(ps)} players, {sum(p['has_data'] for p in ps)} with T20 data, "
          f"{len(data['rank']['recent'])} ranked (recent), {len(data['rank']['smat'])} ranked (SMAT), "
          f"{len(json.dumps(data)) // 1024} KB, {time.time() - t:.0f}s")
    if a.out:
        with open(a.out, "w") as f:
            json.dump(data, f)


if __name__ == "__main__":
    main()
