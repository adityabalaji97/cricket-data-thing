import { shapeAnswer } from '../answerShape';
import { queryChips, removeChip } from '../qbWords';

const years = [
  { year: 2023, balls: 208, runs: 235, strike_rate: 113, wickets: 5, dot_percentage: 27 },
  { year: 2024, balls: 275, runs: 368, strike_rate: 134, wickets: 6, dot_percentage: 29 },
];

test('a by-year result is a line, read from first to last year', () => {
  const a = shapeAnswer(years, { batters: ['Virat Kohli'] }, ['year']);
  expect(a.type).toBe('time');
  expect(a.chart.visual).toBe('metric_lines');
  expect(a.sentence.map(([t]) => t).join('')).toContain('134 in 2024, from 113 in 2023');
});

test('a group with one value is dropped (by batter when one batter is named)', () => {
  const rows = years.map((r) => ({ ...r, batter: 'Virat Kohli' }));
  expect(shapeAnswer(rows, { batters: ['Virat Kohli'] }, ['batter', 'year']).type).toBe('time');
});

test('bowlers rank by economy, cheapest first, unless the question asks for wickets', () => {
  const rows = [
    { bowler: 'A', balls: 60, runs: 90, wickets: 2 },
    { bowler: 'B', balls: 60, runs: 70, wickets: 5 },
    { bowler: 'C', balls: 10, runs: 5, wickets: 0 },
  ];
  const econ = shapeAnswer(rows, { leagues: ['IPL'] }, ['bowler']);
  expect(econ.type).toBe('ranked');
  expect(econ.rows.map((r) => r.label)).toEqual(['B', 'A']);   // C under the 30-ball floor
  const wkts = shapeAnswer(rows, { leagues: ['IPL'] }, ['bowler'], 'wickets');
  expect(wkts.rows[0].label).toBe('B');
});

test('chips read the query in words, and removing one clears it', () => {
  const f = { batters: ['Virat Kohli'], bowl_kind: ['spin bowler'], start_date: '2023-01-01', over_min: 0, over_max: 5 };
  const chips = queryChips(f, ['year']);
  expect(chips.map((c) => c.label)).toEqual(['Virat Kohli', 'since 2023', 'v spin', 'overs 1-6', 'by year']);
  const n = removeChip(f, ['year'], chips.find((c) => c.key === 'overs'));
  expect(n.filters.over_min).toBeNull();
});

test('pace v spin at a ground compares runs an over, not wicket counts', () => {
  const rows = [
    { bowl_kind: 'pace bowler', balls: 436, runs: 350, wickets: 16 },
    { bowl_kind: 'spin bowler', balls: 74, runs: 70, wickets: 2 },
  ];
  const a = shapeAnswer(rows, { venue: 'Sky Stadium, Wellington' }, ['bowl_kind'], 'wickets');
  expect(a.type).toBe('bars');
  expect(a.measure).toBe('economy');
  expect(a.sentence.map(([t]) => t).join('')).toContain('pace went for 4.82 an over, spin 5.68');
});

test('scoring zones are a wheel by share of runs, zone 0 left off, overs 1-50 not a chip', () => {
  const rows = [
    { wagon_zone: 6, balls: 311, runs: 300, strike_rate: 96 },
    { wagon_zone: 3, balls: 274, runs: 320, strike_rate: 117 },
    { wagon_zone: 1, balls: 45, runs: 99, strike_rate: 220 },
    { wagon_zone: 0, balls: 121, runs: 0, strike_rate: 0 },
  ];
  const a = shapeAnswer(rows, { batters: ['Shubman Gill'] }, ['wagon_zone'], null, 'RHB');
  expect(a.type).toBe('zones');
  expect(a.zones.map((z) => z.zone)).toEqual([6, 3, 1]);
  expect(a.sentence.map(([t]) => t).join('')).toContain('most runs through midwicket');
  expect(queryChips({ over_min: 0, over_max: 49 }, []).map((c) => c.key)).not.toContain('overs');
});

test('a year under 30 balls stays in the list but is left off the line and the claim', () => {
  const rows = [{ year: 2020, balls: 1, runs: 1, strike_rate: 100 }, ...years];
  const a = shapeAnswer(rows, { batters: ['Rinku Singh'] }, ['year']);
  expect(a.chart.payload.series[0].points.map((p) => p.x)).toEqual([2023, 2024]);
  expect(a.sentence.map(([t]) => t).join('')).toContain('from 113 in 2023');
  expect(a.rows.map((r) => r.label)).toEqual(['2020', '2023', '2024']);
  expect(a.note).toMatch(/under 30 balls/);
});

test('the claim and the line round the same value', () => {
  const rows = [{ year: 2024, balls: 200, runs: 300, strike_rate: 150.2 }, { year: 2025, balls: 200, runs: 323, strike_rate: 161.4999 }];
  const a = shapeAnswer(rows, { batters: ['Rinku Singh'] }, ['year']);
  const y = a.chart.payload.series[0].points[1].y;
  expect(a.sentence.map(([t]) => t).join('')).toContain(`strike rate ${Math.round(y)} in 2025`);
});

test('a ranking whose top two are close calls them level, not a leader', () => {
  const close = [
    { batter: 'Jos Buttler', balls: 930, runs: 1423, strike_rate: 153.0 },
    { batter: 'Dhruv Jurel', balls: 687, runs: 1043, strike_rate: 151.8 },
  ];
  const a = shapeAnswer(close, { batters: ['Dhruv Jurel', 'Jos Buttler'] }, ['batter']);
  expect(a.sentence.map(([t]) => t).join('')).toBe('Jos Buttler and Dhruv Jurel are level: strike rate 153 and 152.');
  const apart = [{ ...close[0], strike_rate: 160 }, close[1]];
  expect(shapeAnswer(apart, {}, ['batter']).sentence.map(([t]) => t).join('')).toContain('Jos Buttler leads');
});

test('a single year under the floor is "not counted", not "left off the line"', () => {
  const rows = [{ year: 2020, balls: 1, runs: 1, strike_rate: 100 }, years[0]];
  expect(shapeAnswer(rows, { batters: ['Rinku Singh'] }, ['year']).note).toMatch(/not counted/);
});

test('one row states its value with its scope, not "X leads"', () => {
  const rows = [{ batter: 'Virat Kohli', balls: 2697, runs: 3370, strike_rate: 124.95, wickets: 90 }];
  const a = shapeAnswer(rows, { batters: ['Virat Kohli'], leagues: ['IPL'], bowl_kind: ['spin bowler'] }, ['batter']);
  expect(a.type).toBe('single');
  expect(a.chart).toBeUndefined();
  expect(a.sentence.map(([t]) => t).join('')).toBe('Virat Kohli, IPL, v spin: strike rate 125 from 2,697 balls, 3,370 runs.');
});

test('Impact ranks with signs, lists the whole ranking in order, and is picked from the question', () => {
  const { measureAsked } = require('../answerShape');
  const rows = Array.from({ length: 14 }, (_, i) => ({ batter: `P${i}`, balls: 400, runs: 500, impact: 100 - i * 12 }));
  const a = shapeAnswer(rows, { batting_teams: ['RCB'] }, ['batter'], 'impact');
  expect(a.measure).toBe('impact');
  expect(a.rows).toHaveLength(14);
  expect(a.rows[0].value).toBe('+100.0');
  expect(a.rows.map((r) => r.rank)).toEqual([...Array(14).keys()].map((i) => i + 1));
  expect(a.rows[13].value).toBe('−56.0');
  expect(a.sentence.map(([t]) => t).join('')).toContain('leads: Impact +100.0');
  expect(measureAsked('Highest impact in IPL since 2015 for RCB batters')).toBe('impact');
  expect(measureAsked('most WPA for MI')).toBe('wpa');
  expect(measureAsked('win probability added by Bumrah')).toBe('wpa');
  expect(measureAsked('strike rate in the impact player era')).toBe('strike_rate');
  expect(measureAsked('Kohli in the impact player era')).toBeNull();
});

test('a Test or cross-format batting answer leads with the average', () => {
  const rows = [{ format: 'TEST', balls: 16608, runs: 9230, wickets: 197, average: 46.85, strike_rate: 55.6 },
    { format: 'T20', balls: 2554, runs: 3665, wickets: 78, average: 46.99, strike_rate: 143.5 }];
  const f = { batters: ['Virat Kohli'] };
  expect(shapeAnswer(rows, f, ['format'], null, null, 'ALL').measure).toBe('average');
  expect(shapeAnswer(rows, f, ['format'], null, null, 'T20').measure).toBe('strike_rate');
  expect(JSON.stringify(shapeAnswer(rows, f, ['format'], null, null, 'ALL'))).toContain('Tests');
});

// Virat Kohli in Tests by line and length (27 Dec 2026): never out to some of them, so no average there.
const cell = (line, length, balls, runs, wickets) => ({ line, length, balls, runs, wickets, average: wickets ? runs / wickets : null, strike_rate: (100 * runs) / balls });
const KOHLI = [cell('OUTSIDE_OFFSTUMP', 'GOOD_LENGTH', 4269, 1650, 64), cell(null, null, 3437, 1737, 37), cell('ON_THE_STUMPS', 'GOOD_LENGTH', 2143, 1152, 17),
  cell('ON_THE_STUMPS', 'FULL', 955, 730, 3), cell('DOWN_LEG', 'GOOD_LENGTH', 226, 148, 0)];

test('a pitch map in Tests: no average where he was never out, and colours set against his average', () => {
  const a = shapeAnswer(KOHLI, { batters: ['Virat Kohli'] }, ['line', 'length'], null, null, 'TEST');
  expect(a.type).toBe('pitch');
  const { cells, metric } = a.chart.payload;
  expect(cells.find((c) => c.line === 'DOWN_LEG').value).toBeNull();
  expect(metric.mid).toBeCloseTo((1650 + 1152 + 730 + 148) / 84, 1);
  const said = a.sentence.map(([t]) => t).join('');
  expect(said).toContain('67.8');       // not the 243 from three dismissals
  expect(a.rows.find((r) => r.detail.includes('226 balls')).value).toBe('–');
  expect(a.note).toContain('never dismissed');
});

test.each([[['phase']], [['year']], [['batter']], [['phase', 'bowl_kind']]])('no shape breaks on a missing average: %j', (g) => {
  const rows = [{ phase: 'new_ball', year: 2020, batter: 'A', bowl_kind: 'pace bowler', balls: 60, runs: 40, wickets: 0, average: null },
    { phase: 'old_ball', year: 2021, batter: 'B', bowl_kind: 'spin bowler', balls: 90, runs: 50, wickets: 1, average: 50 },
    { phase: 'second_new_ball', year: 2022, batter: 'C', bowl_kind: 'spin bowler', balls: 80, runs: 60, wickets: 2, average: 30 }];
  const a = shapeAnswer(rows, {}, g, null, null, 'TEST');
  expect(a.sentence.map(([t]) => t).join('')).not.toMatch(/NaN|null|undefined/);
  expect(shapeAnswer(rows.slice(0, 1).concat(rows.slice(0, 1)), {}, g, null, null, 'TEST').type).toBeTruthy();
});
