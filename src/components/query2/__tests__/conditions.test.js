import { conditionValue, fieldersOf, forFielding, forFormat, groupChipsFor, phaseOf, queryChips, removeChip, withCondition, withFielders, withPhase } from '../qbWords';
import { shapeAnswer } from '../answerShape';

const f = { batters: ['Virat Kohli'], dimension_filters: ['batter_ball_number:lte:10'] };

test('a condition is set, replaced and cleared, and other dimension filters stay', () => {
  const home = withCondition(f, 'home_away', 'home');
  expect(home.dimension_filters).toEqual(['batter_ball_number:lte:10', 'home_away:eq:home']);
  expect(conditionValue(home, 'home_away')).toBe('home');
  expect(withCondition(home, 'home_away', 'away').dimension_filters).toEqual(['batter_ball_number:lte:10', 'home_away:eq:away']);
  expect(withCondition(home, 'home_away', '').dimension_filters).toEqual(f.dimension_filters);
  expect(conditionValue({}, 'in_sena')).toBeNull();
});

test('conditions read as chips, and removing one clears only it', () => {
  const q = { dimension_filters: ['test_phase:eq:second_new_ball', 'in_sena:eq:in SENA', 'against_sena:eq:v SENA'] };
  const chips = queryChips(q, []);
  expect(chips.map((c) => c.label)).toEqual(['with the second new ball', 'in SENA', 'v SENA']);
  expect(removeChip(q, [], chips[1]).filters.dimension_filters).toEqual(['test_phase:eq:second_new_ball', 'against_sena:eq:v SENA']);
});

test("a Test's ball is left out in another format; home and SENA stay", () => {
  const q = { dimension_filters: ['test_phase:eq:new_ball', 'home_away:eq:home'] };
  expect(forFormat(q, 'TEST')).toBe(q);
  expect(forFormat(q, 'ODI').dimension_filters).toEqual(['home_away:eq:home']);
});

test('a phase is a range of overs, in its own format', () => {
  expect(withPhase({}, 'ODI', 'death')).toEqual({ over_min: 40, over_max: 49 });
  expect(phaseOf({ over_min: 0, over_max: 5 }, 'T20')).toBe('powerplay');
  expect(phaseOf({ over_min: 0, over_max: 5 }, 'ODI')).toBeNull();
  expect(phaseOf(withPhase({ over_min: 3 }, 'T20', ''), 'T20')).toBe('');
});

test('home and away is a quick split everywhere, SENA where every match is an international', () => {
  const labels = (fmt) => groupChipsFor(fmt).map(([l]) => l);
  expect(labels('TEST')).toEqual(expect.arrayContaining(['Home v away', 'In SENA', 'By phase']));
  expect(labels('T20')).toContain('Home v away');
  expect(labels('T20')).not.toContain('In SENA');
});

test('a split by home and away names its rows', () => {
  const a = shapeAnswer([{ home_away: 'away', balls: 9027, runs: 4774, wickets: 115, average: 41.51 }, { home_away: 'neutral', balls: 270, runs: 120, wickets: 4, average: 30 },
    { home_away: 'home', balls: 7311, runs: 4336, wickets: 78, average: 55.59 }],
    { batters: ['Virat Kohli'] }, ['home_away'], null, null, 'TEST');
  expect(a.chart.payload.rows.map((r) => r.name)).toEqual(['Home', 'Away', 'Neutral']);
  expect(a.sentence.map(([t]) => t).join('')).toContain('55.6 (Home), 41.5 (Away)');
});

test("a split by day keeps the days in order, and a Test's day is dropped elsewhere", () => {
  const day = (d, average) => ({ test_day: d, balls: 1000 * d, runs: 400, wickets: 10, average });
  const a = shapeAnswer([day(3, 40), day(1, 50), day(2, 45)], {}, ['test_day'], null, null, 'TEST');
  expect(a.chart.payload.rows.map((r) => r.name)).toEqual(['Day 1', 'Day 2', 'Day 3']);
  const q = { dimension_filters: ['test_day:eq:5', 'series:eq:The Ashes', 'wickets_down_bucket:eq:2-3'] };
  expect(forFormat(q, 'T20').dimension_filters).toEqual(['wickets_down_bucket:eq:2-3']);
  expect(queryChips(q, []).map((c) => c.label)).toEqual(['on day 5', 'in the Ashes', '2-3 wickets down'].sort((x, y) => (
    q.dimension_filters.findIndex((f) => f.startsWith({ 'on day 5': 'test_day', 'in the Ashes': 'series', '2-3 wickets down': 'wickets' }[x]))
    - q.dimension_filters.findIndex((f) => f.startsWith({ 'on day 5': 'test_day', 'in the Ashes': 'series', '2-3 wickets down': 'wickets' }[y])))));
});

test('where caught: a dot a spot, the shares by distance, and how many have a spot', () => {
  const a = shapeAnswer([
    { wagon_x: 181, wagon_y: 140, balls: 6, wickets: 6 }, { wagon_x: 181, wagon_y: 340, balls: 3, wickets: 3 },
    { wagon_x: 230, wagon_y: 200, balls: 1, wickets: 1 }, { wagon_x: 0, wagon_y: 0, balls: 5, wickets: 5 },
  ], { batters: ['Virat Kohli'], dismissal: ['caught'] }, ['wagon_x', 'wagon_y'], null, null, 'TEST');
  expect(a.type).toBe('catches');
  expect(a.shares).toEqual({ behind: 60, infield: 10, deep: 30 });
  expect(a.sentence.map(([t]) => t).join('')).toBe('Virat Kohli: 60% of catches behind the bat.');
  expect(a.note).toBe('10 of 15 catches have a recorded spot');
});

test('fielders: one filter, a chip each, and a map when nothing splits it', () => {
  const q = withFielders({ dimension_filters: ['in_sena:eq:in SENA'] }, ['Joe Root', 'Steven Smith']);
  expect(q.dimension_filters).toEqual(['in_sena:eq:in SENA', 'fielder:in:Joe Root|Steven Smith']);
  const chips = queryChips(q, []).filter((c) => c.key === 'fielder');
  expect(chips.map((c) => c.label)).toEqual(['caught by Joe Root', 'caught by Steven Smith']);
  expect(fieldersOf(removeChip(q, [], chips[0]).filters)).toEqual(['Steven Smith']);
  expect(forFielding(q, [])).toMatchObject({ groupBy: ['wagon_x', 'wagon_y'], filters: { dismissal: ['caught'] } });
  expect(forFielding(q, ['year'])).toMatchObject({ groupBy: ['year'], filters: { dismissal: ['caught'] } });
  expect(forFielding({ batters: ['Virat Kohli'] }, ['year'])).toEqual({ filters: { batters: ['Virat Kohli'] }, groupBy: ['year'] });
});

test('who took them: most first, as counts, however few', () => {
  const a = shapeAnswer([{ fielder: 'Virat Kohli', balls: 29, wickets: 29 }, { fielder: 'Ajinkya Rahane', balls: 34, wickets: 34 }],
    { bowlers: ['Ravichandran Ashwin'], dismissal: ['caught'] }, ['fielder'], null, null, 'TEST');
  expect(a.rows.map((r) => [r.rank, r.label, r.value])).toEqual([[1, 'Ajinkya Rahane', '34'], [2, 'Virat Kohli', '29']]);
  expect(a.sentence.map(([t]) => t).join('')).toBe('Ravichandran Ashwin: Ajinkya Rahane has the most, 34, of 63 catches in all.');
});
