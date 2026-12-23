-- 048_fantasy_draft.sql (FANTASY_PLAN.md F10). Needs 046. Additive: rolling back is DROP TABLE fantasy_swaps, fantasy_lineups,
-- fantasy_squads, fantasy_draft_picks, fantasy_seats, fantasy_drafts, fantasy_pool. A draft league is a fantasy_leagues row
-- with game = 'draft' and season = a key in services/fantasy_tournaments.py.

-- Who can be drafted. No rows for a tournament = it isn't on offer. Don't change `value` once a league has drafted: it
-- decides the default lineups.
CREATE TABLE IF NOT EXISTS fantasy_pool (
    game   TEXT NOT NULL,
    pid    BIGINT NOT NULL,                   -- player_identity.pid; no foreign key, it is rebuilt every night
    team   TEXT NOT NULL,                     -- as matches.team1/team2
    value  NUMERIC(4,1) NOT NULL,             -- the best first: who is picked for somebody who isn't there
    PRIMARY KEY (game, pid)
);

CREATE TABLE IF NOT EXISTS fantasy_drafts (
    league_id    BIGINT PRIMARY KEY REFERENCES fantasy_leagues (id) ON DELETE CASCADE,
    clock        INT NOT NULL,                -- seconds a pick
    rounds       SMALLINT NOT NULL,
    seats        BIGINT[] NOT NULL,           -- member ids in the order of the first round; it reverses each round
    started_at   TIMESTAMPTZ NOT NULL,
    turn         SMALLINT NOT NULL DEFAULT 0, -- turns finished, so also the number of the one being played, from 0
    turn_at      TIMESTAMPTZ NOT NULL,        -- when that turn began
    due_at       TIMESTAMPTZ NOT NULL,        -- when its time runs out
    finished_at  TIMESTAMPTZ,
    swaps_done   SMALLINT NOT NULL DEFAULT 1  -- the last week whose swaps have been decided
);

CREATE TABLE IF NOT EXISTS fantasy_seats (
    member_id  BIGINT PRIMARY KEY REFERENCES fantasy_members (id) ON DELETE CASCADE,
    wishlist   BIGINT[] NOT NULL DEFAULT '{}', -- best first
    autopilot  BOOLEAN NOT NULL DEFAULT FALSE, -- pick for them as soon as their turn comes
    missed     SMALLINT NOT NULL DEFAULT 0     -- turns in a row their time ran out
);

CREATE TABLE IF NOT EXISTS fantasy_draft_picks (
    league_id  BIGINT NOT NULL REFERENCES fantasy_leagues (id) ON DELETE CASCADE,
    turn       SMALLINT NOT NULL,
    member_id  BIGINT NOT NULL REFERENCES fantasy_members (id) ON DELETE CASCADE,
    pid        BIGINT NOT NULL,
    auto       BOOLEAN NOT NULL,
    picked_at  TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (league_id, turn),
    UNIQUE (league_id, pid)
);

-- Who owns whom, by week: from from_week to to_week, both included; to_week NULL = still.
CREATE TABLE IF NOT EXISTS fantasy_squads (
    league_id  BIGINT NOT NULL REFERENCES fantasy_leagues (id) ON DELETE CASCADE,
    member_id  BIGINT NOT NULL REFERENCES fantasy_members (id) ON DELETE CASCADE,
    pid        BIGINT NOT NULL,
    from_week  SMALLINT NOT NULL,
    to_week    SMALLINT,
    PRIMARY KEY (league_id, pid, from_week),
    CHECK (to_week IS NULL OR to_week >= from_week)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_fantasy_squads_one_owner ON fantasy_squads (league_id, pid) WHERE to_week IS NULL;
CREATE INDEX IF NOT EXISTS idx_fantasy_squads_member ON fantasy_squads (member_id);

-- The 11 who play, then the bench in order. A week with no row uses the last one before it.
CREATE TABLE IF NOT EXISTS fantasy_lineups (
    member_id  BIGINT NOT NULL REFERENCES fantasy_members (id) ON DELETE CASCADE,
    week       SMALLINT NOT NULL,
    pids       BIGINT[] NOT NULL,
    PRIMARY KEY (member_id, week)
);

-- What somebody would like to swap for a week, best first; at most one goes through.
CREATE TABLE IF NOT EXISTS fantasy_swaps (
    member_id   BIGINT NOT NULL REFERENCES fantasy_members (id) ON DELETE CASCADE,
    week        SMALLINT NOT NULL,            -- the first week the new player counts
    rank        SMALLINT NOT NULL,
    pid_in      BIGINT NOT NULL,
    pid_out     BIGINT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'done', 'missed')),
    PRIMARY KEY (member_id, week, rank)
);
