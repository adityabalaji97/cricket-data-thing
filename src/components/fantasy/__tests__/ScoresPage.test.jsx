import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import ScoresPage from '../ScoresPage';
import { captainStory, lineWords, playerNote } from '../../../utils/fantasyScores';
import { dayWords, todayIST } from '../../../utils/fantasyDays';

let mockParams = {};
jest.mock('react-router-dom', () => {
  const mockReact = require('react');
  return { Link: mockReact.forwardRef(({ to, children }, ref) => <a ref={ref} href={to}>{children}</a>), useParams: () => mockParams };
}, { virtual: true });

const names = { 1: 'Ishan Kishan', 2: 'Jasprit Bumrah', 3: 'Arshad Khan (Gujarat Titans)' };
const nameOf = (pid) => names[pid];
const played = (pid, impact, classic, line = { runs: 9, balls: 5, out: true }) => ({ pid, impact, classic, complete: true, matches: [{ competition: 'T20I', impact, classic, line }] });
const day = (over) => ({ day: todayIST(), captain: 1, chosen: 1, impact: 61.2, classic: 215, pending: false, players: [played(1, 49.5, 104), played(2, -37.8, 7)], ...over });

test('what the captain was worth', () => {
  expect(captainStory(day(), nameOf)).toBe('Doubling Kishan was worth +49.5. Nobody would have been better.');
  expect(captainStory(day({ captain: 2, chosen: 2 }), nameOf)).toBe('Doubling Bumrah was worth −37.8. Kishan would have been the best pick, at +49.5.');
  expect(captainStory(day({ captain: 2, chosen: 3 }), nameOf)).toMatch(/^Khan didn’t play, so Bumrah was captain\. Doubling/);
  expect(captainStory(day({ players: [played(1, 5, 5)] }), nameOf)).toBe('Doubling Kishan was worth +5.0.');
  expect(captainStory(day({ captain: 9 }), nameOf)).toBe('');
});

test('what he did', () => {
  expect(lineWords({ runs: 103, balls: 43, out: true })).toBe('103 (43)');
  expect(lineWords({ runs: 0, balls: 0, out: false, wickets: 2, conceded: 31, balls_bowled: 23, catches: 1 })).toBe('0* (0), 2 for 31 in 3.5 overs, a catch');
  expect(lineWords({ wickets: 0, conceded: 9, balls_bowled: 6, run_outs_direct: 1, run_outs_shared: 1 })).toBe('0 for 9 in 1 over, 2 run-outs');
  expect(lineWords({ stumpings: 2 })).toBe('2 stumpings');
  expect(lineWords({})).toBe('Played, didn’t bat or bowl');
  expect(playerNote({ matches: 5, captained: 2 })).toBe('5 matches, captain twice');
  expect(playerNote({ matches: 1, captained: 0, out: true })).toBe('1 match, since left');
  expect(playerNote({ matches: 0, captained: 0 })).toBe('Hasn’t played yet');
  expect(dayWords('2027-01-05', new Date('2027-01-06T08:00:00Z'))).toBe('yesterday');
});

const serve = (body, status = 200) => {
  global.fetch = jest.fn(async (url) => (url.endsWith('/account/me') ? { ok: true, json: async () => ({ open: true, user: { name: 'T', email: 't@x.com' } }) }
    : { ok: status === 200, status, json: async () => body }));
};
const players = [{ pid: 1, name: names[1], matches: 1, captained: 1, impact: 99, classic: 208 }, { pid: 2, name: names[2], matches: 1, captained: 0, impact: -37.8, classic: 7 }];

test('your scores: the last day first, opened, and closing', async () => {
  mockParams = {};
  serve({ impact: 61.2, classic: 215, players, days: [day(), day({ day: '2027-01-02', impact: -3, pending: true })] });
  render(<ScoresPage />);
  await screen.findByText('+61.2 today');
  expect(screen.getByText('Ishan Kishan, doubled')).toBeInTheDocument();
  expect(screen.getByText(/Some Impact still to come/)).toBeInTheDocument();
  fireEvent.click(screen.getAllByRole('button', { expanded: true })[0]);
  expect(screen.queryByText('Ishan Kishan, doubled')).toBeNull();
});

test('a friend’s scores, and before the game starts', async () => {
  mockParams = { id: '7', member: '3' };
  serve({ team_name: 'Bilal XI', you: false, impact: 61.2, classic: 215, players, days: [day()] });
  const { unmount } = render(<ScoresPage />);
  await screen.findByText('Bilal XI: +61.2 today');
  expect(global.fetch.mock.calls.some(([u]) => u.endsWith('/fantasy/leagues/7/members/3'))).toBe(true);
  unmount();
  serve({ detail: 'You can see each other’s 11s once the game starts on 1 January.' }, 403);
  render(<ScoresPage />);
  await screen.findByText(/once the game starts/);
});
