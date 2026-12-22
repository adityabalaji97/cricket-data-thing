-- 047_fantasy_captains.sql (FANTASY_PLAN.md F7). Needs 045. Additive: rolling back is DROP TABLE fantasy_captain_orders,
-- fantasy_captains, fantasy_fixtures.

-- When each counted match starts, from ESPN (scripts/sync_fantasy_fixtures.py), whose ids are matches.id. match_day is the
-- IST date of the start: the day captains are set for and players score on.
CREATE TABLE IF NOT EXISTS fantasy_fixtures (
    match_id     TEXT PRIMARY KEY,
    starts_at    TIMESTAMPTZ NOT NULL,
    match_day    DATE NOT NULL,
    competition  TEXT NOT NULL,               -- as fantasy_points.competition
    team1        TEXT NOT NULL,               -- as matches.team1/team2
    team2        TEXT NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_fantasy_fixtures_day ON fantasy_fixtures (match_day);

-- The captain a person chose for a day. set_at is checked against his first ball when the day is scored, so a late write
-- can never count (services/fantasy_captains.captain_on).
CREATE TABLE IF NOT EXISTS fantasy_captains (
    team_id  BIGINT NOT NULL REFERENCES fantasy_teams (id) ON DELETE CASCADE,
    day      DATE NOT NULL,
    pid      BIGINT NOT NULL,
    set_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (team_id, day)
);

-- Who takes over when nobody was chosen, or the one chosen doesn't play: the highest in the order who does. Kept by the day
-- it applies from, so changing it never rewrites a day already played.
CREATE TABLE IF NOT EXISTS fantasy_captain_orders (
    team_id   BIGINT NOT NULL REFERENCES fantasy_teams (id) ON DELETE CASCADE,
    from_day  DATE NOT NULL,
    pids      BIGINT[] NOT NULL,
    PRIMARY KEY (team_id, from_day)
);
