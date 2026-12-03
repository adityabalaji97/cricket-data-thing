import { parseUrl, toUrl, matchScore, applyFilters, describe as words, money, statLine, ranked } from './auctionModel';

const P = (o) => ({ sr: 1, set: 'BA1', name: 'X', state: null, assoc: null, country: 'India', overseas: false, role: 'bat',
  status: 'capped', base_lakh: 30, ipl26: null, smat: null, recent: null, lead: null, ...o });
const players = [
  P({ sr: 1, name: 'Jake Fraser-McGurk', country: 'Australia', overseas: true, base_lakh: 200 }),
  P({ sr: 2, name: 'M Nidheesh', state: 'Kerala', assoc: 'KCA', role: 'bowl', status: 'uncapped', smat: { impact: 9 } }),
  P({ sr: 3, name: 'Satyanarayana Raju', state: 'Andhra', assoc: 'ACA', role: 'bowl', status: 'uncapped', set: 'UFA1', ipl26: 'MI' }),
];
const data = { players, sets: [{ code: 'BA1' }, { code: 'UFA1' }], rank: { smat: [2], recent: [] } };
const none = parseUrl('', data);

test('URL round-trips and drops unknown values', () => {
  const st = parseUrl('?q=raju&role=bowl,zzz&base=30&from=in&cap=u&smat=1&ipl26=MI,XX&set=UFA1&view=impact&scope=smat&p=3', data);
  expect(st.role).toEqual(['bowl']);
  expect(st.ipl26).toEqual(['MI']);
  expect(parseUrl(toUrl(st), data)).toEqual(st);
  expect(parseUrl('?set=NOPE&p=999&view=bad', data)).toMatchObject({ set: null, p: null, view: null });
});

test('search: tokens, hyphens, Keralam, one slip', () => {
  expect(matchScore(players[0], 'jake fraser')).toBeGreaterThan(0);
  expect(matchScore(players[0], 'mcgurk')).toBeGreaterThan(0);
  expect(matchScore(players[1], 'keralam')).toBeGreaterThan(0);
  expect(matchScore(players[1], 'kerala')).toBeGreaterThan(0);
  expect(matchScore(players[2], 'satyanarayna')).toBe(1);
  expect(matchScore(players[2], 'kohli')).toBe(0);
});

test('filters: AND across groups, OR within', () => {
  expect(applyFilters(players, { ...none, role: ['bowl'], state: ['Andhra', 'Kerala'] }).map((p) => p.sr)).toEqual([2, 3]);
  expect(applyFilters(players, { ...none, role: ['bowl'], smat: '1' }).map((p) => p.sr)).toEqual([2]);
  expect(applyFilters(players, { ...none, from: 'os' }).map((p) => p.sr)).toEqual([1]);
  expect(applyFilters(players, { ...none, base: ['200'] }).map((p) => p.sr)).toEqual([1]);
});

test('words', () => {
  expect(words({ ...none, role: ['bowl'], state: ['Andhra'], base: ['30'] }, (c) => c)).toBe('Andhra bowlers at ₹30 L');
  expect(money(200)).toBe('₹2 cr');
  expect(money(125)).toBe('₹1.25 cr');
  expect(money(30)).toBe('₹30 L');
});

test('stat line: counts only below the sample rule, scope always first', () => {
  const p = P({ role: 'bowl', lead: 'smat', smat: { label: 'SMAT 2026', bowl: { wkts: 2, balls: 30 }, bat: null } });
  expect(statLine(p)).toEqual({ scope: 'SMAT 2026', text: '2 wkts · 30b' });
  expect(statLine(P({}))).toBeNull();
});

test('ranked keeps the overall rank when filtered', () => {
  const r = ranked(data, 'smat', [players[1], players[2]]);
  expect(r.rows.map((x) => [x.p.sr, x.rank])).toEqual([[2, 1]]);
  expect(r.rest.map((p) => p.sr)).toEqual([3]);
});
