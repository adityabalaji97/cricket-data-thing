import { matchCards, overCard, overTitle, playerCards } from '../matchCards';
import REAL from './matchFixtures.json';

jest.mock('react-router-dom', () => ({ Link: () => null }), { virtual: true });

const get = (d, id, o) => matchCards(d, o).find((c) => c.id === id);
const clean = (cards) => cards.forEach((c) => [c, ...(c.views || [])].forEach((v) => { expect(v.svg).not.toMatch(/NaN|undefined|null|Infinity/); expect(`${v.claim || ''}${v.note || ''}${v.extra || ''}${v.about?.what || ''}`).not.toMatch(/undefined|null|NaN/); }));

describe('a T20’s and an ODI’s cards', () => {
  test('every picture is complete, in order', () => {
    ['t20i', 'superover', 'namibia', 'hundred'].forEach((k) => { const c = matchCards(REAL[k]); clean(c); expect(c.map((x) => x.id)).toEqual(['went', 'who', 'batting', 'bowling', 'phases', 'pairs']); });
    const one = matchCards(REAL.oneinns); clean(one); expect(one.map((x) => x.id)).toEqual(['went', 'batting', 'bowling', 'pairs']); expect(matchCards({ ...REAL.t20i, broken: true })).toEqual([]);
  });
  test('win chance where there is a model, both scores where there isn’t', () => {
    expect(get(REAL.t20i, 'went').svg).toContain('Arshdeep +37%'); expect(get(REAL.t20i, 'who').svg).toContain('>Impact<');
    expect(get(REAL.namibia, 'went').svg).toContain('target 262'); expect(get(REAL.namibia, 'who').svg).not.toContain('Impact'); expect(get(REAL.superover, 'went').svg).toContain('>tied<');
  });
  test('a touch on the line opens the over under it', () => {
    const opened = []; const { tap } = get(REAL.t20i, 'went', { onOver: (o) => opened.push(`${o.inns}-${o.o}`) }); tap.at(0); tap.at(1); tap.at(null); expect(opened).toEqual(['1-1', '2-20', '2-3']);
  });
  test('two of a name are told apart', () => { expect(get(REAL.t20i, 'pairs').svg).toContain('Kamindu &amp; Shanaka'); });
  test('the Hundred counts balls', () => {
    const d = REAL.hundred; expect(get(d, 'batting').sample).toBe('158/8 in 100 balls'); expect(get(d, 'bowling').svg).toContain('(20)'); expect(overTitle(d, d.overs[1])).toContain('balls 6 to 10'); expect(get(d, 'went').svg).not.toContain('Men)');
  });
  test('one over: its balls, its wickets and the change in the chance', () => {
    const d = REAL.t20i; const c = overCard(d, d.overs.find((o) => o.inns === 2 && o.o === 3)); clean([c]); expect(c.figs).toEqual([['4/3', 'runs, wickets'], ['Arshdeep', 'bowled it'], ['−37%', 'Sri Lanka’s chance']]); expect(c.note).toContain('Jayawardena');
  });
  test('one player: each opponent, then the splits', () => { const c = playerCards(REAL.t20i, 'Arshdeep Singh'); clean(c); expect(c[0].extra).toContain('win chance, Impact +42'); expect(c[1].svg).toContain('Powerplay'); });
});
