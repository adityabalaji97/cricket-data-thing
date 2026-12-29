import { COMPS, teamTableCards } from '../teamTableCards';

const side = (n, i, more = {}) => ({ key: n, name: n, team: n, short: n.slice(0, 3).toUpperCase(), now: 1600 - i * 20, was: 1550, last: '2026-12-20', won: 5, lost: 3, five: [['1', 'W', 'X'], ['2', 'L', 'X'], ['3', 'T', 'X'], ['4', 'N', 'X'], ['5', 'W', 'X']], line: [['2024-02-01', 1500], ['2026-12-20', 1600 - i * 20]], bat: 5 - i, bowl: i - 2, ...more });
const table = (names = ['India', 'England', 'Australia', 'Pakistan', 'Ireland'], more = {}) => ({ in: 'T20I', format: 'T20', since: 2024, latest: '2026-12-20', sides: names.map((n, i) => side(n, i)), beat: { India: { England: [6, 5, 0] }, England: { India: [5, 6, 0] } }, ...more });
const get = (d, id) => teamTableCards(d).find((c) => c.id === id);

test('every picture is complete, in every kind of competition', () => {
  [table(), table(undefined, { in: 'ODI', format: 'ODI' }), table(undefined, { in: 'TEST', format: 'TEST' }), table(undefined, { in: 'IPL' })].forEach((d) => { const c = teamTableCards(d); expect(c.map((x) => x.id)).toEqual(['top', 'strengths', 'beat']); c.forEach((x) => expect(`${x.svg}${x.claim}${x.about?.what || ''}`).not.toMatch(/NaN|undefined|Infinity|null/)); });
});
test('a row opens the side, in the format asked about', () => {
  expect(get(table(), 'top').hits.items[0].to).toBe('/team?team=India'); expect(get(table(undefined, { in: 'TEST', format: 'TEST' }), 'top').hits.items[1].to).toBe('/team?team=England&format=TEST'); expect(get(table(), 'top').claim).toBe('India are top in T20Is');
});
test('the grid gives wins and losses, not only a colour', () => { expect(get(table(), 'beat').svg).toContain('>6–5<'); expect(get(table(undefined, { format: 'TEST', in: 'TEST' }), 'beat').note).toContain('draws not shown'); });
test('too many sides for a grid, or no Impact, and the card is left out', () => {
  expect(teamTableCards(table(Array.from({ length: 18 }, (_, i) => `County ${i}`), { in: 'T20 Blast' })).map((c) => c.id)).toEqual(['top', 'strengths']);
  const d = table(); d.sides.forEach((s) => { s.bat = null; }); expect(get(d, 'strengths')).toBeUndefined();
});
test('a side with no year behind it says since when', () => { const d = table(); d.sides[2] = side('Newcomers', 2, { was: null, line: [['2026-05-22', 1500], ['2026-07-12', 1560]] }); expect(get(d, 'top').svg).toContain('since May 2026'); });
test('thirteen competitions, and nothing for an empty table', () => { expect(COMPS).toHaveLength(13); expect(teamTableCards({ sides: [] })).toEqual([]); });
