# cricket-data-thing (Hindsight)

Cricket stats app: FastAPI + Postgres (Heroku) backend, React/MUI frontend on Vercel
(hindsightcricket.com). Hero features are the **query builder**, **match preview** and
**scorecard**.

## Plans

Feature plans live as `*_PLAN.md` files in the repo root (multi-format expansion:
[MULTI_FORMAT_PLAN.md](MULTI_FORMAT_PLAN.md), with its log in
[MULTI_FORMAT_DEV_LOG.md](MULTI_FORMAT_DEV_LOG.md)). When working on a plan's chunk, read its
plan first and record what you changed there: Claude Code and Codex both work in this repo,
so an unrecorded change is a lost change.

## Visual rules (every chart, card, Reel and page)

Source: the owner's "LLM UI Smells" gist (https://gist.github.com/birep/bb865b2799d3f86d55fde62d7911afbb).
If a design choice only exists to show it could be made, cut it. Check every new visual against:

* **No eyebrows.** No small uppercase, letter-spaced label above a headline. Context that matters goes in
  the headline, the note or the footer scope.
* **No monospace furniture.** Labels, sub-labels, keys and footers use the sans with tabular numbers, in
  sentence case. Monospace only for real code or terminal output.
* **No boxes for structure.** No bordered panels or cards inside cards; separate with spacing or one divider
  rule. Mark the subject with colour (accent name, ringed mark), not a box around the row.
* **Badges only for exceptional state.** No decorative pills, "LIVE"/"verified" tags or pulsing dots. Team
  colour chips only where they identify a side.
* **Plain, literal copy.** No marketing verbs (elevate, unlock, supercharge), no emoji in headings or controls,
  no shorthand needing a footnote ("g = games"), nothing about how it was built.
* **Motivated motion only.** Things animate in the order they happened (ball by ball, over by over) or to
  show a state change. No glows, gradients, pulses, parallax, zooms or count-ups for show.
* **One accent on high-contrast neutrals.** No purple/aurora gradients, no glassmorphism, no "tasteful"
  cream-and-serif over-correction.

## Local development

All work is developed and verified locally before anything reaches git or Heroku.

```bash
scripts/dev/setup_local_db.sh        # build hindsight_local from a subset of production
scripts/dev/run_local_api.sh         # API on :8000 against the local DB
npm start                            # frontend on :3000
python scripts/regression_snapshot.py check   # diff hero endpoints against frozen goldens
```

Run the golden `check` after every backend change: men's T20 output must stay bit-identical as
other formats are added.

## Landmines

* **Never run `cleanup_non_t20.py`.** It deletes any match with more than 260 deliveries — that is
  every ODI and every Test.
* **`.env` holds the production database URL.** Never repoint it at localhost. Local runs export
  `DATABASE_URL` instead, which wins because `load_dotenv()` in `database.py` never overrides an
  exported variable.
* **The `DeliveryDetails` model in `models.py` is stale** and does not match the live table.
  `scripts/recreate_delivery_details.sql` is authoritative.
* **`delivery_details.date` is entirely NULL.** The populated column is `match_date`
  (varchar, ISO `YYYY-MM-DD`).
* **`matches.match_type` means `'league'`/`'international'`,** not the cricket format. Format lives
  in the new `format` column.
* The `/cricket-data-thing/` subdirectory is a stale vendored copy of the app — ignore it.
* There is **no migration framework**. Schema changes are hand-written SQL in `scripts/migrations/`,
  applied to the local DB first and to production as an explicit promotion step.
