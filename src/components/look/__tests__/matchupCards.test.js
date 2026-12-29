import { batName, bowlName, matchupCards } from '../matchupCards';
import { call } from '../names';

const line = (more) => ({ b: 522, r: 313, w: 6, sr: 60, av: 52.2, bw: 87, dot: 72, bd: 8, fs: 11, f: 38, s: 2, sd: 1.2, ...more });
const years = [[2016, 399, 262, 2], [2024, 123, 51, 4]];
const page = (more = {}) => ({ format: 'TEST', bat: 'Steven Smith', bat_team: 'Australia', bat_short: 'Australia', bowl_team: 'New Zealand', bowl_short: 'New Zealand', country: 'New Zealand', hand: 'RHB', since: 2016, until: 2024, ro: 1, o: line(),
  a: line({ av: 56.3 }), b: line({ av: 35.7 }), al: 'anywhere', bl: 'mates', cells: [['OUTSIDE_OFFSTUMP', 'GOOD_LENGTH', 158, 39, 3], ['ON_THE_STUMPS', 'FULL', 16, 20, 0], ['DOWN_LEG', 'FULL', 8, 777, 0]], tag: 520,
  zones: [1, 2, 3, 4].map((z) => [z, 40, z === 3 ? 90 : 10]), ground: { c: [['OUTSIDE_OFFSTUMP', 'GOOD_LENGTH', 9000, 1800, 90]], z: [[3, 900, 540]] }, shots: '5k304'.repeat(9), ns: 9, big: false, cat: [[200, 100]], caught: 1, years, outs: [['Caught', 3], ['LBW', 2], ['Run out', 1]], lh: 0, ...more });
const t20 = (more = {}) => page({ format: 'T20', bat: null, bat_team: 'Chennai Super Kings', bat_short: 'CSK', bowl_team: 'Mumbai Indians', bowl_short: 'MI', country: null, hand: null, squads: true, lh: 33, al: 'everyone', bl: 'everyone',
  o: line({ im: -71.8, raa: -64.4, waa: 4.5, wpa: -0.13, sdi: 2.2 }), ...more });
const pair = (bat, bowl, v, e) => ({ bat, bowl, b: 40, r: 50, w: 1, v, e, x: null, p: null });
const get = (d, id, go) => matchupCards(d, go).find((c) => c.id === id);
const clean = (cards) => cards.forEach((c) => [c, ...(c.views || [])].forEach((v) => { expect(v.svg).not.toMatch(/NaN|undefined|null/); expect(`${v.claim || ''}${v.note || ''}`).not.toMatch(/undefined|null/); }));

describe('the Matchups cards', () => {
  test('every picture is complete and carries its sample, one batter and a side', () => {
    const cards = matchupCards(page()); clean(cards); expect(cards.map((c) => c.id)).toEqual(['matchup', 'usual', 'years', 'scoring', 'pitch', 'outs']); expect(cards[0].sample).toBe('522 balls, 2016–24');
    clean(matchupCards(t20()));
  });

  test('sides by the names people use', () => {
    expect(call('Rohit Sharma')).toBe('Rohit'); expect(call('Virat Kohli')).toBe('Kohli'); expect(call('AB de Villiers')).toBe('de Villiers');
    expect(batName({ bat_hand: 'LHB', bat_team: 'Chennai Super Kings', bat_short: 'CSK' })).toBe('CSK left-handers'); expect(bowlName({ bowl_team: 'Mumbai Indians', bowl_short: 'MI', bowl_type: 'lap' })).toBe('MI left-arm pace'); expect(bowlName({})).toBe('everyone');
  });

  test('T20s lead with Impact, Tests with the average, and the shared headline has something to be read against', () => {
    const m = get(t20(), 'matchup'); expect(m.svg.indexOf('Impact')).toBeLessThan(m.svg.indexOf('runs')); expect(m.svg).toContain('−72'); expect(m.svg).toContain('−0.1');
    expect(get(page(), 'matchup').claim).toBe('Steven Smith v New Zealand: average 52.2. Other Australians: 35.7'); expect(get(page(), 'matchup').note).toContain('run-outs count');
  });

  test('too few balls: the totals and nothing else', () => {
    const cards = matchupCards(page({ o: line({ b: 40 }) })); expect(cards).toHaveLength(1); expect(cards[0].note).toBe('too few to judge'); expect(cards[0].svg).not.toContain('average');
    expect(matchupCards({ format: 'T20', bat: 'A B', bowl: 'C D', thin: 1, since: 2020, until: 2020, o: line({ b: 3, r: 4, w: 0 }) })).toHaveLength(1);
  });

  test('a square is coloured by what others do there, not by his own average', () => {
    const svg = get(page(), 'pitch').svg; expect(svg).toContain('>13<'); expect(svg).toContain('20*'); expect(svg).not.toContain('777'); // 15 balls make a Test square
    expect(svg).toMatch(/--bad/); expect(get(page({ ground: { c: [], z: [] } }), 'pitch').svg.match(/<polygon[^>]*--bad/g)).toBeNull();
    expect(get(page({ format: 'T20', cells: [['ON_THE_STUMPS', 'FULL', 6, 9, 0], ['ON_THE_STUMPS', 'YORKER', 5, 777, 0]] }), 'pitch').svg).not.toContain('777');
  });

  test('a side opens on areas with lines a touch away; one batter with few shots on lines', () => {
    expect(get(t20({ ns: 414 }), 'scoring').views.map((v) => v.name)).toEqual(['Areas', 'Lines']); expect(get(page(), 'scoring').views.map((v) => v.name)).toEqual(['Lines', 'Areas']);
    expect(get(t20(), 'scoring').note).toContain('left-handers flipped'); expect(get(page(), 'scoring').note).not.toContain('flipped');
  });

  test('a bar luck could explain is faded, and a headline needs more than a bold bar', () => {
    const rows = [pair('Sanju Samson', 'Arshdeep Singh', 34.7, 34.6), pair('Shivam Dube', 'Jasprit Bumrah', -32, 30)]; const E = (r, n = 2) => get(t20({ edge: { pairs: { n, rows: r } } }), 'edge');
    expect(E(rows).claim).toBe('Who has the edge?'); expect(E([pair('A Bee', 'C Dee', 5, 30), pair('E Eff', 'G Gee', -5, 30)]).claim).toBe('Nobody clearly ahead');
    expect(E([rows[0], pair('Shivam Dube', 'Jasprit Bumrah', -60, 30)]).claim).toBe('Bumrah has Dube’s number'); expect(E([rows[0], pair('A Bee', 'C Dee', 5, 30)]).svg.match(/opacity="0.38"/g)).toHaveLength(1);
  });

  test('a long list says what it leaves out, and its shared picture always holds the pair it names', () => {
    const rows = Array.from({ length: 14 }, (_, i) => pair(`Bat Man${i}`, 'Bowl Er', 60 - i * 10, i === 6 ? 0 : 200)); rows[5] = pair('The Sure', 'Bowl Er', 10, 1); const c = get(t20({ edge: { pairs: { n: 56, rows } } }), 'edge');
    expect(c.svg).toContain('42 other pairs'); expect(c.claim).toBe('Sure is on top of Er'); expect(c.pic).toContain('Sure v Er'); expect(c.pic).toContain('48 other pairs'); expect((c.pic.match(/ v Er/g) || []).length).toBeGreaterThanOrEqual(8);
  });

  test('Tests: outs against what his average expects', () => {
    const c = get(page({ bat: null, hand: null, bl: 'anywhere', edge: { pairs: { n: 2, rows: [{ bat: 'KL Rahul', bowl: 'Josh Hazlewood', b: 141, r: 89, w: 0, v: 2.17, x: 2.17, p: 0.11 }, { bat: 'Virat Kohli', bowl: 'Todd Murphy', b: 207, r: 89, w: 4, v: -2.42, x: 1.58, p: 0.076 }] } } }), 'edge');
    expect(c.svg).toContain('out 4, expected 1.6'); expect(c.claim).toBe('Nobody clearly ahead');
  });

  test('rows open the smaller matchup', () => {
    const go = jest.fn(); get(t20({ edge: { pairs: { n: 2, rows: [pair('Shivam Dube', 'Jasprit Bumrah', 1, 9), pair('A Bee', 'C Dee', -1, 9)] } } }), 'edge', go).hits.items[0].onClick(); expect(go).toHaveBeenCalledWith({ bat: 'Shivam Dube', bowl: 'Jasprit Bumrah' });
    get(t20({ types: [['spin', 99, 120, 3, 6.7], ['pace', 575, 800, 29, -79], ['lap', 175, 260, 11, 35]] }), 'types', go).hits.items[1].onClick(); expect(go).toHaveBeenLastCalledWith({ bowl_type: 'lap' });
  });

  test('a Test average on under five outs is not drawn', () => {
    const { svg } = get(page({ types: [['pace', 494, 298, 5, null], ['lap', 176, 123, 1, null]] }), 'types'); expect(svg).toContain('59.6'); expect(svg).toContain('123 runs, 1 out'); expect(svg).not.toContain('123.0');
  });

  test('his place among those who have faced most, and none when he has not', () => {
    const rows = Array.from({ length: 14 }, (_, i) => ({ n: `Bat Man${i}`, b: 200, r: 200 + i * 10, w: 5, sr: 100 + i * 5, av: 40 + i, bw: 40 - i, top: true })); const me = { ...rows[13], n: 'Rohit Sharma', me: true, sr: 270, sd: 2.2 };
    const d = page({ format: 'ODI', bat: 'Rohit Sharma', bat_team: null, bowl_team: null, bowl_type: 'pace', length: 'SHORT', country: null, bl: 'fieldRHB', field: { rows: [...rows.slice(0, 13), me], floor: 91, n: 14 } });
    const c = get(d, 'field'); expect(c.title).toBe('Among right-handers v short pace'); expect(c.claim).toBe('Rohit v short pace: 1st of 14 for scoring, 14th for lasting'); expect(c.note).toBe('the 14 right-handers with 91+ balls'); expect(c.svg).toContain('>Rohit<'); clean([c]);
    expect(get({ ...d, field: { ...d.field, rows: [...rows.slice(0, 13), { ...me, top: false }] } }, 'field').views).toHaveLength(1);
  });
});
