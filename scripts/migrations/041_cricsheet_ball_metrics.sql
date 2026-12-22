-- 041: T20 Primer metrics scored from Cricsheet balls (`deliveries`), for the men's T20s the
-- ball-by-ball feed does not cover, and the checks that compare provisional ones with the feed.
--
-- Two kinds of rows, both from `compute_primer_metrics.py cricsheet` with the stored models:
--   * provisional = TRUE: a recent match Cricsheet has and the feed has not delivered yet
--     (matches.data_source = 'cricsheet'), so the scorecard shows Impact and WPA straight away.
--     When the feed has the match, the sync drops its `deliveries` rows and the nightly incremental
--     run scores the feed's balls into ball_metrics; `compute_primer_metrics.py verify` then compares
--     the two by innings, batter and bowler, records the result in cricsheet_metric_checks and deletes
--     the provisional rows of matches that agree (rows of matches that differ stay for inspection).
--     Player names are stored on each row because the `deliveries` rows are gone by then.
--   * provisional = FALSE: a pre-2015 match (2005-2014), which only Cricsheet has. Kept for good.
--
-- cricsheet_innings_targets keeps what Cricsheet's files say about a chase that `deliveries` cannot:
-- the target and the overs it was set over, revised in a rain-hit game. scripts/load_cricsheet.py writes
-- it for each match it loads; scripts/backfill_cricsheet_targets.py fills it for matches loaded before.
--
-- Apply to the local DB first, then production, before deploying code that reads these tables.

CREATE TABLE IF NOT EXISTS cricsheet_ball_metrics (
    delivery_id  INTEGER PRIMARY KEY,   -- deliveries.id
    p_match      VARCHAR NOT NULL,      -- matches.id, the same id the feed uses
    provisional  BOOLEAN NOT NULL,
    inns         SMALLINT NOT NULL,
    seq          SMALLINT NOT NULL,     -- delivery number within the innings, from 1
    over         SMALLINT NOT NULL,
    ball         SMALLINT NOT NULL,
    bat          VARCHAR,
    bowl         VARCHAR,
    team_bat     VARCHAR,
    wide         SMALLINT NOT NULL DEFAULT 0,
    noball       SMALLINT NOT NULL DEFAULT 0,
    out          BOOLEAN NOT NULL DEFAULT FALSE,
    exp_runs     REAL,
    exp_wkts     REAL,
    raa          REAL,
    waa          REAL,
    impact       REAL,
    wp_before    REAL,
    wp_after     REAL,
    wpa          REAL,
    leverage     REAL,
    par          REAL,
    version      SMALLINT NOT NULL,
    scored_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_cricsheet_ball_metrics_match ON cricsheet_ball_metrics (p_match);

CREATE TABLE IF NOT EXISTS cricsheet_metric_checks (
    p_match                 VARCHAR PRIMARY KEY,
    checked_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    status                  VARCHAR NOT NULL,   -- 'match' | 'rain' | 'differs' | 'balls_differ'
    balls_cricsheet         INTEGER,
    balls_feed              INTEGER,
    par_cricsheet           REAL,
    par_feed                REAL,
    max_batter_impact_diff  REAL,
    max_bowler_impact_diff  REAL,
    max_batter_wpa_diff     REAL,
    max_bowler_wpa_diff     REAL,
    detail                  JSONB
);

CREATE TABLE IF NOT EXISTS cricsheet_innings_targets (
    match_id      VARCHAR NOT NULL,     -- matches.id
    innings       SMALLINT NOT NULL,
    target_runs   INTEGER NOT NULL,
    target_balls  INTEGER NOT NULL,     -- the overs the target was set over, in balls
    added_at      TIMESTAMPTZ NOT NULL DEFAULT now(),   -- a match scored before its target arrived is rescored
    PRIMARY KEY (match_id, innings)
);
