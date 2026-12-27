import { conditionValue, forFormat, groupChipsFor, phaseOf, queryChips, removeChip, withCondition, withPhase } from '../qbWords';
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
