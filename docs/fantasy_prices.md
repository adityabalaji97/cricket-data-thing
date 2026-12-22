# Fantasy prices: the model and the test

FANTASY_PLAN.md F4, 22 Dec 2026. Code: `services/fantasy_prices.py`. Backtest: `scripts/analysis/fantasy_price_test.py`.

## What the data says

41,000 player-matches in counted competitions, 2024-26.

- **Impact shows skill slowly.** One match varies by 13.5 runs (standard deviation); players truly differ by about 2 a match.
  It takes about 42 matches before a record says as much about the player as about luck.
- **One year predicts the next weakly.** Impact a match, 15+ matches in both years: 0.15 from 2025 to 2026, and 0.25 once
  the competition is allowed for (0.25 and 0.36 from 2024 to 2025). Matches played: 0.79.
- **The league matters.** Impact a match against the same players elsewhere: IPL -2.1, T20I and PSL -0.7, ILT20 and SA20 -0.4,
  BBL -0.3, MLC +0.1, LPL +0.3, CPL +0.9, T20 Blast +1.9, BPL +2.5, Super Smash +2.9.

So over a year the game is roughly half skill, half luck for one player. Nobody can buy a sure thing.

## The price

1. Take each match's Impact less its league's level; weight the last 12 months 1, the 12 before 0.5, the 12 before that 0.25.
2. Pull the average toward zero as if 42 more ordinary matches were added, then put his own leagues' levels back.
3. Multiply by the matches expected next year (0.61 x last 12 months + 0.17 x the 12 before + 0.83), adding 2 a match for
   turning up.
4. Rank within role: `5 + 7.5 x share^3.2`, to the nearest half. 5.0 to 12.5; the cheapest 11 cost 55.

The plan's first draft was `Impact x m/(m+15) + 2m` on one year, with no allowance for the league.

## The test

Price everyone on what was known on 1 January, then build 1,000 random legal teams and score them on that year.

| | 2026: first draft | 2026: this model | 2025: first draft | 2025: this model |
|---|---|---|---|---|
| Price v later Impact per credit (0 is ideal) | +0.13 | +0.08 | +0.15 | +0.13 |
| Price v matches played | +0.59 | +0.58 | +0.58 | +0.56 |
| Random teams' Impact: average (sd) | +25 (230) | -7 (205) | -8 (208) | -6 (205) |
| The 50 teams the model liked best beat this share of the rest | 59% | 50% | 53% | 61% |

- **Passes the plan's test:** price and later Impact per credit are nearly unrelated in both years.
- **The two formulas test about the same.** This one is used because its parts have evidence behind them, not because it won.
- **No single obvious team, as far as this can show.** One team built greedily on expected Impact beat 93% of random teams in
  2026 and 40% in 2025. With the first draft it was 100% and 63%. One team a year is too few to conclude more.

## Limits

- The league levels and the 42 and 0.61 constants were measured on 2024-26, so the 2026 and 2025 tests aren't fully blind.
- Expected matches come from past ones: nothing knows about injuries, retirements, squads or the 2027 calendar.
- Blast and Super Smash players are dear because they earn more raw Impact, more often. Well-known players with few T20s are
  cheap: Virat Kohli 8.5.
- 2027 has no men's T20 World Cup, so 2026's T20I counts may run high.
