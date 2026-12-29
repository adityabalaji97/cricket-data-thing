import { named, raceLine } from '../raceLine';

const team = (member, team_name, line, more) => ({ member, team_name, line, ...more });
const rows = [
  team(1, 'Reverse Sweepers', [['2027-01-01', 20], ['2027-01-03', 61]]),
  team(2, 'Sunday Sloggers', [['2027-01-01', 5], ['2027-01-02', 30]]),
  team(3, 'Me', [['2027-01-02', 12]], { you: true }),
  team(4, '<b>Tail</b>', [['2027-01-01', -9]]),
  team(5, 'No 11 yet', []),
];

test('names: the leader, you, the one just above you, and the one tapped', () => {
  expect(named(rows).map((r) => r.member)).toEqual([1, 2, 3]);
  expect(named(rows, 4).map((r) => r.member)).toEqual([1, 2, 3, 4]);
});

test('a line for everyone who has scored, carried over days without a match; names are escaped', () => {
  const s = raceLine(rows, 4);
  expect(s.match(/<path/g)).toHaveLength(4);
  expect(s).toContain('aria-label="Reverse Sweepers +61, Sunday Sloggers +30, Me +12');
  expect(s).not.toContain('<b>');
  expect(raceLine([team(1, 'A', [['2027-01-01', 20]])])).toBeNull();
});
