import { canSwap, changed, draftNews, legal11, liveLength, nextTurn, onTurn, thisRound, timeLeft, whyNot } from '../fantasyDraft';

const draft = (more = {}) => ({
  seats: [7, 8, 9], turn: 0, total: 45, rounds: 15, me: 8, on: 7, finished: false, picks: [], tournament: { practice: false },
  people: [{ member: 7, team_name: 'Asha XI' }, { member: 8, team_name: 'Bilal XI' }, { member: 9, team_name: 'Chloe XI' }], blocked: { roles: {}, sides: {} }, ...more,
});

test('the order turns round, as the server has it', () => {
  expect([0, 1, 2, 3, 4, 5, 6].map((n) => onTurn([7, 8, 9], n))).toEqual([7, 8, 9, 9, 8, 7, 7]);
  expect(nextTurn(draft(), 9)).toBe(2);
  expect(nextTurn(draft({ turn: 44 }), 7, 45)).toBeNull();
});

test('the headline says whose pick it is and when yours comes', () => {
  expect(draftNews(draft())).toEqual({ title: 'Asha XI to pick', hint: 'Round 1 of 15. You’re next.' });
  expect(draftNews(draft({ turn: 2, on: 9 })).hint).toBe('Round 1 of 15. You pick after 2 more.');
  expect(draftNews(draft({ turn: 1, on: 8 }))).toEqual({ title: 'Your pick, 2nd of 45', hint: 'Round 1 of 15. You pick again 5th.' });
  expect(draftNews(draft({ turn: 2, on: 9, me: 9 })).hint).toMatch('again straight after');
  expect(draftNews(draft({ turn: 44, on: 9, me: 9 })).hint).toMatch('It’s your last');
  expect(draftNews(draft({ turn: 44, on: 9 })).hint).toMatch('You have all your players');
  expect(draftNews(draft({ on: 5 })).title).toBe('Someone who left to pick');
});

test('this round, with what has gone', () => {
  const d = draft({ turn: 4, picks: [{ turn: 3, member: 9, pid: 50 }] });
  expect(thisRound(d)).toEqual([{ turn: 3, member: 9, pick: 50 }, { turn: 4, member: 8, pick: null }, { turn: 5, member: 7, pick: null }]);
});

test('time left', () => {
  expect(timeLeft(43200, true)).toBe('0:44');
  expect(timeLeft(-5, true)).toBe('0:00');
  expect(timeLeft(3 * 3600000 + 12 * 60000, false)).toBe('3 h 12 min');
  expect(timeLeft(4 * 3600000, false)).toBe('4 h');
  expect(timeLeft(1000, false)).toBe('1 min');
  expect(liveLength(60, 52)).toBe('about 26 minutes');
});

const squad = ['WK', 'BAT', 'BAT', 'BAT', 'AR', 'AR', 'BOWL', 'BOWL', 'BOWL', 'BOWL', 'BOWL', 'WK', 'BAT'].map((role, i) => ({ id: i + 1, pid: i + 1, role, team: 'A' }));
const byId = new Map(squad.map((p) => [p.id, p]));
const week = { xi: squad.slice(0, 11).map((p) => p.id), bench: [12, 13] };

test('who can change places in a lineup', () => {
  expect(legal11(squad.slice(0, 11))).toBe(true);
  expect(changed(week, 1, 12, byId)).toEqual({ xi: [12, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], bench: [1, 13] });
  expect(changed(week, 1, 13, byId)).toBeNull(); // the only keeper for a batter
  expect(changed(week, 12, 13, byId).bench).toEqual([13, 12]); // the bench's order
  expect(changed(week, 2, 3, byId)).toBeNull(); // both already play
});

test('a swap must leave an 11, and a refusal has a reason', () => {
  const [ar1, ar2] = [squad[4], squad[5]];
  const one = squad.filter((p) => p !== ar2);
  expect(canSwap(one, ar1, { id: 99, role: 'BAT' })).toBe(false);
  expect(canSwap(one, ar1, { id: 99, role: 'AR' })).toBe(true);
  const d = draft({ blocked: { roles: { WK: 'No keepers.' }, sides: { B: 'No more B.' } } });
  expect([whyNot(d, { role: 'WK', team: 'A' }), whyNot(d, { role: 'BAT', team: 'B' }), whyNot(d, { role: 'BAT', team: 'A' })]).toEqual(['No keepers.', 'No more B.', '']);
});
