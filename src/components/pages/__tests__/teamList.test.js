import { compOf } from '../TeamList';

// react-router v7 doesn't resolve under this Jest setup (as in the landing tests).
jest.mock('react-router-dom', () => ({ Link: () => null, useLocation: () => ({ search: '' }), useNavigate: () => () => {} }), { virtual: true });

test('the IPL leads by default, and in links from before', () => {
  ['', '?league=IPL', '?league=Indian+Premier+League', '?in=nonsense'].forEach((s) => expect(compOf(s)).toBe('IPL'));
});

test('T20Is, from today’s links and the old ones', () => {
  ['?in=T20I', '?scope=t20i', '?scope=T20I'].forEach((s) => expect(compOf(s)).toBe('T20I'));
});

test('any other competition by its name', () => {
  expect(compOf('?in=TEST')).toBe('TEST'); expect(compOf("?in=Men's%20Hundred")).toBe("Men's Hundred"); expect(compOf('?league=BBL')).toBe('BBL');
});
