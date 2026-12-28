"""
Weekly adoption report (growth plan G0). Shared by GET /admin/usage and scripts/usage_report.py.
"""

from collections import defaultdict
from typing import Any, Dict, List

from sqlalchemy.orm import Session
from sqlalchemy.sql import text


def _has_table(db: Session, name: str) -> bool:
    return bool(db.execute(text("SELECT to_regclass(:n)"), {"n": name}).scalar())


# A referrer from somewhere other than our own site.
_EXTERNAL_REFERRER = ("COALESCE(NULLIF(split_part(split_part(referrer, '://', 2), '/', 1), ''), '') "
                      "NOT IN ('', :own, 'www.' || :own)")
# A bot asking a question by URL: no referrer, only /query?nl= or ?q= pages, no query run ("Grayscale", 27 Oct-14 Nov
# 2026: five ids, US, a page view and a question each). Two events, so it passed the people rule.
_URL_ASKER = ("bool_and(COALESCE(referrer, '') = '' AND event IN ('page_view', 'nl_search') "
              "AND (path LIKE '/query?nl=%' OR path LIKE '/query?q=%'))")
# Did something a page load doesn't do on its own: two different pages, two query runs, or any other action (a question,
# a game, a share...). Page views, the query a /query link runs on load, and note or card views don't count by
# themselves. Crawlers from Nov 2026 passed the old 2-events rule: a US bot opening one /query?batters= link each
# (a page view + its query run, 640 "people" in the week of 30 Nov) and a sitemap crawl logging two page views per
# scorecard (1,035 in the week of 23 Nov).
# game_start counts as a load too: the games fire it on opening a fresh deal or puzzle. A preview story's first card is
# automatic; swiping to a second is not.
_ENGAGED = ("(COUNT(DISTINCT split_part(path, '?', 1)) >= 2 OR COUNT(*) FILTER (WHERE event = 'query_run') >= 2 "
            "OR COUNT(DISTINCT props->>'card') FILTER (WHERE event = 'card_view') >= 2 "
            "OR bool_or(event NOT IN ('page_view', 'query_run', 'note_view', 'card_view', 'game_start')))")
# Arrived from another site, or on one of our own tagged links (Instagram and WhatsApp often send no referrer).
_FROM_OUTSIDE = f"({_EXTERNAL_REFERRER} OR path LIKE '%utm_source=%')"
# Last 7 days' people (see `people` below), for the top pages, sources and countries.
_PEOPLE_7D = f"""
    anon_id IN (SELECT anon_id FROM app_events WHERE ts >= now() - interval '7 days' AND anon_id NOT LIKE 'embed-%'
                GROUP BY anon_id HAVING ({_ENGAGED} OR bool_or({_FROM_OUTSIDE})) AND NOT {_URL_ASKER})
"""


def recent_errors(db: Session, days: int = 7, limit: int = 40) -> List[Dict[str, Any]]:
    """What failed for people, one row a fault, most often first: on the API, in pages built in the background, in the
    connector (its caller's mistakes too: a tool that invites them is worth fixing), in a typed question's query, and in
    the browser. `times` for the API stops at services/error_log.PER_HOUR an hour."""
    parts = ["""
        SELECT 'connector' AS source, tool AS place, COALESCE(error, outcome) AS error, ts, args::text AS example, client AS who
        FROM mcp_call_log WHERE outcome <> 'ok'""", """
        SELECT 'question', 'typed question', COALESCE(run_error, run_status), created_at::timestamptz, query_text, NULL
        FROM nl_query_log WHERE run_status = 'error'""", """
        SELECT 'browser', split_part(path, '?', 1), props->>'error', ts, path, anon_id FROM app_events WHERE event = 'client_error'"""]
    if _has_table(db, "error_log"):
        parts.append("SELECT source, place, error, ts, detail::text, NULL FROM error_log")
    return [dict(r) for r in db.execute(text(f"""
        SELECT source, place, error, COUNT(*) AS times, COUNT(DISTINCT who) AS visitors, MAX(ts) AS last,
               (ARRAY_AGG(example ORDER BY ts DESC))[1] AS example
        FROM ({' UNION ALL '.join(parts)}) x WHERE ts >= now() - make_interval(days => :days)
        GROUP BY 1, 2, 3 ORDER BY times DESC, last DESC LIMIT :limit"""), {"days": days, "limit": limit}).mappings().all()]


def build_usage_report(db: Session, weeks: int = 8) -> Dict[str, Any]:
    """Week-by-week adoption: web users and actions, games, NL searches, connector usage, and
    Notes reach (note views, embeds on other sites, packs posted and the visits they bring)."""
    weeks = max(1, min(int(weeks), 52))
    # Whole weeks: from the Monday (weeks - 1) weeks back, so the oldest row is never a partial week.
    params = {"since": f"{weeks - 1} weeks", "own": "hindsightcricket.com"}

    def rows(sql: str) -> List[Dict[str, Any]]:
        return [dict(r) for r in db.execute(text(sql), params).mappings().all()]

    # People, not crawlers: search engines rendering the scorecard sitemaps (from 23 Oct 2026) arrive as one page view
    # under a brand-new id with no referrer, ~14,000 in a day, and swamped the weekly users (18,586 v Vercel's 192). A
    # visitor counts as a person in a week they did something there (_ENGAGED), or on arriving from another site.
    people = rows(f"""
        WITH v AS (
            SELECT date_trunc('week', ts)::date AS week, anon_id, {_ENGAGED} AS engaged,
                   bool_or({_FROM_OUTSIDE}) AS from_outside, {_URL_ASKER} AS url_asker
            FROM app_events WHERE ts >= date_trunc('week', now()) - (:since)::interval AND anon_id NOT LIKE 'embed-%'
            GROUP BY 1, 2
        )
        SELECT week, COUNT(*) FILTER (WHERE (engaged OR from_outside) AND NOT url_asker) AS users,
               COUNT(*) FILTER (WHERE NOT ((engaged OR from_outside) AND NOT url_asker)) AS crawler_visits,
               COUNT(*) AS all_visitor_ids
        FROM v GROUP BY 1 ORDER BY 1 DESC
    """)
    web = rows("""
        SELECT date_trunc('week', ts)::date AS week,
               COUNT(DISTINCT session_id) AS sessions,
               COUNT(*) FILTER (WHERE event = 'page_view') AS page_views,
               COUNT(*) FILTER (WHERE event = 'query_run') AS query_runs,
               COUNT(*) FILTER (WHERE event = 'share') AS shares,
               -- "Make a graphic" (query builder): graphics made, and the people making them.
               COUNT(*) FILTER (WHERE event = 'graphic_made') AS graphics_made,
               COUNT(DISTINCT anon_id) FILTER (WHERE event = 'graphic_made') AS graphic_makers,
               COUNT(DISTINCT anon_id) FILTER (WHERE event = 'game_finish') AS game_players,
               COUNT(*) FILTER (WHERE event = 'game_finish') AS games_finished,
               COUNT(*) FILTER (WHERE event = 'note_view') AS note_views,
               -- Embeds on other people's sites; our own note pages iframe the same embeds.
               COUNT(*) FILTER (WHERE event = 'embed_view' AND COALESCE(props->>'host', '') NOT IN ('', :own)) AS embed_views,
               COUNT(DISTINCT props->>'host') FILTER (WHERE event = 'embed_view' AND COALESCE(props->>'host', '') NOT IN ('', :own)) AS embed_hosts,
               COUNT(DISTINCT anon_id) FILTER (WHERE event = 'page_view' AND path LIKE '%utm_source=embed%') AS embed_visitors,
               COUNT(DISTINCT anon_id) FILTER (WHERE event = 'page_view' AND path LIKE '%utm_campaign=pack-%') AS pack_visitors,
               COUNT(DISTINCT anon_id) FILTER (WHERE event = 'page_view' AND path LIKE '%utm_source=instagram%') AS instagram_visitors,
               COUNT(DISTINCT anon_id) FILTER (WHERE event = 'page_view' AND path LIKE '%utm_source=youtube%') AS youtube_visitors,
               COUNT(DISTINCT anon_id) FILTER (WHERE event = 'page_view' AND (path LIKE '%utm_source=x&%' OR path LIKE '%utm_source=x')) AS x_visitors
        FROM app_events WHERE ts >= date_trunc('week', now()) - (:since)::interval
        GROUP BY 1 ORDER BY 1 DESC
    """)
    content = rows("""
        SELECT week, SUM(notes_published)::int AS notes_published, SUM(embeds_created)::int AS embeds_created,
               SUM(packs_posted)::int AS packs_posted
        FROM (
            SELECT date_trunc('week', published_at)::date AS week, COUNT(*) AS notes_published, 0 AS embeds_created, 0 AS packs_posted
            FROM notes WHERE status = 'published' AND published_at >= date_trunc('week', now()) - (:since)::interval GROUP BY 1
            UNION ALL
            -- Charts frozen by visitors with the "Image & embed" button (not the bot or the admin).
            SELECT date_trunc('week', created_at)::date, 0, COUNT(*), 0
            FROM chart_snapshots WHERE created_by = 'web' AND created_at >= date_trunc('week', now()) - (:since)::interval GROUP BY 1
            UNION ALL
            -- By the week the pack was made: packs carry no posted-at time.
            SELECT date_trunc('week', created_at)::date, 0, 0, COUNT(*)
            FROM content_packs WHERE status = 'posted' AND created_at >= date_trunc('week', now()) - (:since)::interval GROUP BY 1
        ) x GROUP BY week ORDER BY week DESC
    """)
    returning = rows("""
        WITH firsts AS (SELECT anon_id, min(ts) AS first_seen FROM app_events WHERE anon_id NOT LIKE 'embed-%' GROUP BY anon_id)
        SELECT date_trunc('week', e.ts)::date AS week,
               COUNT(DISTINCT e.anon_id) FILTER (WHERE f.first_seen < date_trunc('week', e.ts)) AS returning_users
        FROM app_events e JOIN firsts f USING (anon_id)
        WHERE e.ts >= date_trunc('week', now()) - (:since)::interval
        GROUP BY 1 ORDER BY 1 DESC
    """)
    mcp = rows("""
        SELECT date_trunc('week', ts)::date AS week, COUNT(*) AS calls,
               COUNT(DISTINCT caller_hash) AS distinct_callers,
               -- Conversations from people other than the owner (session_hash exists from migration 024).
               COUNT(DISTINCT session_hash) FILTER (WHERE NOT is_owner) AS outside_sessions,
               COUNT(*) FILTER (WHERE is_owner) AS owner_calls,
               COUNT(*) FILTER (WHERE outcome <> 'ok') AS failed_calls,
               jsonb_object_agg(COALESCE(client, '?'), 1) AS clients
        FROM mcp_call_log WHERE ts >= date_trunc('week', now()) - (:since)::interval
        GROUP BY 1 ORDER BY 1 DESC
    """)
    # Conversations by people other than the owner. Claude's connector sends no session id (2 of 487 calls in Oct
    # 2026) and caller_hash changes with Anthropic's egress server, so a conversation is estimated from the calls'
    # timing: 30 minutes without a call starts a new one. Two people at once count as one: an undercount.
    convos = rows("""
        WITH c AS (
            SELECT ts, CASE WHEN ts - LAG(ts) OVER (ORDER BY ts) <= interval '30 minutes' THEN 0 ELSE 1 END AS starts
            FROM mcp_call_log WHERE NOT is_owner AND ts >= date_trunc('week', now()) - (:since)::interval
        )
        SELECT date_trunc('week', ts)::date AS week, SUM(starts)::int AS outside_conversations FROM c
        GROUP BY 1 ORDER BY 1 DESC
    """)
    jev = rows("""
        SELECT date_trunc('week', ts)::date AS week, COUNT(*) AS jev_calls,
               COALESCE(SUM(input_tokens), 0) AS jev_input_tokens, COALESCE(SUM(output_tokens), 0) AS jev_output_tokens,
               COUNT(*) FILTER (WHERE NOT ok) AS jev_failed
        FROM jev_usage_log WHERE ts >= date_trunc('week', now()) - (:since)::interval
        GROUP BY 1 ORDER BY 1 DESC
    """) if _has_table(db, "jev_usage_log") else []
    # Plain-English questions from people (the same rule as `people`), not every parse the log holds: bots asking by
    # URL were counted (Q11). Model calls and their cost stay in nl_query_log.
    nl = rows(f"""
        WITH v AS (
            SELECT date_trunc('week', ts)::date AS week, anon_id, {_ENGAGED} AS engaged, bool_or({_FROM_OUTSIDE}) AS from_outside,
                   {_URL_ASKER} AS url_asker, COUNT(*) FILTER (WHERE event = 'nl_search') AS asked
            FROM app_events WHERE ts >= date_trunc('week', now()) - (:since)::interval AND anon_id NOT LIKE 'embed-%'
            GROUP BY 1, 2
        )
        SELECT week, SUM(asked) FILTER (WHERE (engaged OR from_outside) AND NOT url_asker)::int AS nl_searches
        FROM v GROUP BY 1 ORDER BY 1 DESC
    """)
    top_pages = rows(f"""
        SELECT path, COUNT(*) AS views, COUNT(DISTINCT anon_id) AS users
        FROM app_events WHERE event = 'page_view' AND ts >= now() - interval '7 days' AND {_PEOPLE_7D}
        GROUP BY 1 ORDER BY 2 DESC LIMIT 15
    """)
    referrers = rows(f"""
        SELECT COALESCE(NULLIF(split_part(split_part(referrer, '://', 2), '/', 1), ''), '(direct)') AS source,
               COUNT(DISTINCT anon_id) AS users
        FROM app_events WHERE ts >= now() - interval '7 days' AND {_PEOPLE_7D}
        GROUP BY 1 ORDER BY 2 DESC LIMIT 10
    """)
    countries = rows(f"""
        SELECT COALESCE(country, '?') AS country, COUNT(DISTINCT anon_id) AS users
        FROM app_events WHERE ts >= now() - interval '7 days' AND {_PEOPLE_7D}
        GROUP BY 1 ORDER BY 2 DESC LIMIT 10
    """)

    by_week: Dict[str, Dict[str, Any]] = defaultdict(dict)
    for group in (people, web, returning, mcp, convos, jev, nl, content):
        for row in group:
            week = str(row.pop("week"))
            if "clients" in row:
                row["clients"] = sorted((row["clients"] or {}).keys())
            by_week[week].update(row)
    return {
        "weeks": [{"week": week, **values} for week, values in sorted(by_week.items(), reverse=True)],
        "last_7_days": {"top_pages": top_pages, "referrers": referrers, "countries": countries,
                        "errors": recent_errors(db)},
    }
