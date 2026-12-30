import { shade, shadeAverage, shadeRate } from '../kit';
import { MOVED, playerCards } from '../playerCards';
import { playerHref, readAsk } from '../../pages/PlayerPage';
import DATA from './playerFixtures.json'; // GET /player-page, 30 Dec 2026, trimmed

jest.mock('react-router-dom', () => ({ Link: () => null, Navigate: () => null, useLocation: () => ({ search: '' }), useNavigate: () => () => {} }), { virtual: true });
const by = (d) => Object.fromEntries(playerCards(d).map((c) => [c.id, c]));

test('the answer comes first, and every picture draws', () => {
  Object.entries(DATA).filter(([, d]) => d.me).forEach(([, d]) => {
    const cards = playerCards(d); expect(cards[0].id).toBe('worth'); expect(cards.length).toBeLessThanOrEqual(8);
    cards.forEach((c) => { expect(c.title).toBeTruthy(); expect(c.sample).toBeTruthy(); expect(c.views ? c.views.length : c.svg).toBeTruthy(); expect(JSON.stringify(c)).not.toMatch(/NaN|undefined|Infinity/); });
  });
  expect(playerCards(DATA.nobody)).toEqual([]);
});

test('headlines say where they stand, and no more than the numbers allow', () => {
  const title = (k) => by(DATA[k]).worth.title;
  expect(title('kohli')).toBe('Adds wins: 23rd of 150 batters'); expect(title('hardik-bat')).toBe('Costs wins: 142nd of 150 batters'); expect(title('bumrah')).toBe('Adds wins: 2nd of 150 bowlers');
  expect(by(DATA['hardik-bat']).worth.second.text).toBe('With the ball, close to even: 122nd of 150'); // luck could explain it
  expect(title('root')).toBe('Averages 52.8: 9th of 150 batters'); expect(title('rohit')).toBe('Strikes at 111: 9th of 150 batters');
  expect(title('dhull')).toBe('+0.8 wins from 303 balls'); // wins are a total: not ranked on too few balls
  expect(by(DATA.bumrah).worth.says.map((s) => s.text)).toEqual(['at the death: +63, usually +7']); expect(by(DATA.kohli).worth.says).toEqual([]);
});

test('every area and square with enough balls is coloured', () => {
  const plain = (svg) => (svg.match(/<polygon[^>]*fill="var\(--mid\)"/g) || []).length;
  expect(plain(by(DATA.kohli).scoring.views[0].svg)).toBe(0); expect(plain(by(DATA['hardik-bat']).scoring.views[0].svg)).toBe(0);
  const pace = by(DATA.kohli).against.views.find((v) => v.name === 'Pace').svg; expect(plain(pace)).toBe(30 - DATA.kohli.cells.pace.length);
});

test('catches are on the scoring picture, and say when some have no place', () => {
  expect(by(DATA.kohli).scoring.views[0].svg).toContain('>38 caught<'); expect(by(DATA.root).scoring.views[0].svg).toContain('>49 of 50 caught<');
  expect(by(DATA.kohli).scoring.views.map((v) => v.name)).toEqual(['Areas', 'v pace', 'v spin', 'Shots']);
});

test('colour grows with the gap and pales with doubt', () => {
  expect(shade(0, 0, 0)).toBe(0); expect(shadeRate(150, 130, 400, 45)).toBeGreaterThan(shadeRate(150, 130, 20, 45)); expect(shadeRate(110, 130, 400, 45)).toBeLessThan(0);
  expect(shadeRate(190, 130, 400, 45)).toBeCloseTo(1); expect(Math.abs(shadeRate(131, 130, 10, 45))).toBeGreaterThan(0); expect(shadeAverage(63, 32, 12)).toBeGreaterThan(0.5); expect(shadeAverage(177, 40, 2)).toBeLessThan(0.2); expect(shadeAverage(177, 40, 2)).toBeGreaterThan(0); // two outs
});

test('old links open the same player, and their cards have a home', () => {
  const old = readAsk('?name=JJ%20Bumrah&tab=bowling&autoload=true&fmt=mens-test&period=career'); expect(old).toEqual({ name: 'JJ Bumrah', role: 'bowl', scope: 'strong', win: { fmt: 'TEST', period: 'career', start: null, end: null } });
  const ask = { name: 'Virat Kohli', role: 'bat', scope: 'all', win: { fmt: 'ODI', period: 'custom', start: '2025-01-01', end: '2025-06-30' } }; expect(readAsk(playerHref(ask).split('?')[1])).toEqual(ask);
  const ids = new Set(['like', ...Object.values(DATA).flatMap((d) => playerCards(d).map((c) => c.id))]); Object.values(MOVED).forEach((id) => expect(ids.has(id)).toBe(true));
});
