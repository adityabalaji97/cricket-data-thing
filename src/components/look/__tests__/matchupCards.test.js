import { call, matchupCards } from '../matchupCards';

const line = (more) => ({ balls: 1101, runs: 577, wickets: 11, innings: 49, strike_rate: 52.4, average: 52.5, dot_percentage: 75, boundary_percentage: 7, false_shot_percentage: 14, balls_per_dismissal: 100, fours: 80, sixes: 2, impact: null, raa: null, wpa: null, ...more });
const pair = (more = {}) => ({ batter: 'Steven Smith', bowler: 'Stuart Broad', format: 'TEST', hand: 'RHB', since: 2013, until: 2023, overall: line(), batter_usual: { against: 'pace', ...line() }, bowler_usual: { against: 'right-handers', ...line({ average: 25 }) },
  cells: [{ line: 'OUTSIDE_OFFSTUMP', length: 'GOOD_LENGTH', balls: 273, runs: 90, wickets: 2, strike_rate: 33 }, { line: 'ON_THE_STUMPS', length: 'FULL', balls: 30, runs: 12, wickets: 0, strike_rate: 40 }, { line: 'DOWN_LEG', length: 'FULL', balls: 8, runs: 777, wickets: 0, strike_rate: 40 }],
  zones: [1, 2, 3, 4].map((zone) => ({ zone, runs: zone === 3 ? 90 : 10, balls: 40, strike_rate: 50 })), dismissals: [{ how: 'Caught', count: 9 }, { how: 'Bowled', count: 2 }],
  years: [{ year: 2013, balls: 300, runs: 74, wickets: 3 }, { year: 2015, balls: 200, runs: 77, wickets: 0 }], ...more });
const get = (d, id) => matchupCards(d).find((c) => c.id === id);

describe('the batter v bowler cards', () => {
  test('every picture is complete and carries its sample', () => {
    const cards = matchupCards(pair());
    expect(cards.map((c) => c.id)).toEqual(['matchup', 'usual', 'pitch', 'scoring', 'years', 'outs']);
    cards.forEach((c) => { expect(c.svg || '').not.toMatch(/NaN|undefined|null/); expect(c.sample).toBe('1,101 balls, 2013–23'); });
  });

  test('Impact, RAA and win chance only where the format has them', () => {
    expect(get(pair(), 'matchup').svg).not.toContain('Impact'); expect(get(pair(), 'matchup').claim).toBe('Broad gets Steven Smith every 100 balls');
    const t20 = get(pair({ format: 'T20', overall: line({ impact: 5.05, raa: -5.5, waa: 1.515, wpa: -0.037 }) }), 'matchup').svg;
    expect(t20).toContain('+5'); expect(t20).toContain('−6'); expect(t20).toContain('−4%'); expect(t20).toContain('+1.5'); expect(t20.indexOf('Impact')).toBeLessThan(t20.indexOf('runs'));
  });

  test('a Test square needs 15 balls, and one without a wicket has no average', () => {
    const { svg } = get(pair(), 'pitch');
    expect(svg).toContain('45'); expect(svg).toContain('12*'); expect(get(pair(), 'pitch').note).toContain('*: never out there'); expect(svg).not.toContain('777');
  });

  test('a T20 square needs six balls and shows a cross for each time out', () => {
    const cells = [6, 5].map((balls, i) => ({ line: 'ON_THE_STUMPS', length: ['FULL', 'YORKER'][i], balls, runs: 9, wickets: 2, strike_rate: [151, 777][i] }));
    const { svg } = get(pair({ format: 'T20', cells }), 'pitch');
    expect(svg).toContain('>151<'); expect(svg).toContain('6 balls'); expect(svg).not.toContain('777'); expect(svg.match(/stroke-width="1.7"/g)).toHaveLength(2);
  });

  test('every number sits on its own marker', () => {
    const { svg } = get(pair(), 'usual'); const at = (word) => Number(svg.match(new RegExp(`<text x="([\\d.]+)"[^>]*>${word}<`))[1]);
    const dots = [...svg.matchAll(/<circle cx="([\d.]+)" cy="[\d.]+"[^>]*--(good|bad)\)/g)].map((m) => Number(m[1])); // average: Smith 52.5, Broad 25
    expect(Math.abs(at('25.0') - dots[1])).toBeLessThan(1); expect(at('25.0')).toBeLessThan(dots[0]);
  });

  test('shots are lines, catches are crosses on both drawings, and many shots open as areas', () => {
    const shots = [[300, 181, 1], [310, 181, 1], [181, 364, 4], [20, 181, 6]]; const catches = [[250, 250]];
    const few = get(pair({ shots, catches }), 'scoring');
    expect(few.views.map((v) => v.name)).toEqual(['Lines', 'Areas']); expect(few.title).toBe('Where Steven Smith scores and is caught');
    few.views.forEach((v) => expect(v.svg).toContain('1 caught')); expect(few.svg).toContain('1 four'); expect(few.about.what).toContain('1 of 9 catches');
    expect(get(pair({ shots: Array(251).fill([300, 181, 1]), catches }), 'scoring')).toMatchObject({ start: 1, views: [{ name: 'Lines' }, { name: 'Areas' }] });
  });

  test('the shots: a clear gap leads, a rare shot is only "under"', () => {
    const shot_mix = { balls: 100, under: 6, rows: [{ shot: 'DRIVE', share: 30, batter: 30, bowler: 31, more: [0, 0] }, { shot: 'SWEEP', share: 36, balls: 36, runs: 51, wickets: 2, batter: 16, bowler: 11, more: [1, 1] }, { shot: 'CUT', share: null, batter: 12, bowler: 9, more: [-1, 0] }, { shot: 'SLOG', share: null, batter: 5, bowler: 5, more: [0, 0] }] };
    const c = get(pair({ shot_mix }), 'shots');
    expect(c.claim).toBe('More sweeps than either is used to'); expect(c.svg.indexOf('>Sweep<')).toBeLessThan(c.svg.indexOf('>Drive<')); expect(c.svg).toContain('51 off 36'); expect(c.svg.match(/stroke-width="1.7"/g)).toHaveLength(2); expect(c.svg).toContain('&lt;6%'); expect(c.svg).not.toContain('Slog'); expect(c.svg).not.toMatch(/NaN|null/);
    expect(c.note).toBe('share of the 100 balls with a shot recorded; crosses: out');
    expect(get(pair(), 'shots')).toBeUndefined();
  });

  test('a left-hander’s cover is drawn where a right-hander’s is mirrored', () => {
    const label = (svg) => { const t = svg.match(/<text x="([\d.]+)"[^>]*font-size="20"/); return Number(t[1]); };
    const right = get(pair({ zones: [3, 4, 5, 6].map((zone) => ({ zone, runs: zone === 6 ? 90 : 10, balls: 40, strike_rate: 50 })) }), 'scoring');
    const left = get(pair({ hand: 'LHB', zones: [3, 4, 5, 6].map((zone) => ({ zone, runs: zone === 3 ? 90 : 10, balls: 40, strike_rate: 50 })) }), 'scoring');
    expect(label(right.svg)).toBeLessThan(150); expect(label(left.svg)).toBeGreaterThan(230); // cover: left for a right-hander, right for a left-hander
  });

  test('few balls, no wickets: only what can be drawn', () => {
    const d = pair({ overall: line({ balls: 2, runs: 1, wickets: 0, average: null, balls_per_dismissal: null, false_shot_percentage: null }), batter_usual: null, bowler_usual: null, cells: [], zones: [], dismissals: [], years: [{ year: 2014, balls: 2, runs: 1, wickets: 0 }] });
    expect(matchupCards(d).map((c) => c.id)).toEqual(['matchup']);
  });

  test('a run-out is never put down to the bowler', () => {
    const c = get(pair({ dismissals: [{ how: 'Caught', count: 1 }, { how: 'Run out', count: 1 }] }), 'outs');
    expect(c.title).toBe('How Steven Smith got out'); expect(c.note).toBe('run-outs are not Broad’s wickets');
  });

  test('a handful of balls gets no rates, and one wicket is said with the runs', () => {
    const d = pair({ since: 2023, until: 2023, overall: line({ balls: 5, runs: 1, wickets: 1 }), dismissals: [{ how: 'LBW', count: 1 }], years: [{ year: 2023, balls: 5, runs: 1, wickets: 1 }], cells: [], zones: [] });
    const cards = matchupCards(d); expect(cards.map((c) => c.id)).toEqual(['matchup']); expect(cards[0].svg).toContain('out, LBW'); expect(cards[0].sample).toBe('5 balls, 2023');
  });

  test('blue is the batter and red the bowler, and no other colour stands for either', () => {
    const cards = matchupCards(pair()); cards.forEach((c) => expect(c.svg).not.toMatch(/var\(--[ab]\)/));
    expect(get(pair(), 'usual').keys.map((k) => k.mark)).toEqual(['good', 'bad', 'bar']);
    expect(cards.find((c) => c.id === 'years').score).toEqual(['577 off 1,101', 'out 11 times']);
  });

  test('Impact says where it starts when they met before it', () => {
    const t20 = (since) => get(pair({ format: 'T20', since, overall: line({ impact: 5, raa: 1, wpa: 0.1 }) }), 'matchup').note;
    expect(t20(2013)).toContain('Impact from 2015'); expect(t20(2016)).not.toContain('from 2015');
  });

  test('more than five times out is a number, not a row of crosses', () => {
    const cells = [{ line: 'ON_THE_STUMPS', length: 'FULL', balls: 90, runs: 90, wickets: 7, strike_rate: 100 }]; const { svg } = get(pair({ cells }), 'pitch');
    expect(svg).toContain('7 out'); expect(svg).not.toContain('stroke-width="1.7"');
  });

  test('names people use', () => {
    expect(['Virat Kohli', 'Rohit Sharma', 'Steven Smith', 'AB de Villiers', 'Rashid Khan', 'MS Dhoni'].map(call)).toEqual(['Kohli', 'Rohit', 'Steven Smith', 'de Villiers', 'Rashid', 'Dhoni']);
  });
});
