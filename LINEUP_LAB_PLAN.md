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
    is set against par for the competition and phase each ball came from, put on the IPL's scale, with K = 60 balls of
    par mixed in.
  * Batting: each slot's IPL balls by over × (the batter's rate − that slot's par).
  * Bowling: 6 × (rate − the IPL's par for the phase) per over. An over nobody bowls costs 6.
  * Recentred on the mean of the ten default XIIs, so 0 = the average side.
* **The XII:** `order[0..10]` bat, `order[11]` comes on when bowling for `off` (a batter, who then doesn't bowl). Four
  overseas at most.
* **Overs:** the default plan is a depth-first search: the cheapest legal 20 overs that keep bowlers in the phases they
  usually bowl (a penalty for a phase a bowler rarely bowls, and for going past his usual share).
  * Four overs each is a hard rule.
  * Back to back is allowed while editing; it is flagged in coral, with a Fix button that makes the cheapest swap.
* **Interaction:**
  * Batting: hold a row (or grab its ⋮⋮) and drag; the other rows make room. Tap a row to open the swap sheet, which
    shows each option's effect on the whole match.
  * Bowling: drag an over onto an over to trade them, or drag a bowler's name onto an over. Tap an over to pick its
    bowler.
  * A change keeps the reader's overs unless someone in the plan left the field or a bowler joined it.

## Status

- [x] L1 Mockup with the owner's feedback: impact sub, drag everywhere, back to back as a warning (17-18 Dec)
- [x] L2 Default over plan follows phase usage (18 Dec)
- [x] L3 Backend: service, route, warm step in refresh-delivery-details (18 Dec)
- [x] L4 Page in the app on `/team-builder`; the team page's "Lineup Lab ›" link (18 Dec)
- [ ] L5 Ship: PR, merge, deploy (needs the owner's go)
- [ ] L6 Remove the old Fix my team code once L5 has been live a while: `XIBuilderPage.jsx`, `XITab.jsx`, `xiEngine.js`,
      `/xi-builder` routes, the og share card (ask first)
- [ ] L7 Shareable lineups (the XII and overs in the URL, plus a share card)
- [ ] L8 India and the other T20I sides: the same model with an XI (no impact sub), the whole player pool
- [ ] L9 Free pick: build any XII from every current player

## Known limits

* Batting is strike rate only, with no cost for a wicket.
* Players with no T20 data since 2024 (six of the auction's buys) are rated at par.
