import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import DraftPage from '../DraftPage';
import LineupPage from '../LineupPage';
import SwapPage from '../SwapPage';

jest.mock('react-router-dom', () => {
  const mockReact = require('react');
  return { Link: mockReact.forwardRef(({ to, children }, ref) => <a ref={ref} href={to}>{children}</a>), Navigate: ({ to }) => <p>went to {to}</p>, useParams: () => ({ id: '7' }) };
}, { virtual: true });
jest.mock('../../../utils/account', () => ({ useAccount: () => ({ status: 'ready', open: true, user: { email: 'a' } }), inAppBrowser: () => '', signInUrl: () => '/in', openOutsideUrl: () => '' }));

const PLAYERS = [['Rashid Khan', 'BOWL', 'MI Cape Town'], ['Tristan Stubbs', 'BAT', 'Sunrisers Eastern Cape'], ['Heinrich Klaasen', 'WK', 'Durban’s Super Giants']]
  .map(([name, role, team], i) => ({ id: i + 1, name, role, team, matches: 10, impact: 20 - i, runs: 100, balls: 80, wickets: 9, conceded: 200, balls_bowled: 180 }));
let draft; let posts; let refuse;
const ok = (body) => ({ ok: true, json: async () => body });

beforeEach(() => {
  jest.useRealTimers();
  posts = [];
  refuse = null;
  draft = { version: '0', now: new Date().toISOString(), league: { id: 7, name: 'Sunday Sloggers', code: 'c', runs: true }, tournament: { key: 'k', name: 'SA20 2027', most: 5, practice: false },
    sizes: {}, me: 1, started: true, people: [{ member: 1, team_name: 'Asha XI' }, { member: 2, team_name: 'Bilal XI' }], wishlist: [], clock: 60, rounds: 15, seats: [1, 2], turn: 0, total: 30,
    finished: false, on: 1, due_at: new Date(Date.now() + 50000).toISOString(), picks: [], blocked: { roles: { WK: 'The keepers left are needed by teams who don’t have enough yet.' }, sides: {} } };
  global.fetch = jest.fn(async (url, options) => {
    if (url.includes('/fantasy-players/')) return ok({ players: PLAYERS });
    if (options?.method === 'POST') {
      posts.push([url.split('/league').pop(), JSON.parse(options.body)]);
      if (refuse) return { ok: false, status: 409, json: async () => ({ detail: refuse }) };
      if (url.endsWith('/pick')) draft = { ...draft, version: '1', turn: 1, on: 2, picks: [{ turn: 0, member: 1, pid: JSON.parse(options.body).player, auto: false }] };
      if (url.endsWith('/seat')) draft = { ...draft, version: `${draft.version}w`, ...JSON.parse(options.body), people: draft.people.map((p) => (p.member === 1 ? { ...p, autopilot: Boolean(JSON.parse(options.body).autopilot) } : p)) };
    }
    return ok(draft);
  });
});

test('your turn: tap a player, then draft him', async () => {
  render(<DraftPage />);
  await screen.findByText('Your pick, 1st of 30');
  expect(document.title).toMatch('Your pick');
  fireEvent.click(screen.getByText('Heinrich Klaasen'));
  expect(screen.getByText(/keepers left are needed/)).toBeInTheDocument(); // says why, and offers nothing
  expect(screen.queryByText('Draft him')).toBeNull();
  fireEvent.click(screen.getByText('Rashid Khan'));
  expect(posts).toEqual([]); // one tap never drafts
  fireEvent.click(screen.getByText('Draft him'));
  await screen.findByText('Rashid Khan is yours.');
  expect(posts).toEqual([['s/7/draft/pick', { player: 1 }]]);
  expect(screen.getByText('Bilal XI to pick')).toBeInTheDocument();
  expect(screen.queryByText('Rashid Khan')).toBeNull(); // off the list
  fireEvent.click(screen.getByText('Squads'));
  expect(screen.getByText('Rashid Khan')).toBeInTheDocument();
});

test('a refusal is said, and the page looks again', async () => {
  refuse = 'Your time ran out, so we picked Tristan Stubbs for you.';
  render(<DraftPage />);
  await screen.findByText('Your pick, 1st of 30');
  fireEvent.click(screen.getByText('Rashid Khan'));
  fireEvent.click(screen.getByText('Draft him'));
  await screen.findByText(refuse);
});

test('not your turn: a player goes on the wishlist, and can be moved and taken off', async () => {
  draft = { ...draft, on: 2, turn: 1, picks: [] };
  render(<DraftPage />);
  await screen.findByText('Bilal XI to pick');
  fireEvent.click(screen.getByText('Tristan Stubbs'));
  expect(screen.queryByText('Draft him')).toBeNull();
  fireEvent.click(screen.getByText('Add to wishlist'));
  await waitFor(() => expect(posts).toHaveLength(1));
  fireEvent.click(screen.getByLabelText('Put Rashid Khan on your wishlist'));
  await waitFor(() => expect(posts).toHaveLength(2));
  fireEvent.click(screen.getByText('Wishlist 2'));
  fireEvent.click(screen.getByLabelText('Move Rashid Khan up'));
  await waitFor(() => expect(posts).toHaveLength(3));
  fireEvent.click(screen.getByLabelText('Take Tristan Stubbs off your wishlist'));
  await waitFor(() => expect(posts.map((p) => p[1].wishlist)).toEqual([[2], [2, 1], [1, 2], [1]]));
  fireEvent.click(screen.getByText('Pick for me'));
  await screen.findByText(/We’re picking for you/);
});

test('a pick somebody else makes shows up by itself', async () => {
  jest.useFakeTimers();
  draft = { ...draft, on: 2, turn: 1 };
  render(<DraftPage />);
  await act(async () => { await Promise.resolve(); });
  await act(async () => { jest.advanceTimersByTime(100); });
  await act(async () => { await Promise.resolve(); });
  expect(screen.getByText('Bilal XI to pick')).toBeInTheDocument();
  draft = { ...draft, version: '9', on: 1, turn: 2, picks: [{ turn: 1, member: 2, pid: 1, auto: false }] };
  await act(async () => { jest.advanceTimersByTime(2100); });
  await act(async () => { await Promise.resolve(); });
  expect(screen.getByText('Your pick, 3rd of 30')).toBeInTheDocument();
  jest.useRealTimers();
});

const squad = ['WK', 'BAT', 'BAT', 'BAT', 'AR', 'AR', 'BOWL', 'BOWL', 'BOWL', 'BOWL', 'BOWL', 'WK', 'BAT'].map((role, i) => ({ pid: i + 1, name: `Man ${i + 1}`, role, team: 'A' }));

test('a lineup change saves itself', async () => {
  const w = { week: 1, first: '2027-01-17', last: '2027-01-24', locks_at: '2027-01-17T13:30:00Z', locked: false, xi: squad.slice(0, 11).map((p) => p.pid), bench: [12, 13], games: { A: 2 } };
  draft = { weeks: [w], players: squad };
  render(<LineupPage />);
  await screen.findByText('Your 11 for week 1');
  fireEvent.click(screen.getByText('Man 1'));
  expect(screen.getAllByText('Swap')).toHaveLength(1); // only the other keeper
  fireEvent.click(screen.getByText('Man 12'));
  await screen.findByText('Saved.');
  expect(posts[0]).toEqual(['s/7/lineup', { week: 1, players: [12, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 13] }]);
});

test('asking for a swap', async () => {
  const free = { id: 50, name: 'Free Keeper', role: 'WK', team: 'B', matches: 1, impact: 5, runs: 0, balls: 0, balls_bowled: 0 };
  const list = squad.map((p) => ({ ...p, id: p.pid, impact: 1, runs: 0, balls: 0, balls_bowled: 0 })).concat(free);
  const body = { tournament: 'k', week: 2, straight: false, most: 5, decided_at: '2027-01-25T06:30:00Z', locks_at: '2027-01-26T15:30:00Z', squad: squad.map((p) => p.pid), taken: squad.map((p) => p.pid), asked: [], past: [] };
  global.fetch = jest.fn(async (url, options) => {
    if (url.includes('/fantasy-players/')) return ok({ players: list });
    if (options?.method !== 'POST') return ok(body);
    posts.push(JSON.parse(options.body));
    return ok({ ...body, asked: posts[0].swaps });
  });
  render(<SwapPage />);
  await screen.findByText('One swap for week 2');
  fireEvent.click(screen.getByText('Free Keeper'));
  await screen.findByText('Who makes way for Free Keeper?');
  fireEvent.click(screen.getByText('Man 12'));
  await screen.findByText('Added to your list.');
  expect(posts).toEqual([{ swaps: [{ in: 50, out: 12 }] }]);
  expect(screen.getByText('for Man 12')).toBeInTheDocument();
});
