"""
Pre-build the match previews for the next day's fixtures, after the nightly load.

The nightly refresh bumps the data version, so every cached page and story (query_cache) is stale. For each upcoming fixture
this builds the preview page (services/preview_page.py), under the sides' names as the site's links write them, and the
story of cards behind the Instagram posts and saved graphics.

Usage: python scripts/warm_previews.py [--hours 36] [--dry-run]
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("USAGE_LOGGING", "0")

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("warm_previews")

# (include_international, top_teams): what the posts and graphics use.
VARIANTS = ((True, 20),)


def site_team(name: str, teams):
    """The team the page resolves a fixture's name or abbreviation to."""
    want = (name or "").strip().lower()
    for t in teams:
        if want in ((t.get("full_name") or "").lower(), (t.get("abbreviated_name") or "").lower()):
            return t
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=int, default=36)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    import main as app
    from database import get_session
    from mcp_server.server import _default_window
    from routers.match_preview import get_match_preview_cards
    from services.fixture_scraper import fetch_upcoming_fixtures

    db = next(get_session())
    teams = app.get_teams(db=db)
    now = datetime.now(timezone.utc)
    built = skipped = 0
    if not args.dry_run:
        from services.test_days import day_book

        try:
            log.info("Test day book: %s days", len(day_book(db)))
        except Exception as exc:
            db.rollback()
            log.warning("failed Test day book: %r", exc)
    for f in fetch_upcoming_fixtures(30, tests=True):
        start = f.get("start_utc")
        if not start or f.get("format") not in ("T20", "ODI", "TEST") or not f.get("venue"):
            continue
        # A Test is on for five days, so its preview is still being opened after it starts.
        playing = f["format"] == "TEST" and f.get("is_live")
        if not playing and not now < datetime.fromisoformat(start) <= now + timedelta(hours=args.hours):
            continue
        t1 = site_team(f.get("team1_abbr") or f.get("team1"), teams) or site_team(f.get("team1"), teams)
        t2 = site_team(f.get("team2_abbr") or f.get("team2"), teams) or site_team(f.get("team2"), teams)
        if not t1 or not t2:
            log.info("skip %s v %s: team not on the site", f.get("team1"), f.get("team2"))
            skipped += 1
            continue
        if not args.dry_run:  # the page the site shows; the stories below make the posts and saved graphics
            from services.preview_page import get_page

            t0 = time.time()
            try:
                get_page(db, f["venue"], t1["full_name"] or t1["abbreviated_name"], t2["full_name"] or t2["abbreviated_name"], f["format"], wait=True)
                # A visitor's link has the fixture's own spellings.
                get_page(db, f["venue"], f["team1"], f["team2"], f["format"], wait=True)
                log.info("built page %s v %s: %.1fs", f["team1"], f["team2"], time.time() - t0)
            except Exception as exc:
                db.rollback()
                log.warning("failed page %s v %s: %r", f["team1"], f["team2"], exc)
        window_start, _ = _default_window(f["format"])
        for intl, top in VARIANTS:
            label = f"{t1['abbreviated_name']} v {t2['abbreviated_name']} at {f['venue']} ({f['format']}, intl={intl}, top={top})"
            if args.dry_run:
                log.info("would build %s", label)
                continue
            t0 = time.time()
            try:
                story = get_match_preview_cards(
                    venue=f["venue"], team1_id=t1["full_name"] or t1["abbreviated_name"],
                    team2_id=t2["full_name"] or t2["abbreviated_name"], start_date=window_start, end_date=None,
                    include_international=intl, top_teams=top, day_or_night=None, format=f["format"],
                    team1_short=t1["abbreviated_name"], team2_short=t2["abbreviated_name"], db=db,
                )
                cards = sum(len(c["cards"]) for c in story.get("chapters", []))
                log.info("built %s: %s cards, %.1fs", label, cards, time.time() - t0)
                built += 1
            except Exception as exc:  # one fixture never stops the rest
                db.rollback()
                log.warning("failed %s: %r", label, exc)
    log.info("done: %s stories built, %s fixtures skipped", built, skipped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
