import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import PickPage from '../PickPage';

let mockQuery = '';
jest.mock('react-router-dom', () => ({
  Link: ({ to, children }) => <a href={to}>{children}</a>,
  useSearchParams: () => [new URLSearchParams(mockQuery), () => { mockQuery = ''; }],
}), { virtual: true });

const SHAPE = ['WK', 'WK', 'BAT', 'BAT', 'BAT', 'BAT', 'BAT', 'AR', 'AR', 'AR', 'BOWL', 'BOWL', 'BOWL', 'BOWL', 'BOWL'];
const COUNTRIES = ['India', 'England', 'Australia', 'Pakistan'];
const players = SHAPE.map((role, i) => ({ id: i + 1, name: `Man Number${i + 1}`, role, country: COUNTRIES[i % 4], price: 8, matches: 20, impact: i - 5 }));
players.push({ id: 90, name: 'Dear Star', role: 'BAT', country: 'India', price: 60, matches: 30, impact: 300 });
const ELEVEN = [1, 3, 4, 5, 6, 8, 9, 11, 12, 13, 14];
const DRAFT = 'hindsight.fantasy.year2027';

let server; let posts;
beforeEach(() => {
  mockQuery = '';
  localStorage.clear();
  sessionStorage.clear();
  window.HTMLElement.prototype.scrollIntoView = jest.fn();
  server = { user: null, team: null, refuse: null, starts: '2099-01-01' };
  posts = [];
  global.fetch = jest.fn(async (url, options) => {
    const ok = (body) => ({ ok: true, json: async () => body });
    if (url.endsWith('/fantasy-players')) return ok({ starts: server.starts, players });
    if (url.endsWith('/account/me')) return ok({ open: true, user: server.user });
    if (options?.method === 'POST') {
      posts.push(JSON.parse(options.body).players);
      if (server.refuse) return { ok: false, status: server.refuse.status, json: async () => ({ detail: server.refuse.detail }) };
      server.team = { players: posts[posts.length - 1], counts_from: '2027-01-01' };
    }
    return ok({ team: server.team });
  });
});
const signedIn = () => { server.user = { name: 'T', email: 't@example.com' }; };
const headline = (text) => waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(text));

test('picking, refusing with a reason, and dropping', async () => {
  render(<PickPage />);
  await headline('Pick your 11 for 2027');
  fireEvent.click(screen.getByLabelText('Pick Man Number1, 8.0 credits'));
  await headline('Pick 10 more');
  expect(JSON.parse(localStorage.getItem(DRAFT))).toEqual([1]);
  fireEvent.click(screen.getByLabelText('Choose a batter', { selector: 'button:nth-of-type(2)' }));
  fireEvent.click(screen.getByLabelText('Pick Dear Star, 60.0 credits'));
  expect(screen.getByText(/Dear Star would leave 32.0 credits and finishing your 11 takes at least 72.0/)).toBeInTheDocument();
  fireEvent.click(screen.getAllByLabelText(/^Drop Man Number1/)[0]);
  await headline('Pick your 11 for 2027');
});

test('signed out: pick first, sign in to save, and it is saved on the way back', async () => {
  localStorage.setItem(DRAFT, JSON.stringify(ELEVEN));
  const { unmount } = render(<PickPage />);
  await headline('Your 11 is ready');
  fireEvent.click(screen.getByText('Save my 11'));
  const go = screen.getByText('Continue with Google');
  expect(go.closest('a')).toHaveAttribute('href', expect.stringContaining('next=%2Ffantasy%2Fpick'));
  go.addEventListener('click', (e) => e.preventDefault());
  fireEvent.click(go);
  expect(posts).toEqual([]);
  unmount();
  signedIn();
  render(<PickPage />);
  await headline('Your 11 is saved');
  expect(posts).toEqual([ELEVEN]);
  expect(localStorage.getItem(DRAFT)).toBeNull();
});

test('another device: the saved 11 appears', async () => {
  signedIn();
  server.team = { players: ELEVEN, counts_from: '2027-01-01' };
  render(<PickPage />);
  await headline('Your 11 is saved');
  expect(screen.getByText(/It counts from 1 January/)).toBeInTheDocument();
});

test('coming back with a new 11 never overwrites a saved one without asking', async () => {
  signedIn();
  const other = [2, 3, 4, 5, 6, 8, 9, 11, 12, 13, 14];
  server.team = { players: other, counts_from: '2027-01-01' };
  localStorage.setItem(DRAFT, JSON.stringify(ELEVEN));
  sessionStorage.setItem('hindsight.fantasy.saveAfterSignIn', '1');
  render(<PickPage />);
  await screen.findByText('You already have a saved 11. Save this one instead?');
  expect(posts).toEqual([]);
  fireEvent.click(screen.getByText('Keep the saved one'));
  await headline('Your 11 is saved');
  expect(posts).toEqual([]);
  expect(localStorage.getItem(DRAFT)).toBeNull();
});

test('a refusal from the server is shown and the picks stay', async () => {
  signedIn();
  localStorage.setItem(DRAFT, JSON.stringify(ELEVEN));
  server.refuse = { status: 422, detail: 'Your team costs 101.0 credits and you have 100.' };
  render(<PickPage />);
  await headline('Your 11 is ready');
  await waitFor(() => expect(screen.getByText('Save my 11')).not.toBeDisabled());
  fireEvent.click(screen.getByText('Save my 11'));
  await screen.findByText('Your team costs 101.0 credits and you have 100.');
  expect(JSON.parse(localStorage.getItem(DRAFT))).toEqual(ELEVEN);
});

const counting = (over) => { server.starts = '2020-01-01'; server.team = { players: ELEVEN, counts_from: '2027-01-01', counting: true, transfers_left: 1, today: null, ...over }; };
const swap = (out, name) => { fireEvent.click(screen.getAllByLabelText(new RegExp(`^Drop Man Number${out}(,|$)`))[0]); fireEvent.click(screen.getByLabelText(new RegExp(`^Pick Man Number${name},`))); };

test('once it counts, a change is a transfer', async () => {
  signedIn();
  counting();
  localStorage.setItem(DRAFT, JSON.stringify([2]));  // an old unsaved pick never replaces an 11 that counts
  render(<PickPage />);
  await headline('1 transfer left');
  expect(screen.queryByText('Start again')).toBeNull();
  swap(1, 2);
  await headline('No transfers left');
  fireEvent.click(screen.getByText('Make 1 transfer'));
  await waitFor(() => expect(posts).toEqual([ELEVEN.filter((i) => i !== 1).concat(2)]));
});

test('more changes than transfers can’t be saved, and undo puts it back', async () => {
  signedIn();
  counting();
  render(<PickPage />);
  await headline('1 transfer left');
  swap(1, 2);
  fireEvent.click(screen.getByText('Batters'));
  swap(3, 7);
  expect(screen.getByText('This needs 2 transfers and you have 1, so put someone back.')).toBeInTheDocument();
  expect(screen.getByText('Make 2 transfers')).toBeDisabled();
  fireEvent.click(screen.getByText('Undo'));
  await headline('1 transfer left');
  expect(posts).toEqual([]);
});

test('today’s transfer can be taken back and doesn’t cost another', async () => {
  signedIn();
  counting({ players: ELEVEN.filter((i) => i !== 1).concat(2), transfers_left: 0, today: { in: [2], out: [1] } });
  render(<PickPage />);
  await screen.findByText('From tomorrow: M Number2 in, M Number1 out.');
  await headline('No transfers left');
  fireEvent.click(screen.getByText('Undo'));
  await headline('1 transfer left');
  fireEvent.click(screen.getByText('Save'));
  await waitFor(() => expect(posts[0].slice().sort()).toEqual(ELEVEN.slice().sort()));
});

test('an 11 carried in the link from an in-app browser', async () => {
  mockQuery = `team=${ELEVEN.join(',')},999,1`;
  render(<PickPage />);
  await headline('Your 11 is ready');
  expect(JSON.parse(localStorage.getItem(DRAFT))).toEqual(ELEVEN);
});
