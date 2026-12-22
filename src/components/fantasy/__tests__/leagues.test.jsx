import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import FantasyHome from '../FantasyHome';
import JoinPage from '../JoinPage';
import LeaguePage from '../LeaguePage';

let mockParams = {};
const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => ({
  Link: ({ to, children }) => <a href={to}>{children}</a>,
  useNavigate: () => mockNavigate,
  useParams: () => mockParams,
}), { virtual: true });

const CODE = 'abcdefghjk';
const row = (member, team_name, extra) => ({ member, team_name, you: false, runs: false, picked: true, rank: member, impact: 0, classic: 0, played: 0, ...extra });
let server; let posts;
beforeEach(() => {
  mockNavigate.mockReset();
  sessionStorage.clear();
  posts = [];
  server = { user: null, team: null, leagues: [], invite: { name: 'Sunday Sloggers', members: 3, id: null }, table: null, refuse: {} };
  global.fetch = jest.fn(async (url, options) => {
    const path = url.replace(/^.*?\/(fantasy|account)/, '/$1');
    const no = server.refuse[path];
    if (no) return { ok: false, status: no[0], json: async () => ({ detail: no[1] }) };
    if (options?.method === 'POST') posts.push([path, JSON.parse(options.body)]);
    const body = path === '/account/me' ? { open: true, user: server.user } : path === '/fantasy/team' ? { team: server.team }
      : path.startsWith('/fantasy/invite/') ? server.invite : path === '/fantasy/leagues' ? { leagues: server.leagues, id: 7 }
        : path === '/fantasy/join' ? { id: 7 } : server.table || { ok: true };
    return { ok: true, json: async () => body };
  });
});
const signedIn = () => { server.user = { name: 'T', email: 't@example.com' }; };

test('a friend opens the link signed out: name the team, sign in, and land on picking', async () => {
  mockParams = { code: CODE };
  const { unmount } = render(<JoinPage />);
  await screen.findByText('Join Sunday Sloggers');
  expect(screen.getByText('Continue with Google').closest('a')).toHaveAttribute('aria-disabled', 'true');
  fireEvent.change(screen.getByLabelText('Name your team'), { target: { value: 'Bilal XI' } });
  const go = screen.getByText('Continue with Google').closest('a');
  expect(go).toHaveAttribute('href', expect.stringContaining(encodeURIComponent(`/fantasy/join/${CODE}`)));
  go.addEventListener('click', (e) => e.preventDefault());
  fireEvent.click(go);
  unmount();
  signedIn();
  render(<JoinPage />);
  await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/fantasy/pick', { replace: true }));
  expect(posts).toEqual([['/fantasy/join', { code: CODE, team_name: 'Bilal XI' }]]);
});

test('someone with an 11 goes to the table; a taken name says so and can be changed', async () => {
  mockParams = { code: CODE };
  signedIn();
  server.team = { players: [] };
  server.refuse['/fantasy/join'] = [422, 'Somebody in this league is already called A, so pick another name.'];
  render(<JoinPage />);
  fireEvent.change(await screen.findByLabelText('Name your team'), { target: { value: 'A' } });
  fireEvent.click(screen.getByText('Join the league'));
  await screen.findByText(/already called A/);
  server.refuse = {};
  fireEvent.click(screen.getByText('Join the league'));
  await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/fantasy/league/7', { replace: true }));
});

test('a member who opens the link goes to the table, and a dead link says so', async () => {
  mockParams = { code: CODE };
  signedIn();
  server.invite.id = 7;
  const { unmount } = render(<JoinPage />);
  await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/fantasy/league/7', { replace: true }));
  unmount();
  server.refuse[`/fantasy/invite/${CODE}`] = [404, 'That invite link doesn’t work any more.'];
  render(<JoinPage />);
  await screen.findByText('This invite doesn’t work');
});

test('the table: Impact first, Classic a tap away, and nothing destructive on one tap', async () => {
  mockParams = { id: '7' };
  signedIn();
  server.table = { id: 7, name: 'Sunday Sloggers', code: CODE, runs: true, starts: '2020-01-01', table: [
    row(1, 'Asha XI', { you: true, runs: true, impact: 49.6, classic: 100, played: 3 }), row(2, 'Bilal XI', { impact: -3, classic: 2532, played: 3 }),
    row(3, 'Late Lads', { picked: false, rank: null })] };
  render(<LeaguePage />);
  await screen.findByText('You lead on Impact. Classic has you 2nd');
  expect(screen.getByText('+49.6')).toBeInTheDocument();
  expect(screen.getByText('−3.0')).toBeInTheDocument();
  const names = () => screen.getAllByText(/^(Asha XI|Bilal XI|Late Lads)$/).slice(0, 3).map((e) => e.textContent);
  expect(names()).toEqual(['Asha XI', 'Bilal XI', 'Late Lads']);
  fireEvent.click(screen.getByText('Classic'));
  expect(names()).toEqual(['Bilal XI', 'Asha XI', 'Late Lads']);
  fireEvent.click(screen.getByText('League settings'));
  fireEvent.click(screen.getAllByText('Remove')[0]);
  fireEvent.click(screen.getByText('Leave the league'));
  expect(posts).toEqual([]);
  fireEvent.click(screen.getByText('Yes, leave'));
  await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/fantasy', { replace: true }));
  expect(posts).toEqual([['/fantasy/leagues/7/leave', {}]]);
});

test('members who don’t run it can’t remove people or change the link', async () => {
  mockParams = { id: '7' };
  signedIn();
  server.table = { id: 7, name: 'L', code: CODE, runs: false, starts: '2099-01-01', table: [row(1, 'A', { runs: true }), row(2, 'B', { you: true })] };
  render(<LeaguePage />);
  await screen.findByText('2 of 2 have picked their 11');
  fireEvent.click(screen.getByText('League settings'));
  expect(screen.queryByText('Remove')).toBeNull();
  expect(screen.queryByText('Make a new link')).toBeNull();
});

test('home: start a league', async () => {
  signedIn();
  server.team = { players: [] };
  render(<FantasyHome />);
  await screen.findByText('Your 11 is in. Now find some rivals');
  fireEvent.change(screen.getByLabelText('Name the league'), { target: { value: 'L' } });
  fireEvent.change(screen.getByLabelText('Name your team'), { target: { value: 'A' } });
  fireEvent.click(screen.getByText('Start the league'));
  await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/fantasy/league/7'));
  expect(posts).toEqual([['/fantasy/leagues', { name: 'L', team_name: 'A' }]]);
});

test('home: signed out', async () => {
  render(<FantasyHome />);
  await screen.findByText('Pick 11 players for all of 2027');
  expect(screen.getByText('Pick your 11').closest('a')).toHaveAttribute('href', '/fantasy/pick');
});
