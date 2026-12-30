import { MOVED, place, previewCards, sideWord } from '../previewCards';
import { readAsk, writeAsk } from '../../pages/PreviewPage';
import DATA from './previewFixtures.json'; // GET /preview-page, 30 Dec 2026, trimmed

jest.mock('react-router-dom', () => ({ Link: () => null, useLocation: () => ({ search: '' }), useNavigate: () => () => {} }), { virtual: true });

const by = (d) => Object.fromEntries(previewCards(d).map((c) => [c.id, c]));

test('the answer comes first, and every picture has a title and a sample', () => {
  Object.values(DATA).forEach((d) => {
    const cards = previewCards(d);
    expect(cards[0].id).toBe('expect');
    expect(cards.length).toBeLessThanOrEqual(d.format === 'TEST' ? 6 : 8);
    cards.forEach((c) => { expect(c.title).toBeTruthy(); expect(c.sample).toBeTruthy(); expect(JSON.stringify(c)).not.toMatch(/NaN|undefined|Infinity|null%/); });
  });
});

test('headlines say what usually happens and who looks stronger', () => {
  expect(by(DATA['ps-st']).expect.title).toBe('145 to 175 batting first, Perth slightly stronger');
  expect(by(DATA.odi).expect.title).toBe('245 to 355 batting first, India slightly stronger');
  expect(by(DATA.mcg).expect.title).toBe('Pace takes 81% of wickets; New Zealand have won 1 of 5 in Australia');
  expect(by(DATA.mcg).expect.svg).toContain('Wickets to pace');
  expect(by(DATA.new).expect.sample).toMatch(/^\d+ T20Is in these sides’ games/);
  expect(by(DATA.test).expect.title).toBe('Spin takes 66% of wickets; Australia have won 2 of 8 in India');
});

test('a ground with little history says what it was widened to', () => {
  const odi = by(DATA.odi);
  expect(odi.expect.sample).toBe('78 ODIs in India, 2021–26');
  expect(odi.expect.keys.map((k) => k.name)).toEqual(['middle half in India', 'the 6 at Wankhede']);
  expect(odi.enough.title).toBe('What has been enough in India?');
  expect(by(DATA.test).innings.keys[1].name).toBe('the 2 at Nagpur');
});

test('a neutral ground and sides that have never played there', () => {
  const uae = by(DATA.uae);
  expect(uae.expect.title).toBe('Spin takes 54% of wickets');
  expect(uae.sides).toBeUndefined();
});

test('meetings name the winner; bowlers with the better average get the longer bar', () => {
  expect(by(DATA['ps-st']).meetings.games[0].say).toBe('Perth won batting first at Sydney Showground');
  const bowl = by(DATA.test).players.views[0]; expect(bowl.name).toBe('Bowling');
  const widths = [...bowl.svg.matchAll(/height="9"/g)]; expect(widths.length).toBeGreaterThan(2);
  const w = [...bowl.svg.matchAll(/width="([\d.]+)" height="9"/g)].map((m) => +m[1]); expect(w).toEqual([...w].sort((a, b) => b - a));
});

test('grounds and sides are called what people call them', () => {
  expect(['Wankhede Stadium', 'Vidarbha Cricket Association Stadium, Jamtha, Nagpur', 'Melbourne Cricket Ground', 'Perth Stadium', 'Adelaide Oval', 'M Chinnaswamy Stadium, Bengaluru', 'County Ground, Bristol'].map(place))
    .toEqual(['Wankhede', 'Nagpur', 'the MCG', 'Perth', 'Adelaide Oval', 'M Chinnaswamy', 'Bristol']);
  expect(['Mumbai Indians', 'Royal Challengers Bengaluru', 'Sydney Thunder', 'St Kitts & Nevis Patriots', 'MI Cape Town'].map((n) => sideWord(n, 'IPL')))
    .toEqual(['Mumbai', 'Bengaluru', 'Thunder', 'St Kitts', 'MI Cape Town']);
  expect(sideWord('New Zealand', null)).toBe('New Zealand');
});

test('old links open the same match, and their cards have a home', () => {
  const old = readAsk('?venue=Wankhede%20Stadium&team1=India&team2=Australia&includeInternational=true&topTeams=20&autoload=true&story=1&fmt=mens-odi&dayNight=night&matchId=7');
  expect(old).toMatchObject({ venue: 'Wankhede Stadium', team1: 'India', light: 'night', scope: 'comp', matchId: '7', win: { fmt: 'ODI', period: 'recent' } });
  expect(readAsk(writeAsk(old))).toEqual(old);
  const ids = new Set(Object.values(DATA).flatMap((d) => previewCards(d).map((c) => c.id)));
  Object.values(MOVED).forEach((id) => expect(ids.has(id)).toBe(true));
});
