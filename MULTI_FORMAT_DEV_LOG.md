# Multi-Format Dev Log

Plan: [MULTI_FORMAT_PLAN.md](MULTI_FORMAT_PLAN.md) · Working dir: `/Users/adityabalaji/cdt/cricket-data-thing`

> **Every agent (Claude or Codex) reads the CURRENT STATE block below before doing anything else,
> and updates it before ending a session.** See "How to update this log" at the bottom.

---

## CURRENT STATE

> ### START HERE (2026-09-24) — U1 + Phase 0 live
>
> **SEARCH TITLES, NOTES FROM POSTS, YOUTUBE (2026-10-06).** services/search_titles.py (Google autocomplete, best-effort; a
> year only when the data is that year), note_drafts.search_titled (international preview/recap notes: "India vs West
> Indies 2nd T20 2026 preview: ..."), services/ig_notes.py (debate/record posts -> draft analysis notes with slide images +
> markdown tables; YouTube Short title/description in facts.youtube; extras_pending hooked into build_ig_backlog,
> ig_match_day, trend_radar; --extras-pending). Admin card: YouTube copy + note link. Digest lists notes to publish.
>
> **INSTAGRAM BIO LINK + REELS (2026-10-06).** /links (src/components/ig/IgLinks.jsx): the bio page, every link tagged
> utm_source=instagram&utm_medium=bio_link, recent posted carousels from GET /snapshots/ig/recent; usage report counts
> instagram_visitors. /g/<carousel> shows every slide. Reels: migration 019 ig_reels (prod applied); ig_slides.make_reel
> (ffmpeg: slides on 1080x1920, crossfades) runs after each render; GET /snapshots/{id}/reel.mp4; admin "Get reel /
> Share reel"; build_ig_backlog --reels-pending for carousels rendered before. Workflows install ffmpeg if missing.
>
> **INSTAGRAM MYTHS, PLAY-ALONG, TREND RADAR (2026-10-06).** services/ig_posts/myths.py (published notes with a SPEC: claim,
> bucket_bars from the results tables, forest of effects with CIs, verdict; h0 only so far), play.py ("Whose innings is
> this?" from a 14-day-old Guess the Innings puzzle; the game's InningsClue as visual innings_wagon), trends.py +
> scripts/trend_radar.py + .github/workflows/ig-trend-radar.yml (09:00 IST: Reddit/Cricinfo/Google News RSS -> players
> named -> "Is X the most complete batter ...?" with X highlighted -> Jev appeal -> top 3 queued for today, post_by end of
> tomorrow). render_carousels skips carousels already rendered.
>
> **INSTAGRAM RECORDS + MATCH DAY (2026-10-05).** services/ig_posts/records.py: career races as race_lines by balls AND by
> innings (each with its own coverage caveat) + a milestone table (SR/econ, RAA, WPA up to the milestone date); weird
> race ideas use it (ig_backlog._record_post). services/ig_posts/match.py: auto preview cards (PREVIEW_CARDS), recap post
> (WP swing via the story's last_meeting with end=match day, WPA/Impact/RAA bars; ODI: runs/wickets). scripts/ig_match_day.py
> (nightly step, Node 22 + google-chrome) queues previews (next 2 days) and recaps (last 2 days) for --team India and
> renders. build_ig_backlog.py --refresh KEY remakes queued posts keeping their day.
>
> **INSTAGRAM v2 CHUNKS 2-4: DEBATE POSTS (2026-10-05).** services/ig_posts: angles.py (per-role metric catalogue, families),
> context.py (one query-builder field per question + derived economy/wpa_per_100/...), planner.py (Jev scores angles per
> question; rules: T20 needs RAA|Impact + WPA, <=2 per family, 4-6 angles; default order without Jev), questions.py
> (templates x scopes; kept only if leaders differ; Jev fan-appeal score), cards.py (scatter_plus, metric_bars, zones,
> scorecard with split verdict), post.py. Visuals in src/components/story/postVisuals.jsx. ig_backlog debate pillar = generator
> (hand-written debate IDEAS removed); myth posts off (MYTH_POSTS) until they chart results JSON. build_ig_backlog renders.
> Jev locally: TYPESAFE_API_KEY=$(heroku config:get TYPESAFE_API_KEY -a cricket-data-thing).
>
> **INSTAGRAM v2 CHUNK 1: SLIDES FROM THE APP'S COMPONENTS (2026-10-05).** /ig/:carouselId/:n (src/components/ig/IgSlide.jsx,
> no site chrome) draws a slide at 432x540; card slides are the story's own StoryCard (exportMode) + VISUALS/POST_VISUALS
> from the card JSON (ig_carousel.for_story_cards). scripts/render_ig_slides.mjs (scripts/lib/cdp.mjs, headless Chrome,
> 2.5x) screenshots 1080x1350; migration 018 ig_slide_images (prod applied); GET /snapshots/{id}/slides/{n}.png; img.mjs
> serves stored slides first (carousels cache 1h). make_ig_preview.py --write renders against --base (deployed site).
> Brand: public/brand/hindsight-mark.svg (bat-h + ball) and two avatars. Plan v2: ~/.claude/plans/glittery-wiggling-muffin.md.
>
> **INSTAGRAM CHUNK 1: CAROUSELS (2026-10-05).** Snapshot kind 'carousel' (static; services/ig_carousel.py): slides hook /
> chart (another snapshot) / text / verdict / end, drawn by api/img.mjs at /img/{id}.png?slide=n. Backlog posts get
> facts.carousel_id + slides (hand-written HOOKS in ig_backlog, no results in hooks); myth = hook, claim, verdict, end
> (note charts are analysis charts, left on the site); match-day = scripts/make_ig_preview.py (preview-story cards frozen as
> preview_card snapshots). Admin IG card: slide strip, "Get slides" then "Share N slides" (iOS needs the share in a tap).
>
> **INSTAGRAM CHUNK 0: BACKLOG (2026-10-05), plan ~/.claude/plans/glittery-wiggling-muffin.md (chunks 0-7).** Migration 017
> (content_packs.channel/planned_for/pillar/caption; prod applied). services/ig_backlog.py: curated IDEAS (debate = explicit
> query plans, weird = idea_stats regex specs, myth = hypothesis notes 34-42), WEEK template (debate, reactive, myth, debate,
> play, reactive, weird), 1-in-5 player spread; scripts/build_ig_backlog.py --start D [--write] (dry run is read-only). Admin
> Social tab: Reddit / Instagram toggle (GET /admin/content/packs?channel=). Headlines: "ranks" for one subject; innings,
> is_chase and top_teams (only with include_international) now named. Not yet written to prod: waits for the launch date.
>
> **PARTNERSHIP STANDS (2026-10-05), branch partnership-stands, migration 016 (applied local + prod, prod built:
> 202,261 stands, 520 unpaired).** delivery_details.non_striker is wrong on ~45% of ODI wicket balls, so partnerships
> now come from partnership_stands (balls between dismissals, pair = distinct strikers, else striker + modal
> non-striker); query_builder_v2 PARTNERSHIP_STANDS_JOIN feeds group_by partnership/non_striker and
> partnership_players (feed fallback for unpaired stands and legacy T20). Nightly step after the alias refresh;
> `scripts/build_partnership_stands.py --full` after alias renames. Graphic scatter now plots all rows (<=400),
> numbers the rows beating the subject on both axes. LOGIC_VERSION 2026-10-05b. Deployed v489.
> Follow-up (LOGIC_VERSION c): no start_date no longer floors delivery_details at 2005 (ODIs from 2000 now in);
> data_sources reads "delivery_details (all to YYYY)"; 2 local goldens re-captured for that label only.
>
> **QUERY BUILDER COVERAGE & TAXONOMY (2026-10-05), branch qb-coverage, docs/query_builder_metrics.md.**
> control_percentage now over the row's legal balls (wides out; was 87.64 v 87.98 for Gill ODI); every grouped row
> carries control_tagged / control_coverage_pct, and tag filters add <tag>_coverage_pct from a second pass without them;
> services/coverage.py ranks rows under min_coverage (default 90) last for tagged metrics (snapshots, graphics,
> connector; table greys them, src/utils/coverage.js); services/shot_families.py (shot_family filter + group_by,
> graphics default to families); partnership_players filter, and group_by=partnership reads a batters filter that way;
> graphics: denominator = qualifying rows, footer = filters + coverage + family definition, subject under the floor
> is refused. LOGIC_VERSION 2026-10-05a. 6 local goldens re-captured (control % values + additive fields).
>
> **MATCH PREVIEW STORY (2026-10-04), plan + tracker MATCH_PREVIEW_VIZ_PLAN.md.** PRs #40-#44 live (story behind
> `?story=1`, card registry GET /match-preview/{venue}/{t1}/{t2}/cards, services/preview_cards, Foresight removed
> from the UI). Chunk 4 (branch preview-chunk4): every ground card counts one match set, ctx.ground_matches (query
> builder team_innings at the ground, scope = the domestic competitions played there + top internationals, and the
> Data links carry that same scope); par = T20 Primer match_par for the fixture's competition and latest season
> (T20I par is by country), ODI fallback = average complete first innings; chase card = Wilson 95% band +
> "within noise"; ground records hidden under 10 matches; story viewer caps each chapter at 4 swipeable cards with
> the rest scrolling below. Local goldens re-captured: 7 query-builder goldens only had additive keys from the
> hypothesis-lab connector work (new dimension columns, raa_lw_per_100). Chunk 4 deployed (v480). Chunk 5 (branch
> preview-chunk5): services/preview_cards/glance.py (A1 tiles) + ground.py (B1 scatter, B2 worm, B3 phases, B5 pace/spin
> v the ground's main competition; B6 zones and B8 dismissals only where the ground differs, baselines.json).
> Chunk 5 deployed (v481). Chunk 6 (branch preview-chunk6): services/preview_cards/teams.py (C1 dumbbell + C2 ranks on
> RAA/100 centred on the competition average, C3 Elo, C4 last meeting with Primer win probability, C6 XIs).
> Chunk 6 deployed (v482). Chunk 7 (branch preview-chunk7): services/preview_cards/players.py (D1 shrunk key battles,
> D2 death hitters/bowlers, D3 form strips, D4 suits ground, D5 milestones via services/milestones.py, D6 pitch usage).
> Chunk 7 deployed (v483). Chunk 8 (branch preview-chunk8): services/preview_cards/fantasy.py (F1 projected points,
> F2 captaincy, F3 value per credit and F4 rank differentials, IPL only). Chunk 8 deployed (v484). Chunk 9 (branch
> preview-chunk9): snapshot kind preview_card (services/preview_cards/snapshot.py, build_card), img.mjs donut/strips/grid,
> /embed/card/:id, story Image button, preview notes built from story cards (note_drafts.story_sections).
> Chunk 9 deployed (v485). Chunk 10 (branch preview-chunk10): story is the default /venue preview (?story=0 = classic),
> closing card (closing.py), story cached per data load (STORY_VERSION), useStoryCards shares identical requests,
> classic written preview fetched only when the classic page is shown (deployed v486). Follow-up branch preview-chapters:
> swipe = chapter (FEATURED_PER_CHAPTER 1), Line-ups & match-ups chapter with post-toss + matrix panels, logo shows
> the app bars, scripts/warm_previews.py nightly. Classic page retirement still open.
>
> **HYPOTHESIS LAB (2026-10-03), stacked branches lab/0-orient -> lab/1-connector -> lab/2-hypotheses ->
> lab/3-notes, NOT deployed.** Orientation + data provenance: docs/notes-pipeline.md (the 2015+ CSV feed's
> provider is not named in the repo). Phase 1: services/query_dimensions.py (bowler_over_number,
> bowler_entry_over, spell_number [new spell when overs are not exactly 2 apart], bowler_first_over_runs(_bucket),
> prev_over_runs/raa(_bucket), batter_balls_faced(_bucket), impact_player_era, season) as group_by +
> `dimension_filters` (name:op:value), scoped by a scope_matches CTE; services/team_innings.py
> (query_mode=team_innings); match_ids / exclude_batters / exclude_bowlers; metrics_perspective (bowling/batting);
> legacy merge now normalises names with player_alias_map (raw player_aliases maps "DJ Bravo" to two people);
> connector: limit 10,000 + offset, full CSV/JSON block, perspective in text + headers, canonical names,
> player_advanced tool; bowling_context buckets carry raa_per_over/waa_per_over. LOGIC_VERSION 2026-10-03a.
> Local goldens: only additive metadata keys differ (filters_applied.*, columns endpoint lists).
> Phase 2 (lab/2-hypotheses): analysis/hypotheses (pre-registrations committed first, h0-h8 scripts,
> common.py stats/verdicts, run_all.py); scripts/dev/setup_analysis_db.sh builds hindsight_analysis (full
> men's T20 2015+, read-only from prod) -- results NOT yet run (needs that DB). Phase 3 (lab/3-notes):
> scripts/notes/build_hypothesis_notes.py prepare (analysis DB -> analysis/hypotheses/notes/<slug>/ note.md,
> charts.json, cards.json, card-N.png via scripts/notes/render_cards.mjs) / load (DATABASE_URL -> static
> 'ranking' snapshots + DRAFT notes slug hypothesis-<slug>, re-runs update). Feed credit placeholder in
> analysis/hypotheses/credits.py.
> RESULTS (2026-10-03): hindsight_analysis built (2.43M men's T20 balls 2015+, read-only from prod); validation
> reproduced (69/37/34, p 0.32); run_all done; notes + cards in analysis/hypotheses/notes; drafts loaded into
> hindsight_local only (ids 253-261). NOT loaded to prod, NOT deployed. Fixed: BBL 2023 / CPL 2023 / CPL 2024
> season names were dropped by league filters (competition_aliases).
>
> **MOBILE VIZ SWEEP (2026-10-02) — DEPLOYED through 6d681d4 (main == mobile-viz-sweep, Vercel + Heroku).**
> Plan + tracker: MOBILE_VIZ_SWEEP.md (chunks 0-6 done; read its "Deploys / fixes" and "Orphaned components"
> blocks). Shared pieces: hooks/useIsMobile, hooks/useMatchPreview, theme/chartDefaults (validated palette +
> Recharts presets), ui/CollapsibleSection (+openSection), ui/DetailSheet, ui/TakeawayCard, charts/DivergingBars,
> utils/competitionParams, utils/playerProfileUrl. API: /match-preview returns `expect` (build_expect_block;
> local golden re-captured); /players collapses alias spellings. Next: delete the orphaned components once
> approved; backlog notes in HINDSIGHT_FEATURE_PLAN.md (metric threshold filters; Jev-chosen pack charts). FantasyPlanner.test fails on main too (pre-existing). Mockups artifact:
> https://claude.ai/artifact/PgfyGxyZvBQQyvf59YsApX
>
> **DEPLOYED 2026-10-01 (~15:57 UTC):** audit-fixes fast-forwarded into main (dad2ef1), pushed to GitHub
> and Heroku. Before deploy: backup b008, migrations 011-014 applied to prod; after: 015 (prod DB 4182 ->
> 3882 MB), rankings warmed on a one-off dyno (52 payloads, 145 s), smoke tests + content checks pass.
> Prod goldens: 9 endpoints differ exactly in the expected fields (stat definitions) -- re-baseline of
> scripts/goldens/prod awaiting user OK. Rollback: `heroku rollback` (views/indexes are harmless to old
> code); alias data edits (013/014) restorable from backup b008.
>
> **Codebase audit (2026-10-01), branch `audit-fixes` (now merged):** findings in
> AUDIT_CODEBASE_2026-10.md (correctness A1-A18, crashes B1-B5, perf C1-C11). Batch 1 committed, all
> goldens identical, pytest 258 pass: scatter-chart hook crash (F0), player-summary async->def (C4; MCP
> tool no longer asyncio.run()s it), match-preview recent form AND/OR cutoff + form/Elo scoped by
> fmt/gender (A7), main.py player endpoints bind top_teams=None so include_international w/o top_teams
> means all (A9), pitch-map wickets LOWER(out) (A4), train_model text import (B1), nl2query cache hits
> logged model_used='cache' at $0 (A16a), web-only statement_timeout via DB_STATEMENT_TIMEOUT_MS set in
> Procfile (C9, 25 s). Batch 2 (2026-10-01): query_cache key now includes LOGIC_VERSION -- BUMP IT
> with any change to query-builder semantics, else prod serves cached pre-fix results (the cache had
> also been masking 5 stale goldens: impact/raa/waa/wpa null in golden, populated live). A1 exact
> dates (match_date), A2 merge/legacy-only thresholds + pagination applied once after merging,
> services/metrics/sql_defs.py = shared batter/bowler/team ball, run, wicket, dot SQL (mirrors
> sync_stats_from_dd); query-builder grouped mode + scorecard (rows, breakdowns, legacy innings
> wickets) use it. 8 local goldens re-baselined with user sign-off (40d9fc5; capture --only NAME...).
> Batch 3 (A14/A15/A8/A11) on sql_defs too: rolling_form + bowling_context, venue fallback leaders,
> /player/{name}/stats pace-spin + bowling-type columns, player bowling breakdowns, pitch maps,
> matchups (+ innings_position used dead dd.innings -> dd.inns), rankings (prefers bat/bowl/match_date;
> `date` was all NULL so windows widened to whole years), dismissal stats (new
> services/dismissal_stats.py behind /players/... and /player/... routes; filters + all name
> spellings + dd-or-legacy). PENDING SIGN-OFF: match_preview golden (2 prose bullets from matchups).
> Wrapped: all 20 cards on sql_defs; Venue Vibes card was erroring on every request (fixed).
> PERF (2026-10-01): migrations 011 (player_alias_map / player_alias_unambiguous MVs behind
> ALIAS_MAP_CTE / UNAMBIGUOUS_ALIASES), 012 (player_name_spellings MV: stored spellings for indexable
> pre-filters), 013 (collapse alias chains; Mitchell Owen -> "Mitch Owen", Raj Bawa). APPLY 011-013 TO
> PROD BEFORE DEPLOYING audit-fixes. refresh_alias_views() (refresh CONCURRENTLY + ANALYZE) runs in the
> nightly workflow after loads and in the alias scripts. Inline alias CTEs are NOT MATERIALIZED.
> Local warm: match preview 4.05 s -> 0.79 s, scorecard 414 -> 62 ms, QB grouped one scan fewer x2.
> Rankings: payloads persisted in query_cache + scripts/warm_rankings.py nightly step (52 payloads,
> ~80 s local); profile ranking card 0.1-0.3 s warm vs 10-14 s cold. Profile matrices: batter
> pace/spin + bowling types and all bowler panels (over dist, handedness, combos, maidens, ball
> position) now read delivery_details + legacy-for-the-rest via _batter_vs_type_balls_cte /
> _bowler_balls_cte, men's T20 only (ODI balls had leaked in); maidens = bowler conceded 0 in a
> complete over; bowling_ball_stats filter matched nothing without leagues (fixed).
> Prod (read-only, 2026-10-01): stored bowling_stats are correct (local copy is stale -> rerun
> setup_local_db.sh); migration 014 drops wrong MW Short alias; 015 drops 20 never-used indexes
> (~300 MB). APPLY 011-015 TO PROD BEFORE DEPLOYING audit-fixes.
> Open:
> Done 2026-10-01 (batch 6): QB grouped two-level stage 1 + MATERIALIZED stage 2 + tie order + control
> grouping 500 fixed (LOGIC_VERSION e); cumulative mode wickets/spell runs on sql_defs (f).
> match_date::date -> text comparison was measured and REJECTED (slower on venue pages); casts stay.
> Remaining known: broad all-T20 groupings still ~3-6 s locally (cache-dependent in prod).
> Local bowling_stats is stale vs current sync rules (wide double-count, 'leg before wicket' missed,
> old score=0 dots) -- check prod before regenerating.
>
> **Notes plan, steps 1-2 live (2026-09-30):** plan in ~/.claude/plans/can-you-look-at-iterative-plum.md
> (order 1 → 2 → 6 → 6b → 6c → 3-5 → 7 → 8). Migration 009 (app_meta, query_cache, chart_snapshots,
> notes, note_authors, content_packs, content_ideas, matches.data_source). run_deliveries_query goes
> through services/query_cache.py (key = params + app_meta.data_version; nightly workflow bumps and
> prunes). services/snapshots.py + POST/GET /snapshots (POST takes the site's query string).
> Vercel: /img/:id.png (api/img.mjs, Barlow fonts in api/_lib/fonts, test tests/js/share_images.test.mjs
> via `node --test <file>`) and /embed/{q,wp,recap}/:id (api/embed.mjs; q = mcp_server/widget.html
> static mode). "Image & embed" dialog (src/components/ui/ChartExportButton.jsx) on query results and
> scorecard recap / win-probability cards.
> **Step 6 live:** docs/content_guidelines.md + services/content_rules.py (title checks, routing, post-by),
> services/records.py (rank vs all comparable innings/spells since 2015 + career-bests; stats tables, so
> every format), services/content_packs.py + scripts/generate_content_packs.py (nightly step, Jev ranks;
> win-prob series always kept for IPL/BBL/PSL/SA20/Hundred/T20I). /admin Social queue (token in
> localStorage; api/proxy.js forwards X-Admin-Token only).
> **Step 6b live:** services/standout_scanner.py (delivery_details angles: partnership control %/runs,
> innings control %, spells, powerplay/death; populations cached per scope+data version, ~30 s cold per
> format) feeds packs. services/content_ideas.py: /admin Idea box -> nl2query -> ranking image with the
> subject's true rank; per-match ideas ("first ODI v WI") group by match_id and park until a match v that
> opponent in the last 30 days loads; nightly retry for 14 days. Scans/ideas run as BackgroundTasks.
> Ideas also handle "N centuries/50s/wicket hauls in an innings|match" (count_within: query step one,
> count per innings in Python, list layout image/embed, latest first); other count-within asks fail with a
> reason. tests/js/snapshot_fixtures.json is force-added (.gitignore has *.json).
> Parked: site-wide mobile share images for every chart/table (see Notes plan file).
> **Step 6c built (2026-09-30):** scripts/load_cricsheet.py, nightly after the ODI leg
> (continue-on-error). Cricsheet recently-added (7 days) -> men's T20I/ODI + main leagues (LEAGUE_BUCKETS),
> 2015+ only, skipping ids in matches/delivery_details and logging same-date/same-teams under another id
> ("REVIEW ..."). Writes matches (data_source='cricsheet'), deliveries (the scorecard reads those for
> cricsheet matches) and stats via StatsFromDeliveryDetails.write_stats_for_deliveries (balls converted to
> dd shape). Names: Cricsheet id -> people.csv cricinfo id -> dd name (435/436 on the Sep sample), then
> player_aliases, spelling_variant -> main name. Sync upgrade: DeliveryDetailsSync.upgrade_cricsheet_matches
> (in run_full_dd_sync step 2) refreshes the row, sets 'bbb', drops cricsheet stats + deliveries; step 3
> rebuilds. Sync now sets data_source='bbb' on new rows (was NULL). Legacy scorecard: batter balls exclude
> wides, bowler runs exclude byes/leg-byes (scorecard_legacy_pre2015 golden changes by that only).
> Verified on hindsight_local (74 Sep matches loaded, parity vs prod stats, upgrade, guards); prod dry run
> loads 0 (the feed is ahead of Cricsheet right now). Findings, not fixed: Cricsheet has NO Afghanistan
> matches (Rashid's 5 missing ODI wkts are in partial dd matches 1079250/1133018/1150146 -- parked);
> backfill_bowler_runs.py only rewrote rows whose own runs changed, so team_*_excl_bowler/economy_diff and
> bowling fantasy_points were stale -- FIXED by scripts/backfill_bowling_derived.py (below); run_full_dd_sync step 6 (fix_league_names) has never
> imported -- harmless, it is interactive; dd for 1549965 is missing ~31 balls of innings 2.
> Local goldens are stale vs HEAD (no ball_metrics locally); diff against a HEAD server instead.
> **Bowling derived columns repaired in prod (2026-09-30):** scripts/backfill_bowling_derived.py rewrote
> team_runs_excl_bowler/team_economy_excl_bowler/economy_diff (~71k rows, dd + legacy) and bowling
> fantasy_points (~58k rows) by the writers' current rules; recompute checked equal to
> StatsFromDeliveryDetails on sample matches. Backup of the four columns (all rows, by id):
> bowling_stats_backup_derived_20260930 -- drop once nothing looks off. Re-run is a no-op.
> 6c + backfill deployed: origin/main 1720bf5, Heroku v459 (2026-10-01). First nightly with the Cricsheet
> step ran clean (nothing new: the ODI CSV still ends 24 Sep, Cricsheet ends 17 Sep -- the India v WI
> ODIs are in neither source yet; they load automatically when either has them).
> **Notes step 3 built (2026-10-01, local only):** migration 010 (owner byline 'aditya', unique
> (kind, match_id) for recap/preview drafts, notes.pack_id) -- NOT yet applied to prod; 009's notes
> tables had never been created on hindsight_local (only matches.data_source), now applied there.
> services/notes.py + routers/notes.py: public GET /notes, /notes/{slug} (published only, with chart
> data); admin /admin/notes queue (list/get/create/patch/publish/reject/draft), POST /admin/notes/charts
> (pasted /query, /scorecard, /embed, /img URL -> snapshot + ```hindsight chart: id``` fence),
> /admin/authors (+ token rotate; token shown once, sha256 stored); friends' X-Author-Token routes
> /author/me, /author/notes (own drafts only; other people's notes read as 404). Shared admin auth was
> already routers/_auth.py (step 6). tests/test_notes.py: DB-writing tests run only when DATABASE_URL is
> localhost. Local DB has no ball_metrics: use QB_PRIMER_METRICS=0; scorecards 500 locally.
> **Notes step 4 built:** src/components/notes/ -- NotesList (/notes, kind chips, cover thumbnails from
> /img/<first chart>.png), NotePage (/notes/:slug, note_view event, byline + AI badge + disclosure),
> NoteBody (chart fences -> /embed iframes that follow hindsight:resize), AdminNotes (/admin/notes: admin
> token = Drafts/Published/Rejected/Authors, editor with Edit/Preview, Insert chart from a pasted URL,
> Save & publish / Reject / Unpublish; a friend's author token gets New article + own notes). /admin and
> /admin/notes link to each other. Markdown = `marked` via noteMarkdown.mjs (raw HTML escaped, only
> http(s)/relative/mailto links), shared with api/meta.mjs for the bot body (step 5); used instead of
> react-markdown so people and crawlers get one renderer. Snapshot fix: a query chart with no explicit
> sort is now ranked by its chart metric (title said "by strike rate" while rows were in balls order;
> sequences keep their order; economy ascending). Existing snapshots are frozen; new ones after the next
> data_version bump. Local dev: scripts/dev/serve_functions.mjs (Vercel functions on :3100, /bot/<path> =
> crawler view), REACT_APP_API_URL / REACT_APP_EMBED_ORIGIN (src/config.js, NoteBody), DEV_CORS_ORIGINS
> (main.py). NB: a stale uvicorn on :8000 (started 30 Sep) has no DATABASE_URL, i.e. it talks to PROD.
> **Notes step 5 built:** vercel.json sends bots on /notes and /notes/:slug to api/meta.mjs. share.mjs
> noteSummary/notesIndexSummary; meta.mjs adds og:type=article, article:* times/author, JSON-LD Article
> (bot author = Organization), og:image = the note's first chart as /img/<id>.png?size=card (else the
> /_og text card "Notes · <kind>"), and renders the article into #root for crawlers via
> api/_lib/note_html.mjs (same marked renderer; each chart = a table of its numbers + live link; /notes =
> list of links). Head/body injection now uses function replacements ("$&" in a title was a pattern).
> Sitemap: /notes + every published note (lastmod), read fresh, the rest still cached a day. img.mjs card
> size (1200x630) now holds 4 bars + footer (5 overflowed and pushed the watermark off). Tests:
> tests/js/notes_render.test.mjs. Goldens: 19/19 identical vs a clean 4e84c45 worktree server on the same
> local DB (5 of them non-200 on both: no ball_metrics locally).
> **Notes step 7 built:** services/note_drafts.py + scripts/draft_notes.py, nightly step "Draft notes" after
> the content packs (continue-on-error, TYPESAFE_API_KEY passed). Recaps: in-scope matches of the last 10
> days with a result and no recap note; body = build_recap headline + "How it was won" bullets + win_prob
> snapshot + "The numbers that stood out" from the match's content_packs rows (facts + ranking snapshots
> reused, nothing recomputed); title = first pack title passing content_rules, else "T1 v T2: <recap
> headline>", else the result; no primer and no packs -> skipped. Previews: fixtures starting within 36h,
> in scope via fixture_scope(); gather_preview_context + typed_preview.build_candidate_facts (Jev curate,
> else facts in code order and no headline) -- NOT the deterministic sections, which read "0 matches ...
> N/A" on thin samples; < 5 facts -> skipped; venue batting chart (Impact for T20, runs for ODI). Preview
> drafts are rejected once the match is loaded or after 2 days. One recap/preview per match (010 index).
> "Make note" on each Social pack -> POST /admin/content/packs/{id}/note -> analysis draft (bot byline,
> notes.pack_id) opened via /admin/notes?open=<id>. Lean reason text: "Venue bias: chasing_edge" ->
> "Venue: chasing sides win more here" (the only golden diff, match_preview, intended). tests/test_note_drafts.py.
> Local primer data now exists: migration 003 applied to hindsight_local, metric_models row rebuilt from
> ml/models/primer/dl_params_v1.json (no prod read), compute_primer_metrics incremental -> 756,816 balls /
> 3,352 matches. xgboost there needs a newer libomp than anaconda's: a throwaway `conda create -p <dir>
> -c conda-forge llvm-openmp` + DYLD_LIBRARY_PATH=<dir>/lib works without touching ~/cdt/.py312.
> Committed local goldens are still the pre-ball_metrics capture; recapture them deliberately.
> **Notes step 8 built:** usage report (GET /admin/usage + scripts/usage_report.py, second table) gains
> notes_published, note_views, embeds_created (chart_snapshots created_by='web'), embed_views + embed_hosts
> (embed_view events from hosts other than hindsightcricket.com -- our note pages iframe the same embeds),
> embed_visitors (page_view with utm_source=embed), packs_posted (by pack week; packs have no posted-at),
> pack_visitors (utm_campaign=pack-). Fixed: each embed view logged a throwaway "embed-..." anon_id that
> counted as a WAU user; users/returning/sources/countries now exclude them. Nav: "Notes" in Explore
> (More sheet + desktop). Home: "Latest notes" strip after Today's games (3 newest, hidden when none; no
> markdown code in the main bundle -- marked lives in the lazy notes chunk). siteOrigin() (ChartExportButton)
> honours REACT_APP_EMBED_ORIGIN and NoteBody reuses it. CRA build: a stale node_modules/.cache/.eslintcache
> (shared with the :3000 dev server) reported a false 'not defined'; deleting it fixed the build.
> **Quick items (2026-10-01):** Social pack cards show "Basic data · ball-by-ball pending" for Cricsheet-only
> matches (routers/content.py now returns m.data_source; needs a Heroku deploy) and "Season tally" for tally
> packs. /img never drops the highlighted row past the row limit (an 8th-place hit with a long title vanished,
> records packs included). "<team>'s longest ... since <year>" streak charts now show the subject's own runs
> (month-range labels), not the league's. Local goldens recaptured (19/19, all 200; the local
> guess_innings_pool materialized view had never been refreshed). Stale :8000 API (prod DB, since 30 Sep)
> stopped. NOT done (permission-gated, left for the owner): set Australia as winner of 1532482, and
> DROP TABLE bowling_stats_backup_derived_20260930 -- SQL in the session summary.
> **Records framing (2026-10-01, local):** services/record_framings.py, called from records.match_records
> (so packs, recap notes and number checks get it unchanged): team winning/losing runs and batter runs of
> fifties ranked against every run in the scope (or "<team>'s longest ... since <year>"); bowler runs of
> matches with a wicket (ranked only, min 10); head-to-head and ground "first since <year>" after 4+
> straight defeats (full matches history, pre-2015 included; "for the first time, at the Nth attempt" when
> every earlier meeting was lost); a batter's fifty after a 12+ (ODI 10+) innings drought; fastest to
> 50/100(/150) from delivery_details; highest total / top-2 chase / lowest total defended at the ground
> (full-length innings only). "Since <year>" comes from the population (new leagues and grounds have no
> 2015). Charts carry lower_is_better (content_packs._ranking_data passes it to /img). content_rules: a
> title that opens with its subject is not a question ("Will Jacks ..."). Replay on 1,031 local 2025-26
> matches: 18 s, no errors, 0 rule failures. tests/test_record_framings.py.
> **Season tallies (2026-10-01, local):** services/season_tallies.py, run by generate_content_packs.py after
> the per-match packs (failures reported, never fatal). For each main league with a match in the last 10
> days: schedule from ESPN's league scoreboard (calendar of match days, fetched in parallel with retries;
> a missing day skips the league rather than post odds from a partial fixture list); league id from the
> live header feed by name, kept in app_meta "espn_league:<label>" (IPL 8048 known). ESPN ids = matches.id.
> Points table from matches.winner, else ESPN's winner flag / "Match tied (X won the Super Over)"; NRR from
> delivery_details. 20,000 Elo simulations -> chance of top 4 (Hundred top 3) and top 2. Packs (source
> 'tally', static ranking snapshot, all teams on the portrait image via data.row_limit): playoff race
> every 7 league matches; batting and bowling Impact leaders (query snapshots) every 10. Replay IPL 2026 as
> of 1 May: final table = ESPN's for all 10 teams; Sooryavanshi +244 / Bhuvneshwar 250 Impact (validated
> numbers). content_rules.tracked_url now appends with & when the path has a query. tests/test_season_tallies.py.
> **Super Over gap FIXED (2026-10-01):** the feed has no result for a tie, so such matches loaded with winner
> NULL and no outcome. services/match_results.py reads ESPN's summary (/8048/summary?event=<id> answers for
> any event) and writes matches.outcome the way Cricsheet rows already do -- winner stays NULL (Elo and stats
> count a tie as a tie), outcome = {"result": "tie", "eliminator": X} / {"result": "tie"} / {"result": "no
> result"}; never writes a winner (an ESPN winner the feed lacks is listed for review). run_full_dd_sync
> runs it after step 2 for the last 30 days; scripts/resolve_match_results.py backfills (--all/--days/--match,
> --dry-run). Readers: scorecard result line ("Match tied (X won the Super Over)" / "No result"; was "Result
> unavailable"), record_framings and season_tallies use COALESCE(winner, outcome->>'eliminator'), bot recaps
> skip "Result unavailable". Local backfill: 3 Super Overs, 1 tie, 7 no-results; 10 unclear (ESPN 502s,
> mostly 2000-07 ODIs; re-runnable). Goldens 19/19 identical vs ace7b41.
> **Prod backfill done (2026-10-01, Heroku v462+):** 180 unresolved -> 174 written over two runs (7 Super Over /
> one-over eliminator incl. KKR v LSG 1529281, ~30 ties, ~137 no-results); 2019 WC final 1144530 =
> {"tie", eliminator England, method "boundary count"} ("Match tied (England won on boundary count)").
> Left: 4 unresolved (ESPN unavailable; nightly retries the last 30 days, `resolve_match_results.py --all`
> for older), and 1532482 Bangladesh v Australia 14 Jun 2026 -- ESPN says "Australia won by 1 wkt (3b
> rem)" but the feed has no winner: a feed gap, left for a person (the resolver never writes winners).
> **Notes 3-8 DEPLOYED (2026-10-01):** migration 010 applied to prod (author 'aditya' id 34, pack_id,
> idx_notes_bot_match); Heroku v460; Vercel from origin/main 9a68aad. Smoke: /notes 200 (empty), admin 403
> without token, Googlebot /notes gets the server-rendered list, sitemap lists /notes. Prod goldens: 4 diffs,
> none from this deploy -- landing_featured_innings (rolling window), scorecard_legacy_pre2015 (6c wides fix),
> qb_bowling_stats_mode (wickets backfill), match_preview (Jev typed path vs deterministic golden);
> recaptured the same day (19/19 PASS vs v460). First bot drafts arrive with tonight's nightly run.
> After deploy: the plan's checks -- curl -A Googlebot https://hindsightcricket.com/notes/<slug>, a WhatsApp
> unfurl, /sitemap.xml lists the note, and the phone flow in /admin/notes after the first nightly draft.
>
> **Bowler runs + stats modes (2026-09-30):** bowler runs = ball total less byes/leg-byes
> (sync_stats_from_dd double-counted wides/no-balls and charged byes; statsProcessor charged
> byes). Writers fixed; scripts/backfill_bowler_runs.py rewrote ~94.6k bowling_stats rows
> (-213k runs; backup b006 first); a re-run is a no-op. Query-builder batting/bowling_stats modes
> now filter by format/gender and group competitions via competition_aliases (IPL 2026 was a
> separate 'IPL' group). Unused GPT preview narrative removed. Migration 008 resolved the last
> spelling pairs (Shabbir main name). Test suite fully green (157).
>
> **Query builder is format-aware (2026-09-30):** shared links waited on nothing and auto-ran
> before ?fmt= resolved, so an ODI link ran as ALL (+ an unasked top_teams=10) and mixed in T20
> numbers; now the auto-run waits for the format list and reads it at run time. For ODI the
> 'Include T20I' switch and top-teams slider are hidden and never sent; 'Leagues' reads
> 'Competitions'. A URL with only ?fmt= no longer auto-runs an unfiltered query. Connector:
> descriptions tell Claude to pin format and leave T20 switches off for ODIs; format='ODI' drops
> include_international/top_teams. Nightly loader: feed aliases pointing at a reviewed spelling
> variant now map to the main name (it re-split Sooryavanshi on 30 Sep); migration 007 removed
> the 7 rows it had re-added. Local py3.12 env now lives at ~/cdt/.py312 (scratchpad was wiped);
> scripts/dev/interact.mjs is the CDP step runner.
>
> **Player name spellings (2026-09-29):** a feed spelling change split Vaibhav Sooryavanshi
> ("Vaibhav Suryavanshi" / "Vaibhav Sooryavanshi" in delivery_details, "V Suryavanshi" legacy).
> Migration 005 (applied to prod) makes the current spelling canonical. Code: 
> `player_aliases.expand_name_group` expands any name to its whole alias group (was one hop);
> `get_player_names` returns `all_names`; query-builder batter/bowler grouping on delivery_details
> maps to canonical names; search dedupes by display name. `scripts/find_name_variants.py`
> reports candidates. Migration 006 (applied to prod) links 26 more reviewed spelling pairs
> (main name = full-name spelling, most recent first); the 10 left in the report are deliberate
> skips: 8 different people matched on an initial, 2 uncertain (Shehan Madusanka/Madushanka,
> M Mohammed/Mohammed Mohammed).
> Recaps: par (10+ runs off), the deciding phase and comebacks now lead.
>
> **Jev everywhere user-facing (2026-09-29), all fall back cleanly without TYPESAFE_API_KEY:**
> shared helper `services/fact_curation.py` (code writes facts, Jev scores). (1) Scorecard recaps
> `services/match_recap.py`, `GET /matches/{id}/recap`, 'How it was won' card, share-card story,
> MCP `match_recap`. (2) Player standouts `services/player_standouts.py`,
> `GET /player-summary/{batter|bowler}/{name}/standouts` (Impact/RAA/WPA by season + rank), top of
> the Player DNA card, MCP `player_profile`. (3) Search routing `services/search_routing.py`,
> `GET /search/route`: non-exact searches that are really one player/team/venue go to that page;
> questions still go to the NL query builder. (4) Player DNA fact-check `services/summary_check.py`:
> numbers must match patterns; Jev Noul per line; failing lines swapped for deterministic ones.
> MCP `preview_match` also returns the typed preview ('Hindsight's take'). Also fixed: player
> bowling stats mixed ball sources (phase economies inflated, innings after 2025-11 missing);
> matchup lineups took one shared LIMIT 10 (busier team took every slot).
>
> **Jev typed preview (2026-09-29), dark until `TYPESAFE_API_KEY` is set on Heroku:**
> `services/typed_preview.py` writes short single-claim facts from the preview context and asks
> Jev (`services/jev_client.py`, TypeSafe System One) to score how much each matters; the best per
> section replace the deterministic `sections`, and the top fact is `headline` (shown on the
> preview card). With no key or a failed call, output is today's deterministic sections
> (`narrative_source` says which). Note: the GPT narrative (`preview` field) is generated but
> never displayed (the card renders `sections`; MCP builds its own); the typed path skips it.
> `scripts/backtest_jev_winner.py` compares Jev's anonymised winner pick with the lean and Elo
> (`gather_preview_context(elo_as_of=)` keeps Elo pre-match); show Jev's read only if it wins on
> Brier. **Backtest result (2026-09-29, 200 IPL/top-T20I matches 2023-26):** Elo acc 54.5% Brier
> 0.256; lean 53.8% / 0.246; Jev 50.0% / 0.421 (log loss 3.04; >95% sure on 124 of 200). Jev's
> read is NOT shown. Pre-match T20 winner calls are near coin-flip for every predictor.
> Also: fixtures carry `start_utc` and Home shows the viewer's local time; ODI matchup
> consolidated bowling scales to 60 balls.
>
> **Games v3 (2026-09-26):** four dailies, each with a practice mode (`?puzzle=<token>`, no streak):
> Higher or Lower = 10 independent pairs, tap the higher-Impact card; Call It = yes/no "did they win
> it?" with batters at the crease and the model %, ⭐ for a right upset call; Player Journeys = team
> colours + typed guesses (hangman dashes; `name_matches` forgives close spellings/aliases, the
> `/player-journey/names` endpoint is gone); Guess the Innings is now a daily
> (`/games/guess-innings/{daily,hint,check,reveal}`). Shared frontend: `games/daily/usePuzzle.js`,
> `NameGuessGame.jsx`, `NameGuessInput.jsx`. Progress keys moved to `day.v3.<date>` so v2 saves
> are ignored. Name entry is OTP-style letter boxes (initials hint pre-fills each word's first box);
> Guess the Innings shows the season up front and has 4 hints like Journeys. `match_preview` prod golden drifts with rankings data; not a regression.
>
> **Latest:** Phase 2 T20 Primer metrics live (ball_metrics etc.; see newest entry). API on
> Python 3.12; U4 done. U3 colour sweep done (see newest entry; `ui_sweep.mjs` now reports contrast).
> Preview defaults to 1 Jan 8y (ODI) / 4y (T20) on site and connector; venue
> similarity is format-pinned with a shared pool cache (see newest log entry).
>
> **U1 (five UI bugs) is deployed**: commit ab453ab on main; Heroku v411/v412, Vercel `hindsight`
> Ready. **Phase 0 done**: Heroku Postgres is now **essential-1** ($9/mo, 10 GB, 20 connections;
> 3.73 GB used after the copy dropped bloat). The plan change moved the database, so
> **DATABASE_URL changed** — Heroku config, the GitHub secret and local `.env` all point at the
> new host (`c1rqglkbf2a14o…`). Pool is `DB_POOL_SIZE=4 / DB_MAX_OVERFLOW=2` (12 of 20
> connections). Backup `b004` taken before the change. Row counts verified identical.
>
> **U2 (global dark theme + mobile bottom nav) + first U3 pass is live** (2a3a18e on main,
> Vercel `hindsight` production Ready; live phone sweep clean). User validating on device.
> **Phase 1 (MCP connector) is live** at `/mcp` (Heroku v413; see its entry and
> `docs/mcp-connector.md`). Dyno now runs **one** uvicorn worker (`WEB_CONCURRENCY=1`,
> pool 8+4, v414) after R14 memory errors. Next: remaining U3 literals and U4, then Primer metrics.
>
> Plan of record for the wider work lives in `~/.claude/plans/can-you-look-at-iterative-plum.md`:
> U1+Phase 0 (done) → U2 global dark theme + mobile bottom nav → query-builder MCP → U3 →
> T20 Primer metrics → U4. **UI checks:** `node scripts/dev/ui_sweep.mjs <out>` (CDP phone
> emulation; see its header for why plain headless screenshots are wrong at 390px).
>
> **Known, not fixed:** `/rankings/player/{name}?snapshots=6` still exceeds 30s for long windows
> (Player page Global T20 Rank section). Golden check has 5 pre-existing diffs (see 2026-09-24
> entry) — re-capture goldens once confirmed intended.
>
> ### Previous state (2026-08-01)
>
> **ODIs are live end to end** — API, nightly refresh and UI. **A1, A2, A6, A7 and A8 are
> complete**, so all three hero features (query builder, scorecard, match preview) now work
> for ODIs, and the preview is on the dark design system. Heroku v391, Vercel current,
> `mens-odi` reports available. A1 and A2 are done; so are 0.7, A9, and the cross-format work
> below. Five live format-contamination bugs were found and fixed (see the sweep table further
> down); four files remain unchecked.
>
> **The query builder is cross-format by default now**, at the user's direction: the format
> control moved out of the site nav into Filters & Grouping, "All formats" is the default, and
> `group_by=format` works in delivery and both stats modes. `nl2query` knows `format` is a
> column distinct from `competition`. Kohli since 2023 returns ODI 2,430 @ SR 96.5 beside T20
> 2,892 @ SR 143.3 in one query.
>
> **Three traps this exposed, all worth knowing before touching format defaults again:**
>
> 1. **`get_format('ALL')` raises by design.** Any consumer resolving a FormatSpec must use
>    `pinnedFormatParams` from FormatContext, not `formatParams`. `/landing/featured-innings`
>    500s on `format=ALL` (verified) — it resolves a spec for strike-rate bands.
> 2. **Endpoint `Literal`s must list `"ALL"` explicitly** or FastAPI 422s. That is what produced
>    "Failed to load column metadata" with every filter dropdown empty.
> 3. **Pipeline steps silently drop the format.** Twice in one day: `step_backfill_advanced` and
>    `step_refresh_metadata` both called helpers that take `fmt`/`gender` without passing them,
>    so an ODI run refreshed the T20 cache. **`step_populate_columns` and `step_update_players`
>    still take no format at all** — check those next; `update_players` ignoring gender is
>    already the recorded women's-T20 blocker.
>
> **Vercel was not deploying for nine days** and nothing said so. `scripts/vercel-ignore-build.sh`
> skipped every build because Vercel clones shallowly: `git rev-parse --verify` passes on the
> previous SHA while the object is absent, so `git diff` fails with "fatal: bad object" and a
> `|| true` turned that into an empty diff, read as "nothing changed". It now builds when the
> diff *fails*, verified against a real `--depth 1` clone. Note the live project is **hindsight**,
> not `cricket-data-thing` — `.vercel/project.json` points at the wrong, stale project, so a
> bare `vercel` deploys somewhere nobody looks. Worth relinking.
>
> **Known slow, not fixed:** an unfiltered delivery aggregate takes ~23s for T20 alone and
> exceeds Heroku's 30s router timeout under `ALL`. Only reachable by executing with no filters,
> which is not a real user flow, but the 23s baseline is a genuine defect that will worsen as
> formats are added.
>
> **A1 detail.** Pipeline finished in 50m23s. Production now holds 3,053 ODI matches
> (2000-01-09 to 2026-07-25) with ELO, 1,647,737 ODI balls, and ODI batting/bowling stats.
> ELO ran as a separate `ODI/male` pass and reported "all matches already have ELO" for T20 —
> the per-format streams do not disturb each other.
>
> **Two live contamination bugs were found and fixed** (deployed v382, v383):
>
> * **`services/matchups.py` had no format handling at all.** It fed match preview's fantasy
>   projections. Mahmudullah's avg balls per innings went 16.81 → 24.23 (286 T20 innings →
>   478 mixed), pushing his projection from 63 to 71 expected points. Four pins added: the two
>   avg-balls lookups, the `recent_matches` CTE (which cascades to all six delivery reads that
>   join it), and the head-to-head `raw_stats` read.
> * **`services/global_t20_rankings.py` had no format handling.** 588,732 ODI balls — **39% of
>   the ranking pool** — were counting toward "global T20 rankings", via ODI, ICC World Cup,
>   Champions Trophy and Asia Cup.
>
> **Read this before trusting the old goldens.** The first `prod` baseline was captured *after*
> the ODI ball load, so it was only clean for paths that join `matches`. Anything reading
> `delivery_details` directly — the rankings, the head-to-head query — was **already
> contaminated in the baseline itself**. That is why the post-fix numbers moved *away* from the
> golden (372b → 356b was the pin removing 16 ODI balls, i.e. the fix, not a regression). The
> goldens have been re-captured post-fix and now pass 13/13. Judge future diffs on whether the
> pinned value is right, not on whether it matches a stored number.
>
> `/query/deliveries` was verified clean throughout: grouped by over it returns exactly one ball
> at over 20 (a genuine T20 super-over) and nothing at overs 21-50, where the database holds
> 36,155 ODI balls at over 20 alone.


- **Active chunk:** **Phase 0 complete, plus A3, A5, A9 and most of A11.** ODIs are usable in the query
  builder UI and render correct scorecards, all against local data. Next is **Phase A**, which opens with
  the Heroku essential-2 upgrade and the real ODI backfill (A1), then the workflow matrix (A2).
- **Before A1:** production still needs migration `002`, and the branch is **unpushed and
  undeployed** — production is running `main` with only migration 001 applied and its stats
  data repaired.
- **Both former blockers are now resolved in code, locally:**
  - The dropdown cache is partitioned by (format, gender); `/deliveries/columns` takes a format
    parameter. Fixing it exposed that the loader left `delivery_details.competition` raw while
    `matches.competition` was normalised, so `leagues=ODI` matched nothing — the league filter
    was simply broken for non-T20. The loader now normalises on load.
  - The corrupted stats are repaired by `scripts/backfill_recompute_stats.py`. Locally this took
    impossible wicket counts from 21,905 to 19 and batting averages from absurd (Sikandar Raza
    2.61) to correct (Kohli 57.58, top of the list).
- ✅ **Production backfill DONE** (2026-07-26). Corrupt rows 52,070 → 74 (0.04%, source-data
  anomalies); live batting averages verified correct. Backup `b002` predates the change.
- **Branch:** `multi-format` (branched from `main` @ `29b61c1`)
- **Local DB:** `hindsight_local` on localhost:5432 (PG14 server), 644 MB subset of prod, healthy.
  Rebuild any time with `scripts/dev/setup_local_db.sh`.
- **Prod DB:** Heroku `cricket-data-thing`, PG16.13, **essential-1** (6.28 GB / 10 GB).
  Upgrade to essential-2 is **NOT done yet** — deliberately deferred until just before the
  Phase A ODI backfill (chunk A1), since nothing before that needs the extra space.
- **Migrations applied — local:** `001_multi_format_columns.sql` ✅,
  `002_delivery_details_source_columns.sql` ✅
- **Migrations applied — prod:** `001_multi_format_columns.sql` ✅ (2026-07-26, 12s, all 2.33M
  rows stamped T20/male; live app verified healthy after). `002` still pending.
  Applied ahead of A1 because chunk 0.9's backfill needs those columns.
- **Dataset URLs:** all four are in `.env` (gitignored) as `DROPBOX_T20_URL`, `DROPBOX_ODI_URL`,
  `DROPBOX_WT20_URL`, `DROPBOX_TEST_URL`. **This repo is public — never commit these values**, and
  pull slices with `make_csv_slice.py --url-env NAME` so no link lands in shell history.
- **Slices in `data/slices/`** (gitignored, regenerate as needed): `t20_slice.csv` (2,874 matches,
  2015-2022), `odi_slice.csv` (349, 2000-2007), `test_slice.csv` (85, 2020-2025).
- **Goldens:** 13 endpoints in `scripts/goldens/local/`, `check` passes clean (re-captured in 0.2
  after a deterministic-ordering fix; see that entry).
- **Local data loaded:** men's T20 (3,926 matches / 770k balls) **and** men's ODI (257 matches /
  149,599 balls, 2000-2007), with derived batting and bowling stats for both.
- **Blocked on / next action:** nothing blocking. Start **0.7** (frontend foundation). Two known
  follow-ups are listed above: the `/columns` cache partition, and the stored-wickets backfill.

---

## Log entries (newest first)

### 2026-12-29 — Five faults on the live site (Claude Code) — LIVE (30 December)

- **Required rate:** `required_rate:gte:8` compared its labels as words, so "under 4" came back and "10-11.9" and "12+" didn't. More-or-less-than now uses the number behind the group (`Dimension.number`; also `lead`, `wickets_down_bucket`); other groups refuse it with a 422.
- **`/teams/elo-history`** mixed a side's formats: takes `format` (T20 by default) and `gender`.
- **`/teams/elo-rankings?league=IPL`** returned international sides and one spelling of the league: a league now means its own sides under every spelling, unless `include_international=true`.
- **`/visualizations/venue/{v}/similar?leagues=`** never bound its leagues (500).
- **Last-8 chips** (`FormChips.jsx`): a long score puts every chip's balls on a line below.
**Verified:** `tests/test_live_faults.py`, and each address against full data, read-only.
### 2026-12-29 — Query builder: ranked by what the question asks (Claude Code) — LIVE (30 December)

"Most sixes in the IPL" ranked by strike rate: the page knew ten measures, and the server only ever sent the 1,000 rows with the most balls.
- **Server:** `rank_by`, `rank_order` on `/query/deliveries` (`services/query_rank.py`): the top of that ranking over every group. Rates get an automatic minimum (a quarter of the tenth-busiest row's balls, up to 400 in T20s, 1,000 in ODIs, 2,000 in Tests; averages 5 outs), given back in `metadata.rank.min_balls`. Without `rank_by` the answer is as before. New counts: hundreds, fifties, 50+, highest, five-fors.
- **Page:** `query2/rankBy.js` reads the measure and the end asked for (`?m=`, `?o=`), else total Impact in T20s (per 100 balls for up to three named players) and average in ODIs and Tests. Seasons and single innings are ranked rows. ODI and T20I rates start with full members' players (`?sides=all` for everyone). Ducks, maidens and quickest-to-a-mark are said to be missing.
- **Corrected data:** pre-2015 T20 queries leave out super overs and three matches stored twice (`524930 2`, `548352 2`, `571258 2`), so Gayle has 357 IPL sixes, not 358. The golden `qb_legacy_pre2015_window` moves for that. The copies (and `1324669 2`, `1359531 2`) are still in `matches`.
**Verified:** `tests/test_query_rank.py`, `query2/__tests__/rankBy.test.js`, 736 real past questions, 18 record lists by the cricket advisor.
### 2026-12-29 — The menu as pictures (Claude Code) — LIVE (30 December)

- `components/nav/MenuTiles.jsx` and `tilePictures.jsx`: every page outside the bottom bar as a drawing and its name, three across, nothing to scroll at 360 px. One component for the phone's "More" sheet and the desktop drawer, in the look (light or dark) chosen on the new pages. The groups (Explore, Compare, Play) are gone; the order is `NAV_ITEMS`. A new page needs a drawing (tested).
### 2026-12-29 — Scorecards list in the new look, and the biggest comebacks (Claude Code) — LIVE (30 December)

- `/scorecards` is `pages/ScorecardList.jsx` (was `scorecard/ScorecardsBrowse.jsx`; old addresses still work). A card a match: scores, a picture (`look/matchRow.js`: the winner's chance ball by ball in T20s since 2015, else runs as bars), result, most Impact. Opens on internationals and the big leagues (`competition=main`); `competition=all` has every match.
- `?sort=comebacks`: the winner's lowest chance in the chase, before the last ball, under 25%, worst first (`match_browse._comebacks`, cached for the day, warmed by `scripts/warm_pages.py`). Under 1% they go by how long the side was behind (sides win from under 0.5% about twice as often as the model says). Left out: shortened chases (the model takes them to be 20 overs) and wins whose line never gets back over half (a gap in the feed). Ties now say who won the super over.
### 2026-12-29 — Fielding in the new look, by competition (Claude Code) — LIVE (30 December)

- `/fielding?in=` one competition (the IPL first): `pages/FieldingPage.jsx`, `look/fieldingCards.js`, `GET /fielding/boards?in=` (`services/fielding.boards`). Most catches, catches a match, run-outs, keepers; the best behind the bat, in the infield and in the deep; one fielder's map (`?player=`, tap a name); where catches go in each format. Old `?format=` and `?league=` links work.
- A rate needs a quarter of the tenth-busiest fielder's matches. Keepers, part-time too, by `is_keeper` (stumpings and the share of catches behind the bat), on the player's own card as well.
- Each board starts in the first year from which 87% of matches name their fielders (Tests and ODIs 2006), as early years are patchy: Dravid has 96 of his 210 Test catches here. T20Is and ODIs rank full members' players.
### 2026-12-29 — Fantasy leagues: the race (Claude Code) — LIVE (30 December)

- The league page draws each team's Impact added up by match day (`look/raceLine.js`), from two match days on; `line` on each row of `GET /fantasy/leagues/{id}`. Nothing else about the game changes: the rest of the fantasy screens wait until it has been running a while (it starts on 1 January 2027).

### 2026-12-29 — Teams: the sides of a competition, best first (Claude Code) — LIVE (T20 ratings recalculated the same day)

**Done:** `/team` with no side picked (`src/components/pages/TeamList.jsx`, `look/teamTableCards.js`): `?in=` one of 13 competitions, the IPL by default; old `?scope=` and `?league=` links still work.
- **Server:** `services/team_table.py`, `GET /team-table?in=`: rating after the latest match, the move in a year, last five, batting against bowling, who beats whom. `/teams/elo-rankings` stays (the landing page uses it).
- **One side, one rating:** `services/team_names.py` holds every renamed side (moved from `query_dimensions.RENAMED`, plus the Hundred's three of 2026). `elo_calculator.normalize_team_name` and both `get_all_team_name_variations` read it, so a side keeps its rating and its history through a change of name. `elo_update_service` now reads a renamed side's latest rating last (they came in no set order).
- **Done on production, 29 December 2026:** `scripts/recompute_elo.py --write`; undo with `--restore ~/cdt/old_elo_2026-12-29.csv` (owner's Mac). 2,003 of 12,848 T20 matches changed, by up to 145 points (Blast, CPL, India's and Sri Lanka's domestic T20s, ILT20, the Hundred, BPL), none in the IPL, T20Is, ODIs or Tests; a second run finds nothing to change. #403, checked live in all 13 competitions.
**Verified:** `tests/test_team_table.py`, `look/__tests__/teamTableCards.test.js`, `pages/__tests__/teamList.test.js`; hero endpoints the same as main on the same local data.

### 2026-12-29 — Two players side by side in the new look (Claude Code) — live

**Done:** `/compare?a=&b=` rewritten (`src/components/pages/ComparePage.jsx`, `look/compareCards.js`, `look/WhoSheet.jsx`); options are `format`, `role` (left out: bowling for two who have bowled more balls than they have faced, else batting), `in` (a competition or `all`; default strong sides) and `since` (default: this year and the two before in T20s, else 2015). Old `?a=&b=&format=` and `?tab=matchup` links still work.
- **Server:** `services/compare_page.py`, `GET /compare-page`, built in the background if slow; pools warmed by `scripts/warm_matchups.py`. `GET /player-compare` stays, though the site no longer calls it.
- **Rules:** an average counts run-outs; a bowler's economy is over fair balls and his Impact over all but wides, as in the query builder; a Test on neutral ground is neither home nor away; places are among the 150 with the most balls. Every gap is tested against luck (95%), and a headline needs 120 balls each and 2.8 standard errors.
- **Against the same bowlers:** each opponent both met (6+ balls) counts by the smaller of the two ball counts; its luck range uses each player's own spread.
- **Colours:** `--p1` blue and `--p2` orange are people, never good or bad.
**Verified:** `tests/test_compare_page.py`, `look/__tests__/compareCards.test.js`; figures checked against the query builder by the cricket advisor.

### 2026-12-29 — A Test's page in the new look (Claude Code) — live

**Done:** `/scorecard/:matchId` opens `src/components/pages/TestMatchPage.jsx`: a Test's page if `GET /matches/{id}/test-page` has one, otherwise the old `MatchScorecardPage` (ODIs, T20s, or if the new one can't load).
- **Server:** `services/test_match_page.py`, one read of the match's balls plus `wicket_fielders` for catchers; kept in the query cache until the next load.
- **Cards:** `look/testMatchCards.js`: lead, sessions (split where both sides batted), runs above par, batting, bowling, partnerships, who got whom; `?session=5-3` and `?player=` open a sheet; `?screen=batting&innings=3` from old links still works.
- **Runs above par:** a wicket's price is what that batting position has averaged in Tests since 2015, scaled to the match apart for bat and ball, so each sums to nothing. It ignores time and is not Impact. Hidden before 15 wickets.
**Verified:** `tests/test_test_match_page.py`, `look/__tests__/testMatchCards.test.js`; five finished Tests and three cut short; hero endpoints the same as main on the same local data (the frozen goldens differ on 11 for main too: the local data has moved on).
- **Second review:** both advisors said go; their fixes are in. A ball's runs of no recorded kind (always 5; 15 balls in all Tests) are penalties: shown as `pen`, not charged to the bowler, so Green at Sydney (1455615) has 40 here and 45 on the old scorecard.
**Live:** #399, server and site; four Tests, an ODI, a T20, an old deep link and the link preview checked on hindsightcricket.com.
**Next:** look at it during a real Test in progress (only tried on matches cut short) and on a real phone, before 21 January 2027 (India v Australia, Nagpur).

### 2026-12-29 — Matchups: any batting side against any bowling side (Claude Code) — live

**Done:** `/matchups` replaces batter v bowler (`/compare?tab=matchup` links go to it). A side is a player, a team, a hand or a kind of bowling, in one format and optionally one competition, country, length and first year. `pages/MatchupsPage.jsx`, `look/SideSheet.jsx`, `look/matchupCards.js` (what is on the page), `look/matchupDraw.js` (its drawings), `look/names.js`, `utils/matchupLinks.js` (the address). Its own menu entry; ways in from the query page, player pages (bowling types, hands), the preview's key battles and the landing page.
- **Server:** `services/matchup_page.py`, `GET /matchup-page` and `/matchup-options`. One scan a frame with GROUPING SETS; every frame but the matchup itself is cached on its own (`matchup_frame`). Built in the background; `page_builds.get_or_build(patience=9)` waits for a quick one before the 503. `scripts/warm_matchups.py` builds the widest shared frames each night. `GET /matchup` stays for pages already open; nothing on the site calls it now.
- **Rules:** balls leave out wides, wickets are the bowler's; run-outs at either end count only against a whole side. T20s before 2015 only for a batter against a bowler. Two IPL sides open on today's squads for any side (`squads=0`: their games). The edge is Impact with a 95% range in T20s, and outs against his usual average (that country, pulled towards all his matches) with an exact Poisson tail elsewhere. Squares and areas are coloured against everyone's, same-handed for one batter.
- **Two-round reviews** by the UI/UX and cricket advisors, on a prototype; both said go.
**Verified:** `tests/test_matchup_page.py`, `look/__tests__/matchupCards.test.js`, `utils/__tests__/matchupLinks.test.js`; `scripts/check_matchups.py` holds figures checked by hand against the query builder, with the last day fixed; the golden endpoints are unchanged on the local database (the two random games differ on every call).

### 2026-12-29 — The team page in the new look (Claude Code) — live

**Done:** `/team?team=…` is redrawn as `pages/TeamPage.jsx` with `look/teamCards.js` and `look/SlotSheet.jsx`. `teamCards.jsx`, `TestTeamCards.jsx`, `XICard.jsx` and `TeamSquad.jsx` are gone; the list of sides (`TeamList.jsx`) keeps the old look.
- Kept: T20, ODI and Test, recent, all years and own dates, ranks, last 8 to scorecards, rating, who bats and bowls when, the last XI with who else fits (`?xi=last&slot=N`), top players, where they win, against each side, Test wins by country, all five IPL squad cards, Lineup Lab, old `#card` links (`#squad`, `#fits`, `#squad-board`).
- New: the batting order as its own card; ODI innings to the 50th over (the old card stopped at the 20th); every card can be shared.
- Changed: the summary lines are now one picture of ranks. In who else fits, players without a T20I since 2025 are marked "no T20Is".
- `look/When.jsx` (format and years) is shared with the ground page; `Card.jsx` takes `hits`, rows of a picture that lead somewhere.
- After the advisor's review (29 Dec): 14 cards are 11 for an IPL side, 9 are 8 for India. Three calls are notes under the price chart, who fits the gaps opens from a role that is short (`FitSheet.jsx`, `?gap=death_pace`), and won and lost is one card. Units on every rank, years on dates, franchises offer T20s only, `look/Stack.jsx` packs the cards on wide screens. `useSheet.js` is the sheets' shared focus and Escape.
- **Server, ships with it:** `ipl_squads.available` is who can still be signed: since the 16 Dec auction, players on its list whom no side holds. Who-fits and Lineup Lab used last year's unsold and the released, so they offered Livingstone (retired), and who-fits also offered players bought or retained elsewhere (Lawrence, Shanaka). `/team-squad` gains `unplayed`; its `deals` leave out a player since gone.
- `/team-page` v8: first-innings totals carry wickets (`191/7`; all out is `140`). Tests: `results.home` counts adopted homes (`ADOPTED`: Afghanistan in the UAE and India, Pakistan in the UAE), listed in `results.home_in`.
- Zia-ur-Rehman (left-arm spin) and Ziaur Rahman (Afghanistan) (pace) are two players: both bowled in Test 1555123. Don't merge them.
**Verified:** `look/__tests__/teamCards.test.js`; recorded data for seven sides, 56 views and 880 share pictures by script, no words overlapping; the ground page's date picker.

### 2026-12-28 — Batter v bowler in the new look (Claude Code) — live

**Done:** `/compare?tab=matchup` is redrawn as `pages/MatchupPage.jsx` with `look/matchupCards.js`; `MatchupView.jsx` is gone. `GET /matchup` is unchanged. The card, switch and icons moved out of `VenuePage.jsx` to `look/Card.jsx`; `kit.js` gained a pitch and a mirrored wheel. "Two players" keeps the old look.
- Built on the left-hander fix below, which must go live first or with it.
- The card on dismissals now reads "How X got out" and says when a run-out is in it: the old page's outs include them too.
**Verified:** `look/__tests__/matchupCards.test.js`; live data at 360, 390 and 1280 wide, six pairs in three formats, sharing, choosing and clearing players, a pair that never met.
**After the owner's first look:** `GET /matchup` (m4) adds `shots` ([x, y, runs] a scoring shot), `catches` ([x, y]) and `shot_mix` (share of balls by shot family: the pair, the batter v that kind of bowling, the bowler v that hand; a shot under 6 balls has no share).
- Where he scores: lines or areas, catches on both; lines first up to 250 scoring shots. T20 and ODI pitch squares from 6 balls (was 15), Tests still 15 for the average.
- "Used to" card: each number on its own marker, more always to the right, the pair named in the key. New card for the shots he plays.
- Shot mix checked on 26 pairs, 180 shares: 35 clearly off the batter's usual, 46 off the bowler's, 15 off both (about 8 each expected by chance).
- After a UI/UX review: T20s lead with Impact, RAA, WAA and win chance (`waa` and `dots` added to the totals); rates against the usual only from 30 balls; Off and Leg named on the ground; Lines always the first button; a single wicket is said with the runs. Not taken: a ball list with line and length for tiny samples (the licence). Blue is now the batter and red the bowler in every picture; each shot carries runs, balls and outs (6 balls or more); tints are stronger and always carry dark-on-light or light-on-dark ink; the wide share picture has the score beside the chart (the ground page's wide picture has the same slightly smaller title). Checked by script: 70 views and 776 share pictures, no words overlapping.
- Second UI/UX review: ready after three fixes, all made, with its optional points. Format word and clear buttons are 44 px (no clear button on phones: tapping a name selects it, and full names fit); `*` is explained on Test pitches; the shots card names its base when some balls have no shot recorded; Areas has the same two-name colour key as the pitch; more than five crosses become "8 out"; a shot under 6 balls is a hollow bar; years carry balls; "Impact from 2015" when a T20 pair met earlier; the summary's shared headline is balls per wicket. Not taken: opening on areas from 80 scoring shots (the owner asked for lines; still 250). The ground page shares the taller format words and the one-line sample.

### 2026-12-28 — Left-handers' scoring areas were named wrongly (Claude Code) — live

**Done:** the feed numbers wagon zones by where they are on the plot, whoever bats, so a left-hander's zone z is a right-hander's 9 - z. The site used 1-7, 2-6, 3-5, 4-4, 8-8, so a left-hander's cover read "long off" and midwicket "square leg". The social charts did not flip at all, so their leg and off sides were swapped.
- `services/wagon_zones.py` (new) and `src/utils/wagonZones.js` hold the one mapping; used by the scoring wheel, the query answer, `LEG_SQUARE` in `player_cards.py` (`CARDS_VERSION` c7), and the social charts in `ig_posts/cards.py`, `record_profile.py` and `deep_cut.py`.
- The ground's boundary card never flipped left-handers, though its text said so: the text is corrected, the numbers are unchanged.
**Verified:** 14 shot types since 2023, right v left: with 9 - z they differ by 1 to 14%, with the old map by 24 to 87%. New `tests/test_wagon_zones.py`; Python failures are the same with and without this change (they need the local database).

### 2026-12-28 — The ground page in the new look (Claude Code) — live

**Done:** `/venue` with no teams is redrawn: a short question and a picture a card, in Scorebook (light) or Floodlit (dark), switched at the top of the page and kept on the device (`hs-look`). Website only; `GET /venue-page` is unchanged.
- `src/components/look/`: `kit.js` (drawing functions, SVG strings, colours from CSS variables), `groundCards.js` (each server card to a picture), `look.css` (scoped to `.hs`), `useLook.js`, `ShareSheet.jsx` and `picture.js` (any card as a 1080px PNG in the page's own fonts).
- Kept: T20/ODI/Test, recent/all/custom dates, ranks, every ground card (the rare `dismissals` one too), leaders, last results and total dots to scorecards, next fixture, two-team preview, about text, query links, `#card` links. The picker now keeps ODI and Test when it opens a preview.
- Dropped: each card's sentence as its title (it heads the shared picture instead), and "Next here: none scheduled".
- The pace and spin headline on the shared picture is about runs an over, like its picture, and claims a gap only when it is bigger than chance.
**Verified:** new tests in `look/__tests__/groundCards.test.js`; suite passes apart from the older `FantasyPlanner` failure. Against live data: 390, 360, 768 and 1280 wide, both looks, three formats, and other grounds checked for a server card the page leaves out (none).
**Decisions / surprises:** dark is the default, because every page around it is still dark. A new visual on the server needs a drawing in `groundCards.js` or the card is left out.
**Next:** batter v bowler in the same look, for the owner to see before it goes live.
### 2026-12-28 — Batter v bowler keeps to the tracking licence (Claude Code) — live

**Done:** `GET /matchup` gave line, length and zone groups of under 6 balls, and the page printed them. `services/matchup.py` now drops them with `tracking_guard.floor_groups`, as the query builder does, and hides false shots for a pair with under 6 balls (`MATCHUP_VERSION` m3). `MatchupView.jsx` draws only cells of 6+.
**Verified:** `tests/test_matchup_licence.py`; three pairs built on production read-only: only the small groups go, every other field is the same. Player profiles checked: already 15+ balls a cell. Not a golden endpoint.

### 2026-12-28 — The last 8 count wickets (Claude Code) — live

A player's last 8 T20s are coloured by win chance added (2 points either side is level), not runs above par, which left wickets out:
Bumrah's 2/7 v Sri Lanka was +0.9 and level, his 0/35 v Punjab +10 and green. Website only (`FormChips.jsx`); wpa was in the data.

### 2026-12-28 — Impact on the scorecard tabs, and a team sheet for the fantasy 11 (Claude Code) — live

**Done:** the scorecard's Batting and Bowling tabs show each player's Impact beside their figures (`MatchScorecardPage.jsx`).
It was already in the data. Matches without it (ODIs, Tests) look as before. The fantasy picker (`PickPage.jsx`) shows the 11 as
a team sheet: a line a player, Impact as a bar from zero, price, tap to drop. A phone keeps the small grid while picking, so the
player list stays close, and gets the sheet at 11; a wide screen has the sheet throughout. Website only, no migration.
**Verified:** website tests (one old failure, `FantasyPlanner.test.jsx`, also on main); T20, ODI and Test scorecards at 390, 360
and 1280px; filling, dropping from deep in the list and picking the 11th at 390 and 360px without the list jumping.

### 2026-12-28 — The page that zoomed, and "in Australia" (Claude Code) — live

- iPhones zoom in on a text box under 16px and stay there (the ask box was 15.5px, the follow-up 14.5px). One rule in `src/index.css`
  holds every box on a touch screen to 16px or more.
- "Pujara in Australia" said "Couldn't apply" and answered for every away Test. `country` was a group-by only; it is now a filter
  (`country:eq:Australia`, `in`, `ne`) in typed questions, the filter sheet (Where and when > Country) and the connector. "In Asia" and
  "outside India" work. The model's "away", or the country as the opponent, goes unless the question says so.
- It covers every table: the feed leaves SMAT without a country (India), and before 2015 leagues go by their own country, but the
  IPL's 2009 (South Africa) and its 2014 start (UAE). Grouping T20s by country used to drop every match before 2015.

### 2026-12-28 — Home page: recent big games first (Claude Code) — live

- Owner: no IPL ratings until near the IPL, no articles, big recent games instead of random leagues. Order now: ask box, Recent big
  games, Today's Matches, What you can look up, Play, Standout Innings, the day's post if there is one, connector, one credits line.
- `services/big_games.py` + `GET /recent-matches/big`: points for the sides, India, a close finish and how recent (its docstring has the
  table). Results from the last five days come from ESPN's scoreboard until our balls load, under the same match ids.
- `LookUp.jsx`: six questions, each opening a page that sat behind "More". Clicks: `landing_game`, `landing_lookup`.
- IPL ratings show 1 March to 10 June (`ratingsInSeason`); notes stay at /notes; filters for old matches are on /scorecards.

### 2026-12-28 — What failed, and why (Claude Code) — live

- `error_log` (migration 052, run before the deploy) and `services/error_log.py`: the API's 5xx answers, answers slower than
  Heroku's 30 s, and pages or queries that failed in the background. Never a page still being built, a 4xx, or who asked.
- The connector's `mcp_call_log` rows carry the reason (`error`) and how the query was grouped, ranked and in which format.
- The browser sends `client_error` (`src/utils/reportErrors.js`): a broken page, an uncaught error, a request that got no answer.
- `python scripts/usage_report.py --errors 7 --examples` lists them, one row a fault. The nightly job prints the last day's
  (no examples: the repo is public), and the weekly report the last week's. 90 days are kept.
- A failed query's answer no longer carries its SQL.

### 2026-12-28 — Team pages that never opened (Claude Code) — live

- 13 of 21 team pages tried on the live site answered 503 and most kept doing so. The usual batting order's `bat_pos` CTE was run
  again for every ball when Postgres expected one row (Seattle Orcas 38 s, over the 25 s limit), and one build runs at a time, so
  other teams queued behind it. `AS MATERIALIZED`: 0.5 s, same answers. The query dates from 6 December (#341).

### 2026-12-27 — Test and ODI query links could open as T20 (Claude Code) — live

- When `GET /formats` answered after the query page's code had loaded, the page settled on T20 and stayed there, so a shared Test
  or ODI link gave T20 numbers. It now reads the link's own format until the list arrives. Test: `linkFormat.test.jsx`.
- A fielder's map leaves out catches as a substitute, as his catch count always has (Root: 220 catches, map of 222).

### 2026-12-27 — Fielders in every format, and catches in the query builder (Claude Code) — live

- `wicket_fielders` (migration 051): who took each catch, stumping and run-out, from Cricsheet, by match, innings and batter out
  (`delivery_details.p_out`), so it survives a match being loaded again. Nightly: `load_cricsheet` and `sync_tests --results`; old
  matches: `scripts/backfill_wicket_fielders.py --zip all_male_json.zip` (also fills `match_fielding` for ODIs, Tests and T20s before 2015).
- Of our catches with a spot, Cricsheet names the fielder of 16,153 of 16,605 in Tests, 17,857 of 18,950 in ODIs and 43,601 of
  45,272 in T20s, 2026 included. The pairing by order within the over is gone.
- Query builder: a Fielders filter, "By fielder", and Catch map in the filter list. Typed questions: "where does Kohli get
  caught", "Root's catches off spin", "who takes most catches off Ashwin".
- Fielding page and profile card for Tests and ODIs too. A keeper is 5+ stumpings or two catches a match.
- `idx_dd_wickets`: a partial index on the wicket balls; a fielder's map went from 3 s to 0.07 s.
- Fielders are named by id (`player_identity`), not Cricsheet's name: the big load first called Afghanistan's Rashid Khan
  "Rashid Khan (Nepal)" in 10 matches. Fixed in the writer and on production (labels only; no count changed). Undo file for
  `match_fielding`: `~/cdt/undo-2026-12-27/match_fielding_before.csv`.

### 2026-12-27 — Two data corrections on production (Claude Code) — done 27 Dec

- Ratings: 4,651 matches, chain checked after (0 out of place). Ground names: 1,049 T20s and ODIs, 100 Tests.
- Old values are on the owner's Mac in `~/cdt/undo-2026-12-27/` (`elo_before.csv`, `grounds_before.csv`); `--restore` on
  `scripts/recompute_elo.py` / `scripts/fix_ground_names.py` puts them back. Restore the ground names only with #380's
  `ground_names.py` reverted, or the next load applies them again.

### 2026-12-27 — One name for each ground (Claude Code) — live 27 Dec (#380, v703)

- `ground_names.py` holds each ground's one name, and by city where one stored name hid several (`County Ground, Bristol` was
  six county grounds; `National Stadium` was Karachi and Hamilton; `Queen's Park Oval` also held Chesterfield and Invercargill).
  `venue_standardization` applies it on every load, Tests included; `scripts/fix_ground_names.py` corrected what was stored.
- 1,049 T20s and ODIs and 100 Tests. 9 left alone: the two tables name different grounds and which is right isn't known.
- Kept apart on purpose: Nagpur's old and new grounds; Southampton's Northlands Road and the Rose Bowl.

### 2026-12-27 — Ratings: a result behind, and T20 mixed with ODI (Claude Code) — live 27 Dec (#380, v703)

- **Shown a result behind:** `matches.team1_elo` is the rating going into a match. The home page, rankings, team pages and
  previews showed it as the current one. `services/elo.py` `elo_after` / `elo_after_sql` add the latest result. The models
  (`services/ipl_prediction.py`, `ml/`) still read the rating going in, which is right for them.
- **Formats mixed:** `elo_update_service` started new matches from a side's latest rating in any format. T20 ratings are off
  from 2007 (England 43, Australia 42, Sri Lanka 62 too high on 27 Dec); ODIs only since 4 Dec, for a few small sides; the
  IPL not at all. Fixed for new matches.
- **Stored ratings:** `scripts/recompute_elo.py` works them out again (preview by default; `--write --undo file`, `--restore
  file`). Rehearsed locally, undo included. **Run on production only with the owner's yes, and not during a refresh**; then
  bump the data version and warm the pages.

### 2026-12-27 — The audit's filters, and fielding (Claude Code) — live 27 Dec (#380, v703)

- **Filters and splits** (`state_dimensions`, `side_dimensions` in `services/query_dimensions.py`): `required_rate` (T20/ODI chases),
  `wickets_down(_bucket)`, `opponent_strength` (ratings 50+ apart), `series` (Ashes, Border-Gavaskar, World Cups, Champions
  Trophy, Asia Cup); Tests: `test_day`, `test_session`, `lead`, `ball_colour`. `batting_order` is a filter only.
  Totals, targets and wickets are stored after the ball, so the ball's own are taken off.
- Plain joins (`context_joins`) serve both the main query and the run-out count, so averages stay right under every one of them.
- Filter sheet also gets how out, batting pair, batting position and day or night (ODIs).
- **Where caught:** the query builder draws every catch as a spot, under any filter and in every format (`group_by=wagon_x,wagon_y`,
  `dismissal=caught`). **Fielding page** (`/fielding`, `services/fielding.py`) and a card on T20 profiles.
- **Who caught it:** `deliveries` names the fielder of a T20 catch to 2025 and `delivery_details` has the spot; they pair by the
  order of catches within the over. Check: Dhoni and de Kock come out 93% behind the bat, David Miller 80% in the deep.
- Spots: Tests 16,605 of 22,303 catches (nearly all since 2006), ODIs 18,950 of 29,429, T20s 45,271 of 93,000. No fielder's name for
  ODIs and Tests, or for T20 catches in 2026 (counts only).
- The 2024 and 2026 T20 World Cups aren't named in the feed: picked out by dates and grounds (52 and 53 matches).

### 2026-12-27 — Home/away, SENA, and phase filters in the query builder; data audit (Claude Code) — live 27 Dec (#380, v703)

- **New dimensions** (`services/query_dimensions.py`), as filters and group-bys: `home_away`, `in_sena`, `against_sena`. They follow
  the side being measured (`measured_side`): the batter's, or the bowler's when the question is about bowlers.
- **Internationals:** home = the side's own country (`delivery_details.country`; `services/ground_countries.py` for T20Is before 2015).
  Neither side's country = neutral, so Pakistan's Tests in the UAE are neutral.
- **Leagues** (`home_side_join`): home = a ground where the side plays most of the games over this season and the last. Only leagues
  with home games (`HOME_LEAGUES`); IPL 2009 and 2020-22 and the PSL's UAE and hub seasons are neutral (`NEUTRAL_SEASONS`).
- **`test_phase`** (new, old, second new ball) is now in the filter sheet; T20 and ODI get Powerplay / Middle / Death.
- Dismissals at the non-striker's end count under these filters. A named bowler's splits no longer count run-outs and byes.
- **Fixed:** T20I asked for as a competition left out every match before 2015 (MS Dhoni: 43 innings).
- Checked: Kohli's Tests 4,336 at 55.6 home, 4,774 at 41.5 away; his IPL split adds up to 9,341.

**Audit: data we hold and hardly use** (measured on production, 27 Dec):
- Tests: `day`/`session` (868 of 1,143 Tests usable), `trail_by`/`lead_by` (every ball), `daynight` (25 pink-ball Tests).
- Chases: required rate (`inns_rrr`: every T20 and ODI chase). Wickets down (`inns_wkts`, counted after the ball: use the ball before).
- Fielding: `match_fielding`, 8,933 T20s, used only for fantasy points. ODIs have 14 matches, Tests none.
- ODI day or night (`matches.day_or_night`, every ODI). Opponent strength (`team1_elo`), series names (`tournament`, `trophy_name`).
- In the API but not in the filter sheet: dismissal, batting pair, batting position, day or night, over ranges.
- Not usable: `win_prob` for ODIs (6% of balls) and Tests (none).
- **Data fault:** Chelmsford, Derby, Hove, Northampton and Taunton are stored as "County Ground, Bristol" (about 160 matches);
  several Test grounds have two names (Kotla, Wanderers, Sammy, Marrara, Sharjah, Motera / Narendra Modi).

### 2026-12-27 — Team pages for Tests (Claude Code) — live 27 Dec (#374, v702)

- `/team?team=India&format=TEST`: a Test tab for the 12 sides with Tests. `GET /team-page?format=TEST` builds from
  `services/test_team_page.py`: rating, runs a wicket (batting and bowling, overall and by pace and spin, ranked among sides
  with 5+ Tests), home, away and by country, batting first and second, last 10 Tests' batting order, top players, against each side.
- The rating is after the latest Test. `matches.team1_elo` is from *before* each match; the T20 and ODI team pages still show
  that one under "after each match".
- The home page's Test card links a side to its Test page. `scripts/warm_pages.py` builds every Test side (2-6 s each).
- Shared cards moved to `src/components/pages/teamCards.jsx`. The page no longer draws a new tab from the last tab's data.

### 2026-12-27 — A Test day by day, and two nightly steps (Claude Code) — live 27 Dec

- **Score on the home page:** a Test fixture carries `team1_score`, `team2_score`, `day`, `stumps`, `batting` (services/
  fixture_scraper.py). At stumps the score is ours if our balls cover the whole day (`services/test_days.with_our_scores`:
  same day or later and no fewer runs than ESPN's), otherwise ESPN's; during play, ESPN's. On 27 Dec neither live Test was
  in our data yet, so expect ESPN most mornings.
- **What to expect:** `GET /fixtures/{match_id}/test-day`: average runs, wickets and spin share for the day being played, or
  the next one after stumps, at the ground (its country's last 10 years if fewer than 5 Tests there reached that day); after
  stumps, how sides in a similar position ended. Two lines on the home page's Test card, two cards leading the Test preview.
- **Day numbers:** `delivery_details.day` is the source (`match_date` is only the first day). 68 Tests have undated balls
  and 208 have impossible days (all balls on day 1, nearly all 2001-05): left out, 867 of 1,143 used. The day book (~5 s) is
  cached per data version and warmed by `scripts/warm_previews.py`.
- **Nightly "Namesake names" step** failed every night from 4 Dec: XIs were rewritten under the plain name beside the renamed
  row. It now drops a player's repeat row first (35 rows) and renames the rest. No migration.
- **Nightly "Results parity" step** compared today's matches with a page read on 24 Oct. It now stops at the reference's `_to`.

### 2026-12-27 — Broad queries: one scan, and finish in the background — Claude (local; not deployed)

**Done:** `handle_grouped_query` reads the balls once instead of twice (every sum per innings, then per group) and gets 64 MB of
`work_mem`; a query that still hits the statement timeout is finished on a background thread and saved to `query_cache`
(`services/slow_queries.py`: a `run:<key>` row marks it in progress for every process). The API answers 503 + Retry-After, the
query page asks again every 5 s for up to 2 minutes, the connector says to ask again in a minute.
**Verified:** 43 queries identical old v new on production data (read-only). From a laptop: all formats by batter 42 -> 31 s, by bowler
40 -> 24 s, by format and year 33 -> 21 s, all ODI batters 12 -> 6 s. Forced timeout tried locally in the browser with two processes.
**Surprises:** the page starts on T20, not All. `ball_in_spell` running totals take ~40 s even for two IPL seasons (now finished in the background).

### 2026-12-26 — Tests live — Claude — #371, v699, migration 050 on production

**Done, in order:** migration 050 on production; #371 merged and deployed (v699); 1,143 Tests / 2,211,995 balls loaded; results,
scorecards, Elo and stands built; 421 short names linked (`source='cricsheet_register'`); data version bumped and pages warmed.
Database 5.1 GB -> 6.8 GB of 10.
**Verified:** batting, bowling and match rows identical (checksums) to the local rehearsal; live pages opened in a browser.
**Surprises:**
- The connection dropped during `sync_stats_from_dd.py` and one batch (33 Tests, 2001-02) rolled back, yet the step exited 0.
  Rerunning the script fills only what is missing. Compare counts after any long load from a laptop.
- `warm_verdict.py` takes ~2 min a player from a laptop; only its shared pools matter at launch.
- "All formats" with no player, team or date filter times out (25 s limit): 27-34 s before Tests, 35-44 s with them.
- Production links 4 fewer names than local (two players share the full name there): AC Dawson, JC Adams, PA de Silva, RJ Sidebottom.
**Next:** check the first nightly run with Tests; team pages and the connector's preview and profile for Tests.

### 2026-12-26 — Chunk C4 and the profile pages — Claude — Tests across the site (local only)

The audit first: 60 days of use put the query builder (102 people), scorecards (76), profiles (44), previews and venue pages
(41), team pages (35) and Compare (9) in that order. None of 384 plain-English questions mentioned Tests.

- **Previews**: `services/preview_cards/red_ball.py`, 13 cards with `formats=("TEST",)`, shown by `TestPreviewPage.jsx` (no
  classic page: it is built on two innings). Ground cards cover 20 years, country records 10, sides 3.
- **Fixtures**: `fetch_upcoming_fixtures(tests=True)`; off by default, so drafts and social posts never see one. A Test
  stays listed until ESPN's end date.
- **Venue page, player profile, Compare (both tabs)**: `format=TEST`. The average leads; no Impact, par or wins added.
  Career starts in 1999. **Team pages are still T20 and ODI** (its win-loss record reads 0 for Tests), as are the
  connector's `preview_match` and `player_profile`.
- **Second new ball = overs 81-100** (and 161-180), then old ball again: the feed doesn't say when a new ball is taken.
  Overs 101-160 play like the old ball (30.4 runs a wicket, pace 49%, v 26.9 and 71% in 81-100). `phase_case_sql`.
- **Short names**: `scripts/link_short_names.py --tests` links "SK Warne" to "Shane Warne" by ESPNcricinfo id. Joins 21
  players' T20 records that were split in two; 131 more show their full name. Run once, after the Tests are loaded.
- **Fixed**: the load made its own empty `tests.player_aliases`, which hid every short name; `sync_tests.py` now stops if
  the schema holds a table it shouldn't. A query that names no format still means T20s and ODIs; only `ALL` by name adds Tests.

**Going live, in order**: migration 050; deploy; first load with `PGOPTIONS` (`load_delivery_details_full.py --copy`, then the
pipeline with `--skip-load --skip-backfill --skip-columns`, `sync_tests.py --results --all`, `build_partnership_stands.py`);
`link_short_names.py --tests --write` without `PGOPTIONS`; `warm_verdict.py`, or career profiles say "still being built".

### 2026-12-26 — Chunks C0-C3 — Claude — Tests: data, scorecards, query builder, connector (local only)

For India v Australia, first Test 21 January 2027 (Nagpur).

**Tests are in tables of their own** (`tests.matches`, `tests.delivery_details`, ...; migration 050), not the shared ones D1
planned. With them loaded into the shared tables, every GET endpoint was compared with and without: IPL predictions, team
form, ratings and match lists picked Tests up, and some queries ran up to 6x slower. About 200 functions name no format.
Now only a request for Tests reads them (`database.format_tables`, a `SET LOCAL search_path`); scripts use
`PGOPTIONS='-c search_path=tests,public'`, and the loader refuses a Test file anywhere else. `every_match` is a view over
both for lists that mix formats. **`format=ALL` in the query builder covers all three**: `format_tables(db, "ALL")` reads
`every_format`, views over both sets of tables, checked equal to the three formats queried separately in 13 kinds of query.
Phases and chases follow each ball's own format, and rows that add formats together carry a warning. The query page has an
All button (always split by format), and "Kohli by format" now switches to it. Nothing outside the query builder sees
Tests through ALL. Undo: drop the view and both schemas.

**The feed** (`test_bbb.csv`: 1,143 Tests from July 1999, 2.21M balls), checked against Cricsheet's 909: every result the
same, all 3,377 innings totals within 5 runs (3,330 exact). What it gets wrong, all handled:
- `bat_out` is false on nine wickets in ten (Joe Root averaged 412); worked out from `p_out` (`striker_out`).
- No draws or declarations: `scripts/sync_tests.py` records both, declarations from Cricsheet. Without Cricsheet an
  innings closed at 8 down or fewer is a declaration (true of all 909); at 9 down nothing is claimed.
- Tests appear while being played, so `--grown` rebuilds one that has more balls than its stats.
- Six Tests have an unnamed player (`services/delivery_fixes.py`), half have a blank competition, a few thousand balls
  have lower-case hands and styles, day/session are 0 before 2002.
- Fours and sixes include overthrows (~1.3% of innings differ from Cricsheet), as our T20 and ODI numbers do.

**First load:** `load_delivery_details_full.py --copy` (5 min, against most of an hour by INSERT) fills the crease columns
first: the usual four UPDATEs would rewrite 2.2M rows each on a database with a 10 GB cap. Size: 1.75 GB.

**Phases:** new ball 1-20, old ball 21-80, second new ball 81+; the query builder returns `new_ball`, `old_ball`,
`second_new_ball`. A chase is the fourth innings.

**Also fixed:** maidens were always 0 on every scorecard; the ODI filter's label read "T20I".

**Next:** C4 previews, then player pages, search for Test-only players, and ratings (Elo is computed but shown nowhere).

### 2026-09-26 — Games v2: Higher or Lower plays all 10; Player Journeys daily across both tables — Claude

* **Higher or Lower**: a wrong call no longer ends the run -- all 10 are played, score N/10,
  share grid 🟩/🟥 per call.
* **Player Journeys v2** (daily like the others; answer never sent to the browser):
  - Careers from legacy `deliveries` (IPL < 2015) + `delivery_details` (IPL >= 2015) on
    canonical names (player_aliases). Pool: >= 4 seasons, >= 2 franchises, >= 500 runs or >= 25
    wickets, no lone-initial legacy names (216 players).
  - Team names shown as they were that season: delivery_details writes CURRENT names back to 2015,
    so `historical_team()` restores Delhi Daredevils (<=2018), Kings XI Punjab (<=2020), Royal
    Challengers Bangalore (<=2023). The old endpoint's map also no longer merges Deccan Chargers
    into SRH (different franchises).
  - Years shown up front; hints 🏏 style (role + hand + bowling style, labels not codes, feed
    fallback) / 🌍 country / 📊 IPL numbers / 🔤 initials, each -1; guesses from a name list
    (no spelling test), wrong guess -1, 6 guesses; score 5 - hints - misses (min 1 if solved).
  - Endpoints `/games/player-journey/{puzzle,hint,check,reveal,names}`; `puzzle=<ISO date>` is the
    daily, any other token is practice ("play a random one", no streak). Old `/player-journey`
    kept for compatibility.
* Home "Today's games" lists all three; warm-daily-games also builds the journey pool.

### 2026-09-26 — Growth G2: daily games "Call It" and "Higher or Lower" — Claude

* `services/daily_games.py`: deterministic puzzles per (game, IST date) via sha256 seed; #1 =
  2026-09-26; future dates clamp to today, pre-launch to launch. Pools cached 6h per process.
  - **Call It**: 5 decided chases from the last 3 years (slots weighted IPL 40% / top-10 T20I
    25% / other majors 35%); per match the max-leverage inns-2 ball with wp_before 0.15-0.85 and
    12-48 balls left. `/games/call-it/daily` (no answers) + `/games/call-it/reveal?index=`.
  - **Higher or Lower**: batter-seasons per competition (>= 150 balls, last 4 seasons, majors +
    top-10 T20I) of players with >= 600 balls in the window; 11-card chain alternating close
    (< 15) / clear (> 30) Impact gaps. `/games/higher-lower/daily` + `/reveal?index=`.
* Frontend: `games/daily/{dailyStorage.js, DailyGameShell.jsx}` (progress per day, streaks that
  survive only if yesterday was played, share, countdown to midnight IST), `CallItGame.jsx`
  (slider; score 100x(1-sq err); 🟩 right+beat model / 🟨 right / 🟥 wrong or 50%),
  `HigherLowerGame.jsx`. Routes in MensT20Scope, nav "Play" group, Home "Today's games" card.
* `.github/workflows/warm-daily-games.yml` requests both at 18:35 UTC (Call It builds in ~10s
  cold) and fails if either is down. Both daily endpoints are status-only goldens.

### 2026-09-26 — Growth G1: every shared link unfurls with its own title and image — Claude

* The site-wide og:image was an SVG, which WhatsApp/X/Facebook do not render: shared links had
  no image at all. Now `api/og.mjs` (@vercel/og, Node) draws 1200x630 PNGs at `/_og?path=...`:
  scorecards (result, scores, WP sparkline, Impact margin), players (latest-season Impact /
  per-100 / WPA tiles + Impact by season), everything else a branded text card.
* `api/meta.mjs` serves index.html with a page-specific head (title, description, OG/Twitter,
  canonical). `vercel.json` routes ONLY bot/unfurler user-agents there (explicit UA list, no
  `(?i)`), so people get the static app with no extra hop. Summaries live in `api/_lib/share.mjs`.
* `/sitemap.xml` (`api/sitemap.mjs` + API `GET /seo/sitemap-entries`, cached 1 day): last
  year's scorecards, top-500 men's T20 batters (3y), top-200 venues; robots.txt points at it.
* `src/components/ui/ShareButton.jsx` (native share sheet, else copy link; `share` event) on
  scorecard, player, match preview and query results.
* `SITE_URL` / `HINDSIGHT_API_BASE` env vars on Vercel override the defaults when the custom
  domain lands.

### 2026-09-26 — Growth G0: usage measurement, Player Journeys fix — Claude

Growth plan (`~/.claude/plans/can-you-look-at-iterative-plum.md`): G0 foundations → G1 shareable
links/OG → G2 daily games (Call It + Higher or Lower) → G3 AI "Hindsight Notes" → G4 MCP growth.
* **Player Journeys 500 fixed** — my U1 edit left `routers/games.py:278` as
  `WHERE mcompetition IN (...)'`. Both game endpoints are now status-only goldens
  (`status_only` support in regression_snapshot.py; prod/local goldens hold `{"status": 200}`),
  since the mocked-DB sanity tests can never catch SQL errors.
* **Migration 004** (applied to prod): `mcp_call_log`, `app_events`. `services/usage_log.py`
  writes them from one background thread (bounded queue, drop on failure, `USAGE_LOGGING=0` off).
  MCP `_log_call` persists every call with a salted caller hash (USAGE_HASH_SALT).
* **Web events**: `src/utils/analytics.js` (anon id in localStorage, 30-min session, DNT
  honoured, batched `fetch keepalive` to `POST /events`); tracked: page_view (App route change),
  query_run, nl_search, game_start/finish, share (games), connector_copy. The Vercel proxy now
  forwards `x-vercel-ip-country` as `X-Client-Country` (no IP).
* **Reports**: `GET /admin/usage` (X-Admin-Token = ADMIN_TOKEN config var; 404 if unset) and
  `scripts/usage_report.py` share `services/usage_report.build_usage_report` (whole weeks).
  Nightly workflow prunes raw rows older than 90 days.
* tests/conftest.py sets USAGE_LOGGING=0 -- .env is prod, tests must not write usage rows.

### 2026-09-25 — Connector didn't "see" the Primer metrics — Claude

A Claude chat using the connector answered that Hindsight has no Impact/RAA/WPA and approximated
them itself. The data was there, but (1) the text table the model reads stops at 10 columns and
the metrics came after, so only a `sort_by="impact"` query showed them, (2) neither the server
instructions nor get_query_options mentioned them. Fixed: instructions item 5 describes the
metrics and says to sort by them rather than approximate; get_query_options returns a `metrics`
block; the text table always appends impact/raa/waa/wpa when rows carry them. Chats opened before
this deploy may hold the old tool list -- reconnect the connector (or start a new chat).

### 2026-09-25 — Phase 2: T20 Primer metrics (par, Impact, RAA/WAA, WP/WPA, leverage) — Claude

Implements Himanish Ganjoo's *T20 Metrics: A Primer* (Aug 2026) for men's T20 (2015+, the
Hundred excluded). Library: `services/metrics/` (pure numpy/pandas, unit-tested in
`tests/test_primer_metrics.py`):
* `dl_curve.py` — DL Standard fit (weighted LSQ on runs-to-come cell means from 9,794 complete
  first innings; RMSE 0.73 runs; R_std(120,0) = 160.6 vs the Primer's ~170 on its narrower
  5-competition dataset), DL Pro with n0 = 1.04, vectorised lambda solver. F cubic with F(0)=1,
  beta cubic with free constant (8 params; the Primer says 7 without saying which).
* `par_scores.py` — nested shrinkage (global→league→year→ground; T20I global→year→country), eq. 3-4.
  Reproduces the Primer's fig. 1: Hyderabad IPL par 160.0 (2018) → 190.8 (2025), the same +31.
* `ball_metrics.py` — pre-ball state is the PREVIOUS ball's recorded state (feed has ~0.3% rows
  where score ≠ Δinns_runs, wickets without Δinns_wkts, mid-innings max_balls changes), so Impact
  telescopes exactly (verified 0.0 diff) and rain cuts are not charged to a ball. Impact (eq. 9),
  WP from the DL score ratio (eq. 11-12, n = 6 — also the best Brier on our data), WPA, leverage
  (p6 − pw).
* `raa_waa.py` — XGBoost regressor/classifier on (balls left, wickets down, par-or-target, innings),
  wides excluded; runs = what the ball added to the team total (extras included), same as Impact.

Validation (all against the Primer's own tables): IPL 2023-26 RAA leaders Abhishek 322.6 (Primer
309.4), SKY, Sooryavanshi, Salt, Klaasen in near-identical order; IPL 2026 Impact Sooryavanshi 243
(232), Bhuvneshwar 251 (243); WPA Sooryavanshi 1.75 (1.71), Kohli 1.02 (1.00), Kishan 0.75 (0.75);
WP Brier 0.1808 (Primer 0.182), and 0.1823 vs the feed's own 0.1826 on the 873k balls where it has one.

Storage (migration `003_primer_metrics.sql`, applied to prod after backup b005): `metric_models`
(versioned params + validation), `match_par`, `ball_metrics` (2,395,328 rows, 283 MB; DB now 4.1 GB).
Loaded by `scripts/compute_primer_metrics.py full --write`; models in `ml/models/primer/` (.ubj,
11 MB). Nightly: workflow step `compute_primer_metrics.py incremental --write` (never refits;
new matches only) + a DB-size warning over 8 GB.

Surfaces: query builder grouped delivery mode adds impact / impact_per_100 / impact_per_innings /
raa(_per_100) / waa(_per_100) / wpa / avg_leverage (+ metric_balls, metrics_perspective; bowling
side when grouped by bowler without batter; `QB_PRIMER_METRICS=0` kill switch; cumulative mode
returns nulls). Goldens: additions only. Results table shows Impact by default when present,
hides all-null columns, explains the metrics. NL layer knows them ("most impactful IPL 2026
batters" → impact/raa/wpa + bar). MCP: ordered, described, ranked column always in the text
table. Scorecard: player Impact/WPA, `summary.primer` (Impact by over, WP path) → "Win probability ·
Impact" card; desktop summary now a story column + full scorecard. Player page: Impact section
(per season, via the QB API). Credits: glossary.

**Open:** ODI / women's T20 metrics (need their own curves); leverage-weighted variants and
adjusted Impact (Primer 5.3, 7.2); `/analytics/matches/{id}/resource-benchmark` still depends on
the never-created `venue_resources` (unused by the UI) — repoint to dl_curve if it gets a consumer.

### 2026-09-25 — T20-only pages always reachable (MensT20Scope) — Claude

Opening an ODI preview sets the site format to men's ODI (persisted), and the nav then disabled
every `t20Only` page — most of the phone More sheet. Now `FormatContext.MensT20Scope` wraps those
routes in App.js: it re-provides the context as men's T20 for the page's subtree and points the
analytics API client at T20 while mounted (restoring the site format on unmount). Nav items are
never disabled; the More sheet shows a "Men's T20" note when another format is selected.
Verified with the site on mens-odi: all sheet items enabled, player page's boundary-analysis
requests format=T20, and returning to /query still shows Men's ODI. Value building moved to
`buildContextValue` so the provider and the scope share it; `supportsT20OnlyPages` is now unused
by the nav (kept in the context).

### 2026-09-25 — Track U4: phone UX (filter summaries, ScrollTable, sticky QB execute, rankings paging, desktop scorecard) — Claude

New shared pieces in `src/components/ui/`:
* **`ScrollTable`** — drop-in for TableContainer (`paper` replaces `component={Paper}`; margin
  keys in `sx` go outside, the rest incl. maxHeight on the scroller). Edge fades show which side
  has more to scroll; `stickyFirstColumn` pins the name column. Swapped into all ~20 live tables;
  sticky first column on Matchups, Fantasy, preview leaders, Boundary Analysis.
* **`FilterSummary`** (+ `summarizeDateRange` / `summarizeCompetitions` / `joinSummary`) — with
  `collapsed` (phones, once results show) the page's unchanged form becomes one summary line +
  Edit, opening it in a bottom sheet; `data-filter-submit` on the page's GO/Compare closes the
  sheet. Used on Player, Team, Matchups, Doppelgangers, Batter/Team Comparison. The form remounts
  when it moves, so CompetitionFilter now gets `value=` everywhere it is used this way.
* **`TryExamples`** — one-tap presets (URL-param links) on Batter/Team Comparison and Matchups
  start states.

Page changes: QB filters folded by default on phones, "Advanced match context" / "Delivery
analysis" collapse on phones unless set, **sticky Execute** above the bottom nav (needed
`overflow-x: clip` instead of `hidden` on the QB root and its html/body GlobalStyles — `hidden`
makes non-scrolling scroll containers that `position: sticky` attaches to). Rankings: one-line
cards on phones, 25 per list + "Show more". Doppelganger method banners → "How it works"
`<details>`. Home pipeline grid → top 10 + "Show all". Fantasy planner off-season message.
Player: rolling `PROFILE_START_DATE` (6y, was frozen "2020-01-01"), Top Innings context no
longer wraps (table-layout auto on desktop), Global rank distinguishes "failed to load" from
"not ranked" and states the 50-balls-per-length rule. Theme: clickable small chips 32px and
Autocomplete clear/open 38px on coarse pointers; MatchHistory W/L tiles 32px on phones; form
strip / phase labels >= 11px. Radar on Batter Comparison fits phones.

**Scorecard:** desktop (>= 1000px) summary is two columns (result across, story left, full
scorecard always open right). Backend: result text pluralises ("won by 1 wicket"), derives the
bat-first margin when the feed lacks `outcome.by` and the target was not revised (DLS); worm
lines share one scale (format overs x match-high runs, was each innings stretched to its own
length and top score) and `summary.worm_axis` ticks are format-aware (ODI 10-50). Goldens:
scorecard_modern/legacy differ only in worm points + worm_axis (intended).

Sweep: `ui_sweep.mjs` now also reports offender ancestry/position, small-text and tap-target
samples, skips visibility:hidden (closed drawers), and takes `LOAD_MS`.

### 2026-09-25 — API on Python 3.12 (3.10 EOL Oct 2026); MCP lifespan restartable — Claude

* `.python-version` 3.10 → **3.12** (Heroku heroku-24), nightly workflow 3.11 → 3.12. Not 3.13:
  numpy 1.26.4 has no 3.13 wheels and the ML pins stay put. Every pin has a cp312 wheel.
* `sqlalchemy>=2.0.9,<2.1`: an unpinned rebuild would have jumped to 2.1.0 (behaviour-changing
  minor; drops the implicit greenlet dep). Upgrade it on purpose later.
* **MCP session manager is now restartable.** A `StreamableHTTPSessionManager` can run() once,
  and every TestClient re-runs the lifespan, so since Phase 1 all 24 `tests/test_sanity.py`
  tests errored. `mount_mcp` now returns a `run_mcp()` context factory that rebuilds the SDK
  routes (fresh manager) and swaps their handlers into the registered /mcp routes. Prod unchanged.
* Verified on a local 3.12 venv: app imports (61 routes, same as 3.11); pytest 109 passed,
  2 failed — both stale tests that fail identically on 3.11 (`Indian Premier League (IPL)` alias
  added since; partnership fallback SQL no longer uses `LEFT JOIN player_aliases pa_bat`).
  Golden A/B vs live 3.10: only the known `match_preview` top_ranked_players diff. Latest joblib
  models give identical predictions on 3.12 vs 3.11 (none are loaded by the API itself —
  Foresight reads `match_predictions`). MCP initialize/tools/list/find_entities OK.
* Local macOS note: xgboost needs `llvm-openmp` in the conda base to import at all.
* `Tests.py` (root, old bokeh script) imports distutils (removed in 3.12); nothing uses it.

### 2026-09-24 — Track U3: colour/contrast sweep; preview drops Similar, Dismissals, Venue Twins — Claude

**Preview sections sunset** (user call, "unless we find a better use"): Similar, Venue Twins and
Dismissals (the caught-dismissal field designer = the field-position callouts) are gone from
`VenueNotes.jsx`. Components (`VenueSimilarity`, `VenueDismissalAnalytics`) and the backend
endpoints are kept, unimported, for revival; the field designer still serves the player page.

**Finding theme escapes by rendering, not grepping.** `scripts/dev/ui_sweep.mjs` now probes
colour after the full-height resize: light *neutral* surfaces (HTML background or SVG fill; lime
and team colours excluded) and leaf text under 3:1 against its composited background (disabled
controls and text over gradients skipped). report.json gains `lightIslands`/`islands` and
`lowContrast`/`low`. `LOAD_MS`/`SETTLE_MS` for the slow local API. Live baseline was 8 light
islands + 180 low-contrast texts across 23 routes.

Fixes, by root cause:
* **Theme bug:** MuiChip `colorPrimary`/`colorSuccess`/… applied to *outlined* chips too, so
  they got near-black "on accent" text on a transparent chip. Now `filledX` / `outlinedX` keys.
* `utils/teamColors.textOn(color)` picks near-black or white by actual contrast (replaces
  LandingPage's local gamma-space version). Used for ELO rank badges (home + EloLeaderboard),
  player form pills, comparison player chips, wagon-wheel/pitch-map chips, boundary badges.
* `hindsightDark.fieldSvg` tokens: CaughtDismissalScatterMap, VenueBoundaryShape and the wagon
  wheels drew a #fafafa ground with slate labels.
* White comparison cards (BatterComparison/TeamComparison selected items) → background.paper.
* designSystem `neutral[400]` was textGhost (2.5:1) but ~20 sites use it for real captions →
  #5f6672 (~3.2:1). QB footer → textFaint. Preview NR segment/axis labels, phase-strategy cells
  (white on #55ae6a) deepened, GlobalT20Rankings table borders, BallRunDistribution labels sit
  inside the bar only when they fit, LineLength heat-cell captions brighter.

**Verified:** build OK; `check_theme_literals.sh main` clean; local sweep: 0 light islands and 0
low-contrast texts on all routes except Wrapped's logo "H" (white on Spotify green, brand).

**Left:** GuessInningsShareCard is a white exported PNG by design (restyle is a product call);
comparison_full still overflows horizontally on phones (tables → U4 ScrollTable).

### 2026-09-24 — Preview default windows; venue similarity format-pinned and cached — Claude

**Preview window (site + connector):** the match preview's default start is now 1 January,
8 years back for ODIs and 4 for T20s (`src/utils/dateDefaults.js` `getPreviewStartDate`,
`mcp_server/server.py` `_default_window`). App.js follows the pinned format until the user
touches the date, and the day/night toggle no longer widens the window on its own.

**Venue similarity (`services/venue_similarity.py`) had no format at all.** With no competition
filter it scanned every format; with one it pinned T20 regardless; phases were T20 over literals
(so ODI grounds were profiled on overs 0-19); caches ignored format. Now:

* `format`/`gender` on `/visualizations/venue/{v}/similar` and `/tactical-edges` (and passed
  through the nested call); `_build_delivery_details_filters` always pins one format; phase
  overs come from `format_config` via `_phase_overs`. `VenueSimilarity.jsx` sends both.
* **Pool cache.** The seven pool-wide queries do not depend on the previewed venue, so they
  moved into `_load_venue_pool`, cached by (format, gender, dates, competition filters) for 6h,
  max 8 entries. Zone filters (bat hand / bowl kind / style) are *not* in that key — they run
  one extra query. An end date of today or later is treated as none so keys survive the
  browser/server date skew.
* Phase query rewritten as per-innings then per-ground (the three `COUNT(DISTINCT
  p_match||inns)` sorts were 8.4s); phase x pace/spin folded into it; the "output" zone query is
  skipped when there are no zone filters (it was a duplicate).
* Verified byte-identical responses before/after the refactor for 7 cases (T20/ODI similar,
  All Venues, LHB zone filter, tactical edges T20/ODI-death). From a laptop against prod:
  cold T20 4y pool ~22s (was 26-29s), every other venue ~1s, zone-filter change 21.5s → 4.6s.
* Kingsmead ODI "not enough data" is correct: 4 ODIs since 2018, pool minimum is 5.

**Open:** a cold T20 pool is still ~20s; if it H12s on Heroku, precompute venue features nightly.

### 2026-09-24 — ODI fixtures, preview_match MCP tool, Home connector card — Claude

* **Matchups are format-specific** (verified: Marsh v Maharaj 6 off 7 in T20, 53-54 off 80 in
  ODIs, matching raw delivery_details).
* **Today's AUS v SA ODI was missing from Home/preview because the fixture scraper only allowed
  T20Is and top T20 leagues.** `services/fixture_scraper.py`: `_is_odi_event` (ESPN
  internationalClassId 2 / card "ODI", both sides top-20) + fixtures carry `format`. Home cards
  link with `fmt=mens-odi|mens-t20` and label ODIs. App-level `?fmt=` sync (App.js) replaces the
  query-builder-only one; preview resets its fetch guard on format change so it refetches.
* **Leaders bug (pre-existing, all formats):** `/venues/{v}/stats` with "all leagues" + include
  internationals selected internationals ONLY (Wankhede leaders were Bethell/Hetmyer). Now league
  matches + internationals, matching venue notes. Wankhede T20 leaders: SKY 1069, Rohit 792, ...
* **MCP `preview_match`** (venue, team1, team2, format T20|ODI, window defaults 3y T20 / 8y ODI):
  venue record, leaders, H2H, form, recent at venue, standout batter-v-bowler edges, deep link to
  `/venue?...&fmt=`. Calls the preview's own endpoint functions (late `import main`).
* **MCP aggregates-only:** `query_cricket_data` requires `group_by` — raw ball-by-ball rows
  (licensed feed) are not redistributed.
* **Home "05 / Connect" card** with the connector URL (copy button), Claude/ChatGPT steps and
  example prompts; pipeline section renumbered 06.

**Verified:** preview_match for Kingsmead ODI and Wankhede MI v CSK T20 (10-12s each); A/B goldens
vs live: 12/13 identical (known local match_preview rankings diff); Home card at 390px, no page
overflow.

### 2026-09-24 — Match preview format leakage + query builder mobile layout — Claude

User report (phone): an ODI preview (Kingsmead, AUS v SA) showed T20 numbers; top-teams input
blanked itself; query builder cards overflowed and the column dropdown was unusable.

**Findings:** "0 ODIs since 2021" and "~13 ODIs since 2008" were *correct* (Kingsmead's last
ODI in the data is Feb 2020; 14 since 2008, one excluded by top-10). But most preview sections
were format-blind or hard-coded to men's T20:
* `/venues/{v}/stats` (Leaders): every query `format = 'T20'` literal, no format param.
* `/venues/{v}/teams/{t1}/{t2}/history` (Recent/H2H/Form): no format filter at all — this also
  leaked ODIs into **T20** previews.
* `/venues/{v}/dismissals`: legacy `deliveries` only (T20, stops 2025-11) — no ODI, no 2026 T20.
* `/visualizations/venue/{v}/wagon-wheel|pitch-map`: T20 pin + T20 phases, and the international
  filter was `LIKE '%International%'`, which matches nothing (labels are T20I/ODI) — so
  "include internationals" never added T20Is to the venue field map either.
* `/boundary-analysis`: T20 phases, format not plumbed.
* `/teams/{a}/{b}/matchups`: service supported fmt, route never passed it.

**Done:**
* All six endpoints take `format` (T20|ODI, default T20) + `gender`; per-format phases via
  format_config / `phase_case_sql`; international label via `_international_bucket`. Dismissals
  now split legacy (<2015, men's T20) + delivery_details (>=2015 and all other formats) with
  names normalised (`leg before wicket`→`lbw`).
* Frontend: Matchups, VenueDismissalAnalytics, DismissalFieldDesigner (venue), BoundaryAnalysis
  send `pinnedFormatParams`; post-toss + fantasy top picks + Foresight hidden for non-men's-T20
  (T20 scoring/models) with a note; Explore links carry `fmt=`; QueryBuilder applies `?fmt=` on
  in-app navigation; venue header says "ODIs"/"T20s" by format.
* CompetitionFilter top-teams: draft text state, commit only 1–20 (NaN was stored and echoed).
* Query builder mobile: root grid had no column template, so its implicit column sized to the
  widest child (~520px) → every card clipped at 390px and menus anchored off-screen. Now
  `minmax(0, 1fr)`; filters header wraps; columns menu capped at viewport width. Fantasy tabs
  scrollable.
* `scripts/dev/ui_sweep.mjs`: overflow detection no longer treats `overflow: hidden` ancestors as
  scrollers (body is overflow-x hidden, which masked all clipping); added `preview_odi` route.

**Verified:** Kingsmead ODI via API — leaders Miller/Amla/de Villiers, ODI-only recent results,
ODI dismissals + ODI-phase boundaries, ODI XI in matchups (Marsh/Carey/Green/Head). E2E phone run
of the ODI preview: every request carries format=ODI. A/B goldens vs live (T20 defaults): 12/13
identical, match_preview = known local-environment rankings diff. Phone sweep: no clipping
except Home's intentional carousel.

### 2026-09-24 — Phase 1: Hindsight MCP connector (query builder for Claude/ChatGPT) — Claude

**Done** (branch `phase1-mcp`; see `docs/mcp-connector.md`):
* `mcp_server/server.py`: MCP Python SDK 2.2 `MCPServer` + `Apps` extension. Tools
  `find_entities` (players/teams/venues via services/search.py + competitions incl. aliases),
  `get_query_options` (enum values from /query/deliveries/columns), `query_cricket_data`
  (filters, group_by, sort_by, chart hints; returns a markdown table for the model,
  structuredContent for the view, and a /query deep link). All read-only.
* `mcp_server/widget.html`: MCP Apps view `ui://hindsight/query-result` — self-contained
  table/bar/line/scatter (inline SVG, no CDN), host light/dark theme, size-changed reporting.
* Mounted at exactly `/mcp` (SDK route added to FastAPI's router), stateless + JSON responses
  (main.py's BaseHTTPMiddleware breaks SSE). `main.py` now uses a `lifespan` (replaces the
  deprecated `on_event("startup")`) that also runs the MCP session manager.
* Guardrails: READ ONLY transaction + `statement_timeout` per call, 500-row cap, global
  60 calls/min budget, generic user-facing errors (details logged), `mcp_call` JSON log lines.
* `services/query_builder_v2.py`: `run_deliveries_query()` keyword entry point +
  `validate_format_bounds()` / `QueryValidationError` (route maps to 422, unchanged) +
  `GROUP_BY_COLUMNS` (route + tool share it; **adds `format`** to the advertised group-by list).
* `requirements.txt`: `mcp==2.2.0`; numerical/ML stack pinned to production's pip freeze
  (pandas 2.3.3, numpy 1.26.4, scipy 1.15.3, statsmodels 0.15.0, scikit-learn 1.7.2,
  xgboost 3.2.0, joblib 1.6.0). The nightly GH Action (Python 3.11) was silently getting
  pandas 3 / sklearn 1.9 from the unbounded requirements; it now matches production.

**Verified:** JSON-RPC tests (initialize, tools/list, resources/read, tools/call x9) against a
local server on the prod DB (read-only). A/B golden check vs the live API: 11/13 identical;
`qb_columns` differs only by `+format`; `match_preview` top_ranked_players differ **identically
on unmodified main** in the same local env (macOS x86 numerics in the rankings mixed model) —
environmental, not this change. Widget rendered in a test host at 390px and 720px, dark + light.

**Decisions / surprises:** Postgres.app blocks new local binaries behind a GUI permission
prompt, so local MCP tests ran against prod with READ ONLY sessions. Rate limit is global, not
per-IP (hosts call from shared IPs).

**Deployed:** a32a7b6 → Heroku v413; `/mcp` verified in production (all tools + UI resource).
Build installed the pinned stack + mcp 2.2.0 on Python 3.10.21.

**Memory (R14) — found and fixed on deploy day:** the 512MB Basic dyno had been logging R14
"Memory quota exceeded" every ~20s since at least 08:51 UTC (before this deploy): two uvicorn
workers idle at ~230MB each, so any heavy page (IPL predictions, doppelgangers, rankings) pushed
it into swap. Now `WEB_CONCURRENCY=1` with `DB_POOL_SIZE=8 / DB_MAX_OVERFLOW=4` (v414) — same 12
DB connections, one worker. Post-change sweep of the heaviest pages + MCP suite: 0 R14, 103×200.

**Heroku warning:** Python 3.10 reaches end-of-life October 2026 and Heroku will drop it. Moving
to 3.12 re-resolves the numerical stack (pandas 3 etc. need 3.11+), which shifts rankings and may
break the joblib ML models — plan it as its own chunk with a golden A/B, not a drive-by.

**Next:** add the connector in Claude and ChatGPT and try it; OAuth before wider sharing; Primer
metrics become query-builder columns (and so connector columns).

### 2026-09-24 — Track U2 (+ first U3 pass): one dark theme, mobile bottom nav — Claude

**Done** (branch `u2-dark-theme-mobile-nav`):
* **One theme.** `src/theme/hindsightTheme.js` (palette/overrides from the former scoped
  `previewDark`, type scale/shape from designSystem) is the global MUI theme via
  `src/theme/index.js`. `previewDark.js` deleted, the `/venue` ThemeProvider removed, and every
  `isQueryRoute ? qbColors…` branch in the App.js nav dropped. CssBaseline + `src/index.css` set
  `color-scheme: dark` and the page colour on html/body (no white first paint, no light iOS
  overscroll, dark native date pickers); `index.html` theme-color + `manifest.json` dark.
* **designSystem.colors remapped to dark equivalents** (neutral 0-100 surfaces, 200-300
  hairlines, 400-950 text; primary = lime accent scale; semantic 50/100 tints, 600-900 readable
  hues). ~40 components index these directly in sx; remapping flipped them without per-site edits.
  Added the missing success/warning/error 100 and 900 keys.
* **Mobile nav.** Below md: sticky compact header (logo, page title, search) +
  `src/components/nav/MobileBottomNav.jsx` (Home · Search · Preview · Query · More; More is a
  grouped bottom sheet: Explore / Compare / Play + Wrapped, Credits). Grouping lives in
  `navItems.js` (`group`, `PRIMARY_NAV_PATHS`, `MORE_NAV_GROUPS`). Old hamburger popover removed.
  Home shows the bottom nav too and hides its own Explore button below md. Header hidden on
  /wrapped (full-screen story). Query builder's own "Hindsight / Query Builder + Explore" row
  removed (duplicate of the app header at every width).
* **Sticky offsets** in `src/theme/layout.js`: VenueSectionTabs sit under the 52px header
  (`STICKY_BELOW_HEADER`), sections use `SECTION_SCROLL_MARGIN`.
* **Charts.** `src/theme/chartTheme.js`: registered ECharts theme `hindsight` (passed in
  VenueNotes + VenueSimilarity); Recharts axes/grid/legend/tooltip restyled globally in index.css.
* **U3 literal pass:** tooltips, grey.50 fills, white gradients (VenueNotesCardShell — the Team
  header card; RecentMatchesSummaryCard), primary-fill + white text → contrastText,
  `primary.light` is now a soft tint (icon circles), Search page rebrand + SearchBar defaults to
  dark, MatchHistory loser text (was #0f172a) + `readableOnDark()` in utils/teamColors.js for
  team-coloured text, VenueSimilarity heat cells, PitchMap export background, ZoomableChart.
* **Guard:** `scripts/check_theme_literals.sh [base]` fails on light backgrounds / near-black
  text in lines added vs base (`// theme-literal-ok` to allow one).

**Verified:** `npm run build` (pre-existing warnings only); literal check clean vs main;
`scripts/dev/ui_sweep.mjs` against local dev: all 20 routes body `rgb(10,12,17)`, no overflow,
no light islands in first screens; desktop 1440 sweep of home/search/query/preview/player/
rankings consistent; More sheet opened via CDP (grouped, active item highlighted).

**Known / next (U4):** Top Innings and team phase tables overflow/overlap on phones (need a
ScrollTable); "Filters & Grouping" title wraps on phones; filter forms still take the first
screen (bottom-sheet editor); Rankings still ~33k px on mobile; ~140 older literals remain in
less-visited components (wrapped/cards, EloRacerChart, FantasyPlanner) — dark-safe but not audited.

### 2026-09-24 — Track U1 (UI bug fixes) — Claude

**Done** (branch `u1-ui-bugfixes`):
* **Nav disabled for every new visitor.** "All formats" is the default slug, and the nav keyed
  `t20Only` pages off `isDefaultFormat`, so Player/Team/Comparison/Matchups/Rankings/games/Fantasy
  were greyed out on first visit (11 of 15 items in the phone menu). New
  `FormatContext.supportsT20OnlyPages` (T20 or ALL, men's); App.js uses it for tabs and menu;
  disabled menu items now say "Men's T20 only". Those pages never read the format, so "all" was
  always safe for them.
* **Player page "Failed to fetch".** ~15 sections fetched on mount against a 6-connection pool
  (2+1 per worker); router logs showed bursts of simultaneous 30s 503s. New
  `src/components/ui/LazySection.jsx` mounts sections near the viewport (first two eager) in
  `UnifiedPlayerProfile.jsx`. Match preview already had lazy activation. Pool resize pending (Phase 0).
* **Doppelgangers broken for every post-2015 player.** batting_stats/bowling_stats use legacy
  names before the 2015 split and current names after; the target was resolved to the legacy
  name. `services/search.py`: `_merge_rows_by_canonical_name` folds rows under the current name
  via `player_aliases`, target resolved to the current name, and both doppelganger queries are
  pinned to men's T20 (`DOPPELGANGER_FORMAT_PIN`) — they were blending ODIs in.
* **2026 IPL season invisible to IPL-specific queries.** The feed labels it `IPL`; 13 queries
  filtered `competition = 'Indian Premier League'`, so IPL Predictions had no match rows (Win
  Rate/Elo/Situational/Venue all 50 for every team) and team roster/H2H/games missed 2026.
  New `competition_aliases.sql_in_list()`; `IPL_COMPETITIONS_SQL` used in
  `services/ipl_prediction.py`, `services/team_roster.py`, `services/team_h2h.py`, `routers/games.py`.
* **Match preview, venue with no matches:** Summary now renders `EmptyState` with reasons + Edit
  filters, and venue-history sections are dropped (team sections kept). Boundary analysis ignored
  `top_teams` (showed 327 balls beside "0 T20s"); now plumbed route → service → helper → prop.
  Venue "similar" 404 ("not found in qualified pool") renders a not-enough-data empty state.
  Invisible white header card (literal white gradient) and `grey.300` bar fixed.
* **"Total deliveries" under All formats showed the ODI count.** refresh script wrote the count
  to the bare key on every leg (ODI last); now `scoped_key()`. `/query/deliveries/columns` sums
  per-format counts under ALL. Nightly workflow: T20 leg no longer `--skip-metadata` (metadata
  is per-format; the T20 dropdown cache was never refreshed nightly).
* `src/components/ui/EmptyState.jsx` extended (reasons/action/icon; palette colours) —
  backward compatible with its 10 existing callers.

**Verified:** local API against hindsight_local — doppelgangers found for V Kohli / Virat Kohli /
JJ Bumrah; leaderboard OK; IPL predictions now differentiate (RCB 62.6 … MI 34.7, win-rate
8.7–91.5). `npm run build` OK (only pre-existing warnings). CDP iPhone-emulation sweep of local
dev server: empty-venue state, player lazy sections, all 15 menu items enabled.
Golden check: 5 endpoints differ (qb_columns, qb_batter_vs_pace_by_length,
qb_death_overs_venue, landing_featured_innings, qb_legacy_pre2015_window) — **identical set on
a clean checkout (changes stashed)**, so pre-existing drift, not this work; goldens need a
re-capture once someone confirms those drifts are intended.

**Decisions / surprises:** headless `chrome --screenshot` cannot go below 500px wide — it faked
right-edge clipping on every page at 390px; use CDP `Emulation.setDeviceMetricsOverride`
(mobile sweep script to be promoted to `scripts/dev/ui_sweep.mjs`). Essential-tier plan changes
move the DB and rewrite DATABASE_URL.

**Deployed + Phase 0 (same day):** merged to main (ab453ab), `git push heroku main` (v411),
Vercel `hindsight` production Ready. `pg:backups:capture` → b004 (5.15 GB → 349 MB). `heroku
addons:upgrade … heroku-postgresql:essential-1` (~20 min read-only; DATABASE_URL rewritten to a
new host). Row counts identical for matches, batting_stats, bowling_stats, players, nl_query_log,
delivery_details (4,164,765), deliveries (1,835,431); pg_trgm and guess_innings_pool present.
`DB_POOL_SIZE=4 DB_MAX_OVERFLOW=2` (v412). GH secret `DATABASE_URL` and local `.env` updated.
Post-deploy phone sweep of home/player/venue_full/iplpred on the live site: one 503 left
(`/rankings/player/V Kohli?snapshots=6`, a slow query), down from bursts of five.

**Next:** after tonight's run confirm keys `total_deliveries` + `total_deliveries:ODI:male` exist
and the nightly job succeeds on the new secret. Then U2 (global dark theme + mobile bottom nav).

### 2026-08-01 — Chunks A6, A7, A8 — Claude — match preview redesign complete

**Done** — the preview is dark-themed and format-aware end to end. T20 goldens stayed 13/13
throughout.

* **A6** — filters extracted from the `/venue` route in App.js into
  `components/preview/PreviewFilters.jsx`, restyled dark. Verbatim extraction, so T20 output
  was provably unchanged going into A7. App.js 947 → 807 lines.
* **A7** — the 4-phase split now comes from `format_config` via `phase_case_sql` instead of
  three inlined T20 literals. `fmt`/`gender` threaded through `gather_preview_context` to phase
  stats, venue stats, team form, H2H and matchups. **Format added to the preview cache key.**
* **A8** — `/venue_notes` accepts a format; the frontend sends one; `PhaseWiseStrategy` derives
  its bars from config; and the child components are dark-themed via a scoped MUI theme.

**Two gaps A7 left that only showed up by reading the ODI output**

Neither was in the chunk brief, and both would have passed a "does it deploy" check:

1. **Venue stats reported T20 numbers in an ODI preview** — "avg winning score 197" at Wankhede.
   Not contamination: `build_competition_filter_delivery_details` pins correctly but defaults to
   T20, and nothing passed a format.
2. **Then ODI venue stats were paired with T20 team form** — "India WWWLL; batting first scored
   192, 219, 233" against an ODI benchmark of 395. Five `matches` queries in the history and H2H
   path had no format predicate at all.

**And a gap A7 left overall:** the backend was format-aware but *unreachable* — the frontend sent
no format and `/venue_notes` did not accept one. Backend format-awareness is not done until a
caller can actually select it.

**On the restyle approach.** ~370 MUI surfaces across a dozen components versus ~14 hardcoded
light literals. A scoped `ThemeProvider` on the `/venue` route handles the 370; the literals were
fixed by hand. Global theming was rejected deliberately — it would restyle every page in one
untested step. White text on coloured backgrounds (W/L/NR badges, boundary chips, phase strip)
was left alone; it is already correct on dark.

**Open, not fixed:**
* An ODI phase response returned only two of four buckets at Wankhede. May be legitimate sparse
  data in the default window, may be real. **Check before trusting the ODI preview.**
* Avg winning score of 395 at Wankhede looks high even for ODIs, off a 9-match sample.
* `MULTI_FORMAT_PLAN.md` line references for A6-A8 were all stale. Verify before trusting others.


### 2026-07-27 — Chunk A1 — Claude — ODI load complete, pipeline running

**Done**
- **Full ODI load: 1,647,737 balls, 3,248 matches, 2000-01-09 to 2026-07-25.**
- Production golden baseline captured (`scripts/goldens/prod/`, 13 endpoints) while `matches`
  was still T20-only, so the match sync has a clean before-state to diff against.
- Verified the format pins hold against real post-2015 ODI data — see CURRENT STATE.

**Four failures on this load, four distinct bugs, all in ingest code**

Worth reading as a group, because they share one cause: **the ODI feed differs from the T20
feed in ways the 349-match dev slice did not contain.** The slice was too small and drawn from
too early in the file to hold any of them. Code was tested against data easier than reality.

1. **Over-cap guard aborted on any ball past the cap.** One 2005 West Indies innings runs to 51
   overs — 11 balls out of 1,647,737. Made proportional (`OVER_CAP_BREACH_LIMIT = 0.01`);
   confirmed a genuinely mislabelled file still aborts, at 56.7%.
2. **Same guard, second run.** Both attempts stopped at exactly 500,000 rows. I wrongly blamed
   the Mac sleeping; an identical stopping point should have ruled that out immediately.
3. **`load_delivery_details_full.py` — pandas re-inferred coerced integers back to float64**
   when nulls were present, so `"322.0"` was rejected for an INTEGER column 1.6M rows in. Fixed
   by building the Series with `dtype=object`.
4. **`backfill_advanced_data.py` — temp-table column types did not match the real table.**
   The bulk update does `COALESCE(dd.col, t.col)`; when a numeric column arrives as a decimal or
   uses `"-"` for a gap, pandas leaves it as object and `to_sql` creates TEXT. Postgres rejects
   the statement outright.

**On bug 4, note what fixing it column-by-column cost:** `control` was already handled, then the
run failed on the wagon trio, then on `pred_score`/`win_prob` — three round trips through a
multi-hour job. The fix now reads target types from `information_schema` and coerces to match,
which covers all nine advanced columns and any added later. Verified by round-tripping real ODI
rows through `to_sql` and running the actual `UPDATE ... COALESCE` against `delivery_details`.

**Trap for whoever picks this up:** judge that fix by whether the `COALESCE` type-checks, not by
whether the types match exactly. `text` vs `varchar` and `bigint` vs `integer` are both fine —
my first probe reported "STILL BROKEN" purely because it compared type names.

**Data note, not acted on:** the ODI feed uses `-1` as a sentinel in `pred_score` and `win_prob`
(first-innings early balls). Stored as-is, matching how T20 already behaves. Consistency with
T20 was judged more valuable than cleanliness; revisit if either column is ever surfaced in UI.

**Expected gap, not a bug: 195 ODI matches have balls but no `matches` row.**

`delivery_details` holds 3,248 distinct ODI `p_match`; `matches` got 3,053. The sync reported
`Errors: 0` because it skipped them deliberately. All 195 fail the `HAVING MIN(over) = 0` gate
on innings 1 — the feed's coverage starts partway through (over 3, 4, 8, in one case 49), and 16
have no innings 1 at all. 65,708 balls, spread 2000-2024 across every ODI competition, so it is
source incompleteness rather than a boundary artifact. The gate is right: building a match row
from partial ball-by-ball data would produce wrong totals. Leave it. If these are ever wanted,
they need a `partial_coverage` flag, not a relaxed gate.

**OPEN: the format-pin surface is far larger than chunk 0.4g assumed.**

A crude audit (`(FROM|JOIN) (delivery_details|batting_stats|bowling_stats)` vs any format
predicate) reports **46 of 53 service/router files with zero pins**. Do **not** read that as 46
bugs — it is a lead list, and most entries are safe for one of three reasons:

* **Keyed by `match_id`/`p_match`** — a single match is inherently one format. This is why both
  scorecard goldens stayed identical despite `match_scorecard.py` showing 5 unpinned reads.
* **Scoped by competition** — `team_roster.py` and all the `wrapped/*` cards filter to
  `competition = 'Indian Premier League'`, which is T20 by construction.
* **Pinned through a helper the regex cannot see** — `delivery_data_service.py` embeds
  `format_filter_sql("dd", ...)` inside `build_competition_filter_delivery_details`, so its
  reads are pinned via `{competition_filter}`.

**The real risk is cross-match aggregates that are neither competition-scoped nor match-keyed.**
All three bugs found so far were exactly that shape.

Sweep progress against that list:

| file | reads | verdict |
|---|---|---|
| `services/relative_metrics.py` | 8 | **FIXED** (v384) — see below |
| `services/resource_benchmark.py` | 3 | safe, match-keyed |
| `routers/player_line_length.py` | 7 | **FIXED** (v385) — was 68% wrong for Kohli, see below |
| `services/rolling_form.py` | 10 | **still to check** — 4 competition-scoped, 6 not |
| `services/search.py` | 10 | **still to check** — heavily competition-scoped, verify `:leagues` empty is not a no-op |
| `services/venue_similarity.py` | 9 | **still to check** |
| `services/bowling_context.py` | 3 | **still to check** |
| `services/venue_boundary_shape.py` | 2 | **still to check** |

**`relative_metrics.py` was the worst found so far**, because the contamination was in the
*comparison cohort*, not the player's own numbers. In the default last-50-matches window the
cohort held 89 ODI innings (avg 28.07 balls) beside 353 T20 innings (avg 13.67) — a ~21%
inflated baseline that depressed every T20 player's percentile. Eight aggregates pinned, plus
`_resolve_effective_start_date`, where "the last N matches" was being computed across formats
(observable: the window start moved 2026-07-14 → 2026-07-12 at the default window of 50).

**`player_line_length.py` was the most badly wrong endpoint found.** Virat Kohli's *T20* line
and length profile was built from 22,982 balls — 15,653 of them ODI, so **68% wrong format**.
Because the global baseline was equally contaminated, the error was invisible from the numbers
alone: his good-length strike rate read 98.0 against a benchmark of 91.4. Pinned, they read
123.2 against 107.4. Verified to the ball: 7,329 / 7,305 / 7,304 matches the T20-only counts.

**Two traps this file demonstrated, both worth checking for in the remaining files:**

1. **A pin inside a plain string does nothing but break the query.** Six of the seven sites were
   f-strings; the seventh was not, so it would have sent a literal `{FORMAT_PIN_SQL_BARE}` to
   Postgres and 500'd the endpoint. Always verify the placeholder is inside an f-string —
   `grep` for the constant is not enough.
2. **A contaminated metric and a contaminated baseline hide each other.** Both moved by roughly
   the same proportion here, so the *shape* of the profile looked plausible throughout. Do not
   sanity-check these by eye; compare against a format-pinned count from the database.

**Watch for this shape when checking the rest:** a filter parameter that is a no-op when empty.
`build_matches_filter_sql` with `leagues=[]` and `include_international=False` returns nothing at
all, so an endpoint can look competition-scoped while actually being unscoped for the default
call. That is why the crude audit's `comp_scope` count cannot be trusted on its own.

`services/ipl_prediction.py` (18 reads) and `services/wrapped_legacy.py` (38) are large but
IPL-scoped; check the scoping holds rather than pinning blindly.

**Method that worked, use it again:** grepping for unpinned SQL found nothing on its own — both
bugs were caught by *diffing live endpoint responses* against a captured baseline and then
tracing the moved number back to its query. Reading code missed `matchups.py` entirely.

### 2026-07-26 — Chunk A11 (partial) — Claude

**A9 introduced a bug that this fixed.** Making ELO per-format left the rankings query
partitioning by team alone, so a team's "latest" rating became whichever format it played most
recently and one table mixed T20 and ODI ratings. `services/elo.py` and `/teams/elo-rankings` are
now scoped, and the landing page sends the format and re-fetches on change. T20 now tops with
England 1716 over 112 teams; ODI with South Africa 1611 over 16.

Worth generalising from: **each chunk that makes something format-aware can leave a consumer
reading the now-ambiguous column.** After a change like A9, grep for readers of the affected
column rather than assuming the write side is the whole job.

Also unified the landing page's mobile breakpoint — it used a hand-picked `max-width:759px` while
`App.js` uses the theme's `sm`.

**`/landing/featured-innings` is now format-aware** — pinned on format, with the "standout"
strike-rate threshold taken from that format's benchmark band rather than a T20 constant of 130.

**⚠️ Caches keep being the trap.** Featured innings looked like it worked and did not: the
response cache was one global entry with no format in the key, so whichever format asked first was
served to every other. ODI was returning T20 innings at SR 207 and looking plausible. That is the
**third** instance — after `query_builder_metadata` (0.6) and the analytics response cache (0.7).
**When making anything format-aware, check its cache key before believing the result.**

**Still outstanding for A11: `/recent-matches/discover`.** I attempted it and **reverted**, so
the endpoint is untouched and working. Worth reading before the next attempt:

The format *pin* was easy and worked — ODI correctly narrowed to 3 matches against T20's 116.
What defeated it in the time available is that `'T20I'` is hardcoded as the international label
in at least four layers: three SQL `CASE` expressions and a `SELECT` literal
(`services/recent_matches.py` around lines 555, 607, 612, 717), the Python grouping key in
`_competition_stats_from_rows`, the group label in the grouping loop, and `_display_competition`
itself. Binding it as `:intl_label` fixed the labels but broke the endpoint with an empty-string
error I did not finish tracing — the first query in the chain still succeeds in isolation, so the
failure is further down, most likely a query whose params dict does not carry the new binding.

Suggested approach next time: add the binding to **one** query at a time and test after each,
rather than replacing all four literals at once. Also check the `priority` ordering expression,
which may reference the same literal.

### 2026-07-26 — Chunk A9 — Claude — per-format ELO

Done before A1 deliberately: ELO was computed chronologically over every match with ratings held
in a dict keyed by team name alone, so the moment real ODI data reached production a team's ODI
results would have moved its T20 rating. Each `(format, gender)` is now its own pass with a fresh
calculator, and all four selection points are scoped.

**Two leaks that only measurement caught.** The first run logged "T20: 0 matches missing" and yet
moved the T20 checksum — `get_matches_after_date` was still being called without a format, so the
ODI pass pulled in every format's matches. The missing-count check had the mirror-image flaw: it
counted all formats, so once one pass filled its own matches the next reported nothing to do.
Reading the code suggested it was fine; only comparing checksums before and after showed it was not.

**Verified by isolation, not absolute values:** nulling ODI ratings and recomputing leaves the T20
checksum byte-identical, and a second pass finds nothing to do. ODI ratings are era-plausible,
Australia top at 1683 in 2006.

⚠️ **Local ELO legitimately differs from production** and always will: ratings depend on the full
match history, and the local database is a 3,926-match subset of production's 11,500. My first
verification attempt compared a local recompute against a production-derived checksum and
"failed" for that reason alone. Do not treat that gap as a bug.

One golden moved — the match preview's ELO line — and was re-captured.

### 2026-07-26 — Chunks A3 and A5 — Claude

Both chosen deliberately as the Phase A work that needs no production load and no spend, so they
could be built and verified against the local ODI slice.

**A3 query builder UI.** Over inputs were capped at 19 and the innings dropdown hardcoded to two
entries, so the UI could not express an ODI query even though the backend has accepted one since
0.6. Both now come from the selected format, with the cap shown in the field label. All three
requests carry the format, including the columns lookup — its values are cached per format, so
without it an ODI query was offered the T20 competition list. That fetch re-runs on format change.

**A5 scorecard.** The phase breakdown used a hardcoded `over < 6 / over < 15` CASE with "1-6"
labels, so an ODI card split at T20 boundaries. Now from format_config: an ODI reads
Powerplay 1-10, Middle 11-40, Death 41-50. The chase note no longer subtracts from a literal 120
— it uses the format's innings length, prefers the innings' own allowance for rain-reduced games,
derives the target from the innings before the chase, and returns nothing for Tests. The
result-text wicket-margin fallback is guarded to two-innings matches.

Verified: T20 caps at over 19 with 38 competitions, ODI at 49 with 3; an overs 41-50 ODI filter
resolves to the death phase over 12,046 balls; a 2006 England v Ireland ODI renders with correct
phases and a Target 302 note. Goldens 13/13 throughout.

### 2026-07-26 — Chunk 0.8 — Claude — PHASE 0 COMPLETE

**Sunset endpoints pinned to men's T20.** `main.py`'s 23 raw-SQL queries are pinned by wrapping
the table in a filtered subquery rather than editing 23 different WHERE clauses — a subquery
cannot interact with existing filter logic, and Postgres pushes the predicate down.

**Grep was not sufficient, and only querying the endpoint revealed it.** `/players` is built with
the SQLAlchemy ORM rather than a SQL string, so the textual substitution missed it and the
endpoint still returned ODI-only players. Four ORM sites needed the filter added directly.
`/players` now returns 5,668 names instead of 6,146, and Andrew Strauss, Ed Joyce and Geraint
Jones — ODI-only in the local data — are correctly absent. **Lesson for later chunks: pinning by
pattern-matching SQL text leaves ORM queries untouched.**

**Navigation defined once.** `src/navItems.js` replaces the four hand-maintained copies in
`App.js` (tab-index map, title map, desktop Tabs, mobile Menu). Verified against the originals:
all 15 entries match on label, tab index and title.

Eleven entries carry `t20Only`. They stay reachable but are disabled in both navs when a non-T20
format is selected, because their endpoints are now T20-pinned and would otherwise render an empty
page that reads as broken rather than out of scope.

### 2026-07-26 — Chunk 0.7 — Claude — frontend foundation

**Done:** `src/theme/hindsightDark.js` is now the only definition of the dark design system;
`queryBuilderTheme.js` is a thin alias so its seven importers are untouched, `LandingPage` maps
its short names onto the shared tokens, and the tokens are published as CSS custom properties
(`--hs-*`) for stylesheets that cannot import JS. Added `src/context/FormatContext.jsx` (fed by
`GET /formats`, persisted to localStorage and `?fmt=`) and `src/components/FormatSwitcher.jsx`
in both the mobile and desktop headers.

**No visual drift, proven rather than eyeballed:** every token was compared against the previous
definitions. All 19 query-builder tokens are byte-identical. The only change anywhere is the
landing page's `hairline`, 0.06 → 0.07 alpha — the pre-existing drift between the two copies,
now reconciled.

**Notes for the next session**
- `analyticsApi.js` holds the active format at module level and `FormatProvider` pushes the
  selection into it, so anything already routed through that module becomes format-aware without
  touching the 132 inline `config.API_URL` fetches. Migrating a call site to `analyticsApi` is
  now how you make it format-aware.
- Switching format clears the analytics response cache, otherwise a switch can serve the previous
  format's numbers from cache.
- `matchScorecard.css` still contains its own hex literals. The CSS variables exist for it now,
  but the substitution has not been done — worth doing when the scorecard is next touched.
- Two stray `#0a0c11` literals remain in inline JSX styles (`search/SearchBar.jsx:237`,
  `scorecard/MatchScorecardPage.jsx:641`). Cosmetic, not duplicate palettes.
- There is no browser driver in this environment, so nothing was screenshotted. The token
  comparison above is the substitute; a human should still glance at the landing page and query
  builder before this ships.

### 2026-07-26 — Chunks 0.9 and 0.10 — Claude

**0.10 player-name canonicalisation — COMPLETE (local).** `ALIAS_MAP_CTE` and
`UNAMBIGUOUS_ALIASES` in `services/player_aliases.py`; applied to the batting and bowling
stats-mode grouping, and the six previously-bare `player_aliases` joins behind the
`non_striker`/`partnership` groupings now go through the deduplicated source.

* Kohli returns as **one** row (3,660 runs, average 46.92) where there were two.
* Grouped totals match the raw table exactly — 1,175,427 runs over 67,301 rows collapsing to
  5,456 groups — proving the join does not fan out.
* **39 ambiguous legacy names are deliberately excluded.** `scripts/report_ambiguous_aliases.py`
  classifies them: 25 are genuinely different players, including **`DJ Bravo` → Darren *and*
  Dwayne Bravo**, `MW Short` → D'Arcy and Matthew Short, `RK Singh` → Rinku and Rupesh Singh.
  Collapsing those would have merged real careers and shown it without any hint of a problem.
* Fixed an unstable sort found on the way: `ORDER BY innings_count DESC` had no tiebreaker, so
  merely adding a join reshuffled the leaderboard. Same class as the scorecard bug in 0.2.

**0.9 production backfill — COMPLETE.** Backup `b002` captured first (the only prior backup
was from 2025-05-24, 25 MB — not a usable rollback). Migration 001 applied to production as a
newly-discovered prerequisite. A 50-match batch behaved correctly (455 rows repaired), then the
full run completed over all 10,219 matches in about 2h20m at ~1.2 matches/sec (network-bound
against RDS, not CPU).

**Result on production:**

| | Before | After |
|---|---|---|
| Impossible wicket counts | 52,070 of 185,050 (28%) | **74 of 182,062 (0.04%)** |
| Average wickets per batting innings | 4.876 | **0.767** |
| Maximum | 80 | **3** |

The 74 survivors are source-data anomalies — the feed flags the same batter dismissed more than
once in one innings — not a code fault, and the same pattern seen locally. Integrity is clean:
zero orphans and zero half-written matches.

**Live endpoints confirmed fixed:** batting averages now read Pooran 38.17, de Kock 28.26,
Sikandar Raza 26.09 (was **2.61**); team phase averages read 32.44 and 20.26 (was **4.22**).

**Note for whoever picks this up:** the backfill is network-bound against RDS — roughly 1.5% CPU,
all round-trip latency — so it takes hours rather than minutes. Run it **detached** (`nohup`);
a first attempt was killed with the tool session that started it.

**What the interruption cost, and what it did not.** Corrupt rows had already dropped from
51,615 to 36,049 when it stopped, and that progress survived. An integrity sweep found **no
half-written matches** — every match has both batting and bowling stats or neither, which is what
the delete-and-rebuild-per-match design is meant to guarantee. One match (`1018875`, a CPL 2016
game with only its second innings recorded) was left with its stats deleted and not rebuilt;
recomputing it restored 4 rows and there are now zero orphans among matches that exist in the
`matches` table. Thirty other `delivery_details` matches have no stats, but they are not in the
`matches` table at all and predate this work.

The script now commits every 50 matches instead of 200, so an interruption loses less, and takes
`--match` for repairing a single game and `--resume-from` for continuing a partial run.

### 2026-07-26 — Chunk 0.6 — Claude — query builder is format-aware

**Done:** `format`/`gender` request parameters (default men's T20); over and innings bounds
validated against the format instead of fixed `le=19`; the phase grouping expression on the
delivery_details path now comes from `format_config`.

**Verified:** goldens 13/13 on defaults; an ODI query returns 149,599 balls with phase strike
rates of 70.3 (powerplay) / 75.5 (middle) / 106.8 (death) — the right shape for the format;
`over_max=45` gives 200 for ODI and 422 for T20; `innings=4` gives 200 for Tests and 422 for ODI.

**Left open:** `/columns` format scoping, see CURRENT STATE. The legacy `deliveries` grouping map
deliberately keeps its hardcoded phase literal — that table holds only men's T20 from before
2015, so the T20 split is correct there by construction.

### 2026-07-26 — Chunk 0.4d/0.4e/0.4f + 0.5 — Claude — 0.4 COMPLETE

**Done**
- **0.4d loader** — required `--format`/`--gender`, column stamping, nine new source columns in
  `COL_MAP`, and an over-vs-cap sanity check.
- **0.4e sync** — `overs` from play, normalizer wired into `competition`/`event_name`/
  `match_type`, `day_or_night` from the feed, format/gender stamped onto `matches`.
- **0.4f** — `phase_bounds()` in `sync_stats_from_dd`, fantasy gated on an implemented-ruleset
  registry.
- **0.5 (folded in)** — `table_routing()` replaces the 2015 date fork in both hero paths.

**Verified end-to-end on the local database**
- Mislabelling the ODI slice as T20 aborts (over 49 vs cap 19), exit 1.
- 149,599 ODI balls loaded; 257 ODI matches created; 4,201 batting and 2,985 bowling stat rows.
- `overs`: 184 matches at 50, rest 45-49 for shortened games, **never 20**.
- `competition`: ODI 228, ICC World Cup 15, ICC Champions Trophy 14. `match_type` international
  for all 257. `event_name` keeps the series name.
- ODI phase split 28k/77k/18k — middle-dominant, as ODI boundaries imply.
- ODI `fantasy_points` NULL; T20 untouched.
- A 2007 World Cup ODI scorecard renders (Scotland 136/10 in 34.1 overs) where date-based
  routing previously returned nothing.
- **Goldens 13/13 identical at every step**, including with two formats in both
  `delivery_details` and `matches`. That is the contamination canary — the single-table design
  and the 0.4g pins both hold.

**Proof the phase swap is a no-op for T20:** recomputing 493 batting innings with the old
hardcoded tuples and the new format-driven ones produced **zero** differences. (Comparing against
*stored* rows is not a valid test — see below.)

---

### ⚠️ 2026-07-26 — PRE-EXISTING DATA BUG FOUND — needs a backfill decision

**What is wrong.** `delivery_details.out` and `bat_out` are `VARCHAR` holding the strings
`'true'`/`'false'`, not booleans. `sync_stats_from_dd.py` tested them with plain truthiness, and
the string `'false'` is truthy in Python — so **every ball counted as a wicket**.

A second, subtler error sat on top: a wicket falling on a ball a batter faced is not necessarily
*that batter's* wicket, because the non-striker can be run out at the bowler's end. `bat_out`
distinguishes the two (3,738 striker dismissals vs 3,939 total wickets in the ODI slice).

**Two traps for anyone touching this code:**

1. **Do not switch to `p_out == p_bat`.** It looks equivalent and agrees with `bat_out` for ODIs
   (3,738) and Tests (2,802), but it is **broken in the T20 feed** — the two id columns never
   match on any of the 7,961 T20 wicket balls in the sample. Using it would credit every T20
   batter with zero dismissals. `bat_out` is the only signal that works across all three feeds.
2. **`bat_out` is not a dismissal flag on its own.** Outside wicket balls it is `'true'` on almost
   every delivery in the ODI and Test feeds (149,398 of 149,599 ODI rows). It only carries meaning
   in conjunction with `out`.

**Casing differs between the two sides of the pipeline:** the source CSVs write Python-style
`'True'`/`'False'`, the loaded table holds lowercase `'true'`/`'false'`. So a bare `== 'true'`
works against the database and silently matches nothing against a CSV — the comparison must be
case-insensitive.

**Blast radius in the stored data** (`batting_stats.wickets` can only ever be 0 or 1):

| Rows | Impossible (`wickets > 1`) | Share |
|---|---|---|
| All T20 (63,704) | 21,905 | **34.4%** |
| 2026 matches (12,176) | 11,309 | **93%** |
| 2025 matches (21,401) | 6,648 | 31% |
| 2024 matches (22,194) | 3,948 | 18% |
| 2013-14 matches (7,933) | 0 | 0% |

The clean pre-2015 rows come from the legacy `statsProcessor.py` path; the corruption is entirely
from the `delivery_details` sync, and it grows as more matches arrive through it. The maximum
stored value is **76 wickets for a single batter in a single innings**.

**Code is fixed** (`_truthy`, `_is_out`, `_batter_dismissed`), so anything synced from now on is
correct — ODI rows came out with wickets only ever 0 or 1. **The stored T20 data is still wrong.**

**Decision needed:** re-run the stats sync for affected T20 matches. It is a delete-and-recompute
of `batting_stats`/`bowling_stats` for matches from 2015 onward, which is why it wants an explicit
go-ahead and a backup rather than being folded in silently. Worth checking first which
user-visible features read `batting_stats.wickets` and phase wickets, to gauge how visible the
error currently is.

**Also noted:** recomputed `balls_faced`/`dots` differ from stored values by 1-3 on some innings.
That is a *separate*, pre-existing discrepancy between the legacy and delivery_details paths, not
caused by this work — the old-vs-new isolation test showed zero differences. Worth a look before
any backfill, since a backfill would move those numbers too.

---

### 2026-07-26 — Chunk 0.4a/0.4b — Claude — data sources, Test recon, migration 002

**Done**
- All four dataset URLs into `.env`; `make_csv_slice.py` gained `--url-env` (there is deliberately
  **no `--url` flag** — the links carry an access key and this repo is public).
- `scripts/migrations/002_delivery_details_source_columns.sql` applied locally: `tournament`,
  `season`, `daynight`, `trophy_name`, `rain`, plus Test-only `day`, `session`, `trail_by`,
  `lead_by`. `recreate_delivery_details.sql` updated to match.
- Slices built for all three formats.

**The big finding: the four CSVs do NOT share a schema.** My earlier claim that the ODI file has
"the exact same schema as t20_bbb.csv" was **wrong**. Actual differences:

| | extra columns | missing columns |
|---|---|---|
| `t20_bbb.csv` | `bowl_runs`, `bowl_wkt` | `rain`, `gmt_offset` |
| `odi_bbb.csv` | `rain`, `gmt_offset` | `bowl_runs`, `bowl_wkt` |
| `test_bbb.csv` | `trail_by`, `lead_by`, `day`, `session` | `max_balls`, `inns_runs_rem`, `inns_balls_rem`, `inns_rr`, `inns_rrr`, `rain`, `gmt_offset` |

**`test_bbb.csv` has no `max_balls` column at all.** Anything that reads it must tolerate absence,
not just a zero or NULL value. Good news: `scripts/load_delivery_details_full.py:124-125` already
keeps only mapped columns that exist, so a missing column is skipped rather than crashing.

**Test recon (front-loads chunk C0)** — from `test_slice.csv`, 85 matches, 2020-2025:
- `inns` spans **1-4** as expected: 69 matches have 4 innings, 15 have 3 (innings wins and draws),
  1 has 2.
- `over` **resets per innings**; the longest innings in the sample reached over 197. So
  `UNBOUNDED_OVER_MAX` was raised from 199 to 299 in `format_config.py` — 199 was uncomfortably
  close to real data.
- **`day` (1-5) and `session` (1-3) are real columns.** Sessions are how Tests are actually
  structured, so Phase C should revisit whether the over-based new-ball/old-ball buckets in
  `format_config.py` are the right phase model at all. Noted in a comment there.
- `winner` is `'-'` for draws (7 of 85). `target` is populated on every row, including first
  innings — do not treat "has a target" as "is a chase".
- ~1,683 balls per match on average.

**Verified, do not "fix" this:** the CSVs are **1-indexed** on `over` (ODI 1-50, Test 1-197) while
`delivery_details.over` is **0-indexed** (T20 rows run 0-19). `load_delivery_details_full.py:131-132`
already subtracts 1. Anyone comparing a CSV over number to a database one will otherwise be off by
one over, which silently shifts every phase boundary.

**Also fixed:** the URLs in `.env` had to be **quoted** — they contain `&`, so an unquoted value
breaks `source .env` (bash treats it as a background operator and truncates the URL).

**Next:** 0.4c competition normalizer, then 0.4d/0.4e loader and sync, then 0.4g (pin the
format-blind consumers) before any ODI data is loaded locally.

---

### 2026-07-26 — Chunk 0.4c/0.4g/0.4h — Claude

**Done**
- `services/competition_normalizer.py` — `normalize_competition()`, `resolve_event_name()`,
  `is_international()`, plus `unmapped_competitions()` for auditing.
- **Pinned the format-blind consumers** (0.4g): `format_filter_sql()` now scopes
  `delivery_data_service.build_competition_filter_delivery_details` (backs the match preview and
  six other services), `query_builder_v2.build_where_clause`, and all six condition lists in
  `services/visualizations.py` (via a `T20_MEN_PIN` constant — those pages are being sunset, not
  made format-aware). All default to men's T20, so nothing changes until 0.6 threads the format
  parameter through.
- **Retired `cleanup_non_t20.py`** (0.4h) — now prints why and exits 1.

**Why 0.4g could not wait for the 0.6/0.8 gating chunks**
Three separate places decided "this is domestic cricket" by *negating* a competition name
(`dd.competition != 'T20I'`), which an ODI or Test row satisfies just as well. The query
builder's `delivery_details` path was worse: with neither `leagues` nor `include_international`
set it emitted **no competition predicate at all**. Any of these would have started silently
mixing formats the moment ODI rows landed — which happens during this very chunk's verification.
The legacy `deliveries` table needs no pin; it is men's T20 pre-2015 by construction.

**Verified**
- Normalizer against all three slices: ODI (349) → `ODI` 298, `ICC Champions Trophy` 30,
  `ICC World Cup` 21; Test (85) → `ICC World Test Championship` 73, `Test` 12; no blank buckets,
  every match keeps a specific `event_name`.
- **T20 is a provable no-op**: across all 2,874 T20 matches in the slice, every normalized bucket
  equals the raw feed value verbatim, and `is_international()` agrees with the legacy substring
  rule on all 2,874. That was the requirement.
- Goldens **13/13 identical** after the pinning work.
- Landmine drill: `python cleanup_non_t20.py` exits 1 and leaves the database untouched.

**Decisions / surprises**
- `trophy_name` is the best normalization key — it collapses sponsor renames that `competition`
  splits apart: "VB Series", "Carlton & United Series", "Commonwealth Bank Series" and "Carlton
  Series" are all one tournament under the trophy "Australian Tri Series (CB Series)".
- Tests never leave `competition` empty, but the values are inconsistent per series ("Zimbabwe in
  BDESH Test" vs "Zimbabwe in Bangladesh Test"), with `WTC` for World Test Championship matches.
- `is_international` deliberately branches: ODIs and Tests are only played between countries, so
  team names settle it; T20 keeps the historical competition-substring rule so existing rows do
  not move.

**Next (the remaining half of 0.4)**
1. **0.4d loader** — `--format`/`--gender` flags on `scripts/load_delivery_details_pipeline.py`
   and `load_delivery_details_full.py`; stamp the columns; extend `COL_MAP` with the nine new
   source columns; add the single over-vs-`over_max` sanity check.
   *Note `load_delivery_details_full.py:124-125` already skips CSV columns that do not exist, and
   `:131-132` already converts 1-indexed CSV overs to 0-indexed — do not duplicate either.*
2. **0.4e sync** — in `sync_from_delivery_details.py`: derive `overs` from the highest over
   bowled (not `first_row.max_balls`, which Tests do not even have); `competition`/`event_name`/
   `match_type` from the normalizer; `day_or_night` from the new `daynight` column; stamp
   format/gender onto `matches` and the stats tables.
3. **0.4f** — `phase_bounds()` in `sync_stats_from_dd.py:95,170`; fantasy only when
   `format_config` declares a `fantasy_ruleset`.
4. **0.5 (folded in)** — swap `query_builder_v2.py:23-24` and `match_scorecard.py:17` to
   `table_routing()`. Required: the ODI slice is 100% pre-2015, so without this the loaded data
   returns nothing from either hero feature.
5. **Then load the ODI slice and re-run the goldens** — they must still be 13/13. That is the
   contamination canary and the first real test of the single-table design.

### 2026-07-25 — ODI data recon (unplanned, gates chunk 0.4) — Claude

Pulled a real ODI slice to de-risk 0.4 and found two things that change the plan.

**1. `max_balls` is NOT a reliable format signal — this breaks the planned approach.**
The plan (and `sync_from_delivery_details.py:172`) treats `max_balls` as the format signal via
`overs = (max_balls or 120) // 6`. In the slice:

- **111 of 349 matches (32%)** have `max_balls = 0` on their first row.
- `max_balls` **varies within a single match** in 115 of 349 matches, so reading it from
  `first_row` is arbitrary.
- Those same matches clearly *are* ODIs: their highest over is 45-50.

Because `0 or 120` evaluates to `120` in Python, the current code would assign **`overs = 20` to a
third of all ODI matches** — silently mislabelling them as T20-shaped. Legitimate rain-reduced
games also appear (`max_balls` of 282, 240 → 47, 40 overs), so a strict equality check against the
format's `balls_per_innings` would abort constantly.

*Revised approach for 0.4:* the explicit `--format` flag is authoritative for what gets stamped
into the `format` column. Derive `matches.overs` from the **maximum over actually observed in the
match** (or the max of `max_balls` across the match, ignoring zeros), not from `first_row`. Use
`max_balls` only as a soft sanity check — warn if the observed innings length *exceeds* the
format's `balls_per_innings`, rather than requiring equality.

**2. `competition` is empty far more often than expected — but `tournament` always covers it.**
- **197 of 349 matches (56%)** have an empty `competition` (86,604 of 149,599 rows).
- In **every single one**, `tournament` is populated ("Australia in South Africa ODI Series",
  "ICC World Cup", …).

`matches.competition` is `NOT NULL`, so the `tournament` fallback is **mandatory, not optional** —
without it more than half the ODI load fails to insert. Plan risk #4 was rated minor; it is not.

**Other observations**
- `inns` only ever takes values 1 and 2 in this window — no super overs to handle yet.
- The file is chronological and starts earlier than assumed: **2000**, not 2005. Combined with
  chunk 0.3's `table_routing`, those pre-2015 ODIs correctly route to `delivery_details`.
- The ODI CSV column is `date`; the `delivery_details` table has both `date` (NULL) and
  `match_date` (populated). Don't assume the CSV and table column names line up.
- `winner` can be `'-'` (no result), and `target` is empty even on second-innings rows for some
  matches — the sync's result handling needs to tolerate both.

**Tooling added:** `scripts/dev/make_csv_slice.py` streams only the leading bytes of the Dropbox
folder's zip and extracts whole matches, so nobody has to download 11 GB to test the loader.

### 2026-07-25 — Chunk 0.3 — Claude — COMPLETE

**Done**
- `format_config.py` — the single source of truth. Four specs: men's T20, women's T20, men's ODI,
  Tests. Each carries innings count, balls per innings, chase innings, over cap, a 3-phase and a
  4-phase model, fantasy ruleset key, and SR/economy benchmark bands.
- `services/analytics_common.py` — added `phase_bounds()`, `phase_case_sql()`, `table_routing()`
  and `format_filter_sql()`.
- `routers/formats.py` — `GET /formats`, wired into `main.py`.

**Verified**
- `phase_case_sql()` reproduces **both** existing inline literals character-for-character
  (`d.over` and `dd.over` variants from `services/query_builder_v2.py:475,2990`). This is the
  guarantee that migrating a T20 call site in chunk 0.6 changes nothing.
- T20 `display_overs` come out as `1-6 / 7-15 / 16-20`, matching the hand-written `PHASE_META`
  labels in `services/match_scorecard.py:19-23` — independent confirmation the bounds are right.
- `table_routing('ODI','male', 2005→2010)` → `delivery_details` only, which is the whole point:
  the old date-only fork would have sent those to the legacy table, which has never held ODIs.
- `/formats` reports `available: false` for the three unloaded formats and `3926` matches for
  men's T20.
- Goldens: **PASS 13/13**.

**Decisions / surprises**
- Phase *keys* are deliberately reused across formats (`powerplay`/`middle`/`death`, with Tests
  substituting `new_ball` for the first). That is what lets the existing `pp_*`/`middle_*`/`death_*`
  stat columns serve every format unchanged — decision D3. Only labels and over ranges vary.
- Tests declare `over_max = None`; the API cap comes from `UNBOUNDED_OVER_MAX = 199` via
  `effective_over_max()`, so an unbounded filter can't reach the query layer.
- `get_format()` raises on an unknown combination rather than falling back to T20 — a silent
  fallback would produce plausible-but-wrong numbers, which is the worst failure mode here.
- Format availability in `/formats` is **data-driven** (`COUNT(*) > 0` on `matches`), so no
  feature flag is needed to reveal a format — loading its data is what enables it. The count is
  cached for the process lifetime; call `reset_coverage_cache()` after a load.
- `.gitignore` also ignores `*.sql` wholesale, which silently excluded both the new migration and
  `scripts/recreate_delivery_details.sql` (the file the plan calls authoritative — it was never
  tracked). Added negations for `scripts/migrations/` and that file.

**Next**
- Chunk 0.4: pipeline format-awareness — `--format`/`--gender` flags on the loader, column
  stamping, `max_balls` cross-check, retire `cleanup_non_t20.py`, per-format phase bounds in
  `sync_stats_from_dd.py`, and fantasy gating on `fantasy_ruleset`.

### 2026-07-25 — Chunk 0.2 — Claude — COMPLETE (local only)

**Done**
- `scripts/migrations/001_multi_format_columns.sql`: adds `format`/`gender` to `matches`,
  `delivery_details`, `batting_stats`, `bowling_stats`, and `gender` to `players`; CHECK
  constraints on the allowed values; swaps `players` `UNIQUE(name)` → `UNIQUE(name, gender)`;
  adds a partial `idx_dd_format_gender` and `idx_matches_format_gender`. Idempotent.
- `models.py`: the four models above plus `Player` updated to match, with `UniqueConstraint`
  in `Player.__table_args__`.
- `scripts/recreate_delivery_details.sql` (the authoritative DDL) updated to include the new
  columns, checks and index, so a rebuild-from-scratch matches a migrated database.
- **Bug fix:** `services/match_scorecard.py` — `_bat_vs_bowler_sql` and `_bowl_vs_batter_sql`
  ordered by `balls DESC` with no tiebreaker. Added `bowler_name` / `batter_name` as the final
  sort key.

**Verified**
- Migration ran in **1.5 s** on the 770k-row local `delivery_details` — confirms the PG11+
  fast-default path, so production should be near-instant too.
- `SELECT format, gender, count(*)` → exactly one `(T20, male)` bucket per table, equal to the
  pre-migration totals (`delivery_details` 770,040 · `matches` 3,926 · `players` 6,887).
- Re-running the migration is clean (NOTICEs only).
- `models.py` imports and the ORM reflects all new columns.
- Goldens: **PASS, 13/13**, stable across repeated runs.

**Decisions / surprises**
- The golden check initially failed on `scorecard_legacy_pre2015` with 110 differences — which
  turned out to be **pure row reordering, not a data change**: an order-insensitive comparison of
  the whole payload was equal, and the re-captured golden is byte-identical in size (51,696) to
  the original. Root cause: the new `idx_matches_format_gender` changed the query plan, and the
  vs-bowler breakdown's `ORDER BY ... balls DESC` had no tiebreaker, so equally-faced bowlers came
  back in a different order. Fixed at source rather than papered over in the harness (an unstable
  sort means the scorecard could render rows differently between deploys on identical data).
  Goldens were then re-captured.
- Worth knowing for later chunks: **adding an index can flip golden diffs without any data
  changing.** If a check fails, compare order-insensitively before assuming a regression.

**Next**
- Chunk 0.3: `format_config.py` (phase splits, innings counts, balls per innings, benchmark bands),
  `GET /formats`, and `phase_case_sql()` / `phase_bounds()` / `table_routing()` in
  `services/analytics_common.py`. No call sites migrated in that chunk.

### 2026-07-25 — Chunk 0.1 — Claude — COMPLETE

**Done**
- Created branch `multi-format`.
- `scripts/dev/setup_local_db.sh` — builds `hindsight_local` from a **subset** of production.
- `scripts/dev/run_local_api.sh` — runs the API against the local DB, and refuses to start if
  `DATABASE_URL` looks like production.
- `scripts/regression_snapshot.py` — golden-response harness (`discover` / `capture` / `check`).
- `MULTI_FORMAT_PLAN.md` (status tracker + per-chunk briefs), this log, and `CLAUDE.md` pointing
  future sessions at both.
- `.gitignore` had a blanket `*.json` rule that would have silently excluded the goldens; added
  negations for `scripts/goldens/`.

**Verified**
- Local DB built: 3,926 matches · 770,040 `delivery_details` · 118,177 `deliveries` ·
  63,704 `batting_stats` · 46,551 `bowling_stats` · 6,887 players. Total **644 MB**.
- API starts against the local DB and serves all three hero features.
- `regression_snapshot.py discover` → 13 endpoints; `capture` → all 13 returned HTTP 200;
  `check` → **PASS, all 13 identical** (harness proven non-flaky).

**Environment findings (important for whoever picks this up)**
- Prod Postgres is **16.13**; the machine's Postgres.app server is **14.18**. `pg_dump` 14 refuses
  to dump a PG16 server. Fix: **pgAdmin 4 ships PG16.1 client binaries** at
  `/Applications/pgAdmin 4.app/Contents/SharedSupport/` — the setup script uses those by default
  (`PG16_BIN` env var overrides). No conda/Homebrew install needed. A plain-SQL schema dump from
  PG16 restores into the PG14 local server without complaint, so the local server stays on 14.
- **Disk is the binding constraint**: only ~19 GB free (volume at 90%). A full 6.3 GB prod restore
  plus later ODI test data would be uncomfortably tight, so the local DB is a **subset**:
  - all small tables in full (`players`, `player_aliases`, `query_builder_metadata`)
  - `matches` + `batting_stats` + `bowling_stats` for the subset window
  - `delivery_details` from **2024-01-01** (~769k rows) — the modern code path
  - `deliveries` from **2013–2014** (~118k rows) — keeps the legacy pre-2015 path testable,
    which chunk 0.5 (table routing) specifically needs
  - Expected local size ≈ 1.4 GB.
- `database.py` calls `load_dotenv()` with default `override=False`, so an **exported
  `DATABASE_URL` wins over `.env`**. That is how we point the API at the local DB without ever
  editing `.env` (which holds the production URL).

**Decisions / surprises**
- **`delivery_details.date` is 100% NULL in production** (all 2.33M rows); `match_date` (varchar,
  ISO `YYYY-MM-DD`) is the populated column. This silently produced a 0-row copy on the first run
  and will bite anything that filters `delivery_details` by date. Compare on `match_date`.
- `delivery_details` has **no** foreign key to `matches`, so it is sliced directly rather than
  through a join.
- The live `delivery_details` table has both `match_id` and `p_match` (both varchar). As the plan
  says, `models.py:308-396` is stale — `scripts/recreate_delivery_details.sql` is authoritative.
- `/query/deliveries/columns` reports `total_deliveries: 2326879` — the **production** count. It is
  served from the copied `query_builder_metadata` cache table, not counted live, so local responses
  quote prod totals. Harmless and stable, but don't be confused by it.
- Heroku plan upgrade deferred (see CURRENT STATE) rather than done up front as chunk 0.1
  originally implied — it costs money from the moment it runs and buys nothing until A1.
- Running the copy pipeline as a *backgrounded* shell task hung indefinitely on the first table;
  the identical command in the foreground finished in seconds. Run `setup_local_db.sh` in the
  foreground (the full build takes ~6 minutes, almost all of it `delivery_details`).

**Next**
- Chunk 0.2: write `scripts/migrations/001_multi_format_columns.sql`, apply to `hindsight_local`
  only, update `models.py` + `scripts/recreate_delivery_details.sql`, re-run the golden `check`.

---

## How to update this log

1. **Read the CURRENT STATE block first.** It is the single source of truth for what has been
   applied locally vs. on production.
2. **Append a new entry at the top of the log section** when you complete a chunk *or* when a
   session ends mid-chunk. Never leave work undescribed — the next session may be a different tool.
3. **Update CURRENT STATE in the same edit.**
4. **Record every schema change** with its migration filename and whether it has run locally and/or
   on prod. Migration drift between the two is the highest-risk failure mode in this project.
5. **Note deviations from the plan explicitly** under "Decisions / surprises" rather than silently
   changing course.

Entry template:

```markdown
### YYYY-MM-DD — Chunk X.Y — <Claude|Codex>

**Done:** what changed, which files
**Verified:** commands run and their results
**Decisions / surprises:** anything that contradicts or extends the plan
**Next:** the exact next step for whoever picks this up
```

### 2026-12-30: The match preview from first principles (Claude Code): LIVE 30 Dec (#405)

One scrolling page replaces both the tap-through story and the older detailed page, for T20s, ODIs and Tests. The question it
answers: from what these sides and this ground have done before, what can I expect? Prototyped, then reviewed by the UI/UX and
cricket advisors before and after the build. Usage behind it: 66 of 121 visitor sessions saw one card of the story.

- **`GET /preview-page`** (`services/preview_page.py`, cached and built in the background like the venue page). Its docstring has the
  rules: when a ground is widened to its country or competition, how old seasons' scores are moved, and when a side is called
  stronger. Checked since 2015: the higher-rated IPL side won 380 of 764, ODI sides 150+ ahead won 73-80%, less 54-59%.
- **The page:** `pages/PreviewPage.jsx`, `look/previewCards.js`, `look/previewDraw.js`. At most 7 pictures. Filters: competition or
  all matches here, day or night where the ground has both, years, format. `/venue` with no match asks which one.
- **Old links keep working:** short codes, `fmt`, `dayNight`, and `#card` (the map is `MOVED` in previewCards.js).
- **Kept:** the story of cards (`services/preview_cards`, `/match-preview/.../cards`): Instagram posts, saved graphics and /g use it.
- **A Test, day by day** (the owner's main ask): one picture with a button a day, opening on the day being played or next: runs,
  wickets, pace or spin's share, and how many Tests ended on it. It leads the page once the Test is within a day of starting;
  before that it comes second. After stumps, "how Tests ended from about here" goes above it. The page itself is cached; which
  day it is comes from the fixture.
- **Gone from the site:** the classic page (VenueNotes, post-toss XI set-up, story viewer; 24 files nothing else used) and
  approved storylines on the preview.
- **App shell:** every page used to load the full lists of grounds and sides for the old form. It no longer does.
- `scripts/warm_previews.py` builds each fixture's page after the nightly load.
- Data note: our overs count from 0. A powerplay is `over < 6`.

### 2026-12-30: Test previews: last night's position, and dots for few Tests (Claude Code): LIVE 30 Dec

- **During play** the preview opens with how Tests ended from about last night's position (before, only after stumps). The close comes
  from ESPN's match notes ("End Of Day: Australia - 233/4"), `test_days.last_close`; kept in memory, nothing stored. If a line is
  missing it shows nothing. Checked on the MCG Test: 87 ahead with 6 left, 1 won, 7 drew, 3 lost of 11; it was drawn.
- **A day with fewer than 15 Tests** shows each one as a dot over a faint middle half.

### 2026-12-30: The player page in the new look (Claude Code) (LIVE)

How good is this player, and what makes them good or beatable? The content of the Nov page, redrawn, behind one opening picture:
the player among the 150 with most balls. Prototyped, then reviewed by both advisors before and after the build.

- **`GET /player-page`** (`services/player_page.py`), on the Compare page's figures and pool, so ranks agree. The rules are in its
  docstring. Cached, built in the background, baselines warmed by `scripts/warm_matchups.py`, match-day players by `warm_verdict.py`.
- **What it corrects:** the old page led with a player's best ranks whatever the whole said (Hardik Pandya: "Top 20% strike rate",
  while 142nd of 150 for wins added), and coloured the pitch and areas against the player's own average.
- **Every "usual" is the pool's.** One colour rule, `kit.shade`, now also in Matchups: size of the gap times how sure it is. The
  owner wants every area and square coloured; pale means small or unsure.
- **The line under the name** ("India, opener"): side, then usual batting position or bowling style in the years shown (`who`).
- **Headline** is written once on the server and used by the page and its link preview.
- **Too few balls:** more games, then more years, and the page says so. T20 ranks need as many balls as the pool.
- **Where the batter was caught** is on the scoring picture (all, off pace, off spin).
- **Old links keep working:** `tab=bowling`, `fmt=`, dates, and `#card` (`MOVED` in playerCards.js).
- **Gone from the page:** the filters inside single cards (phase, one bowling type), the runs-v-par line of the start card, ranks
  for dots. Matchups and the query builder still answer those. `/player/{name}/summary` and `/cards` stay: the link preview,
  Instagram posts and card graphics use them.

### 2026-12-30: T20 and ODI scorecards in the new look (Claude Code) (LIVE)

How did it go, and who did most? Then the scorecard, open on the page. The Test page's sibling, reviewed by both advisors.

- **`GET /matches/{id}/page`** answers for any match: `kind: "test"` (`test_match_page.py`) or `"match"` (`services/match_page.py`).
  `MatchPage.jsx` draws a Test itself or opens `OneDayPage.jsx`; pictures in `look/matchCards.js`. An over or a player opens
  over the page (`?over=2-3`, `?player=`). Old `?screen=batting&innings=2` links land on the right card.
- **One set of rules for result lines:** `services/match_words.py`, used by the page, `/scorecard` (shared links, card images) and the
  scorecards list. The target and length come from the chase's last ball. It fixes about 1,000 targets, 300 margins and 300 "balls to
  spare"; all 8,324 stored margins agree. When rain stops a chase the feed's last target is the par, so the margin is in runs.
- **Two older faults, also on the live page:** a name with two aliases (DJ Bravo) counted its balls twice in up to 170 T20s before 2015
  (`ONE_ALIAS`); a winner whose name differs from the balls' is read from the scores, and "Result unclear" where the two disagree.
- **T20s (2015 on):** win chance by ball, swings named; players ranked by win chance added (the top one won the award in 52% of
  5,545 matches), Impact beside it. **ODIs, the Hundred, older T20s:** both scores at the same ball, players by `above_match`.
  The feed's ODI win chance isn't used: 94% of balls have none, and its even chases were won 65% of the time.
- **The recap** (home page, shared links, card images) no longer says a phase "decided it": only the winners' own, where both batted.
- **Gone:** `src/components/scorecard/`, with the written recap, top performers and the image buttons for the recap and win chance
  (every picture shares itself now). `/recap` and `/scorecard` stay.
- **Test page:** full names and 11px text in the batting and bowling rows.

### 2026-12-31: The query builder in the new look (Claude Code) (LIVE)

Ask about any ball and get an answer you can trust. The logic, the API and old links stay; the page, the pictures and the claims are new.
Both advisors reviewed it before the prototype and after.

- **The usual** (`services/usual.py`, `GET /query/deliveries?...&usual=true`): what the others do under the same filters. For a player, the
  150 with most balls in the same format, competitions and dates, year for year; for a side or a ground, the others in the same
  competitions and years (full members against full members). None where the filter is the result itself. It arrives after the answer;
  `scripts/warm_matchups.py` keeps the common pools ready.
- **Pictures** (`look/queryCards.js`, `look/queryDraw.js`): one thing as lanes against the usual, two players side by side, years, a split,
  a grid for two splits, a pitch map, areas, a ranking, catches; three splits or more are the table (`query2/QueryTable.jsx`: sort, columns,
  download). What may be claimed is in queryCards' docstring.
- **Rankings against one named player have a minimum** (30 balls, or 12), and Impact's minimums count only balls with Impact (`query_rank.py`).
- **Questions as asked** (`nl2query._apply_exact`, `unanswerable`): World Cups, "outside Wankhede", "excluding powerplay", two sides, "min 15
  innings" are applied; ball speeds, googlies, finals and "who will win" are said not to be there. Every applied filter now has a chip.
- **A T20 link always opens in T20s.** The site remembers a visitor's last format and T20 links didn't name theirs, so one opened by someone
  last on ODIs gave ODI figures (`linkSlug`). Links now always carry `fmt`.
- **Filters:** a row each in one searchable list, by name or by value ("yorker" finds Length).
- **Gone:** the six tiles, the dozen split buttons, "Make a graphic" on the page (`/graphics` stays), and the code only they used
  (QueryResults, GraphicMaker, ChartPanel, PitchMap, NLInterpretation, RoleCards). Pitch maps' small labels are 11px everywhere.

### 2026-12-31: Shared pictures without the big headline (Claude Code) (LIVE)
Owner's request: the summary headline took a quarter of every shared picture and repeated its first rows. Now (`look/ShareSheet.jsx`) the
definition is the heading, a card's `what` (or its title) is one small second line where it adds something, and `pic` is a closer-set drawing
for the picture only (rankings, team table, who did most, par). Cautions and ranks the headlines carried moved to that second line.
- **A shared answer is headed by the query in words** (`qbWords.definition`), never by the question as typed: filters may have changed since,
  and a typed opinion would become our headline. "Best" isn't said: WPA over all T20s ignores the strength of the opposition.
- An open share picture picks up the "usual" figures when they arrive; "thin line: luck" shows only where the line is drawn.

### 2026-12-31: The home page and the site's two bars in the new look (Claude Code) (LIVE)
Four parts: the ask box, the day's picture, the next matches, the recent games. Both advisors reviewed it before the prototype and twice after.
- **One call** (`GET /home-page`, `services/home_page.py`; its docstring has the rules): a comeback or one player's win from the last three days
  leads for one day (`app_meta.home_led` remembers), unless a much bigger match is still to start today; else the biggest match still to start on the next day that has one; else the biggest recent
  game. Never a player's numbers without a match behind them: the owner couldn't tell why that player was there.
- **Rows:** a ground's usual first innings, never who will win; "well ahead" only between full members 150+ rating points apart. Recent games name
  the winners' best by win chance added. The five biggest of the week, newest first. A rain-cut chase shows its target and no line or bars. A match being played shows no score. Results we don't hold yet are plain lines at the end.
- `scripts/warm_pages.py` builds the home page and its previews first after the nightly load. A preview not built yet: `building`, and the page asks again.
- **The bars** (`nav/SiteBar.jsx`) replace the header, the bottom bar and the Explore drawer on every page. They take the page's look; the light or dark
  switch is there and gone from each page (`useLook` is one shared store). Search and More open over the page. Pages still dark only
  (`BOTH_LOOKS` lists the others) keep dark bars, their name in the bar and no switch: add a page to that list, and to the pattern in
  `public/index.html`, when it gets both looks.
- A player's share over 100% of one swing is no longer printed on scorecards ("+105%" reads as a mistake); the name stays.
- **Gone:** LandingPage, the innings carousel, the lookup questions, the day's-post slot, the ratings card. `/recent-matches/big` and
  `/landing/featured-innings` stay up but the site no longer calls them.

### 2027-01-01: Compare: a batter then and now, or two, and what is behind every row (Claude Code) (LIVE, #414)
The owner wanted to set a player against himself ("is Smith really in decline?"), then to tap any row for what is behind it, turn by turn. Prototype, two advisors' reviews, then this.
- **`/compare` for batting** is now `look/TwoSides.jsx` over `GET /sides-page`: the same name twice is then and now (`split`, the first year of "now"; `from`), two names are two batters
  (`since`). Five cards: year by year, overall, balls faced (type, length, line, shot, given more), scoring areas, how out. Two batters keep Impact, the same bowlers and how often they score
  big from `GET /compare-page`, which still draws all of bowling. Linked from the player page's years card.
- **Behind a row** (`look/Trail.jsx`, `GET /sides-behind`): "Pace › Good length › Drive", three cuts deep and one more for a bowler, a length and a line, with a switch for the part of the
  innings. `row` and `part` in the address, so back undoes a step and a link opens there.
- **One row for everything** (`look/rows.js`): how often (bar, the field's tick) and how well (dot, one signed figure: runs per 100 balls against the field). In Tests an out counts as 30 runs; in
  T20s and ODIs outs are left out of the figure and said in words when luck can't explain them. The pale band is where luck alone would put an ordinary batter. Nothing with 6 balls is hidden.
- **The field** is the year's 150 busiest batters who bat the same way round, without the player himself: results matched on year, country (Tests), part of the innings and pace or spin; shares
  on year, country and type of bowler. A T20's competition is *not* matched on: trying it moved Ishan Kishan's 2026 against pace from +30 to +22.
- **"Changed" / "clearly different"**: 2.8 times luck for rows the page has, 3.3 for what is only found by going further in, with 25 outs (Tests) or 400 balls on both sides. By the player's own spread;
  the band uses the field's.
- **Traps found on the way:** the feed redrew wide/outside off in 2018 (kept as one line); a push and a block weren't told apart before 2018 (one shot outside T20s); T20 false shots went from 12% to 27%
  of balls as marking changed (not used); raw wagon zones are places on the ground (flip for left-handers).
- **New tables** `field_cells`, `field_pool`, `field_outs` (migration 053, about 100 MB), filled by `scripts/build_field_cells.py` (`--all` once, then this year and last nightly).
  **Order of release:** migration, `--all`, server, site. Without the tables `/sides-page` fails.
- Checked against the reviewed prototype: 5,892 figures in ten comparisons and three formats, none different in balls, runs or outs.
- Not done: bowlers then and now; matchups that widen; ways out don't open.
- **Same day, after the first look at Smith year by year (LIVE):** "Before starts in" did nothing for one batter (the year was dropped on the server); fixed. False shots are back, one line in the
  table behind a row, Tests and ODIs only, against the field playing the same shots in the same year (`Sides.misses`; migration 054 adds `f` and `n` to `field_cells`, then `--all`). They carry the
  finding averages miss: his results against pace fell around 2020, his control (13% to 20%, others 18% and 19%) only from 2024.

### 2027-01-02: Compare: periods that start on any day, two or three of them, and where a batter changed (Claude Code) (LIVE)
Ishan Kishan's T20 career has three spells that calendar years blur (to May 2025, to April 2026, since), so a then-and-now link couldn't show them.
- **Address:** `split` is now one or two years or days (`2020`, `2020,2024`, `2025-05-23,2026-04-29`), `from` a year or a day. Every old link means what it did. `/sides-behind` takes days as `years=from:to,…`.
- **Server** (`services/sides_page.py`, s7): a batter's balls are counted apart by day (`cuts_of`, `faced`); the field stays by year, so `field_cells` is unchanged and there is no migration. `Sides` takes any number of sides.
- **`breaks`:** the best one cut of his matches (runs against the field's; an out is 30 runs in Tests), then one more in either half, or the best two at once where no single cut stands out; kept only if shuffled
  matches cut as cleanly under 1 time in 100, with 12 matches either side. Offered as "Where it changed". Of the 40 busiest batters, 11 have one in T20s and 4 in Tests. The day is a best guess: Ishan's first is May 2025
  over every T20 and January 2026 against strong sides only.
- **Page:** `By match` (each period's own figure as a step over a rolling line), a picker with years or a date, three colours, a third ground under the two. Ball counts go under the words when there is no room beside them
  (they used to be dropped).
- **Checked:** old code against new on the same data, 34,455 figures in seven comparisons, none different. Tests: 13 new on the server, 3 on the site; the 5 that fail fail without this too.
