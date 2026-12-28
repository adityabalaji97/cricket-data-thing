import { dayLabel, scoreLine } from '../BigGames';

jest.mock('react-router-dom', () => ({ Link: () => null }), { virtual: true });

test('days are counted in IST', () => {
  const now = Date.parse('2026-12-27T19:00:00Z'); // 00:30 on the 28th in India
  expect([dayLabel('2026-12-28', now), dayLabel('2026-12-27', now), dayLabel('2026-12-24', now)]).toEqual(['Today', 'Yesterday', '24 Dec']);
});

test('full overs and all-out wickets are left unsaid', () => {
  expect(['191/8 (20.0)', '397/8 (50.0)', '169/5 (16.3)', '301/10 (39.4)', '148/8 (20)', '384 & 329/8d'].map(scoreLine))
    .toEqual(['191/8', '397/8', '169/5 (16.3)', '301 (39.4)', '148/8', '384 & 329/8d']);
});
