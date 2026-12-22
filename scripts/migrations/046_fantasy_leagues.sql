-- 046_fantasy_leagues.sql (FANTASY_PLAN.md F6). Needs 043 (users) and 045. Additive: rolling back is DROP TABLE
-- fantasy_members, fantasy_leagues.
CREATE TABLE IF NOT EXISTS fantasy_leagues (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT NOT NULL,
    game        TEXT NOT NULL,
    season      TEXT NOT NULL,
    code        TEXT NOT NULL UNIQUE,         -- in the invite link; whoever has it can join
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- The earliest member runs the league (there is no owner column to be left pointing at someone who has gone). team_name is
-- all other members see of a person.
CREATE TABLE IF NOT EXISTS fantasy_members (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    league_id   BIGINT NOT NULL REFERENCES fantasy_leagues (id) ON DELETE CASCADE,
    user_id     BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    team_name   TEXT NOT NULL,
    joined_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (league_id, user_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_fantasy_members_name ON fantasy_members (league_id, lower(team_name));
CREATE INDEX IF NOT EXISTS idx_fantasy_members_user ON fantasy_members (user_id);
