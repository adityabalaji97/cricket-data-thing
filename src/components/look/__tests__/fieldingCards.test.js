import { fieldingCards, partOf } from '../fieldingCards';
import { bandOf } from '../../fielding/CatchMap';

const who = (player, catches) => ({ player, matches: 50, catches, stumpings: 0, run_outs: 4, direct: 1, per_match: catches / 50 });
const three = [who('A One', 30), who('B Two', 20), who('C Three', 10)];
const spots = [{ player: 'A One', n: 9, matches: 50 }, { player: 'B Two', n: 5, matches: 50 }, { player: 'C Three', n: 2, matches: 50 }];
const d = { in: 'IPL', format: 'T20', since: 2008, matches: 1243, coverage: 100, least: 50, catches: three, rate: three, run_outs: three, keepers: [], where: { behind: [], infield: spots, deep: spots }, spots: 6248, share: { behind: 26, infield: 25, deep: 49 } };

test('the parts of the field are the map elsewhere’s', () => {
  [[180, 100], [180, 200], [10, 180], [100, 100], [250, 164], [181, 20]].forEach(([x, y]) => expect(partOf(x, y)).toBe(bandOf(x, y)));
});

test('cards: no keepers’ view without keepers, a tap picks the fielder, the map waits for one', () => {
  const picked = []; const base = { word: 'the IPL', open: 'A One', onPick: (p) => picked.push(p) };
  const cards = fieldingCards(d, base);
  expect(cards.map((c) => c.id)).toEqual(['most', 'parts', 'share']);
  expect(cards[0].views.map((v) => v.name)).toEqual(['Catches', 'A match', 'Run-outs']);
  cards[0].views[0].hits.items[1].onClick(); expect(picked).toEqual(['B Two']);
  expect(cards[1].views.map((v) => v.name)).toEqual(['Infield', 'Deep']);
  const fielder = { player: 'A One', catches: 30, map: { points: [{ x: 180, y: 300, n: 2 }], plotted: 12, bands: { behind: 0, infield: 0, deep: 100 } } };
  expect(fieldingCards(d, { ...base, fielder }).map((c) => c.id)).toEqual(['most', 'where', 'parts', 'share']);
});
