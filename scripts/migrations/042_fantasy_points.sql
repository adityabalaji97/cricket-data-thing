-- 042_fantasy_points.sql (FANTASY_PLAN.md F2). Additive: rolling back is DROP TABLE. (041 is taken by the unmerged
-- branch feat/cricsheet-provisional-metrics.)
--
-- match_fielding: everyone in each match's XI (and impact subs) with the catches, stumpings and run-outs Cricsheet
-- credits him with. The ball-by-ball feed names no fielders, and the loader's `deliveries` rows are dropped once the
-- feed has a match. Everyone has a row, zeros included, so rows for a match mean Cricsheet has published it, and a
-- player who did nothing is known to have played. pid is the ESPNcricinfo id from Cricsheet's register (NULL when the
-- register has none). Written by scripts/load_cricsheet.py nightly; scripts/backfill_match_players.py for old matches.
CREATE TABLE IF NOT EXISTS match_fielding (
    match_id         VARCHAR NOT NULL,
    cricsheet_id     TEXT NOT NULL,
    pid              BIGINT,
    team             TEXT NOT NULL,
    player           TEXT NOT NULL,
    catches          SMALLINT NOT NULL DEFAULT 0,
    stumpings        SMALLINT NOT NULL DEFAULT 0,
    run_outs_direct  SMALLINT NOT NULL DEFAULT 0,   -- the only fielder named
    run_outs_shared  SMALLINT NOT NULL DEFAULT 0,   -- one of two or more
    PRIMARY KEY (match_id, cricsheet_id)
);

-- fantasy_points: one row per player per counted match, shared by every league (services/fantasy_scoring.py). No foreign
-- keys: player_identity is emptied and rebuilt every night. No row for a match = pending, never 0.
CREATE TABLE IF NOT EXISTS fantasy_points (
    match_id          VARCHAR NOT NULL,
    pid               BIGINT NOT NULL,               -- player_identity.pid
    match_date        DATE NOT NULL,                 -- matches.date (local to the ground, not the IST match day)
    competition       TEXT NOT NULL,                 -- canonical (services/competition_aliases.py)
    team              TEXT NOT NULL,
    impact            NUMERIC(8,2),                  -- NULL until the match has its Primer metrics
    classic           NUMERIC(7,1) NOT NULL,
    classic_complete  BOOLEAN NOT NULL,              -- false until Cricsheet's fielding is in
    breakdown         JSONB NOT NULL,                -- parts of both scores; each adds up to its total
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (match_id, pid)
);
CREATE INDEX IF NOT EXISTS idx_fantasy_points_pid ON fantasy_points (pid, match_date);
CREATE INDEX IF NOT EXISTS idx_fantasy_points_date ON fantasy_points (match_date);
