# /auction: IPL 2027 auction page, v1 plan

Owner-approved scope (3 Dec 2026). Auction is on **16 Dec**. Hand each chunk to an agent in order; A0–A5 are v1,
A6 is v1.1. Tick the tracker when a chunk lands.

| Chunk | What | Status |
|---|---|---|
| A0 | Build script + nightly-cached data (round 2) | [x] 3 Dec |
| A1 | Endpoint + caching | [x] 3 Dec |
| A2 | Page shell, list spine, URL state | [x] 3 Dec |
| A3 | Search + filter chips | [x] 3 Dec |
| A3b | Ranked-by-Impact view | [x] 3 Dec |
| A4 | Player bottom sheet | [x] 3 Dec |
| A5 | Entry banners, link previews, review gate, PR | [x] 3 Dec |
| A6 | Purse board (v1.1) | [ ] |


## Owner decisions, round 2 (3 Dec 2026) — these override anything below

1. **Daily refresh, no redeploys.** Don't pin the JSON. `services/auction_page.build(db)` builds it from the DB; `GET /auction/data`
   serves it from `services/query_cache.py` keyed by `data_version` (the nightly load bumps it), with a one-build-at-a-time lock
   (cold builds must never stack up on the 2 web workers; a waiting request gets the previous version or a quick 503). A final step
   in `.github/workflows/refresh-delivery-details.yml` warms it (`python scripts/build_auction_page.py --warm`). Overseas players
   refresh the same way whenever they play in any league we load. Only the list CSV lives in the repo.
2. **Row stat line depends on the player:** uncapped → SMAT 2026 first (fallback: T20s since 2024); capped/overseas → T20s since 2024
   first. If an overseas player has no T20s since 2024, widen to since 2022 and say so in the scope label.
3. **IPL 2026 side: filter only.** Not shown in rows or the sheet.
4. **New view: "Ranked by Impact"** (chunk A3b). A toggle above the list: `Auction order | Ranked by Impact`. Impact = bat + ball
   combined (same method as the SMAT round-ups), scope switch `T20s since 2024` (default, includes SMAT 2026) | `SMAT 2026`.
   Minimum sample (e.g. 120 balls faced + bowled) to be ranked; the rest sit below a divider, unranked. Rows keep set + base price;
   tap → the same sheet. Descriptive copy only ("what they've done"); a one-line note that Impact barely repeats year to year.
   Filters apply to both views. URL: `view=impact&scope=smat26`.
5. **Base-price buckets** ₹30 L / ₹40–75 L / ₹1–1.5 cr / ₹2 cr. **Banners** come down 17 Dec (IST).

## Decisions (opinionated)

- **One precomputed file, no per-player calls.** Prod has 2 web workers; the page makes exactly one fetch. The
  precedent is the 19-0 game: `scripts/build_season_draft.py` → `services/pinned/season_draft_IPL.json`, served by
  `routers/pages.py::season_draft_data` (gzip + `lru_cache` keyed on mtime). Copy that pattern.
- **Refresh = re-run the script + backend deploy.** SMAT 2026 Super Eights/knockouts change numbers until about the
  auction; run it after each match day (sequential, read-only against prod, `unset DATABASE_URL` first and guard
  against localhost, as in the prod-URL memory). No migration, no new table.
- **No team-colour chip on rows.** Everyone in the list is unsigned, so the current-side chip is blank for all 282.
  The IPL 2026 side appears only as plain text ("IPL 2026: MI") and as a filter. Never "ex-".
- **Auction history goes into the JSON** (120 players have past lots), so the sheet does not call
  `/player/{name}/auctions`. `AuctionCard` takes an optional `lots` prop; with it, it skips its fetch.
- **No new dependency for search.** About 30 lines of normalise + token-prefix + one-edit fuzz over 282 rows.
- **`set=` filters; the rail jumps.** `?set=UFA1` is a shareable "this set only" view; tapping the rail scrolls to
  `#UFA1` without touching filters.

## A0: Build script

**Goal:** `scripts/build_auction_page.py` turns `data/auction_raw/ipl/2027/{auction_list,purses}.csv` plus the DB into
`services/pinned/auction_2027.json`, and writes `src/utils/auctionDataVersion.js` (hash, like `draftDataVersion.js`).

**Files:** new `scripts/build_auction_page.py`, new `services/auction_page.py` (pure helpers, testable),
`services/auctions.py` (reuse `TEAMS`, `history` shape), `tests/test_auction_page.py`.

**Queries** (all batched over the 217 pids, run one after another, through `run_deliveries_query` as
`services/squad_grade.squad_players` does; never one query per player):
1. SMAT 2026: `fmt=T20, leagues=['SMAT'], include_international=False`, season window, `group_by=[batter]` and
   `[bowler]` (plus batting/bowling team for the state). ~2 queries.
2. T20s since 1 Jan 2024 by competition: `leagues=[]`, `include_international=False` (= all men's T20 incl. T20Is;
   see the query-scope memory), `group_by=[batter, competition]` and `[bowler, competition]`. ~2 queries.
3. Pace dot trait: bowlers, same window, `bowl_kind=pace`, `group_by=[bowler]`. 1 query.
4. Auction lots: one SQL on `auction_lots` for all pids.

**State sides:** `ASSOC` map in `services/auction_page.py` (31 codes in the CSV: ACA→Andhra, KCA→Kerala,
KSCA→Karnataka, DDCA→Delhi, PCA→Punjab, …). Normalise the DB side names with `{"Keralam": "Kerala"}` so the two count
as one side. The script **fails loudly** if a code maps to a side with zero SMAT 2026 balls, so a typo can't pass
silently. "Playing SMAT 2026" = at least one SMAT 2026 appearance in the deliveries, not the assoc code.

**Stats per role** (`role` from the CSV; the second discipline is shown too once it clears the threshold):

| Role | Primary line | Secondary |
|---|---|---|
| BATTER, WICKETKEEPER | inns, runs, balls, SR, avg, boundary %, dot % | bowling if ≥60 balls |
| BOWLER | balls, wkts, econ, dot %, balls per wicket (only when wkts ≥ 8) | batting if ≥60 balls |
| ALL-ROUNDER | both, whichever has more balls first | — |

**Thresholds:** `MIN_BALLS = 60` for any rate (SR, avg, econ, dot %). Below it the line shows counts only
("3 inns · 41 balls"), flagged `small: true`. Averages and balls-per-wicket also need ≥3 dismissals / ≥8 wickets.
**Trait:** `pace_dots40` = pace bowler, ≥240 balls in T20s since 2024, dot % ≥ 40. It is the only trait chip.

**Scope labels** (strings in the JSON, so the UI never invents them): `"SMAT 2026"` (never "domestic career"),
`"T20s since 2024"`, `"IPL auctions 2018–26"`.

**Data contract:**
```json
{
  "version": "a1b2c3d4e5", "built": "2026-12-05", "auction_date": "2026-12-16",
  "smat_through": "2026-12-04", "thresholds": {"min_balls": 60, "min_wkts_bpw": 8, "trait_balls": 240},
  "sets": [{"code": "UFA1", "no": 23, "label": "Uncapped fast bowlers 1", "count": 8}],
  "purses": [{"team": "LSG", "name": "Lucknow Super Giants", "purse_cr": 47.45, "slots": 7, "overseas": 3}],
  "players": [{
    "sr": 181, "set": "UFA1", "name": "…", "pid": "1234567", "country": "India", "overseas": false,
    "state": "Andhra", "assoc": "ACA", "age": 22, "role": "BOWLER", "bat": "RHB", "bowl": "Right Arm Fast",
    "status": "Uncapped", "base_lakh": 30, "ipl2026": null, "has_data": true,
    "smat": {"scope": "SMAT 2026", "side": "Andhra", "games": 7,
             "bat": {"inns": 2, "runs": 11, "balls": 9, "small": true},
             "bowl": {"balls": 150, "wkts": 9, "econ": 7.4, "dot": 44.0, "bpw": 16.7, "small": false}},
    "comps": [{"comp": "SMAT", "scope": "T20s since 2024", "bowl": {"balls": 312, "wkts": 14, "econ": 7.9, "dot": 41.2}}],
    "traits": ["pace_dots40"], "trait_balls": 480,
    "lots": [{"year": 2026, "status": "unsold", "team": null, "base_lakh": 30, "price_lakh": null, "bids": null}]
  }]
}
```
`has_data: false` rows (65) carry no `smat`/`comps`; they are never dropped.

**Tests:** assoc map covers every code in the CSV; Keralam → Kerala; threshold flips `small`; trait boundary
(39.9 % no, 40 % yes, 239 balls no); 282 rows out, order = `sr`; no rate field present when `small`.
**Done when:** script runs against prod in under ~2 minutes with ≤6 queries, file under 250 KB raw.

## A1: Endpoint and caching

**Files:** `routers/pages.py` (new `GET /auction/data`), reuse `_draft_bytes` (rename to `_pinned_bytes`),
`tests/test_auction_route.py`.
**Behaviour:** reads the pinned file, gzip when accepted, `Cache-Control: public, max-age=900, s-maxage=3600,
stale-while-revalidate=86400`, `ETag: version`. Client asks `?v=<auctionDataVersion>` so a rebuild changes the URL.
**Done when:** 200 with gzip (~50 KB), 304 on matching ETag, no DB session opened.

## A2: Page shell, list spine, URL state

**Files:** new `src/components/pages/AuctionPage.jsx`, `src/components/auction/{AuctionList,SetHeader,SetRail,
PlayerRow,useAuctionUrl}.js(x)`, `src/App.js` (route `/auction`, lazy), `src/utils/auctionDataVersion.js`.
Tokens from `theme/hindsightDark`; `Eyebrow`, `ProfileCard`, `PlayerLink` from existing kits.

**URL scheme** (`useAuctionUrl`, `replace` for typing/filters, `push` only for the sheet so Back closes it):
`/auction?q=&set=UFA1&state=ACA&role=bat|bowl|ar|wk&base=30,75&from=in|os&cap=c|u&smat=1&ipl26=MI&p=<pid>#UFA1`.
Unknown values are dropped, not errors.

**List (phone, 390 px):**
```
┌──────────────────────────────────────┐
│ IPL 2027 auction · 282 players · 16 Dec│  one-line header
│ [🔍 Name, state or country        ]   │
│ (Role)(Base)(Indian/Overseas)(More ▾) │  chips scroll horizontally
│ 217 with T20 data · SMAT 2026 to 4 Dec│  scope line
├──────────────────────────────────────┤
│ SET 1 · CAPPED BATTERS · 7      BA1 ▸│  sticky header      ┐
│ 1  Bevon Jacobs   NZ  24  ₹2 cr     ›│                      │ rail: BA1
│    T20s since '24 · SR 151 · 812 b   │                      │ AL1 WK1
│ 4  Karun Nair  KSCA  35  ₹75 L      ›│                      │ FA1 SP1
│    SMAT 2026 · 6 inns · SR 142       │                      │ U… (tap
├──────────────────────────────────────┤                      │ to jump)
│ SET 23 · UNCAPPED FAST BOWLERS 1 · 8 │                      ┘
│ 181 Name   Andhra 22  ₹30 L          ›│
│    SMAT 2026 · 9 wk · econ 7.4 · 150b│
│    [40%+ dot balls]                   │
│ 190 Name   Punjab 19  ₹30 L          ›│
│    No T20 data in Hindsight yet      │  muted, still tappable
└──────────────────────────────────────┘
```
Row: auction number, name, state (Indian) or country code (overseas, with a small plane glyph as in 19-0), age,
base price right-aligned mono. Second line: the one most relevant line for the role (SMAT 2026 if it has ≥1 game,
else T20s since 2024), with balls always shown. Rail: a 32 px-wide vertical strip of set codes on the right,
collapsible to a "Sets" button that opens a sheet on screens < 360 px.

**CARTA:** scope line always visible (Complete); counts-only below 60 balls (Accurate); one fetch, rows virtualised
only if scroll janks past 282 (Timely); rows ≥ 48 px, text ≥ 11 px, no horizontal page overflow at 320 px (Accessible).
**Tests (jest):** URL parse/serialise round-trip; invalid params dropped; set grouping keeps `sr` order.
**Done when:** `/auction` loads with one network call and deep links land on the right set.

## A3: Search and filter chips

**Files:** `src/components/auction/{FilterBar,FilterSheet,search}.js(x)`.
**Search:** normalise (lowercase, strip diacritics/dots, collapse spaces); match tokens by prefix on name, state name,
assoc code, country; one-edit tolerance for tokens ≥ 4 letters; rank exact > prefix > fuzzy, then `sr`.
**Chips:** Role · Base price (₹30 L, 40–75 L, ₹1 cr+, ₹2 cr) · Indian/Overseas · Capped/Uncapped · Playing SMAT 2026 ·
IPL 2026 side (plain-text codes; no team colours). "More" opens the filter sheet with state and set pickers.

**Filtered state:**
```
│ [🔍 andhra                     ✕]   │
│ (Bowler ✕)(₹30 L ✕)(SMAT 2026 ✕)     │
│ 5 of 282 · Andhra bowlers at ₹30 L    │  filter context in words
│ SET 23 · UNCAPPED FAST BOWLERS 1 · 2 │  only sets with matches
```
**Empty state:** "No one in the list matches. [Clear filters]" plus the active filters in words.
**Tests:** "keralam" and "kerala" both find KCA players; "jake fraser" finds Fraser-McGurk; "mcgurk" by token; filter
combinations AND across groups, OR within a group.
**Done when:** every chip round-trips through the URL and a pasted URL reproduces the view.

## A4: Player bottom sheet

**Files:** `src/components/auction/PlayerSheet.jsx`, `AuctionCard.jsx` (optional `lots` prop).
```
┌──────────────────────────────────────┐
│ ─────                                 │
│ #181 · Set 23 · Uncapped · ₹30 L base │
│ Name                     Andhra · 22  │
│ Right Arm Fast · RHB                  │
│ [40%+ dot balls · 480 balls since '24]│
│ SMAT 2026 · 7 games                   │
│  9 wkts  econ 7.4  dot 44%  150 balls │  tiles
│ T20s since 2024, by competition       │
│  SMAT     312 b  14 w  7.9  41%       │
│  T20I      40 b   2 w   —   counts    │  small: counts only
│ IPL auctions  (AuctionCard, lots prop)│  hidden if none
│ IPL 2026: released by MI              │  text only (if any)
│ [Full profile ›]  [Squad needs ▾]     │
└──────────────────────────────────────┘
```
"Squad needs" expands ten franchise chips (team colours are fine here: they are the franchises, not his side)
linking to `/team?team=X#squad`. **No-data sheet:** header block, then "We have no T20 ball-by-ball for him yet
(65 of 282 players). His SMAT games may not be in our data." No zero tiles. Full profile link only when `pid`.
**CARTA:** every number carries its scope and balls; tiles titled by what they show; 32 px+ tap targets; sheet
traps focus and closes on Back/Esc/swipe.
**Tests:** sheet opens from `?p=`; small sample renders counts only; no-data path shows no tiles.
**Done when:** tap → sheet in < 100 ms (no fetch), Back closes it.

## A5: Entry banners, review gate, PR

**Banners:** one-line card at the top of `LandingPage.jsx` and `TeamPage.jsx` (IPL sides only): "IPL 2027 auction ·
16 Dec · 282 players, set by set ›". Shown while `today ≤ 2026-12-16` (IST); no menu item.
**Review before PR:** CDP phone emulation (390×844 and 320×640) screenshots of list, filtered, empty, sheet,
no-data sheet; then a **Fable visual reviewer** pass against `MOBILE_VIZ_SWEEP.md`'s CARTA checklist,
`docs/content_guidelines.md` (no steal/value/bargain, no predictions, no blame) and card consistency. Fix, re-shoot,
then PR. Owner signs off on screenshots before merge.
**Done when:** PR merged, backend + Vercel deployed, `/auction` live, banners visible, OWNER_TODO has "re-run
build_auction_page.py after each SMAT match day".

## A6 (v1.1): Purse board

Collapsible strip above the list from `purses` in the JSON: ten team-colour chips, purse ₹ cr, slots, overseas slots,
sorted by purse. Auction-day live updates (sold lots, remaining purse) need a small admin-entered table; plan
separately if wanted.

## Out of v1

Live auction-day updates; predicted prices or any "steal/value" label; gap-to-player matching ("fits MI's need");
Impact/RAA/WPA on rows; per-competition strength adjustment; pre-2026 SMAT seasons; a menu entry; share images.

## Open questions for the owner

1. The IPL 2026 side: show it as "released by MI" in text, or hide it except as a filter?
2. Refresh cadence: after every SMAT match day until 16 Dec, or once after the SMAT final?
3. Second line of a row: SMAT 2026 first (current form) or T20s since 2024 first (bigger sample)?
4. Base-price chip buckets: is ₹30 L / 40–75 L / ₹1–1.5 cr / ₹2 cr right?
5. Overseas players with no T20s since 2024 but older ones: show "T20s since 2024: none" or widen their window?
6. Keep the banner on the day after (results), or switch it off on 16 Dec?
