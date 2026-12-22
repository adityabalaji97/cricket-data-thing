import { ROLE_ORDER, creditsLeft, fillRest, guide, shortName, signed, slotsFor, toPlayer } from '../fantasyPicker';
import { SIZE, canAdd, preparePool, rulesFor, validate } from '../fantasyRules';

const RULES = rulesFor('year');
const COUNTRIES = ['India', 'England', 'Australia', 'Pakistan', 'New Zealand', 'South Africa'];
let seed = 11;
const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const players = Array.from({ length: 400 }, (_, i) => toPlayer({
  id: i + 1, name: `Test Player${i + 1}`, role: ROLE_ORDER[Math.floor(rand() * 4)], country: COUNTRIES[Math.floor(rand() * 6)],
  price: 5 + 0.5 * Math.floor(16 * rand() ** 2.5), impact: Math.round(300 * rand() - 120), matches: Math.ceil(40 * rand()),
}));
const ready = preparePool(players, RULES);

test('Fill the rest always finishes a legal 11, from any start the picker allows', () => {
  for (let run = 0; run < 60; run += 1) {
    let mine = [];
    const start = Math.floor(rand() * 11);
    while (mine.length < start) {
      const have = mine;
      const ok = players.filter((p) => canAdd(p, have, ready, RULES).ok).sort((a, b) => b.price - a.price);
      mine = have.concat(ok[Math.floor(rand() * Math.min(15, ok.length))]);
    }
    const full = fillRest(mine, players, ready, RULES, rand);
    expect(full).toHaveLength(SIZE);
    expect(full.slice(0, mine.length)).toEqual(mine);
    expect(validate(full, RULES)).toEqual([]);
  }
});

test('it uses the credits and does not give everybody the same 11', () => {
  const teams = Array.from({ length: 20 }, () => fillRest([], players, ready, RULES, rand));
  expect(new Set(teams.map((t) => t.map((p) => p.id).sort().join())).size).toBeGreaterThan(15);
  teams.forEach((t) => expect(creditsLeft(t, RULES)).toBeLessThan(20));
});

test('spots and guidance', () => {
  expect(slotsFor([])).toHaveLength(11);
  expect(slotsFor([]).filter((s) => s.role)).toHaveLength(8); // 1 + 3 + 1 + 3 needed, 3 for anyone
  const full = fillRest([], players, ready, RULES, rand);
  expect(slotsFor(full).every((s) => s.player)).toBe(true);
  expect(guide([], RULES)).toEqual({ headline: 'Pick your 11 for 2027', hint: 'You still need a keeper, 3 batters, an all-rounder and 3 bowlers. About 9.1 credits a player.' });
  expect(guide(full.slice(0, 7), RULES).headline).toBe('Pick 4 more');
  expect(guide(full, RULES).headline).toBe('Your 11 is ready');
});

test('names and numbers', () => {
  expect(shortName('Arshad Khan (Gujarat Titans)')).toBe('A Khan');
  expect(shortName('KL Rahul')).toBe('KL Rahul');
  expect([signed(12.4), signed(-3), signed(0)]).toEqual(['+12', '−3', '0']);
});
