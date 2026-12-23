import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import CaptainPage from '../CaptainPage';
import { dayTab, dayWords, moved, todayIST, until } from '../../../utils/fantasyDays';

jest.mock('react-router-dom', () => {
  const mockReact = require('react');
  return { Link: mockReact.forwardRef(({ to, children }, ref) => <a ref={ref} href={to}>{children}</a>), useParams: () => ({}) };
}, { virtual: true });

const NAMES = ['Ishan Kishan', 'Jasprit Bumrah', 'Dewald Brevis'];
const order = NAMES.map((name, i) => ({ pid: i + 1, name }));
const soon = (minutes) => new Date(Date.now() + minutes * 60000).toISOString();
const match = (at) => [{ competition: 'T20I', team: 'India', against: 'New Zealand', starts_at: at }];
let server; let posts;
beforeEach(() => {
  posts = [];
  server = { refuse: null, captain: { order, days: [{ day: todayIST(), locks_at: soon(300), locked: false, captain: null, stand_in: 1,
    players: [{ ...order[0], matches: match(soon(300)) }, { ...order[1], matches: match(soon(300)) }] }] } };
  global.fetch = jest.fn(async (url, options) => {
    if (url.endsWith('/account/me')) return { ok: true, json: async () => ({ open: true, user: { name: 'T', email: 't@example.com' } }) };
    if (options?.method === 'POST') {
      posts.push([url.replace(/^.*\/fantasy/, ''), JSON.parse(options.body)]);
      if (server.refuse) return { ok: false, status: server.refuse[0], json: async () => ({ detail: server.refuse[1] }) };
      return { ok: true, json: async () => ({ ok: true, from_day: todayIST() }) };
    }
    if (server.none) return { ok: false, status: 404, json: async () => ({ detail: 'Pick your 11 first.' }) };
    return { ok: true, json: async () => JSON.parse(JSON.stringify(server.captain)) };
  });
});
const radio = (name) => screen.getByRole('radio', { name: new RegExp(name) });

test('one tap makes a captain', async () => {
  render(<CaptainPage />);
  await screen.findByText('2 of your 11 play today');
  expect(radio('Ishan Kishan')).toHaveTextContent('Captain if you choose nobodyMake captain');
  fireEvent.click(radio('Jasprit Bumrah'));
  expect(radio('Jasprit Bumrah')).toBeChecked();
  await screen.findByText('Jasprit Bumrah counts double today.');
  expect(posts).toEqual([['/captain', { day: todayIST(), player: 2 }]]);
});

test('too late: the choice goes back and says why', async () => {
  render(<CaptainPage />);
  await screen.findByText('2 of your 11 play today');
  server.refuse = [409, 'That day’s captain is locked: one of your players’ matches has started.'];
  server.captain.days[0].locked = true;
  fireEvent.click(radio('Jasprit Bumrah'));
  await screen.findByText(/captain is locked/);
  expect(radio('Jasprit Bumrah')).not.toBeChecked();
  await screen.findByText('Ishan Kishan is captain and counts double, up or down.');  // the stand-in
  expect(radio('Ishan Kishan')).toBeDisabled();
});

test('it locks on this page when the time passes, without a reload', async () => {
  server.captain.days[0].locks_at = soon(-1);
  render(<CaptainPage />);
  await screen.findByText('Ishan Kishan is captain and counts double, up or down.');
  expect(radio('Jasprit Bumrah')).toBeDisabled();
});

test('somebody we didn’t expect to play can still be captain', async () => {
  render(<CaptainPage />);
  await screen.findByText('2 of your 11 play today');
  expect(screen.queryByRole('radio', { name: /Dewald Brevis/ })).toBeNull();
  fireEvent.click(screen.getByText('My player’s match isn’t listed'));
  fireEvent.click(radio('Dewald Brevis'));
  await waitFor(() => expect(posts).toEqual([['/captain', { day: todayIST(), player: 3 }]]));
});

test('the order', async () => {
  render(<CaptainPage />);
  await screen.findByText('If you forget');
  expect(screen.queryByText('Save this order')).toBeNull();
  expect(screen.getByLabelText('Move Ishan Kishan up')).toBeDisabled();
  fireEvent.click(screen.getByLabelText('Move Dewald Brevis up'));
  fireEvent.click(screen.getByText('Save this order'));
  await screen.findByText('Your order counts from today.');
  expect(posts).toEqual([['/captain-order', { players: [1, 3, 2] }]]);
});

test('no 11, and nobody playing', async () => {
  server.captain.days = [];
  const { unmount } = render(<CaptainPage />);
  await screen.findByText('None of your 11 play in the next week');
  unmount();
  server.none = true;
  render(<CaptainPage />);
  await screen.findByText('Pick your 11 first');
});

test('days and times in words', () => {
  const evening = new Date('2027-01-05T20:00:00Z');  // 1:30 am on the 6th in India
  expect(todayIST(evening)).toBe('2027-01-06');
  expect([dayWords('2027-01-06', evening), dayWords('2027-01-07', evening), dayWords('2027-01-09', evening)]).toEqual(['today', 'tomorrow', 'on Saturday 9 January']);
  expect([dayTab('2027-01-06', evening), dayTab('2027-01-09', evening)]).toEqual(['Today', 'Sat 9']);
  expect(until('2027-01-05T20:01:00Z', evening)).toBe('in 1 minute');
  expect(until('2027-01-05T19:00:00Z', evening)).toBe('now');
  expect(until('2027-01-05T23:00:00Z', evening)).toMatch(/^at /);
  expect(moved([1, 2, 3], 2, -1)).toEqual([1, 3, 2]);
  expect(moved([1, 2, 3], 0, -1)).toEqual([1, 2, 3]);
});
