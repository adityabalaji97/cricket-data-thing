-- "The field" for the Compare page (services/sides_page.py): what each year's 150 busiest batters did, counted by kind of ball, so a page or a tap reads
-- these few hundred thousand counts and one player's balls instead of every ball ever bowled. Counts only, no names but the pool's.
-- Written nightly by scripts/build_field_cells.py (this year and last; --all for every year).
-- scope: 'strong' (major leagues, T20Is and ODIs between the top 12; every Test) or 'all' (T20s and ODIs, whoever plays).
-- Undo: DROP TABLE field_cells; DROP TABLE field_pool; DROP TABLE field_outs;
CREATE TABLE IF NOT EXISTS public.field_cells (
    fmt     TEXT NOT NULL,
    scope   TEXT NOT NULL,
    y       SMALLINT NOT NULL,
    hand    TEXT NOT NULL,      -- RHB or LHB: a batter is set against those who bat the same way round
    place   TEXT NOT NULL,      -- Tests: the country played in; T20s: the competition; ODIs: ''
    phase   TEXT NOT NULL,      -- powerplay, middle, death; in Tests new or old ball
    kind    TEXT NOT NULL,      -- pace or spin
    type    TEXT,               -- rap, lap, off, leg, sla, lws (services/matchup_page.py TYPES)
    length  TEXT,
    line    TEXT,               -- OFF, STUMPS, LEG: wide or not isn't kept, as the feed moved that edge in 2018
    shot    TEXT,               -- the family (services/shot_families.py); outside T20s a push counts as a block, not told apart before 2018
    zone    SMALLINT,           -- 1 to 8 by the batter's side, as a right-hander's
    b       INTEGER NOT NULL,   -- balls faced
    r       INTEGER NOT NULL,   -- runs off the bat
    w       INTEGER NOT NULL,   -- times out to the bowler or run out
    ss      INTEGER NOT NULL    -- squares of the runs
);
CREATE INDEX IF NOT EXISTS idx_field_cells ON public.field_cells (fmt, scope, hand, y);

CREATE TABLE IF NOT EXISTS public.field_pool (
    fmt     TEXT NOT NULL,
    scope   TEXT NOT NULL,
    y       SMALLINT NOT NULL,
    pid     BIGINT NOT NULL,
    PRIMARY KEY (fmt, scope, y, pid)
);

-- How the same batters were out.
CREATE TABLE IF NOT EXISTS public.field_outs (
    fmt     TEXT NOT NULL,
    scope   TEXT NOT NULL,
    y       SMALLINT NOT NULL,
    hand    TEXT NOT NULL,
    place   TEXT NOT NULL,
    way     TEXT NOT NULL,      -- Caught, Bowled, LBW, Run out, Stumped, Other
    n       INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_field_outs ON public.field_outs (fmt, scope, hand, y);
