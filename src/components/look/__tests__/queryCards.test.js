import { shapeAnswer, perspectiveOf } from '../../query2/answerShape';
import { definition, queryChips, removeChip } from '../../query2/qbWords';
import { parseUrlParams } from '../../../utils/urlParamParser';
import { queryCard } from '../queryCards';
import REAL from './queryFixtures.json';

jest.mock('react-router-dom', () => ({ Link: () => null }), { virtual: true });

/** A recorded question as the page draws it; `usual: null` is the moment before the others' figures arrive. */
const draw = (name, more = {}) => {
  const q = REAL[name]; const filters = parseUrlParams(q.search); const groupBy = new URLSearchParams(q.search).getAll('group_by'); const persp = perspectiveOf(filters, groupBy); const data = more.data || q.data;
  const answer = shapeAnswer(data, filters, groupBy, null, null, q.fmt, q.rank, q.total);
  return queryCard(answer, data, { filters, groupBy, usual: q.usual, fmt: q.fmt, persp, onRow: () => ({ onClick: () => {} }), ...more });
};
const clean = (c) => { expect(c.svg).not.toMatch(/NaN|undefined|\bnull\b|Infinity|>–</); expect(`${c.title}${c.note}${c.sample}`).not.toMatch(/undefined|NaN|–/); };

describe('answers as pictures', () => {
  test('every recorded answer is complete', () => { Object.keys(REAL).forEach((k) => { const c = draw(k); expect(c).toBeTruthy(); clean(c); clean(draw(k, { usual: null })); clean(draw(k, { usual: { of: null } })); }); });
  test('one player is set against the usual, and only a clear gap is called slower or cheaper', () => {
    expect(draw('one').title).toBe('Kohli strikes at 125, slower than the usual 141'); expect(draw('one', { usual: null }).title).toBe('Kohli strikes at 125'); expect(draw('bowler').title).toBe('Bumrah goes for 6.8 an over, cheaper than the usual 8.0');
    const near = { ...REAL.one.usual, rows: [{ ...REAL.one.usual.rows[0], strike_rate: 128 }] }; expect(draw('one', { usual: near }).title).toBe('Kohli strikes at 125, usually 128');
  });
  test('too few balls: the runs and the balls, and no more', () => { const c = draw('few'); expect(c.title).toBe('Coles: 6 off 8 balls'); expect(c.few).toBe(true); expect(c.svg).not.toContain('Impact'); });
  test('a leader who may not be one is said to have company', () => { expect(draw('rate').title).toMatch(/could be level$/); expect(draw('rank').title).toMatch(/leads: Impact/); });
  test('two splits are a grid, neutral until the usual is known', () => { const c = draw('grid'); expect(c.svg).toContain('>Powerplay<'); expect(c.svg).toContain('color-mix'); expect(draw('grid', { usual: null }).svg).not.toContain('color-mix'); });
  test('a side’s innings are totals, not a strike rate', () => { expect(draw('teams').title).toBe('Sides average 187 an innings in 2026, from 157 in 2015'); });
  test('matches lead with the match', () => { expect(draw('sides').title).toBe('Highest: England, 257 runs (England v India, 2026)'); });
});

test('a condition with no control of its own is still a chip, and can be taken off', () => {
  const f = { dimension_filters: ['venue:ne:Wankhede Stadium, Mumbai'], having: ['innings_count:gte:15'] }; const chips = queryChips(f, []);
  expect(chips.map((c) => c.label)).toEqual(['not at Wankhede Stadium', 'innings at least 15']);
  expect(removeChip(f, [], chips[0]).filters.dimension_filters).toEqual([]); expect(removeChip(f, [], chips[1]).filters.having).toEqual([]);
});

test('a shared picture is headed by what it is', () => {
  const f = parseUrlParams('?start_date=2024-01-01'); const say = (g, more) => definition(g, ['bowler'], { format: 'T20s', by: 'WPA', ...more });
  expect(say(f)).toBe('Bowlers by WPA: all T20s, since 2024'); expect(say(f, { first: 'lowest' })).toBe('Bowlers by WPA, lowest first: all T20s, since 2024'); expect(say(parseUrlParams('?leagues=IPL&start_date=2024-01-01'))).toBe('Bowlers by WPA: IPL, since 2024'); expect(say(f, { format: 'all formats' })).toBe('Bowlers by WPA: since 2024, all formats');
  expect(definition(parseUrlParams('?batters=Virat+Kohli&bowl_kind=spin+bowler'), [], { format: 'T20s' })).toBe('Virat Kohli, v spin, T20s');
  expect(draw('rate').what).toMatch(/could be level with the first$/); expect(draw('rate').pic).toContain('Sunil Narine'); expect(draw('rate').note).toContain('thin line'); expect(draw('rank').note).not.toContain('thin line');
});
