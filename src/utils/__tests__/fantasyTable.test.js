import { ordered, placeOf, signed1, verdict } from '../fantasyTable';

const row = (team_name, rank, impact, classic, extra = {}) => ({ team_name, rank, impact, classic, picked: rank !== null, played: 4, you: false, ...extra });

test('places and numbers', () => {
  expect([1, 2, 3, 4, 11, 12, 13, 21, 22, 101, 111].map(placeOf)).toEqual(['1st', '2nd', '3rd', '4th', '11th', '12th', '13th', '21st', '22nd', '101st', '111th']);
  expect([signed1(12.46), signed1(-3), signed1(0), signed1(-0.04)]).toEqual(['+12.5', '−3.0', '0.0', '0.0']);
});

test('by Classic: its own places, ties shared, people with no 11 last', () => {
  const rows = [row('A', 1, 50, 100), row('B', 2, 40, 300), row('C', 3, 30, 300), row('D', null, 0, 0)];
  expect(ordered(rows, 'classic').map((r) => [r.team_name, r.rank])).toEqual([['B', 1], ['C', 1], ['A', 3], ['D', null]]);
  expect(ordered(rows, 'impact')).toBe(rows);
});

test('the headline', () => {
  const me = { you: true };
  expect(verdict([row('A', 1, 50, 100, me), row('B', 2, 40, 300)], true)).toBe('You lead on Impact. Classic has you 2nd');
  expect(verdict([row('B', 1, 50, 300), row('A', 2, 40, 100, me)], true)).toBe('You’re 2nd on Impact and Classic');
  expect(verdict([row('A', 1, 5, 9, me), row('B', 1, 5, 9)], true)).toBe('You share the lead on Impact and Classic');
  expect(verdict([row('A', 1, 0, 0, { ...me, played: 0 }), row('B', null, 0, 0, { played: 0 })], false)).toBe('1 of 2 have picked their 11');
  expect(verdict([row('A', 1, 0, 0, { ...me, played: 0 }), row('B', 1, 0, 0, { played: 0 })], true)).toBe('Nobody has scored yet');
  expect(verdict([row('A', null, 0, 0, me)], false)).toBe('Pick your 11 before the game starts');
  expect(verdict([row('A', 1, 0, 0, me)], false)).toBe('You’re the only one here, so invite your friends');
});
