import { DRAWN_VISUALS, groundCards } from '../groundCards';
import { esc, sign } from '../kit';

const page = (cards, more = {}) => ({ venue: 'Wankhede Stadium, Mumbai', format: 'T20', matches: 42, cards, ...more });
const card = (id, visual, payload, more = {}) => ({ id, visual, payload, title: `${id} title`, sample: '42 innings at Wankhede Stadium · 2024–26', ...more });

const T20 = page([
  card('phases', 'phase_diverging', { comparison: 'IPL', rows: [{ phase: 'powerplay', here: 9.7, all: 9.7, diff: -0.1 }, { phase: 'death', here: 11.6, all: 11, diff: 0.6 }] }),
  card('recent-results', 'recent_results', { matches: [{ match_id: '9', date: '2026-11-26', team1: 'A', team2: 'B', score1: '149/6', score2: '152/4', winner: 'B', won_batting_first: false }, { match_id: '8', date: '2026-11-25', team1: 'A', team2: 'C', score1: '20/1', score2: '', winner: null }] }),
  card('par', 'par', { value: 197, series: [{ year: 2024, value: 188, n: 7 }, { year: 2026, value: 206, n: 3 }] }),
  card('totals', 'totals_scatter', { points: [{ match_id: '1', year: 2024, total: 125, won: false, recent: true }, { match_id: '2', year: 2024, total: 234, won: true, recent: false }] }),
], {
  ranks: { label: 'IPL grounds', rate: { value: 9.78, rank: 6, of: 12 }, chase: null, spin: { value: 31, rank: 10, of: 12 } },
  leaders: { min_balls: { bat: 60, bowl: 72 }, bat: [{ name: 'Suryakumar Yadav', runs: 695, balls: 411, strike_rate: 169, raa: 119 }], bowl: [{ name: 'Jasprit Bumrah', wickets: 25, balls: 451, economy: 7.17 }] },
});

describe('the ground page’s cards', () => {
  test('par first, then the ranks, the ground, who does well, and the last results', () => {
    expect(groundCards(T20).map((c) => c.id)).toEqual(['par', 'ranks', 'phases', 'totals', 'leaders', 'leaders-bowl', 'recent-results']);
  });

  test('every picture is complete: nothing missing reaches the page', () => {
    groundCards(T20).forEach((c) => {
      expect(c.title).toBeTruthy(); expect(c.sample).toBeTruthy();
      expect(c.svg || '').not.toMatch(/NaN|undefined|null/);
      expect(Boolean(c.svg) || Boolean(c.rows)).toBe(true);
    });
  });

  test('the sample drops the ground’s name, which the page already shows', () => {
    expect(groundCards(T20).find((c) => c.id === 'phases').sample).toBe('42 innings, 2024–26');
  });

  test('the pace and spin headline is about the runs in its picture, and only claims a gap bigger than luck', () => {
    const rows = (spin, balls) => [{ phase: 'middle', pace_econ: 9.7, spin_econ: spin, pace_balls: balls, spin_balls: balls, spin_pct: 49 }];
    const claim = (r) => groundCards(page([card('pace-spin', 'pace_spin', { rows: r })]))[0].claim;
    expect(claim(rows(8.2, 2000))).toBe('Spin goes at 8.2 in the middle overs, pace at 9.7');
    expect(claim(rows(8.2, 100))).toBe('No clear gap between pace and spin');
  });

  test('the years travel with the ranks and the leaders', () => {
    const cards = groundCards({ ...T20, window: { start_date: '2024-01-01', end_date: '2026-12-28' } });
    expect(cards.find((c) => c.id === 'ranks').sample).toBe('42 matches, 2024–26');
    expect(cards.find((c) => c.id === 'leaders').sample).toContain('2024–26');
  });

  test('a season resting on few innings, and a gap too small to matter, are drawn faint', () => {
    const cards = groundCards(T20);
    expect(cards.find((c) => c.id === 'par').svg.match(/opacity="0.4"/g)).toHaveLength(1);
    expect(cards.find((c) => c.id === 'phases').svg.match(/opacity="0.4"/g)).toHaveLength(1);
  });

  test('results name the winner, and a match without one says so', () => {
    const [won, none] = groundCards(T20).find((c) => c.id === 'recent-results').rows;
    expect(won.sides.map((s) => s.won)).toEqual([false, true]); expect(won.result).toBe('won chasing');
    expect(none.sides.some((s) => s.won)).toBe(false); expect(none.result).toBe('no result');
  });

  test('a Test at a ground with a batter never out, and no ranks', () => {
    const cards = groundCards(page([card('test-results', 'metric_bars', { metric: { label: 'Tests', format: 'int' }, rows: [{ name: 'Batted first, won', value: 2 }, { name: 'Drawn', value: 0 }] })], {
      format: 'TEST', ranks: null, leaders: { min_balls: { bat: 150, bowl: 200 }, bat: [{ name: 'X', runs: 210, outs: 0, average: null }], bowl: [] } }));
    expect(cards.map((c) => c.id)).toEqual(['test-results', 'leaders']);
    expect(cards[1].svg).toContain('never out');
  });

  test('a card the page cannot draw is left out, and names from the data are escaped', () => {
    expect(groundCards(page([card('x', 'something_new', {})]))).toEqual([]);
    expect(esc('<img onerror="x">')).toBe('&lt;img onerror=&quot;x&quot;&gt;');
    expect(sign(-0.2)).toBe('0');
  });

  test('draws every visual the ground page’s server cards use', () => {
    ['par', 'boundary_zones', 'pace_spin', 'chase_band', 'totals_scatter', 'benchmarks', 'phase_diverging', 'dismissals', 'phase_bars', 'worm', 'recent_results', 'result_list', 'metric_bars']
      .forEach((v) => expect(DRAWN_VISUALS).toContain(v));
  });
});
