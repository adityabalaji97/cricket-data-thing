// The two example chips, on one line under the ask box. A hand-kept list, never visitors' raw text: it is the most-viewed spot on the
// site. Each is a question people asked, with a stored query checked to answer it, so a tap opens the answer without a model call.
// `say` is the chip; the two of a day must fit a phone together (askExamples.test.js). Owner: curate this list.
const q = (say, label, search) => ({ say, q: label, to: `/query?${search}&q=${encodeURIComponent(label)}` });
export const EXAMPLES = [
  q('Kohli home v away', 'Kohli home v away in Tests', 'batters=Virat+Kohli&group_by=home_away&fmt=mens-test'),
  q('Rinku v pace', 'Rinku Singh vs pace', 'batters=Rinku+Singh&bowl_kind=pace+bowler&group_by=year&fmt=mens-t20'),
  q('Bumrah, second new ball', 'Bumrah with the second new ball', 'bowlers=Jasprit+Bumrah&dimension_filters=test_phase%3Aeq%3Asecond_new_ball&group_by=year&fmt=mens-test'),
  q('Gill by phase', 'Shubman Gill since 2024, by phase', 'batters=Shubman+Gill&start_date=2024-01-01&group_by=phase&fmt=mens-t20'),
  q('Samson v pace', 'Sanju Samson vs pace', 'batters=Sanju+Samson&bowl_kind=pace+bowler&group_by=year&fmt=mens-t20'),
  q('Tilak at the death', 'Tilak Varma at the death, by length', 'batters=Tilak+Varma&over_min=15&over_max=19&group_by=length&fmt=mens-t20'),
  q('Jurel v Buttler', 'Jurel vs Buttler, IPL since 2024', 'batters=Dhruv+Jurel&batters=Jos+Buttler&leagues=IPL&start_date=2024-01-01&group_by=batter&fmt=mens-t20'),
  q('NZ at the death', 'New Zealand bowling at the death since 2024', 'bowling_teams=New+Zealand&start_date=2024-01-01&over_min=15&over_max=19&group_by=bowler&fmt=mens-t20'),
];

// Two a day, in IST, cycling through the list.
export const examplesFor = (now = Date.now(), n = 2) => {
  const start = (Math.floor((now + 5.5 * 3600e3) / 864e5) * n) % EXAMPLES.length;
  return Array.from({ length: n }, (_, i) => EXAMPLES[(start + i) % EXAMPLES.length]);
};
