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
    expect(get(pair(), 'matchup').svg).toBe('');
    const t20 = get(pair({ format: 'T20', overall: line({ impact: 5.05, raa: -5.5, wpa: -0.037 }) }), 'matchup').svg;
    expect(t20).toContain('+5'); expect(t20).toContain('−6'); expect(t20).toContain('−4');
  });

  test('a square needs 15 balls, and one without a wicket has no average', () => {
    const { svg } = get(pair(), 'pitch');
    expect(svg).toContain('45'); expect(svg).toContain('12*'); expect(svg).not.toContain('777');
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

  test('names people use', () => {
    expect(['Virat Kohli', 'Rohit Sharma', 'Steven Smith', 'AB de Villiers', 'Rashid Khan', 'MS Dhoni'].map(call)).toEqual(['Kohli', 'Rohit', 'Steven Smith', 'de Villiers', 'Rashid', 'Dhoni']);
  });
});
