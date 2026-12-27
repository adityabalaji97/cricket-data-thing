import React from 'react';
import { render, screen } from '@testing-library/react';
import { TestTeamCards, testSummary } from '../TestTeamCards';

jest.mock('react-router-dom', () => ({
  Link: ({ children }) => <span>{children}</span>, useLocation: () => ({ pathname: '/team', search: '' }), useNavigate: () => () => {},
}), { virtual: true });

const r = (won, lost, drew) => ({ won, lost, drew, of: won + lost + drew });
const kind = (value, rank) => ({ value, rank, of: 12 });
const page = {
  team: 'India', played: 45, won: 21, lost: 17, drawn: 7, rating: { now: 1613, rank: 4, of: 12, series: [{ date: '2026-11-27', elo: 1613 }] },
  wicket: { bat: { all: kind(34.2, 2), pace: kind(32.8, 3), spin: kind(35.7, 5) }, bowl: { all: kind(27.1, 3), pace: kind(28.6, 4), spin: kind(25.6, 2) } },
  results: { last: [], home: r(13, 7, 1), away: r(8, 10, 6), batting_first: r(12, 9, 3), batting_second: r(9, 8, 4),
    abroad: [{ name: 'Australia', ...r(1, 3, 1) }], against: [{ name: 'England', ...r(6, 4, 1) }] },
  order: { tests: 10, rows: [{ position: 7, batter: 'Dhruv Jurel', innings: 5, average: null }] },
  top: { bat: [{ name: 'Shubman Gill', runs: 2600, average: 47.3 }], bowl: [], min_balls: { bat: 300, bowl: 400 } },
};

test('the summary: the rating, the best and worst of pace and spin, and the record with draws', () => {
  expect(testSummary(page).map((x) => `${x.rank} | ${x.what}`)).toEqual([
    '4th of 12 | Rating · 1613', '2nd of 12 | Spin bowling · 25.6 runs a wicket', '5th of 12 | Batting v spin · 35.7 runs a wicket',
    '21–17–7 | Won–lost–drew · 45 Tests']);
  expect(testSummary({ ...page, rating: null, wicket: { bat: {}, bowl: {} } })).toHaveLength(1);
});

test('the cards draw, and a batter never out has no average', () => {
  render(<TestTeamCards team="India" data={page} win={{ fmt: 'TEST', period: 'recent' }} />);
  expect(screen.getByText('Away, by country')).toBeInTheDocument();
  expect(screen.getByText('1–3–1')).toBeInTheDocument();
  expect(screen.getByText('Dhruv Jurel')).toBeInTheDocument();
  expect(screen.getByText('–')).toBeInTheDocument();
});
