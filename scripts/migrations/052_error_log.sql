-- What failed and why, so a fault shows in the usage report and not only to whoever met it: on 28 Dec 2026 team pages were
-- timing out, for up to three weeks, and the only record was Heroku's last two hours of log.
-- error_log: the API's own failures (services/error_log.py). Browser ones are app_events rows named client_error, and the
-- connector's reason goes on its mcp_call_log row. Nothing about who: no address, no id. Pruned at 90 days, as those are.
-- Run before deploying the code that writes it. Undo: DROP TABLE error_log; ALTER TABLE mcp_call_log DROP COLUMN error;
CREATE TABLE IF NOT EXISTS error_log (
    id      BIGSERIAL PRIMARY KEY,
    ts      TIMESTAMPTZ NOT NULL DEFAULT now(),
    source  VARCHAR(16) NOT NULL,   -- api, page (a page built in the background), query (one finished in the background)
    place   VARCHAR(200) NOT NULL,  -- the route ('/player/{player_name}/cards') or the kind of page
    status  SMALLINT,
    error   VARCHAR(300),
    ms      INTEGER,
    detail  JSONB                   -- what was asked for, enough to try it again
);
CREATE INDEX IF NOT EXISTS idx_error_log_ts ON error_log (ts);
ALTER TABLE mcp_call_log ADD COLUMN IF NOT EXISTS error VARCHAR(300);
