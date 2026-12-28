import { failedRequest, reportError, resetReports } from '../reportErrors';
import { track } from '../analytics';

jest.mock('../analytics', () => ({ track: jest.fn() }));
beforeEach(() => { track.mockClear(); resetReports(); });

const ours = 'https://hindsightcricket.com';
const request = (path, responseStatus, duration = 100) => failedRequest({ name: `${ours}${path}`, responseStatus, duration }, ours);

test('a failed request of ours is named without what was asked', () => {
  expect(request('/api/fantasy/join/AB12CD', 500)).toBe('500 from /api/fantasy');
  expect(request('/api/query/deliveries?batters=X', 504, 30000)).toBe('504 from /api/query');
});

test('a page still being built is no fault, but a 503 after 30 seconds is', () => {
  expect(request('/api/team-page?team=Surrey', 503)).toBeNull();
  expect(request('/api/team-page?team=Surrey', 503, 30000)).toBe('503 from /api/team-page');
});

test('answers, missing pages, other sites and our own reporting are left out', () => {
  expect(request('/api/venues', 200)).toBeNull();
  expect(request('/api/venues', 404)).toBeNull();
  expect(request('/api/events', 500)).toBeNull();
  expect(request('/static/x.js', 500)).toBeNull();
  expect(failedRequest({ name: 'https://other.com/api/x', responseStatus: 500, duration: 1 }, ours)).toBeNull();
});

test('each fault once, five at most, without noise or links', () => {
  reportError('script', new TypeError('x is undefined at https://hindsightcricket.com/a?b=c'));
  reportError('script', new TypeError('x is undefined at https://hindsightcricket.com/a?b=c'));
  reportError('script', 'ResizeObserver loop limit exceeded');
  reportError('script', 'Script error.');
  reportError('promise', undefined);
  expect(track.mock.calls).toEqual([['client_error', { kind: 'script', error: 'TypeError: x is undefined at <link>' }]]);
  for (let i = 0; i < 9; i += 1) reportError('script', `fault ${i}`);
  expect(track).toHaveBeenCalledTimes(5);
});
