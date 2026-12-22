-- 044_roles_prices.sql (FANTASY_PLAN.md F4). Additive: rolling back is DROP TABLE fantasy_prices, player_roles.
-- No foreign keys to player_identity: it is emptied and rebuilt every night.
CREATE TABLE IF NOT EXISTS player_roles (
    pid         BIGINT PRIMARY KEY,          -- player_identity.pid (ESPNcricinfo's id)
    name        TEXT NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('WK', 'BAT', 'AR', 'BOWL')),
    country     TEXT,                        -- ESPN's national side, for the year game's limit; NULL = can't be picked there
    reviewed    BOOLEAN NOT NULL DEFAULT FALSE,  -- the owner has settled role and country: rebuilds leave them alone
    basis       JSONB NOT NULL,              -- ESPN's label and the counts the role came from
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS fantasy_prices (
    game        TEXT NOT NULL,               -- 'year'
    season      TEXT NOT NULL,               -- '2027'
    pid         BIGINT NOT NULL,
    price       NUMERIC(3,1) NOT NULL CHECK (price > 0),
    basis       JSONB NOT NULL,              -- expected matches and Impact behind it
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (game, season, pid)
);
