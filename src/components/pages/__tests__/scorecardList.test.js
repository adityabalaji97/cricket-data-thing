import { headingOf } from '../ScorecardList';
import { chanceLine, comeback, inningsRuns, percent, runBars } from '../../look/matchRow';

jest.mock('react-router-dom', () => ({ Link: () => null, useLocation: () => ({ search: '' }), useNavigate: () => () => {} }), { virtual: true });
const none = { competition: '', team: '', opponent: '', year: '', on: '', sort: '' };

test('the heading says what the filters say', () => {
  expect(headingOf(none)).toBe('Latest matches');
  expect(headingOf({ ...none, competition: 'IPL', sort: 'comebacks' })).toBe('Biggest comebacks in the IPL');
  expect(headingOf({ ...none, team: 'India', opponent: 'Pakistan', competition: 'T20I', year: '2022' })).toBe('India v Pakistan in T20Is, 2022');
  expect(headingOf({ ...none, on: '10-23' })).toBe('Matches on 23 October');
  expect(headingOf({ ...none, competition: "Men's Hundred" })).toBe('Latest matches in the Hundred');
});

test('a comeback is a win from under 25%', () => {
  const c = { points: [[0, 0.5], [0.5, 0.2], [0.98, 0.0011], [1, 1]], low: 0.0011, low_at: 0.98, over: 19 };
  expect(comeback(c)).toBe(true); expect(comeback({ ...c, low: 0.3 })).toBe(false); expect(comeback(null)).toBe(false);
  expect(percent(0.0011)).toBe('under 1%'); expect(percent(0.0118)).toBe('1%');
  expect(chanceLine(c)).toContain('<circle'); expect(chanceLine({ ...c, low: 0.4 })).not.toContain('<circle');
});

test('runs as bars, two innings apart', () => {
  expect(inningsRuns({ line: '384 & 329/8d' })).toEqual([384, 329]); expect(inningsRuns({ runs: 311, wickets: 5 })).toEqual([311]);
  expect(runBars([{ line: '384 & 329/8d' }, { line: '363 & 273' }], 0).match(/<rect/g)).toHaveLength(4);
});
