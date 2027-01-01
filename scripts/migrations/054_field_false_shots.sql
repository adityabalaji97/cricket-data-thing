-- False shots in the field's counts (053), for Tests and ODIs on the Compare page: balls where the batter's control was marked, and those he wasn't in control of.
-- Kept for T20s too but not used there: the marking changed (12% of balls in 2015, 27% in 2026).
-- Fill with scripts/build_field_cells.py --all. Undo: ALTER TABLE field_cells DROP COLUMN f, DROP COLUMN n;
ALTER TABLE public.field_cells ADD COLUMN IF NOT EXISTS f INTEGER NOT NULL DEFAULT 0;   -- not in control: missed, edged or mistimed
ALTER TABLE public.field_cells ADD COLUMN IF NOT EXISTS n INTEGER NOT NULL DEFAULT 0;   -- control marked
