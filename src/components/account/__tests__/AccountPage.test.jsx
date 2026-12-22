import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import AccountPage from '../AccountPage';
import { inAppBrowser, openOutsideUrl, signInUrl } from '../../../utils/account';

let mockQuery = '';
jest.mock('react-router-dom', () => ({
  Link: ({ to, children }) => <a href={to}>{children}</a>,
  useSearchParams: () => [new URLSearchParams(mockQuery)],
}), { virtual: true });

const person = { name: 'Asha', email: 'asha@example.com' };
let server;
beforeEach(() => {
  mockQuery = '';
  server = { open: true, user: null };
  global.fetch = jest.fn(async (url, options) => {
    if (/sign-out|delete/.test(url)) server.user = null;
    return { ok: true, json: async () => (options?.method === 'POST' ? { ok: true } : { ...server }) };
  });
});

test('signed out: Google, and back to this page', async () => {
  render(<AccountPage />);
  const go = await screen.findByText('Continue with Google');
  expect(go.closest('a')).toHaveAttribute('href', signInUrl('/account'));
});

test('not configured: no button', async () => {
  server.open = false;
  render(<AccountPage />);
  await screen.findByText('Signing in isn’t open yet');
  expect(screen.queryByText('Continue with Google')).toBeNull();
});

test('says what happened when Google sent them back without signing in', async () => {
  mockQuery = 'signin=cancelled';
  render(<AccountPage />);
  await screen.findByText(/You stopped at Google/);
});

test('sign out', async () => {
  server.user = person;
  render(<AccountPage />);
  await screen.findByText('Signed in as Asha');
  fireEvent.click(screen.getByText('Sign out'));
  await screen.findByText('You’re signed out.');
  expect(screen.queryByText('asha@example.com')).toBeNull();
});

test('deleting takes a second tap, and keeping is the default', async () => {
  server.user = person;
  render(<AccountPage />);
  fireEvent.click(await screen.findByText('Delete account'));
  expect(screen.getByText('Keep my account')).toHaveFocus();
  expect(global.fetch.mock.calls.some(([u]) => u.endsWith('/delete'))).toBe(false);
  fireEvent.click(screen.getByText('Delete my account'));
  await screen.findByText('Your account is deleted.');
  const [, sent] = global.fetch.mock.calls.find(([u]) => u.endsWith('/delete'));
  expect(sent).toMatchObject({ method: 'POST', credentials: 'include', body: '{"confirm":"delete"}' });
});

test('coming back with the back button asks again instead of showing the last person', async () => {
  server.user = person;
  render(<AccountPage />);
  await screen.findByText('Signed in as Asha');
  server.user = null;
  act(() => { window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true })); });
  expect(screen.queryByText('Signed in as Asha')).toBeNull();
  await waitFor(() => screen.getByText('Sign in to Hindsight'));
});

test('in-app browsers', () => {
  const iphone = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)';
  const android = 'Mozilla/5.0 (Linux; Android 15; Pixel 9; wv) AppleWebKit/537.36 Chrome/130 Mobile Safari/537.36';
  expect(inAppBrowser(`${iphone} Mobile/15E148 Instagram 350.0`)).toBe('Instagram');
  expect(inAppBrowser(`${iphone} Mobile/15E148`)).toBe('this app');
  expect(inAppBrowser(android)).toBe('this app');
  expect(inAppBrowser(`${iphone} Version/18.0 Mobile/15E148 Safari/604.1`)).toBeNull();
  expect(inAppBrowser(android.replace('; wv', ''))).toBeNull();
  expect(openOutsideUrl('https://hindsightcricket.com/account', android)).toMatch(/^intent:\/\/hindsightcricket\.com\/account#Intent;scheme=https;/);
  expect(openOutsideUrl('https://hindsightcricket.com/account', iphone)).toBeNull();
});
