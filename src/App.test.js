import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import LandingPage from './components/LandingPage';
import { FormatProvider } from './context/FormatContext';

// ChartExportButton imports axios, which ships as ESM that Jest doesn't transform.
jest.mock('axios', () => ({ get: jest.fn(), post: jest.fn() }));

// react-router-dom 7 ships ES modules Jest can't resolve; plain anchors stand in for Link.
jest.mock('react-router-dom', () => {
  const React = require('react');
  return {
    Link: React.forwardRef(({ children, to, ...props }, ref) => (
      <a ref={ref} href={typeof to === 'string' ? to : '#'} {...props}>{children}</a>
    )),
    useNavigate: () => jest.fn(),
    useLocation: () => ({ pathname: '/', search: '', hash: '' }),
  };
}, { virtual: true });

const mockResponse = (payload) => Promise.resolve({
  ok: true,
  json: () => Promise.resolve(payload),
});

beforeEach(() => {
  window.matchMedia = window.matchMedia || (() => ({
    matches: false,
    addEventListener: jest.fn(),
    removeEventListener: jest.fn(),
    addListener: jest.fn(),
    removeListener: jest.fn(),
    dispatchEvent: jest.fn(),
  }));

  global.fetch = jest.fn((url) => {
    const target = String(url);
    if (target.includes('/fixtures/upcoming')) {
      return mockResponse([]);
    }
    if (target.includes('/recent-matches/big')) {
      return mockResponse({ games: [
        { match_id: '2', format: 'T20', league: null, ended: '2026-12-27', team1: 'India', team1_score: '259/6', team2: 'Sri Lanka', team2_score: '242 (19.4)',
          winner: 'India', result_text: 'India won by 17 runs', loaded: false },
        { match_id: '1', format: 'T20', league: null, ended: '2026-12-24', team1: 'India', team1_score: '191/8 (20.0)', team2: 'Sri Lanka', team2_score: '161/7 (20.0)',
          winner: 'India', result_text: 'India won by 30 runs', loaded: true, why: 'India won from as low as 29% win probability.' },
      ] });
    }
    if (target.includes('/landing/featured-innings')) {
      return mockResponse([]);
    }
    if (target.includes('/teams/elo-rankings')) {
      return mockResponse({ rankings: [] });
    }
    return mockResponse({});
  });
});

test('renders redesigned landing sections and explore drawer', async () => {
  render(<FormatProvider><LandingPage /></FormatProvider>);

  expect(await screen.findByText("Today's Matches")).toBeInTheDocument();
  // L1: the promise and the ask box come first.
  expect(screen.getByText('Hindsight shows you why.')).toBeInTheDocument();
  expect(screen.getByRole('searchbox', { name: /ask a cricket question/i })).toBeInTheDocument();
  const chips = screen.getAllByRole('link').filter((a) => (a.getAttribute('href') || '').startsWith('/query?'));
  expect(chips).toHaveLength(3); // two under the ask box, one in "What you can look up"
  chips.forEach((a) => expect(a.getAttribute('href')).not.toContain('nl='));
  // The big games follow the ask box: one with a scorecard opens it, last night's says it is coming.
  expect(await screen.findByText('India won from as low as 29% win probability.')).toBeInTheDocument();
  expect(screen.getByText('Scorecard soon')).toBeInTheDocument();
  expect(screen.getAllByRole('link').map((a) => a.getAttribute('href')).filter((h) => (h || '').startsWith('/scorecard/'))).toEqual(['/scorecard/1']);
  expect(screen.getByText('What you can look up')).toBeInTheDocument();
  expect(screen.getByText('Recent Standout Innings')).toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: /explore/i }));

  expect(screen.getAllByRole('link', { name: 'Lineup Lab' }).length).toBeGreaterThan(0);
  expect(screen.getByText(/Himanish Ganjoo & TechRadar/)).toBeInTheDocument();
});

test('a failed fixtures request shows an error with a retry, not "No match today"', async () => {
  const ok = global.fetch.getMockImplementation();
  let fail = true;
  global.fetch.mockImplementation((url) => (String(url).includes('/fixtures/upcoming') && fail
    ? Promise.resolve({ ok: false, status: 503, json: () => Promise.resolve({}) })
    : ok(url)));
  render(<FormatProvider><LandingPage /></FormatProvider>);

  expect(await screen.findByText("Couldn't load the fixtures.")).toBeInTheDocument();
  expect(screen.queryByText(/No match today/)).not.toBeInTheDocument();

  fail = false;
  fireEvent.click(screen.getAllByRole('button', { name: 'Try again' })[0]);
  await waitFor(() => expect(screen.queryByText("Couldn't load the fixtures.")).not.toBeInTheDocument());
});
