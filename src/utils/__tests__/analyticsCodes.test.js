import { withoutCodes } from '../analytics';

test('an invite code never reaches the counts', () => {
  expect(withoutCodes('/fantasy/join/abcdefghjk')).toBe('/fantasy/join/-');
  expect(withoutCodes('https://hindsightcricket.com/fantasy/join/abcdefghjk?x=1')).toBe('https://hindsightcricket.com/fantasy/join/-?x=1');
  expect(withoutCodes('/fantasy/league/7')).toBe('/fantasy/league/7');
  expect(withoutCodes('/query?nl=join')).toBe('/query?nl=join');
});
