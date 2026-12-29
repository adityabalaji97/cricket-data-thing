import { compareCards, figure } from '../compareCards';

jest.mock('react-router-dom', () => ({ Link: () => null }), { virtual: true });

const KEYS = ['im', 'raa', 'waa', 'wpa', 'sr', 'av', 'bw', 'dot', 'bd', 'fs', 'ec'];
const fig = (more = {}) => ({ b: 1000, r: 1500, w: 40, sr: 150, ec: 9, av: 37.5, bw: 25, dot: 30, bd: 20, fs: 25, sd: 1.7, im: 8, raa: 6, waa: 1, wpa: 1.6, sdi: 2.3, ...more });
const player = (n, more = {}, all = {}) => ({ n, all: fig(all), e: Object.fromEntries(KEYS.map((k) => [k, 5])), in: true, hand: 'RHB', rank: Object.fromEntries(KEYS.map((k) => [k, [30, 150, 10, 60]])), phase: { powerplay: fig(), death: fig({ b: 43, im: 98 }) }, side: {}, inn: { 1: fig(), 2: fig() },
  types: { pace: [600, 900, 20, 60], spin: [400, 600, 20, 10] }, years: [[2024, 400, 600, 10, 20], [2025, 50, 90, 1, 45], [2026, 550, 810, 20, 15]], innings: Array.from({ length: 12 }, (_, i) => [i * 9, i * 6, i % 4, 1]), zones: [1, 2, 3, 4, 5, 6, 7, 8].map((z) => [z, 50, z * 10]), shots: [['DRIVE', 400, 600, 5], ['CUT', 300, 200, 3]], lengths: [['GOOD_LENGTH', 700, 900, 9]], lines: [['ON_THE_STUMPS', 700, 900, 9]], how: [], ...more });
const pair = (more = {}, a = {}, b = {}) => ({ format: 'T20', role: 'bat', main: 'im', names: ['Virat Kohli', 'Rohit Sharma'], pool: 150, floor: 814, least: 30, mid: { powerplay: 1, 1: 1, 2: 1 }, a: player('Virat Kohli', a), b: player('Rohit Sharma', b, { im: 2.9 }),
  shared: { n: 44, balls: 518, a: { b: 867, v: 19.1, e: 18.3 }, b: { b: 604, v: -9.2, e: 25.1 }, rows: [['Mitchell Starc', [33, 59, 0, 1], [24, 60, 1, 3]]] }, ...more });
const get = (d, id) => compareCards(d).find((c) => c.id === id);

describe('two players side by side', () => {
  test('every picture is complete, in every format and role', () => {
    [pair(), pair({ format: 'TEST', main: 'av' }), pair({ format: 'ODI', main: 'sr' }), pair({ role: 'bowl' }), pair({ role: 'bowl', format: 'ODI', main: 'ec' })].forEach((d) => { const c = compareCards(d); expect(c.length).toBeGreaterThan(4); c.forEach((x) => [x, ...(x.views || [])].forEach((v) => { expect(v.svg).not.toMatch(/NaN|undefined|Infinity/); expect(v.svg).toMatch(/<(rect|circle|polygon|text)/); })); });
  });
  test('a gap luck could make is called one', () => {
    expect(get(pair(), 'worth').claim).toBe('Impact per 100 balls: Kohli +8.0, Rohit +2.9. Too close to call'); const s = get(pair(), 'shared'); expect(s.claim).toMatch(/Too close to call$/); expect(s.svg).toContain('too close to call'); expect(s.about.what).toContain('The gap is 28; luck alone could make one of 31.');
    const clear = get(pair({ shared: { ...pair().shared, a: { b: 1, v: 38.4, e: 20.6 }, b: { b: 1, v: -1.9, e: 18.6 } } }), 'shared'); expect(clear.claim).not.toMatch(/close/); expect(clear.svg).not.toContain('too close');
  });
  test('a few balls never make a headline', () => expect(get(pair({}, {}, { phase: { powerplay: fig(), death: fig({ b: 43, im: -90 }) } }), 'when').claim).toBe('Kohli v Rohit: little between them'));
  test('a real difference does', () => expect(get(pair({}, {}, { phase: { powerplay: fig({ im: -40 }) } }), 'when').claim).toBe('Powerplay: Kohli is clearly ahead'));
  test('low is better for a bowler’s economy', () => { const d = pair({ role: 'bowl', format: 'ODI', main: 'ec' }, { phase: { powerplay: fig({ ec: 4 }) } }, { phase: { powerplay: fig({ ec: 6 }) } }); expect(get(d, 'when').claim).toBe('Powerplay: Kohli is clearly ahead'); });
  test('one outside the pool is said to be', () => { const d = pair({}, { in: false }); expect(get(d, 'worth').about.what).toContain('814 balls or more, and Kohli'); });
  test('areas side by side, then a ground each', () => { const c = get(pair(), 'areas'); expect(c.views.map((v) => v.name)).toEqual(['Side by side', 'Kohli', 'Rohit']); expect(c.svg).toContain('Third man'); });
  test('nobody to compare, no cards', () => { expect(compareCards({ names: ['A B', 'C D'], missing: ['A B'], format: 'T20' })).toEqual([]); expect(figure({ main: 'ec' }, 7.5)).toBe('7.50'); });
});
