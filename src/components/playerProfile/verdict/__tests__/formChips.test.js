import { tone, winChance } from '../FormChips';

jest.mock('react-router-dom', () => ({ Link: () => null }), { virtual: true });

test('wickets count: 2/7 is a good day and 0/35 is not, whatever the runs say', () => {
  expect(tone(winChance({ raa: 0.86, bowl: { wpa: 0.218 } }))).toBe('up');
  expect(tone(winChance({ raa: 10.01, bowl: { wpa: -0.034 } }))).toBe('down');
});
test('bat and ball add up, and a match with no win model stays neutral', () => {
  expect(winChance({ bowl: { wpa: 0.1 }, bat: { wpa: -0.04 } })).toBeCloseTo(6);
  expect(winChance({ bowl: { wpa: null }, bat: { wpa: 0 } })).toBe(0);
  expect(tone(winChance({ bowl: { wpa: null } }))).toBe('none');
});
