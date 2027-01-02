import { apart, clearly, cuts, signed, worth } from './rows';
import { pageOf, periodCards } from './periodCards';
import { inside, phasesOf, readPath, writePath, yearsOf } from './behind';
import { turn } from './periods';

const t = (b, r, w, er, ew, ss = r * 3, es = er * 3) => ({ b, r, w, ss, er, ew, es, all: b });

describe('how well: runs for every 100 balls against the field', () => {
  it('counts an out as 30 runs in Tests and leaves it out elsewhere', () => {
    expect(worth(t(1000, 600, 10, 500, 20), 'TEST').v).toBeCloseTo(40); // 100 runs more, 10 outs fewer
    expect(worth(t(1000, 600, 10, 500, 20), 'T20').v).toBeCloseTo(10);
  });
  it('says nothing under 6 balls, or where the field is thin', () => { expect(worth(t(5, 10, 0, 4, 0), 'T20')).toBeNull(); expect(worth({ b: 50, r: 10, w: 0, er: null }, 'T20')).toBeNull(); });
  it('has no figure on a thin row, but still a place and a band', () => { const w = worth(t(20, 40, 0, 26, 1), 'T20'); expect(w.says).toBe(false); expect(w.v).toBeCloseTo(70); expect(w.se).toBeGreaterThan(20); });
  it('says when outs are more than luck makes', () => { expect(worth(t(200, 260, 20, 260, 8), 'T20').out).toBe(1); expect(worth(t(200, 260, 9, 260, 8), 'T20').out).toBe(0); expect(worth(t(200, 100, 20, 100, 4), 'TEST').out).toBe(0); });
  it('writes the sign', () => { expect([signed(30.4), signed(-7.6), signed(0.3)]).toEqual(['+30', '−8', '0']); });
});

describe('clearly different', () => {
  // Smith against right-arm pace, 2014-19 and 2020-26, as the review had it: 3.4 times luck.
  const a = { b: 5781, r: 3257, w: 36, ss: 9435, er: 2993, ew: 102.3, es: 8300 }; const b = { b: 4485, r: 2318, w: 63, ss: 6736, er: 2439, ew: 87.6, es: 6900 };
  it('holds for Smith against right-arm pace', () => { expect(clearly(a, b, 'TEST', 'type=rap')).toBe(true); expect(apart(a, b, 'TEST', 3.6, 0)).toBe(false); });
  it('needs 25 outs on both sides in Tests', () => { expect(clearly({ ...a, w: 24 }, b, 'TEST', 'type=rap')).toBe(false); });
  it('asks more of what is only found further in, the same row the same everywhere', () => {
    const x = t(500, 600, 20, 650, 20); const y = t(500, 770, 20, 660, 20); const z = [2.8, 3.3].map((bar) => apart(x, y, 'T20', bar, 0)); expect(z).toEqual([true, false]);
    expect(clearly(x, y, 'T20', 'kind=pace|length=FULL')).toBe(true); expect(clearly(x, y, 'T20', 'kind=pace|length=FULL|shot=DRIVE')).toBe(false);
  });
});

it('keeps every cut with 6 balls, the most faced first', () => {
  const list = [['a', 6, 0], ['b', 300, 200], ['c', 5, 5]].map(([name, x, y]) => ({ name, key: `type=${name}`, tap: '', sides: [t(x, x, 0, x, 1), t(y, y, 0, y, 1)] }));
  expect(cuts(list, 'T20').map((r) => r.name)).toEqual(['b', 'a']);
});

const node = (b, r, w) => [b, r, w, r * 3, r * 0.9, w + 1, b, r * 3];
const answer = { names: ['Steven Smith'], format: 'TEST', hands: ['RHB', 'RHB'], sides: [[2014, 2019], [2020, 2026]], career: [2014, 2026], more: [[], [['rap', 'FULL', 'OFF', [100, 120], [90, 60]]]], ways: [{ Caught: 30 }, { Caught: 40, LBW: 5 }], usual_ways: [{ Caught: 28 }, { Caught: 41 }], caught: [[], []], order: [{ open: 1, '3 or 4': 80 }, { '3 or 4': 60 }],
  years: [Object.fromEntries([2014, 2018, 2019, 2020, 2026].map((y) => [y, [['pace', 500, 300, 6, 900, 250, 9, 800]]]))], nodes: { '': [node(1500, 900, 18), node(1000, 600, 12)], 'kind=pace': [node(1500, 900, 18), node(1000, 600, 12)], 'kind=pace|length=FULL': [node(200, 150, 2), [1, 30]], 'length=FULL|line=OFF|type=rap': [node(100, 80, 1), node(90, 70, 2)], 'kind=pace|phase=new': [node(700, 400, 8), node(500, 300, 6)] } };

describe('the page', () => {
  it('draws five cards for one batter, and never a count under 6', () => {
    const page = pageOf(answer); const cards = periodCards(page); expect(cards.map((c) => c.id)).toEqual(['years', 'overall', 'faced', 'out']); // no scoring areas in this answer
    const length = cards[2].views.find((v) => v.name === 'Length').svg; expect(length).toContain('200 and under 6 balls');
  });
  it('tells two batters apart by name', () => {
    const page = pageOf({ ...answer, names: ['Steven Smith', 'Dwayne Smith'], sides: [[2020, 2026], [2020, 2026]], years: [answer.years[0], answer.years[0]] }); expect(page.sides.map((s) => s.name)).toEqual(['S Smith', 'D Smith']); expect(yearsOf(page)).toBe('2014-2026,2014-2026');
  });
  it('calls a man what the other cards do', () => { expect(pageOf({ ...answer, names: ['Ishan Kishan', 'Rohit Sharma'], years: [answer.years[0], answer.years[0]] }).name).toBe('Kishan or Rohit'); });
  it('goes behind a row, in a part of the innings too', () => {
    const page = pageOf(answer); const path = readPath('kind=pace'); expect(writePath(path)).toBe('kind=pace'); expect(readPath('p_bat=1|kind=pace')).toEqual([['kind', 'pace']]);
    expect(inside(page, page.nodes, path, '').left).toBe('1,500 balls in 2014–19, 1,000 in 2020–26'); expect(inside(page, page.nodes, path, 'old')).toBeNull(); expect(phasesOf('TEST', page.nodes, path).map((p) => p.balls.join('/'))).toEqual(['1,500/1,000', '700/500', '0/0']);
  });
});

it('shows false shots behind a row where there are any', () => {
  const page = pageOf(answer); const path = readPath('kind=pace'); const svg = (nodes) => inside(page, nodes, path, '').parts.find((p) => p.id === 'known').svg; expect(svg(page.nodes)).not.toContain('False shots');
  const more = { ...page.nodes, 'kind=pace': [[...page.nodes['kind=pace'][0], [11.1, 17.2]], [...page.nodes['kind=pace'][1], null]] }; expect(svg(more)).toContain('False shots'); expect(svg(more)).toMatch(/11%<tspan[^>]*> v 17%/);
});

it('finds the year a batter changed only when it stands out', () => {
  const year = (avg) => ({ cells: [['pace', '', [1000, avg * 20, 20, 0, 0, 0, 0, avg * 60], [1000, 600, 20, 0, 0, 0, 0, 1800]]] }); const page = (list) => ({ format: 'TEST', years: Object.fromEntries(list.map((a, i) => [String(2014 + i), year(a)])) });
  expect(turn(page([80, 80, 80, 30, 30, 30])).year).toBe('2017'); expect(turn(page([40, 38, 42, 39, 41, 40]))).toBeNull();
});

describe('three spells, cut by the day', () => {
  const n3 = (...v) => v.map(([b, r, w]) => node(b, r, w)); const form = Array.from({ length: 60 }, (_, i) => [`202${i < 20 ? 4 : i < 40 ? 5 : 6}-0${1 + (i % 9)}-1${i % 10}`, 20, i >= 20 && i < 40 ? 40 : 26, 1, 27, 1]).sort((a, b) => (a[0] < b[0] ? -1 : 1));
  const page = pageOf({ ...answer, format: 'T20', names: ['Ishan Kishan'], hands: ['LHB', 'LHB', 'LHB'], days: ['2024-01-10', '2026-09-19'], sides: [['2024-01-10', '2025-05-22'], ['2025-05-23', '2026-04-28'], ['2026-04-29', '2026-09-19']], form, breaks: ['2025-05-23', '2026-04-29'], order: [{}, {}, {}], ways: [{ Caught: 9 }, { Caught: 5 }, { Caught: 7 }], usual_ways: [{ Caught: 8 }, { Caught: 5 }, { Caught: 7 }], caught: [[], [], []], more: [[], [], []],
    nodes: { '': [[8000, 10400, 300, 31200, 10400, 300, 8000, 31200], [2000, 4000, 60, 12000, 2800, 80, 2000, 8400], [2400, 3720, 90, 11160, 3400, 100, 2400, 10200]], 'kind=pace': n3([1200, 1600, 50], [300, 600, 12], [300, 480, 14]), 'kind=pace|length=FULL': [node(200, 300, 9), [1, 30], node(40, 60, 2)] } });
  it('names them so a row has room', () => { expect(page.sides.map((s) => s.label)).toEqual(['to May ’25', 'to Apr ’26', 'since']); expect(page.sides.map((s) => s.full)).toEqual(['2024–May ’25', 'May ’25–Apr ’26', 'since Apr ’26']); });
  it('draws all three in every row, and starts with the matches', () => {
    const cards = periodCards(page); expect(cards[0].views[0].name).toBe('By match'); expect(cards[0].views.every((v) => 'tap' in v && 'hits' in v && !(v.tap && v.hits))).toBe(true); /* else a switch of view keeps the last one's */ const svg = cards.find((c) => c.id === 'overall').svg; expect(svg).toContain('8,000, 2,000 and 2,400 balls'); expect(svg.match(/>since</g).length).toBe(2); expect(svg).toContain('changed twice');
    expect(cards.find((c) => c.id === 'faced').svg).toContain('200, under 6 and 40 balls');
  });
  it('goes behind a row with the same days', () => { expect(yearsOf(page)).toBe('2024-01-10:2025-05-22,2025-05-23:2026-04-28,2026-04-29:2026-09-19'); expect(inside(page, page.nodes, readPath('kind=pace'), '').left).toBe('1,200 balls to May ’25, 300 to Apr ’26, 300 since'); });
});
