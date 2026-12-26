-- Tests in tables of their own: tests.matches, tests.delivery_details, tests.batting_stats, tests.bowling_stats and
-- tests.partnership_stands, the same shape as the public ones. About 200 functions read the public tables without
-- saying which format they want; in a shared table they picked Tests up (IPL predictions, team form, ratings) and some
-- queries ran several times slower. A session reads these by putting `tests` first on its search_path
-- (database.format_tables, or PGOPTIONS for the scripts). Row ids come from the public sequences, so they stay unique.
-- Undo: DROP VIEW every_match; DROP SCHEMA every_format CASCADE; DROP SCHEMA tests CASCADE;
BEGIN;

CREATE SCHEMA IF NOT EXISTS tests;

CREATE TABLE IF NOT EXISTS tests.matches (LIKE public.matches INCLUDING ALL);
CREATE TABLE IF NOT EXISTS tests.delivery_details (LIKE public.delivery_details INCLUDING ALL);
CREATE TABLE IF NOT EXISTS tests.batting_stats (LIKE public.batting_stats INCLUDING ALL);
CREATE TABLE IF NOT EXISTS tests.bowling_stats (LIKE public.bowling_stats INCLUDING ALL);
CREATE TABLE IF NOT EXISTS tests.partnership_stands (LIKE public.partnership_stands INCLUDING ALL);

ALTER TABLE tests.matches ADD CONSTRAINT matches_are_tests CHECK (format = 'TEST');
ALTER TABLE tests.delivery_details ADD CONSTRAINT balls_are_tests CHECK (format = 'TEST');
ALTER TABLE tests.batting_stats ADD CONSTRAINT batting_stats_match_id_fkey FOREIGN KEY (match_id) REFERENCES tests.matches (id);
ALTER TABLE tests.bowling_stats ADD CONSTRAINT bowling_stats_match_id_fkey FOREIGN KEY (match_id) REFERENCES tests.matches (id);

-- Wickets at the non-striker's end, about 1,000 rows: every batter query looks for his own (services/nonstriker_outs.py)
-- and read the whole table to find them.
CREATE INDEX IF NOT EXISTS idx_test_nonstriker_outs ON tests.delivery_details (p_out)
    WHERE LOWER("out") = 'true' AND LOWER(COALESCE(bat_out, '')) = 'false';

-- Every format's matches, for the lists that show them side by side (services/recent_matches.py, match_browse.py).
CREATE OR REPLACE VIEW public.every_match AS
    SELECT id, date, venue, city, event_name, team1, team2, toss_winner, toss_decision, winner, outcome, player_of_match,
           overs, match_type, competition, format, gender, data_source FROM public.matches
    UNION ALL
    SELECT id, date, venue, city, event_name, team1, team2, toss_winner, toss_decision, winner, outcome, player_of_match,
           overs, match_type, competition, format, gender, data_source FROM tests.matches;

-- The same table names over both, for a query-builder question across every format: a session reads these with
-- every_format first on its search_path. A column added to a public table later must be added to its Test twin and here.
CREATE SCHEMA IF NOT EXISTS every_format;
CREATE OR REPLACE VIEW every_format.matches AS SELECT * FROM public.matches UNION ALL SELECT * FROM tests.matches;
CREATE OR REPLACE VIEW every_format.delivery_details AS
    SELECT * FROM public.delivery_details UNION ALL SELECT * FROM tests.delivery_details;
CREATE OR REPLACE VIEW every_format.batting_stats AS
    SELECT * FROM public.batting_stats UNION ALL SELECT * FROM tests.batting_stats;
CREATE OR REPLACE VIEW every_format.bowling_stats AS
    SELECT * FROM public.bowling_stats UNION ALL SELECT * FROM tests.bowling_stats;
CREATE OR REPLACE VIEW every_format.partnership_stands AS
    SELECT * FROM public.partnership_stands UNION ALL SELECT * FROM tests.partnership_stands;

COMMIT;
