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

let server; let posts; let joins;
beforeEach(() => {
  mockQuery = '';
  localStorage.clear();
  sessionStorage.clear();
  window.HTMLElement.prototype.scrollIntoView = jest.fn();
  server = { user: null, team: null, refuse: null, starts: '2099-01-01' };
  posts = [];
  joins = [];
  global.fetch = jest.fn(async (url, options) => {
    const ok = (body) => ({ ok: true, json: async () => body });
    if (url.endsWith('/fantasy-players')) return ok({ starts: server.starts, players });
    if (url.endsWith('/account/me')) return ok({ open: true, user: server.user });
    if (url.includes('/fantasy/invite/')) return server.invite ? ok(server.invite) : { ok: false, status: 404, json: async () => ({ detail: 'gone' }) };
    if (url.endsWith('/fantasy/join')) {
      joins.push(JSON.parse(options.body));
      return server.taken ? { ok: false, status: 422, json: async () => ({ detail: server.taken }) } : ok({ id: 7 });
    }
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
  expect(screen.getByText('M Number2 in, M Number1 out, from tomorrow.')).toBeInTheDocument();
  expect(screen.queryByText('Fill the rest')).toBeNull();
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

const INVITE = 'hindsight.fantasy.invite';
const invited = () => { localStorage.setItem(INVITE, JSON.stringify({ code: 'abcdefghjk' })); localStorage.setItem(DRAFT, JSON.stringify(ELEVEN)); server.invite = { name: 'Sunday Sloggers', members: 1, id: null }; };

test('from an invite: name the team and sign in once, and the 11 is saved and the league joined', async () => {
  invited();
  const { unmount } = render(<PickPage />);
  await screen.findByText('You’ll join Sunday Sloggers when you save.');
  fireEvent.click(screen.getByText('Save my 11'));
  expect(screen.getByText('Continue with Google').closest('a')).toHaveAttribute('aria-disabled', 'true');
  fireEvent.change(screen.getByLabelText('Name your team'), { target: { value: 'Bilal XI' } });
  const go = screen.getByText('Continue with Google');
  go.addEventListener('click', (e) => e.preventDefault());
  fireEvent.click(go);
  unmount();
  signedIn();
  render(<PickPage />);
  await headline('You’re in Sunday Sloggers');
  expect(screen.getByText(/You’re Bilal XI\./)).toBeInTheDocument();
  expect(screen.getByText('See the league').closest('a')).toHaveAttribute('href', '/fantasy/league/7');
  expect(posts).toEqual([ELEVEN]);
  expect(joins).toEqual([{ code: 'abcdefghjk', team_name: 'Bilal XI' }]);
  expect(localStorage.getItem(INVITE)).toBeNull();
});

test('a taken team name keeps the saved 11 and asks for another', async () => {
  invited();
  signedIn();
  server.taken = 'Somebody in this league is already called A, so pick another name.';
  render(<PickPage />);
  await screen.findByText('You’ll join Sunday Sloggers when you save.');
  await waitFor(() => expect(screen.getByText('Save my 11')).not.toBeDisabled());
  fireEvent.click(screen.getByText('Save my 11'));
  fireEvent.change(screen.getByLabelText('Name your team'), { target: { value: 'A' } });
  fireEvent.click(screen.getByText('Save and join'));
  await screen.findByText(server.taken);
  expect(joins).toHaveLength(1);
  server.taken = null;
  fireEvent.change(screen.getByLabelText('Name your team'), { target: { value: 'B' } });
  fireEvent.click(screen.getByText('Join the league'));
  await headline('You’re in Sunday Sloggers');
  expect(posts).toEqual([ELEVEN]);
});

test('an invite can be turned down, and a dead one says so', async () => {
  invited();
  signedIn();
  const { unmount } = render(<PickPage />);
  await screen.findByText('You’ll join Sunday Sloggers when you save.');
  await waitFor(() => expect(screen.getByText('Save my 11')).not.toBeDisabled());
  fireEvent.click(screen.getByText('Save my 11'));
  fireEvent.click(screen.getByText('Save without joining'));
  await headline('Your 11 is saved');
  expect(joins).toEqual([]);
  unmount();
  invited();
  server.invite = null;
  render(<PickPage />);
  await screen.findByText(/The invite you opened has stopped working/);
  expect(localStorage.getItem(INVITE)).toBeNull();
});

test('a dropped player is one tap from coming back, and a refusal goes when you look elsewhere', async () => {
  localStorage.setItem(DRAFT, JSON.stringify(ELEVEN));
  render(<PickPage />);
  await headline('Your 11 is ready');
  fireEvent.click(screen.getAllByLabelText(/^Drop Man Number1(,|$)/)[0]);
  await headline('Pick 1 more');
  fireEvent.click(screen.getByText('Undo'));
  await headline('Your 11 is ready');
  fireEvent.click(screen.getAllByLabelText(/^Drop Man Number3(,|$)/)[0]);
  fireEvent.click(screen.getByText('Batters'));
  fireEvent.click(screen.getByLabelText('Pick Dear Star, 60.0 credits'));
  expect(screen.getByRole('status')).toHaveTextContent('Dear Star');
  fireEvent.click(screen.getByText('Bowlers'));
  expect(screen.getByRole('status')).not.toHaveTextContent('Dear Star');
});

describe('the team sheet', () => {
  const media = window.matchMedia;
  const screenIs = (phone) => { window.matchMedia = () => ({ matches: phone, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} }); };
  beforeEach(() => { window.scrollTo = jest.fn(); });
  afterEach(() => { window.matchMedia = media; });

  test('a phone keeps the small grid until there are 11, and goes back to it when one is dropped', async () => {
    screenIs(true);
    localStorage.setItem(DRAFT, JSON.stringify(ELEVEN.slice(0, 10)));
    render(<PickPage />);
    await headline('Pick 1 more');
    expect(screen.queryByLabelText('Your 11')).toBeNull();
    fireEvent.click(screen.getByText('Fill the rest'));
    await headline('Your 11 is ready');
    expect(screen.getByLabelText('Your 11')).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(/^Drop Man Number3, Impact −3, 8.0 credits/));
    await headline('Pick 1 more');
    expect(screen.queryByLabelText('Your 11')).toBeNull();
  });

  test('a wide screen shows the sheet from the start, with open lines that go to the right role', async () => {
    screenIs(false);
    localStorage.setItem(DRAFT, JSON.stringify([15, 1]));
    render(<PickPage />);
    await headline('Pick 9 more');
    expect(screen.getByLabelText('Your 11').querySelectorAll('button')).toHaveLength(11);
    expect(screen.getByText('Impact between them')).toHaveTextContent('+4 Impact between them');
    fireEvent.click(screen.getByLabelText('Choose an all-rounder'));
    expect(screen.getByRole('button', { name: /^All-rounders/ })).toHaveAttribute('aria-pressed', 'true');
  });
});
