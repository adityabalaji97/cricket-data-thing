-- 049_fantasy_pool_players.sql (FANTASY_PLAN.md F11). Needs 048. The draft list keeps its own names and roles: players with no
-- counted match have none in player_roles, and a role must not change under a squad already drafted. Safe before the deploy: the
-- code before it ignores the new columns. Rolling back is ALTER TABLE fantasy_pool DROP COLUMN name, DROP COLUMN role, DROP
-- COLUMN gone.
ALTER TABLE fantasy_pool ADD COLUMN IF NOT EXISTS name TEXT;
ALTER TABLE fantasy_pool ADD COLUMN IF NOT EXISTS role TEXT CHECK (role IN ('WK', 'BAT', 'AR', 'BOWL'));
ALTER TABLE fantasy_pool ADD COLUMN IF NOT EXISTS gone BOOLEAN NOT NULL DEFAULT FALSE;  -- out of the tournament: stays with whoever has him, can't be picked
UPDATE fantasy_pool p SET name = r.name, role = r.role FROM player_roles r WHERE r.pid = p.pid AND p.name IS NULL;
ALTER TABLE fantasy_pool ALTER COLUMN name SET NOT NULL, ALTER COLUMN role SET NOT NULL;
