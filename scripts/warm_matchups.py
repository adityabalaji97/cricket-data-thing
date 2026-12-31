#!/usr/bin/env python3
"""
Build the widest frames the Matchups page shares (services/matchup_page.warm) into the query cache after the nightly load:
everyone against each kind of bowling in T20s and in the IPL, right- and left-handers. Cold, one is 3 to 8 seconds.
Then the pools the two-player page reads its places from (services/compare_page.warm).

    python scripts/warm_matchups.py
"""
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.disable(logging.INFO)


def main() -> int:
    from database import get_session
    from services import compare_page, player_page
    from services.matchup_page import warm

    t = time.time()
    db = next(get_session())
    print(f"{warm(db)} frames in {time.time() - t:.0f}s")
    t = time.time()
    print(f"{compare_page.warm(db)} comparison pools in {time.time() - t:.0f}s")
    t = time.time()
    print(f"{player_page.warm(db)} player page baselines in {time.time() - t:.0f}s")
    from services import usual

    t = time.time()
    print(f"{usual.warm(db)} pools for the query builder's usual in {time.time() - t:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
