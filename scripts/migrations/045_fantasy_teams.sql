-- 045_fantasy_teams.sql (FANTASY_PLAN.md F5). Needs 043 (users). Additive: rolling back is DROP TABLE fantasy_team_players,
-- fantasy_teams. Deleting an account deletes its teams.
CREATE TABLE IF NOT EXISTS fantasy_teams (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    game        TEXT NOT NULL,                -- 'year'
    season      TEXT NOT NULL,                -- '2027'
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, game, season)
);

-- Who was in the 11 and when, so a transfer never rewrites the past: a player scores from from_day to to_day, both
-- included (IST match days); to_day NULL = still in it.
CREATE TABLE IF NOT EXISTS fantasy_team_players (
    team_id     BIGINT NOT NULL REFERENCES fantasy_teams (id) ON DELETE CASCADE,
    pid         BIGINT NOT NULL,              -- player_identity.pid; no foreign key, it is rebuilt every night
    price       NUMERIC(3,1) NOT NULL,        -- what he cost when picked
    from_day    DATE NOT NULL,
    to_day      DATE,
    PRIMARY KEY (team_id, pid, from_day),
    CHECK (to_day IS NULL OR to_day >= from_day)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_fantasy_team_players_now ON fantasy_team_players (team_id, pid) WHERE to_day IS NULL;
