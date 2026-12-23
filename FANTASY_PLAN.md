# Hindsight fantasy and accounts

Written 22 Dec 2026 against `main` at `13031ef`. Replaces the earlier FANTASY_ROOMS_PLAN.md (never committed).

**Deadlines:** the year game opens **1 Jan 2027**. The SA20 draft is tested from **17 Jan**. Accounts, draft and all three
games must be solid **before the IPL**.

Screens: `docs/fantasy-ui/`. `Pick.dc.html` and `Today.dc.html` are current: their script blocks hold working logic for the
squad rules. The other six are a first pass at the draft with old squad sizes; take the layout, not the numbers.

## The idea

One game, **pick 11**, over three lengths, scored on **Impact** with **Classic** points beside it.

| | Year | Tournament | Match |
|---|---|---|---|
| Covers | Every counted match, 1 Jan to 31 Dec | One league's group stage | One match |
| Pick by | 100 credits | Draft (default for IPL and SA20) or 100 credits | 100 credits |
| Changes | 3 transfers a month | Draft: weekly lineup, 1 free agent a week. Credits: transfers, number to be set | None after the start |
| Captain | Set each match day | Set each match day | One |
| Built for | 1 Jan | 17 Jan (draft) | Before the IPL |

Everything belongs to a **league**: a group of friends with an invite link and a table.

## Rules agreed

1. Impact decides the ranking. Negatives count. Classic is always shown beside it.
2. **Every team is 11 players,** with role limits, in every game.
3. **Captains score double in every game,** Impact and Classic, up or down.
4. Draft is ready to use for IPL and SA20.
5. The year game starts 1 Jan 2027. No points are backdated: someone who joins later scores from the day they join.
6. Accounts use Google sign-in. Everything public today stays public without signing in.
7. League stage only for tournaments. No playoff game.
8. Free to play.

## Squad rules, used by every game

| Rule | Value |
|---|---|
| Players | 11 |
| Keepers | 1 to 4 |
| Batters | 3 to 6 |
| All-rounders | 1 to 4 |
| Bowlers | 3 to 6 |
| Credits | 100 (credit games) |
| Per team | At most 7 from one side (tournament and match). At most 5 from one country (year) |
| Overseas | At most 4, where the league has that rule |

Write these once, as one pure function on the server and one in `src/utils/fantasyRules.js`, tested against the same JSON
cases. The server decides; the browser explains.

**The picker must never lead to a dead end.** Refuse a player if the credits left could not finish a legal 11, and say so in
one sentence. `reserve()` in `Pick.dc.html` does this: 1,376 random part-built squads all finished legally. Without it,
about a quarter could not.

## Captains

- On each match day, one of your 11 counts double for all his matches that day.
- You can change him until the first ball of the first match any of your players has that day.
- **Captain order:** each person ranks their 11 once. If they set nobody, or the one they set doesn't play, the highest
  player in that order who does play gets it.

Why the order matters: on 2026 data a match-day captain added about 65% to a typical team's year, and a team choosing on
form beat the same team with no captain 88% of the time. Without a fallback, anyone who forgets is out of it.

## Year game

- **Counted:** IPL, BBL, PSL, CPL, SA20, ILT20, MLC, BPL, LPL, T20 Blast, Super Smash, and T20Is between top-12 sides.
  Keep the list in one config and use the names from `services/competition_aliases.py`.
- **Transfers:** 3 a month, unused ones carry over. Hold at most 6. A transfer counts from the next match day.
- **Prices:** fixed for the year in v1, reviewed on 1 July. New players are added monthly.
- **Not included:** The Hundred and ODIs, which have no Impact. A Classic-only ODI World Cup game can follow; the Classic
  calculator is T20-only and would need its own ODI rules.

2026 numbers behind this (nine leagues plus top-12 T20Is, 442 matches):

- Classic totals track matches played (0.92); Impact totals much less (0.33). Classic rewards whoever plays most.
- Bumrah: 11th on Impact, 129th on Classic. Sikandar Raza: 6th on Classic, 847th of 871 on Impact.
- The same batters averaged about 2 runs less Impact per innings in the IPL than elsewhere. Prices should allow for it.
- About 30% of T20 Blast batters and 24% of Super Smash batters played in the other competitions. Both add many players
  most people won't know, so search and sorting matter.

## Prices

First-draft formula, from 2026: `value = Impact * m/(m+15) + 2*m` where m is matches; rank within role;
`price = 5 + 7.5 * percentile^3.2`, to the nearest 0.5. It gives 5.0 to 12.5. The cheapest 11 cost 55 and the dearest 135, so
100 is a real limit.

Before using it: add the two new leagues, use matches expected in 2027 instead of last year's count, and check that no
single obvious team wins. Test: build 1,000 legal teams on 2025 data and score them on 2026. A good price list leaves
price and later Impact per credit nearly unrelated. `src/utils/draftEngine.js` (19-0) has a pricing engine worth reusing.

**Roles** need a real source. The database has balls faced and bowled but no reliable keeper flag.
`services/fantasy_planner.py` and `services/auctions.py` carry some roles. Build one reviewed `player_roles` table; the owner
checks the top 300 by hand.

## Draft

- Snake draft. Each player belongs to one person in that league.
- 11 play each week, plus a bench. SA20: 13 each for 4 people, 15 for 3. IPL: 15 each for 5.
- SA20 with 5 people works but is thin: about one unfilled spot per team a week even with 13 each.
- A starter who doesn't play that week is replaced by the first bench player who did and keeps the team legal. A spot
  nobody can fill scores -5 Impact.
- One free-agent swap a week, last place first.

SA20 weeks (IST; check against official fixtures):

| Week | Matches | Locks |
|---|---|---|
| 1 | 17-24 Jan | Sun 17 Jan, 19:00 |
| 2 | 26-31 Jan (MI Cape Town play once) | Tue 26 Jan, 21:00 |
| 3 | 2-7 Feb | Tue 2 Feb, 21:00 |
| 4 | 9-14 Feb | Tue 9 Feb, 21:00 |

## Accounts

- Server-side Google OAuth: authorization code with PKCE and `state`, in FastAPI. Ask only for name and email.
- The site calls the API on its own domain (`/api`), so use a session cookie: HttpOnly, Secure, SameSite=Lax. Store only a hash
  of the session token. No tokens in localStorage.
- Check `Origin` on every request that changes something. After sign-in, redirect only to paths on this site.
- **Every signed-in response must be `Cache-Control: private, no-store`.** The cache policy near `main.py:326` sets
  `public, s-maxage` by path, so new account and fantasy paths must be left out of it; one cached "my team" would show a person's data to someone else. Write a test for this first.
- Confirm that `Set-Cookie` survives the Vercel to Heroku hop on a preview before building on it.
- Google refuses sign-in inside some in-app browsers. Detect that and offer "Open in your browser".
- Friends see a team name, never an email. Include sign out, delete account and a short privacy page.
- **Pick first, sign in to save.** Keep the unsaved team in the browser through sign-in.

Same accounts later: saved queries and followed players.

**Only the owner can do this:** create the Google Cloud OAuth client, add redirect addresses for production, preview and
localhost, and put the client ID and secret in Heroku config. Never commit them.

## Tables

`users`, `user_identities`, `sessions`, `player_roles`, `fantasy_prices`, `fantasy_leagues`, `fantasy_members`, `fantasy_teams`,
`fantasy_team_players` (with from and to dates, so a transfer never rewrites the past), `fantasy_captains`, `fantasy_draft_picks`,
`fantasy_lineups`, `fantasy_fixtures`, `fantasy_points`.

- Key players on `player_identity.pid`. Debutants have none until they play, so allow a pending player.
- `fantasy_points` is one row per player per match, shared by every league. Team scores are worked out from it.
- Two people can't draft the same player: enforce it with a unique constraint, not only in code.

## Scoring

- `services/fantasy_scoring.py` returns Impact and Classic per player per match, each with a breakdown that adds up.
- Impact = batting `impact` (wides left out) minus the `impact` of every ball bowled, **wides included**: a bowler answers for
  his wides. From `ball_metrics`; it must match `query_cricket_data`, which follows the same rule since 22 Dec 2026
  (`services/metrics/sql_defs.impact_wpa_ball`).
- **Classic wicket = 30 here only.** Leave `WICKET_POINT = 25` in `fantasy_points_v2.py`: stored stats use it. Pass a value in.
- Runs after `compute_primer_metrics.py` in the nightly workflow (01:47 IST). Running it twice must change nothing.
- The feed corrects matches later, so recompute the last 7 days nightly, then freeze.
- `match_players` and fielding come from Cricsheet and can lag. Show Impact when it lands; mark Classic as incomplete until then.
- A match with no data yet is "pending", never 0.

**Fixtures are a risk.** Captain locks need start times for 12 competitions. `services/fixture_scraper.py` looks 4 days ahead
through ESPN, whose event ids match `matches.id`. Check it covers all 12 before building locks on it. Store start times in UTC;
a match day is the IST date of the start.

## Interface

Follow Visual rules in `CLAUDE.md`. 390px first, 44px tap targets, one accent, no boxes for structure, no labels above headlines.

What should make it a pleasure to use:

- **The headline always says what to do next:** "Pick 4 more", "5 of your 11 play today".
- **Every refusal explains itself** in one sentence and says what would fix it.
- **"Fill the rest"** finishes a team in one tap, so nobody is stuck.
- **Picking feels instant.** Rules run in the browser; saving happens behind it.
- **One tap on match day:** open, tap a captain, done.
- **Results tell a story:** "Doubling Kishan was worth +49.5", not just a total.
- Motion only shows a change: a player moving into his spot, a total counting to its new value once. Respect reduced motion.

Reuse one squad picker, one captain list, one league table and one player breakdown across all games.

## Chunks

Order follows what is needed first. Commit after each; every chunk must leave the site deployable.

| # | Chunk | Done when |
|---|---|---|
| **Now to 25 Dec** | | |
| F1 | Rules function, both languages, shared test cases | Same verdict on every case in Python and JS |
| F2 | `fantasy_scoring.py` and `fantasy_points` | IPL 2026 Impact matches the connector for every player and match |
| F3 | Accounts | Sign in, out and delete work on a preview; no signed-in response is cacheable |
| F4 | Roles and prices | Owner has checked the top 300; the price test is written up |
| F5 | Squad picker and saving a year team | A new visitor picks 11, signs in, and finds the same team on another device |
| **26 to 31 Dec** | | |
| F6 | Leagues: invite link, table with both scores | A friend joins from a WhatsApp link in under a minute |
| F7 | Fixtures, captains, captain order | The lock holds at first ball; a missed day falls back correctly |
| F8 | Nightly job, transfers, player breakdown | A replay of January 2026 gives the same table twice |
| F9 | Launch check | See below. **Year game open by 1 Jan** |
| **1 to 16 Jan** | | |
| F10 | Draft: board, turns, lineups, auto-subs, free agents | Two browsers can't take one player or pick out of turn |
| F11 | SA20 squads; practice draft on last season's data | The owner's group drafts for real by 16 Jan |
| **Before the IPL** | | |
| F12 | Match game; tournament by credits | |
| F13 | Fixes from SA20; IPL squads and settings | |
| F14 | Share images; read-only `fantasy_league` connector tool for Claude and Muse | |
| F15 | Saved queries, followed players | |

**If time runs short before 1 Jan,** cut the player breakdown, then transfers (none are needed in the first days). Accounts,
the picker, captains and scoring can't be cut.

## Launch check

- `python scripts/regression_snapshot.py check` is clean: existing T20 output has not changed.
- Two accounts in two browsers never see each other's private data, including after the back button.
- The rules can't be beaten by calling the API directly.
- The nightly job has finished before 06:00 IST three nights running.
- Players who share a name stay separate (the two Arshad Khans).
- Every screen works at 390px with no sideways scroll, by keyboard and with reduced motion.

## Still open

1. Number of transfers in a credits tournament.

## Log

- 22 Dec 2026: plan written. Owner confirmed the country limit and the 6-transfer cap. No code yet.
- 22 Dec 2026: **bowlers lose Impact for wides, site-wide** (owner's call). The connector, query builder, scorecard, match
  lists, On this day, preview leaders and player standouts left wides out of a bowler's Impact; now they count. Batters,
  team rows, RAA, WAA and WPA are unchanged. IPL 2026 on local data: Arshdeep Singh +56.3 to +25.3 (14th to 23rd), Nandre
  Burger -20.2 to -52.2. The 2026 figures quoted in this plan (Bumrah 11th, prices) were worked out before this, so F4
  must recompute them. Cached results reset by `LOGIC_VERSION`. Tests: `tests/test_bowler_wides_impact.py`; golden
  `scorecard_modern` re-captured (bowlers only). Six query-builder goldens were already out of date on `main` and were left.
- 22 Dec 2026: **F1 done.** Limits in `src/utils/fantasyRules.json`, read by `services/fantasy_rules.py` and
  `src/utils/fantasyRules.js`; 285 shared cases (`scripts/fantasy_rule_cases.py` writes them). `reserve()` in `Pick.dc.html`
  covers roles and credits only, so the check now also covers the team, country and overseas caps, exactly (tested against
  trying every finish). No random part-built squad gets stuck in any game. A player with no role, side or price yet can't be
  picked. New `.json` files need `git add -f`: `.gitignore` hides them.
- 22 Dec 2026: **F2 done.** `services/fantasy_scoring.py`, `scripts/build_fantasy_points.py` (nightly step added after
  "Namesake names", since it needs the player ids), migration `042_fantasy_points.sql` (**local only; production not
  migrated**). IPL 2026 on production data, read-only: 1,984 batting and bowling figures against the connector's code, 0
  differ (`scripts/check_fantasy_impact.py`). Second run changes 0 rows.
  - Fielding had no source: the feed names no fielders. New table `match_fielding`, one row per player in each XI, filled by
    `load_cricsheet.py` nightly and `backfill_match_players.py` for old matches. Checked on IPL 2026: 677 caught, 12 by
    substitutes, 665 credited. Direct run-outs 12, shared 6 each.
  - Classic adds 4 for being in the XI: not in the rules above, but every score in `Today.dc.html` includes it.
  - `fantasy_points` has no foreign key to `player_identity`, which is emptied and rebuilt every night.
  - To go live: apply 042 to production, run `backfill_match_players.py`, then `build_fantasy_points.py`.
- Found for later chunks: **F3** `api/proxy.js` drops `Cookie` and rewrites an unknown `Origin` to hindsightcricket.com, so
  sessions and the Origin check both need it changed; the proxy always calls the production Heroku app, and Vercel
  previews are off (`scripts/vercel-ignore-build.sh`), so "works on a preview" needs a decision. **F4** `main_side` is a
  franchise for many uncapped players, so countries need their own source. **F7** the fixture scraper's league filter lacks
  CPL, MLC, BPL, LPL, T20 Blast and Super Smash; ESPN itself lists games weeks ahead. ODI Classic rules already exist
  (`fantasy_points_odi.py`).
- 22 Dec 2026: **WPA counts wides against bowlers too** (owner's call, after checking the Primer). The Primer says only
  "Wides have been removed from the dataset" (p. 3); its WPA is the shift on each ball, sign flipped for the bowler (p. 31),
  which a wide has. So this extends the Primer rather than follows its tables, and the docs and connector say so.
- 22 Dec 2026: **F2 live** (#356, Heroku v687, migration 042 on production). Fielding for 8,917 men's T20s since 2015; points
  for 580 counted 2026 matches (13,049 rows). Cricsheet publishes no Afghanistan matches, so their T20Is (11 of 106 in 2026)
  take fielding from ESPN's scorecards instead (`scripts/load_espn_fielding.py`, nightly, for any counted match Cricsheet
  lacks; same match and player ids). On 51 matches with both, every catch and stumping agreed; run-out credit differed for 8
  of 1,146 players. All 580 matches are complete. ESPN also marks keepers (`rosters[].position`), a source for F4. Cricsheet's register gives Pakistan's and Bahrain's
  Asif Ali one entry; `fielding_rows` now takes the id that batted or bowled in the match.
- 22 Dec 2026: **F3 built, not live.** `services/accounts.py`, `routers/accounts.py`, migration `043_accounts.sql` (local
  only), `/account` and `/privacy` (not linked). Tested on localhost with a stand-in for Google, in Chrome and by
  `tests/test_accounts.py`. `main.py` marks everything under `/account` and `/fantasy` `private, no-store`, and any route
  using `current_user`; use `signed_in_writer` for anything that changes something. Tables holding a person's things must
  `REFERENCES users ON DELETE CASCADE`.
  - To go live: the owner's Google client, with redirect URIs `https://hindsightcricket.com/api/account/google/callback` and
    `http://localhost:8000/account/google/callback`; migration 043; deploy; `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in
    Heroku config. Without them the page says signing in isn't open.
  - Still to check on the real site: that `Set-Cookie` survives Vercel to Heroku.
- 22 Dec 2026: **F3 live** (#359, v690, migration 043). Google accepts the client, `Set-Cookie` survives Vercel to Heroku, and
  the owner has signed in on the real site. `/account` isn't linked yet.
- 22 Dec 2026: **F4 built; waiting for the owner's check of 300 roles.** Roles and countries come from ESPN
  (`data/fantasy/players.json`: label, national side, matches kept in 2026), settled by what each player does. The Pick
  screen's formula was tested and changed: `docs/fantasy_prices.md`. Migration `044_roles_prices.sql` is local only;
  `scripts/build_fantasy_prices.py --on 2027-01-01` fills both tables and never changes a reviewed role. Prices must be
  built again just before opening.
- 22 Dec 2026: **F4 finished without a hand check** (owner's call). Roles are ESPN's label settled by what each player does,
  then by the IPL auction lists and the IPL fantasy site: two or more outside sources that agree win. Migration 044 is on
  production, its tables empty until the prices are built.
- 22 Dec 2026: **F5 built.** `/fantasy/pick` (not linked), `services/fantasy_teams.py`, `routers/fantasy.py`, migration
  `045_fantasy_teams.sql` (local only). Pick signed out, sign in to save, same 11 on another device; checked in Chrome at 390px
  with a stand-in for Google. A first team saved after 1 January counts from the next day; later changes wait for transfers
  (F8). "Fill the rest" varies, so a league doesn't fill up with one team. To go live: 045, then
  `build_fantasy_prices.py --on 2027-01-01` on production. Until prices exist the page says picking isn't open.
- 22 Dec 2026: **F5 live** (#361, #362; v692), prices built for 1,161 players on production. `/fantasy/pick` isn't linked.
- 22 Dec 2026: **F6 built.** `services/fantasy_leagues.py`, migration `046_fantasy_leagues.sql` (local only), pages `/fantasy`,
  `/fantasy/join/:code` and `/fantasy/league/:id`, none linked from the site. One 11 plays in every league a person is in.
  Whoever joined first runs the league, so it is never left without anyone. Members see team names and scores only, not each
  other's players: that waits for F8. WhatsApp shows a preview card without the league's name. Checked in Chrome at 390px with
  two people and a stand-in for Google. Scores use the match's date at the ground until F7 stores start times.
- 22 Dec 2026: **daily prices would work, if wanted.** On 2026 data a recalculation takes 0.02 s once matches are scored; 36%
  of players priced 7.0 or more who played that day would have moved, nearly all by 0.5, and half moved 1.0 or less over six
  months. It needs rules first: whether a rise makes a team richer, and what a player is sold for.
- 22 Dec 2026: **F6 live** (#363, v693, migration 046), not linked from the site.
- 22 Dec 2026: **F7 built.** `services/fantasy_captains.py` (every score now comes from its `team_days`), migration
  `047_fantasy_captains.sql` (local only), `/fantasy/captain`, and `scripts/sync_fantasy_fixtures.py` in the nightly job.
  - ESPN's daily schedule had all 580 counted matches of 2026, with the right league, sides and start times; the only 13 extra
    were abandoned or no-result. It calls the T20 Blast "Twenty20 Cup (England)". So F7 doesn't use `fixture_scraper.py`.
  - A match day is the IST date of the start. That moves all 72 CPL and MLC matches of 2026 by a day.
  - A chosen captain counts if set before **his own** first ball, checked when scoring. The screen locks earlier, at the
    first match any of the 11 is likely in (his latest side in that competition, so a new signing isn't expected until he
    has played). A new captain order waits until tomorrow once any counted match has started that day.
  - Until somebody arranges their order, it is dearest first.
- 22 Dec 2026: **F8 built** (on top of F7). No migration.
  - **Transfers** (`services/fantasy_teams.py`): 3 a month from the month a team starts counting, unused carry over, 6 at most.
    They count from the next day and can be changed or undone until midnight IST; only the difference from the 11 that
    counts today is charged. Somebody who joined late can still change freely until their team starts counting.
  - **Scores page** (`/fantasy/scores`, and `/fantasy/league/:id/team/:member` for a friend once the game has started): the
    last day as a sentence, each player's share, every day. A friend's transfer isn't shown until it counts.
  - **Nightly:** start times, then points. On the 1st, `build_fantasy_prices.py --add-new` prices players new to the game and
    never changes an existing price (owner: prices stay fixed).
  - **Replay** (`scripts/replay_fantasy.py`): January 2026 four times with 20 people and February once with 40, captains, orders
    and transfers included. The same table every time, and every total equal to a separate plain calculation.
- 22 Dec 2026: **F9 launch check run:** `docs/fantasy_launch_check.md`. One item fails: the nightly job finishes after 06:00 IST
  most nights, because GitHub starts it hours late; nothing in the game depends on it. League tables load twice as fast, and
  invite codes are kept out of page-view counts. The menu link is a separate pull request: merging it opens the game.
- 22 Dec 2026: **F7-F9 live** (#364, #365, #366, Heroku v694, migration 047), not linked from the site.
- 22 Dec 2026: **UI/UX review** (Fable advisor, phone first, 41 screenshots) **and its fixes.** No migration.
  - **An invite now leads to picking, and signing in comes once, at the save.** The invite waits in the browser; saving asks
    for the team's name, signs in, saves the 11 and joins. Somebody who already has an 11 still joins on the invite page.
  - Four tabs on every signed-in screen: Leagues, Captain, Scores, Your 11. The front page's headline is about today: who
    plays, whether a captain is needed, or who it is. Leagues and scores say how far off the next team is.
  - The league table and the scores page both stop at today, with a test that they agree. (They differed only when tested on
    a past date; no future points exist on the live site.)
  - Players who share a surname within an 11 get full names. The player list shows last year's runs or wickets, and moves to
    2027 figures once there are some. Transfers say how, when and who; a dropped player is one tap from coming back.
  - **Left out, for the owner:** a match-day reminder (needs an email or push service), the invite preview card's site-wide
    style (monospace, small heading), the green Explore button in the desktop header, sorting by Impact per credit, and
    pre-filling a league's name from the person's own (friends are promised they never see it).
  - The draft (F10): one turn-based draft where whoever starts it sets the clock, from 60 seconds to hours, with the wishlist
    picking when time runs out (owner: build for both). Leagues of 5 at most for SA20, because the squads are thin beyond that.
- 23 Dec 2026: **Fantasy opened** (#367, #368, Heroku v696): "Fantasy 2027" is in the menu. Owner: no match-day reminders.
- 23 Dec 2026: **F10 built.** Migration `048_fantasy_draft.sql` (local only). `services/fantasy_draft.py` (the draft),
  `fantasy_weeks.py` (lineups, bench, swaps, scores), `fantasy_tournaments.py` (weeks and squad sizes), pages under
  `/fantasy/league/:id/` (`draft`, `lineup`, `captain`, `swaps`). A tournament is only on offer once `fantasy_pool` has its
  players, so nothing shows on the site until F11 loads the squads.
  - **One draft, five clocks:** 1 or 2 minutes, or 1, 4 or 12 hours. From an hour up the clock stops from midnight to 8 am IST.
    A clock that couldn't finish before the first match is refused. 2 to 5 people: 15 each up to 3 people, then 13.
  - **No background job.** A turn that ran out is finished by whoever looks next, as of the moment it ran out: the same picks and
    times whoever looks, and when. Two turns missed in a row and we pick for that person at once until they say otherwise.
  - **Two browsers can't clash:** every change holds the draft's row, and two unique constraints back it up. Tested with three
    real connections tapping at once.
  - **Squads can always play.** A pick is refused if the squad couldn't then field an 11, or if it takes a keeper (or other role)
    that a team without enough still needs. At most 7 from one side in a squad.
  - **Bench:** when a week is over and scored, or 2 days later, as many missing starters as possible are replaced, in bench
    order. A spot nobody can fill costs 5 Impact. Captains choose from the week's 11, on the year game's screen.
  - **Swaps:** ask for up to 5 players; at noon the day after a week ends, last place chooses first, one each. Anybody who got
    nobody can then take a free player, first come, until the next lock. Three swaps in all (weeks 2 to 4).
  - **Practice:** `scripts/build_fantasy_pool.py sa20-2026-practice` offers last season (1 to 19 Jan 2026, 92 players); the
    scores are in as soon as the draft ends. Two teams' totals matched a separate plain calculation.
  - To go live: 048, deploy, then a pool. For F11: SA20 2027 squads, `value` for players with no price, debutants with no id, and
    the week dates against the official fixtures. Don't change `value` once a league has drafted: it sets default lineups.
- 23 Dec 2026: **F10 live** (#369, Heroku v697, migration 048). The practice draft on SA20 2026 is on (93 players).
- 23 Dec 2026: **F11 built: the SA20 2027 squads.** Migration `049_fantasy_pool_players.sql` (local only).
  - `data/squads/sa20_2027.json` is up to date to 22 Dec: 114 players, 19 a side, each with his ESPNcricinfo id. Four changes since
    the auction: Boast for Duan Jansen and Donald for Pollard (Joburg), Noor Ahmad for Williamson (Durban), Beuran Hendricks for
    Burger (Sunrisers; from Club Cricket SA only). The squad reviews read this file too.
  - **Namesake caught:** our "Daniel Smith" plays for the Philippines; MI Cape Town's is 946453.
  - 22 players have no counted match in 2026, so no price or role. Roles come from what they did in T20s since 2023 (Daniel Smith
    and Bacher: from ESPN's label), and they rank after everyone with a price.
  - The draft list now keeps its own names and roles, so the monthly price build can't change a role under a squad.
  - **When a squad changes:** edit the file, run `scripts/build_fantasy_pool.py sa20-2027`. Once a league has drafted, that only
    adds newcomers and marks who has gone; nothing else moves.
  - **Fixtures:** the 30 league matches agree between ESPN and the published list. Weeks and locks are as planned (9, 7, 7 and 7
    matches). The nightly job fetches start times two weeks ahead; `sync_fantasy_fixtures.py --from --to` gets them all now.
  - Checked: 40 five-person drafts on the real squads, picking at random; every squad could field an 11.
