import { fetchTestDay, testDayLabel } from '../iplSchedule';

test('a Test being played says its day, and stumps once play has closed', () => {
  expect(testDayLabel({ isLive: true, day: 2, stumps: false })).toBe('Day 2');
  expect(testDayLabel({ isLive: true, day: 1, stumps: true })).toBe('Day 1, stumps');
  expect(testDayLabel({ isLive: true, day: null })).toBeNull(); // a live T20
  expect(testDayLabel({ isLive: false, day: null })).toBeNull();
});

test('no answer for the day never breaks the page', async () => {
  global.fetch = jest.fn().mockRejectedValue(new Error('down'));
  expect(await fetchTestDay('1')).toBeNull();
  global.fetch = jest.fn().mockResolvedValue({ ok: false });
  expect(await fetchTestDay('1')).toBeNull();
});
