-- Who took each catch, stumping and run-out, from Cricsheet: the ball-by-ball feed names no fielders. Every format in one
-- table: match ids are unique across them, and a batter is out once an innings, so (match, innings, who was out) finds the
-- ball (delivery_details.p_out) and survives a match being loaded again. n numbers the fielders of one run-out.
-- Written nightly (scripts/load_cricsheet.py, scripts/sync_tests.py); scripts/backfill_wicket_fielders.py for old matches.
-- Undo: DROP TABLE wicket_fielders; DROP INDEX public.idx_dd_wickets, tests.idx_dd_wickets;
CREATE TABLE IF NOT EXISTS public.wicket_fielders (
    match_id    VARCHAR NOT NULL,
    inns        SMALLINT NOT NULL,
    out_pid     BIGINT NOT NULL,       -- ESPNcricinfo id of the batter out
    n           SMALLINT NOT NULL,     -- 1 for a catch or stumping
    kind        TEXT NOT NULL,         -- caught (caught and bowled too), stumped, run out
    pid         BIGINT,                -- the fielder's ESPNcricinfo id
    player      TEXT NOT NULL,
    substitute  BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (match_id, inns, out_pid, n)
);
CREATE INDEX IF NOT EXISTS idx_wicket_fielders_pid ON public.wicket_fielders (pid);

-- The wicket balls alone (about 3 in 100), to find a fielder's: his map took 3 s without it.
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_dd_wickets ON public.delivery_details (p_match, inns, p_out) WHERE dismissal IS NOT NULL;
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_dd_wickets ON tests.delivery_details (p_match, inns, p_out) WHERE dismissal IS NOT NULL;
