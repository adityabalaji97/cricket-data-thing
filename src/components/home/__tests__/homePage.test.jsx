import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import HomePage from '../HomePage';
import SiteBar, { hasBothLooks } from '../../nav/SiteBar';
import { flipLook } from '../../look/useLook';
import { EXAMPLES, examplesFor } from '../examples';
import { beat, leadOf, rangeBar, resultOf, rowSays, whenOf } from '../homeWords';
import MATCHES from '../../look/__tests__/previewFixtures.json';

let mockPath = '/'; const mockGo = jest.fn();
jest.mock('react-router-dom', () => ({ Link: ({ to, children, ...rest }) => <a href={to} {...rest}>{children}</a>, useNavigate: () => mockGo, useLocation: () => ({ pathname: mockPath, search: '', hash: '' }) }), { virtual: true });
jest.mock('axios', () => ({ get: jest.fn(), post: jest.fn() }));
jest.mock('../../../context/FormatContext', () => ({ useFormat: () => ({ isDefaultFormat: true }) }));

const now = new Date(2027, 0, 1, 9, 0);
const fixture = (more = {}) => ({ match_id: '1', start_utc: new Date(2027, 0, 1, 13, 45).toISOString(), venue: 'Adelaide Oval', team1: 'Adelaide Strikers', team2: 'Melbourne Stars', format: 'T20', league: 'BBL', where: 'here', country: 'Australia', range: { lo: 153, mid: 166, hi: 198 }, tests: null, ahead: null, ...more });
const game = { match_id: '7', date: '2026-12-24', format: 'T20', competition_display: 'BBL', team1: 'Hurricanes', team2: 'Renegades', winner: 'Renegades', result_text: 'Renegades won by 6 wickets (DLS)', innings_scores: [{ team: 'Hurricanes', runs: 153, wickets: 8 }, { team: 'Renegades', runs: 134, wickets: 4 }], chance: null, best: null, target: { runs: 131, balls: 96 } };
const page = { day: '2027-01-01', lead: { kind: 'match', match_id: '1', fixture: fixture(), page: null }, next: [fixture({ match_id: '2' })], recent: [game], soon: [{ match_id: '9', format: 'T20', ended: '2026-12-27', team1: 'India', team2: 'Sri Lanka', winner: 'India', result_text: 'India won by 17 runs' }], building: false };
const answer = (d) => { global.fetch = jest.fn((u) => Promise.resolve({ ok: true, json: () => Promise.resolve(String(u).includes('/home-page') ? d : { suggestions: [{ type: 'player', name: 'V Kohli', display_name: 'Virat Kohli' }] }) })); };
beforeEach(() => { mockPath = '/'; mockGo.mockClear(); window.scrollTo = () => {}; answer(page); });

test('the ask box comes first, then the day’s picture, the matches and the games', async () => {
  render(<HomePage />);
  expect(screen.getByText('Hindsight shows you why.')).toBeInTheDocument();
  expect(await screen.findByText('Adelaide Strikers v Melbourne Stars', { selector: 'h2' })).toBeInTheDocument();
  expect(screen.getAllByRole('heading').map((h) => h.textContent)).toEqual(['Cricket, ball by ball. Hindsight shows you why.', 'Adelaide Strikers v Melbourne Stars', 'Next matches', 'Recent games']);
  expect(screen.getAllByRole('link').map((a) => a.getAttribute('href')).filter((h) => h.startsWith('/scorecard/'))).toEqual(['/scorecard/7']); // no link where there is no scorecard
  expect(screen.getByText('India beat Sri Lanka by 17 runs')).toBeInTheDocument();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'kohli v spin' } }); fireEvent.click(screen.getByRole('button', { name: 'Ask' }));
  expect(mockGo).toHaveBeenCalledWith('/query?nl=kohli%20v%20spin');
});

test('a preview still being built is asked for again', async () => {
  jest.useFakeTimers(); answer({ ...page, building: true }); render(<HomePage />);
  await React.act(async () => { for (let i = 0; i < 6; i += 1) await Promise.resolve(); }); await React.act(async () => { jest.advanceTimersByTime(5100); });
  expect(global.fetch.mock.calls.filter(([u]) => u.includes('/home-page')).length).toBe(2); jest.useRealTimers();
});

test('every preview has a claim, and no picture is broken', () => {
  Object.values(MATCHES).filter((p) => p?.ground && p.team1).forEach((p) => {
    const c = leadOf({ kind: 'match', match_id: '1', fixture: fixture({ format: p.format, team1: p.team1, team2: p.team2, venue: p.venue, league: p.league }), page: { ...p, ground: { ...p.ground, ...(p.ground.points ? { points: [] } : {}) }, met: [], meetings: null, likely: null, sides: null, stronger: p.league ? null : p.stronger } }, now);
    expect(`${c.title}${c.over}${c.svg}`).not.toMatch(/undefined|NaN|null/); expect(c.title).toMatch(/ v /); expect(c.go).toBe('Open the preview'); expect(c.over).toMatch(/today 1:45 pm at /);
  });
});

test('what the rows may say', () => {
  expect(rowSays(fixture())).toEqual([]);
  expect(rowSays(fixture({ where: 'all' }))).toEqual(['Few games here: the range is the whole BBL']);
  expect(rowSays(fixture({ format: 'ODI', league: null, where: 'country', country: 'India', ahead: 'India' }))).toEqual(['India are well ahead: such sides win about 3 in 4', 'Few games here: the range is ODIs in India']);
  expect(rowSays(fixture({ format: 'TEST', league: null, range: null, tests: [10, 1, 2017] }))).toEqual(['10 Tests here since 2017, 1 drawn']);
  expect(rowSays(fixture({ format: 'TEST', is_live: true, stumps: true, team1_score: '247', team2_score: null }))).toEqual(['Adelaide Strikers 247']); expect(rowSays(fixture({ is_live: true, team1_score: '247' }))).toEqual([]); // no scores while it is on
  expect(resultOf(game)).toBe('Won by 6 wickets, target 131 from 16 overs'); expect(resultOf({ result_text: 'Match drawn' })).toBe('Match drawn'); expect(resultOf({ result_text: 'Match tied (India won the Super Over)' })).toBe('Match tied (India won the Super Over)');
  expect(beat({ team1: 'South Africa', team2: 'England', winner: 'England', result_text: 'England won by an innings and 3 runs' })).toBe('England beat South Africa by an innings and 3 runs');
  expect(rangeBar({ lo: 90, mid: 100, hi: 300 })).not.toMatch(/NaN|-\d/);
  expect(whenOf(new Date(2027, 0, 2, 10, 30).toISOString(), now)).toBe('Tomorrow 10:30 am'); expect(whenOf(new Date(2027, 0, 3, 10, 30).toISOString(), now)).toBe('Sun 10:30 am');
});

test('the example chips open a stored query, two a day that fit one line', () => {
  EXAMPLES.forEach((x) => { const p = new URLSearchParams(x.to.split('?')[1]); expect(p.has('nl')).toBe(false); expect(p.get('q')).toBe(x.q); expect(p.getAll('group_by').length).toBeGreaterThan(0); expect(p.get('fmt')).toBeTruthy(); });
  const seen = new Set(); for (let d = 0; d < 4; d += 1) { const two = examplesFor(Date.parse('2026-11-24T06:00:00Z') + d * 864e5); two.forEach((x) => seen.add(x.q)); expect(two[0].say.length + two[1].say.length).toBeLessThan(37); }
  expect(seen.size).toBe(EXAMPLES.length);
  expect(examplesFor(Date.parse('2026-11-24T18:29:00Z'))).not.toEqual(examplesFor(Date.parse('2026-11-24T18:31:00Z'))); // midnight in India
});

test('the bars: search and More open over the page, and the look follows the switch', async () => {
  render(<SiteBar />); const top = () => document.querySelector('.hb-top');
  expect(screen.getByRole('switch', { name: 'Dark' })).toHaveAttribute('aria-checked', 'true'); fireEvent.click(screen.getByRole('switch')); expect(top().dataset.look).toBe('book'); React.act(flipLook); expect(top().dataset.look).toBe('night');
  const foot = document.querySelector('.hb-foot'); fireEvent.click([...foot.querySelectorAll('button')].find((b) => b.textContent === 'Search'));
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'virat' } });
  expect((await screen.findByText('Virat Kohli')).closest('a').getAttribute('href')).toContain('/player?name=Virat+Kohli'); expect(screen.getByText('Ask “virat”').closest('a').getAttribute('href')).toBe('/query?nl=virat');
  fireEvent.keyDown(document, { key: 'Escape' }); expect(screen.queryByRole('searchbox')).toBeNull();
  fireEvent.click([...foot.querySelectorAll('button')].find((b) => b.textContent === 'More')); expect(screen.getByRole('link', { name: 'Lineup Lab' })).toBeInTheDocument();
});

test('a page that is still dark only keeps dark bars, its name and no switch', () => {
  mockPath = '/team-builder'; React.act(flipLook); render(<SiteBar />);
  expect(document.querySelector('.hb-top').dataset.look).toBe('night'); expect(screen.getByRole('heading', { name: 'Lineup Lab' })).toBeInTheDocument(); expect(screen.queryByRole('switch')).toBeNull(); React.act(flipLook);
  expect(['/', '/scorecard/12', '/player'].every(hasBothLooks)).toBe(true); expect(['/scorecards/x', '/games', '/venues', '/fantasy'].some(hasBothLooks)).toBe(false);
});
