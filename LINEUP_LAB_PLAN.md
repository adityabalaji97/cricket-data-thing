# Lineup Lab

Replaces Fix my team on `/team-builder` (owner, 17-18 Dec 2026). Pick an IPL side's XII, drag the batting order and the
overs around, and see the lineup's worth in **runs a match against the average IPL 2027 side**. Phone first; a joy to use
is the bar.

## How it works

* **Data:** `GET /lineup-lab/data` (`services/lineup_lab.py`), one cached call for all ten sides: each squad
  (`ipl_squads.squad`), each player's phase numbers since 2024, and the IPL baselines. Cached per data version and squad
  move, warmed nightly by `scripts/warm_lineup_lab.py` (~50 s cold on production). Default XIIs:
  `data/lineup/ipl_2027_xii.json` (a name that no longer resolves is topped up from the squad).
* **Model:** `src/utils/lineupModel.js`, run in the browser.
  * Every men's T20 ball since 2024 in the strong leagues, plus T20Is between full members. A player's rate in each phase
    is set against par for the competition and phase each ball came from, put on the IPL's scale, with K balls of par
    mixed in. K was chosen by the test below: batting 250 / 120 / 1000 (powerplay / middle / death), bowling par / 500 /
    250, dismissals 250.
  * Batting: each slot's IPL balls by over × (the batter's rate − that slot's par − a wicket's runs × his dismissals
    per ball above par). A wicket costs 17 runs in the powerplay, 8.3 in the middle, 2.3 at the death.
  * Bowling: 6 × (rate − the IPL's par for the phase) per over; wickets don't count. An over nobody bowls costs 6.
  * Recentred on the mean of the ten default XIIs, so 0 = the average side.
* **The XII:** `order[0..10]` bat, `order[11]` comes on when bowling for `off` (a batter, who then doesn't bowl). Four
  overseas at most.
* **Overs:** the default plan predicts the captain. Every complete IPL innings since 2024 is a template (which bowler
  bowled which overs); the side's likeliest bowlers fill it by how well each one's own usage fits (his overs per innings,
  0 to 4, and his phases, from every complete innings with a known XI in the strong leagues), plus 0.1 × the runs he'd
  give away and how unusual the spread is. A pure bowler (faces under 0.3 balls per ball he bowls) always gets overs.
  A frontline bowler left with fewer than three overs is named under Bowling. Without usage data it falls back to the
  cheapest legal plan.
  * Four overs each is a hard rule.
  * Back to back is allowed while editing; it is flagged in coral, with a Fix button that makes the cheapest swap.
* **Interaction:**
  * Batting: hold a row (or grab its ⋮⋮) and drag; the other rows make room. Tap a row to open the swap sheet, which
    shows each option's effect on the whole match.
  * Bowling: drag an over onto an over to trade them, or drag a bowler's name onto an over. Tap an over to pick its
    bowler.
  * A change keeps the reader's overs unless someone in the plan left the field or a bowler joined it.
* **Sharing:** the address always holds the lineup on screen: `?team=MI&xi=Suryakumar+Yadav~Ryan+Rickelton~…&off=5&ov=a987…`
  (the XII by name, sub last; `off` is the batter the sub replaces, by his place in `xi`; `ov` is each over's bowler, by
  place in base 36, `-` for nobody). The default lineup is just `?team=`. A link that no longer fits the squad falls back to
  the default (or keeps the XII and shares the overs out again). The share icon opens the phone's share sheet, or copies
  the link on a computer. Link previews (`api/_lib/share.mjs` lineupSummary, `api/og.mjs` lineupCard) score it with
  `api/_lib/lineupModel.mjs`, a copy of the model that `scripts/dev/check_engine_copies.mjs` keeps identical.

## Status

- [x] L1 Mockup with the owner's feedback: impact sub, drag everywhere, back to back as a warning (17-18 Dec)
- [x] L2 Default over plan follows phase usage (18 Dec)
- [x] L3 Backend: service, route, warm step in refresh-delivery-details (18 Dec)
- [x] L4 Page in the app on `/team-builder`; the team page's "Lineup Lab ›" link (18 Dec)
- [x] L5 Ship: PR #351, live 18 Dec (v684)
- [x] L5b Compact first screen (the whole XII on one phone screen, a scorecard of Bat / Overs / Bowl), tested ratings and
      the usage plan (19 Dec)
- [ ] L6 Remove the old Fix my team code once L5 has been live a while: `XIBuilderPage.jsx`, `XITab.jsx`, `xiEngine.js`,
      `/xi-builder` routes, the og share card (ask first)
- [x] L7 Shareable lineups (19 Dec): the link always holds the lineup on screen, a share button by the team name, and a
      preview card scored by a checked copy of the model
- [x] L8 India and the other T20I sides (19 Dec): the twelve full members, an XI each (no impact sub), on T20I par and
      T20I spreads; the team sheet has IPL 2027 and T20Is tabs
- [ ] L9 Free pick: build any XII from every current player

## How the model was tested (18-19 Dec)

Ratings built on data before IPL 2025 (and again before IPL 2026) against what players did in that IPL season, per ball,
weighted by balls (scripts in the session scratchpad; numbers here so they aren't lost):

| | Repeats next season? | Effect |
|---|---|---|
| Bowlers' wickets | No (r = −0.12) | worse at every K: left out |
| Batters' dismissals | Yes (r = 0.21) | 5.6% better (K = 250): in |
| Bowling economy, K = 60 (the old K) | | 7% worse than par; K ≈ 500 is 5% better |
| Powerplay economy | No | every K worse than par: par |
| Batting, K = 60 | | 12% better than par; K ≈ 250 is 16% better |

Who bowls, fitted on IPL 2025 and tested on IPL 2026 (data from before each): overs given to a different bowler than the
real one, per innings: usage plan 2.7 of 20, the side's previous match 5.8, the old cheapest-plan 6.8. Other leagues cut
the error for IPL newcomers from 1.61 to 1.12 overs a player. The ratings barely move who bowls (0.1). "Pure bowlers
bowl" helped in both seasons (2.80 → 2.73). Weighting the pecking order or the IPL record didn't help; sides with more
frontline bowlers than overs barely happen in real IPL XIs (0 innings in 2025, 3 in 2026), so those get the note instead.

## The T20I sides (L8, 19 Dec)

* **Data:** `GET /lineup-lab/data?comp=t20i` (`build_t20i` in `services/lineup_lab.py`), cached per data version, warmed
  nightly with the IPL build (one after the other). The same player ratings, put on **T20I par** (T20Is between full
  members since 2024: dismissals, runs a ball by slot and phase, conceded by over) instead of the IPL's; the spreads are
  the 420 complete T20I innings between full members (Afghanistan's recent XIs aren't recorded, so a T20I innings counts as
  a spread even without a known XI, and usage takes the XIs rebuilt from the ball by ball where none is recorded). A
  wicket's cost is refitted the IPL's way on the 328 first innings of T20Is between full members: 12.5 / 5.3 / 1.5 (90%
  bootstrap ranges 7.1-17.4, 3.1-7.0, 0.7-2.2; the IPL's are 17 / 8.3 / 2.3): lower-scoring sides have fewer runs to lose.
* **The sides:** India, Australia, England, South Africa, New Zealand, Pakistan, Sri Lanka, West Indies, Bangladesh,
  Afghanistan, Zimbabwe, Ireland. A side's pool is everyone who has played a T20I for it since the 2024 World Cup (21 to
  44 players; XIs from `match_players`, or from the ball by ball where they aren't recorded). The likely XI is its eleven
  most-picked players, each match counting half as much per year old, in their average batting place. Checked by eye: a
  180-day half-life picked the second-string sides of the latest tours, a year picks the World Cup sides.
* **The page:** `?team=IND` (or `?team=India`); links carry an XI and no `off`. Player lines show T20Is played and the
  last one. The score is against the average of the twelve likely XIs (India +14, England +10 ... Zimbabwe −18 on 19 Dec).
* **Speed:** a 40-man pool made the swap sheet slow (each option re-plans the overs). Plans are cached by their
  candidate bowlers and the spreads solved best-first with a lower bound (both give the same plans: checked on 1,169
  swaps), and the sheet opens at once with the list following (under 0.4 s on a laptop).

## Known limits

* Players with no T20 data since 2024 (six of the auction's buys) are rated at par.
* A side with six or more frontline bowlers: the plan leaves one short (MI's Pathirana gets 1, Afghanistan's Ahmadzai 1);
  the reader can drag.
* T20I likely XIs are the most-picked players, not a selector's pick: an injured regular drops out after a year.
