"""
Story-style match preview cards (MATCH_PREVIEW_VIZ_PLAN.md).

build_story(ctx) runs every registered CardSpec, drops cards with no data or below their sample
floor, adds the "At a glance" summary built from those cards, ranks the cards inside each chapter
(chapters keep a fixed order), and returns the JSON manifest the frontend renders. A card that fails to build is logged and left out; it never takes
the story down.
"""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from services.preview_cards.closing import closing_card
from services.preview_cards.context import PreviewContext
from services.preview_cards.existing import EXISTING
from services.preview_cards.fantasy import FANTASY
from services.preview_cards.glance import at_a_glance
from services.preview_cards.ground import GROUND
from services.preview_cards.spec import CHAPTERS, Card, CardSpec
from services.preview_cards.players import PLAYERS
from services.preview_cards.red_ball import RED_BALL
from services.preview_cards.series import SERIES
from services.preview_cards.teams import TEAMS

logger = logging.getLogger(__name__)

REGISTRY: List[CardSpec] = [*SERIES, *EXISTING, *GROUND, *TEAMS, *PLAYERS, *FANTASY, *RED_BALL]

# Part of the cached story's key (routers/match_preview.py): bump when any card's logic or copy
# changes, so a deploy never serves stories built by older code. Data loads expire it on their own.
STORY_VERSION = "2026-11-04.1"  # match ids on recent results and totals points: they link to scorecards
STORYLINE_BOOST = 1.25


def build_story(ctx: PreviewContext, registry: List[CardSpec] = None) -> Dict[str, Any]:
    from database import format_tables

    with format_tables(ctx.db, ctx.fmt):  # Tests have tables of their own
        return _build_story(ctx, registry)


def _build_story(ctx: PreviewContext, registry: List[CardSpec] = None) -> Dict[str, Any]:
    cards: List[Card] = []
    for spec in registry or REGISTRY:
        try:
            card = spec.make(ctx)
        except Exception as exc:  # pragma: no cover - one card never breaks the story
            logger.warning("preview card %s failed: %r", spec.id, exc)
            continue
        if card is not None:
            cards.append(card)
    try:  # the approved storylines (MATCH_PREVIEW_STORYLINES_PLAN.md chunk 4): not registry cards, one per point
        from services.preview_cards.storylines import cards as storyline_cards

        cards.extend(storyline_cards(ctx))
        # Cards elsewhere about a storyline's players move up in their chapter (chunk 5): the story follows the talk.
        from services.preview_cards.storylines import players as storyline_players

        names = storyline_players(ctx)
        if names:
            for c in cards:
                if c.chapter != "storylines" and any(n in c.title or n in json.dumps(c.payload, default=str) for n in names):
                    c.relevance = round(c.relevance * STORYLINE_BOOST, 4)
    except Exception as exc:  # pragma: no cover
        logger.warning("preview storylines failed: %r", exc)
    try:
        glance = at_a_glance(ctx, cards)
    except Exception as exc:  # pragma: no cover
        logger.warning("preview card glance failed: %r", exc)
        glance = None
    if glance is not None:
        cards.append(glance)
    closing = closing_card(cards, {spec.id: spec.question for spec in (registry or REGISTRY) if ctx.fmt in spec.formats})
    if closing is not None:
        cards.append(closing)
    chapters = []
    # A namesake's side suffix is dropped for the fixture's own sides (chunk 4 of PLAYER_IDS_PLAN.md).
    from services.player_identity import drop_obvious_sides

    sides = [ctx.team1, ctx.team2, ctx.t1, ctx.t2]
    for chapter_id, title in CHAPTERS:
        chapter_cards = sorted((c for c in cards if c.chapter == chapter_id), key=lambda c: -c.relevance)
        if chapter_cards:
            chapters.append({"id": chapter_id, "title": title,
                             "cards": [drop_obvious_sides(c.to_json(), sides) for c in chapter_cards]})
    return {
        "fixture": {"venue": ctx.venue, "team1": ctx.t1, "team2": ctx.t2, "format": ctx.fmt, "gender": ctx.gender,
                    # Everything needed to rebuild this story: a card's graphic (snapshot kind
                    # preview_card) is made server-side from these, never from client data.
                    "params": context_params(ctx)},
        "chapters": chapters,
    }


PARAM_KEYS = ("venue", "team1", "team2", "team1_short", "team2_short", "format", "start_date", "end_date",
              "include_international", "top_teams", "day_or_night")


def cached_story(db, ctx: PreviewContext) -> Dict[str, Any]:
    """The story as the site serves it (GET /match-preview-cards): a story is ~30 queries, so the finished story is cached
    per data load (query_cache) and a repeat view is one lookup. STORY_VERSION keeps a deploy from serving stories built
    by older code. The Instagram preview (services/ig_backlog.preview_post) reads it here too, so its slides are the
    story the site shows."""
    from services.query_cache import cached_run

    from services.preview_cards.storylines import fingerprint

    # An approval, edit or new test changes the storylines without a data load: part of the key, so it shows at once.
    key = {"endpoint": "preview_story", "story_version": STORY_VERSION, "storylines": fingerprint(ctx), **context_params(ctx)}
    return cached_run(db, key, lambda: build_story(ctx))


def context_params(ctx: PreviewContext) -> Dict[str, Any]:
    return {"venue": ctx.venue, "team1": ctx.team1, "team2": ctx.team2, "team1_short": ctx.team1_short,
            "team2_short": ctx.team2_short, "format": ctx.fmt,
            "start_date": ctx.start.isoformat() if ctx.start else None,
            "end_date": ctx.end.isoformat() if ctx.end else None,
            "include_international": ctx.include_international, "top_teams": ctx.top_teams,
            "day_or_night": ctx.day_or_night}


def context_from_params(db, params: Dict[str, Any]) -> PreviewContext:
    """The PreviewContext a story was built with, from context_params (validated here)."""
    def day(v):
        return date.fromisoformat(v) if v else None
    fmt = params.get("format") or "T20"
    if fmt not in ("T20", "ODI", "TEST"):
        raise ValueError("format must be T20, ODI or TEST")
    if not params.get("venue") or not params.get("team1") or not params.get("team2"):
        raise ValueError("venue, team1 and team2 are required")
    if params.get("day_or_night") not in (None, "day", "night"):
        raise ValueError("day_or_night must be day or night")
    return PreviewContext(
        db=db, venue=str(params["venue"]), team1=str(params["team1"]), team2=str(params["team2"]), fmt=fmt,
        gender="male", start=day(params.get("start_date")), end=day(params.get("end_date")),
        include_international=bool(params.get("include_international", True)),
        top_teams=max(1, min(50, int(params.get("top_teams") or 20))), day_or_night=params.get("day_or_night"),
        team1_short=params.get("team1_short"), team2_short=params.get("team2_short"),
    )


def build_card(ctx: PreviewContext, card_id: str) -> Optional[Tuple[Dict[str, Any], str]]:
    """One card (its JSON) and its chapter title, building only what it needs."""
    titles = dict(CHAPTERS)
    if card_id in ("glance", "ask") or card_id.startswith("storyline-"):  # made with the whole story
        story = build_story(ctx)
        for chapter in story["chapters"]:
            for card in chapter["cards"]:
                if card["id"] == card_id:
                    return card, chapter["title"]
        return None
    spec = next((s for s in REGISTRY if s.id == card_id and ctx.fmt in s.formats), None)
    if spec is None:
        return None
    from database import format_tables

    with format_tables(ctx.db, ctx.fmt):
        card = spec.make(ctx)
    return (card.to_json(), titles[card.chapter]) if card else None


__all__ = ["PreviewContext", "STORY_VERSION", "build_story", "cached_story", "build_card", "context_from_params", "context_params", "REGISTRY"]
