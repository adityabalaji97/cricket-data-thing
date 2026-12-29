import { dismissal, playerCards, sessionCard, testMatchCards } from '../testMatchCards';

jest.mock('react-router-dom', () => ({ Link: () => null }), { virtual: true });

const bat = (n, r, b, out, at) => ({ n, at, r, b, f: 1, s: 0, out, ov: [[at, r, out ? 1 : 0]] });
const inns = (n, team, against, runs, wickets, more = {}) => ({ n, team, against, runs, wickets, overs: '80', last: 80, falls: [[10, 1, 'Travis Head', '4']], extras: { b: 1, lb: 0, w: 0, nb: 2, all: 3 }, declared: false, follow_on: false,
  batting: [bat('Travis Head', 60, 90, { kind: 'c', helper: 'Srikar Bharat', bowler: 'Mohammed Shami' }, 1), bat('Alex Carey', 20, 40, null, 2)], bowling: [{ n: 'Mohammed Shami', b: 60, o: '10', m: 2, r: 30, w: 1, nb: 1, wd: 0, kind: 'pace bowler', ov: [[0, 0, 0], [2, 4, 1]] }], ...more });
const part = (n, team, r, w, worth) => ({ inns: n, team, r, w, b: 60, worth });
const match = (more = {}) => ({ id: '1', date: '2023-02-17', venue: 'Feroz Shah Kotla', team1: 'Australia', team2: 'India', winner: 'India', over: true, result: 'India won by 6 wickets', state: null, target: 115, side: 'India', balls: 240, settled: true, prices: [30, 6], night: false,
  innings: [inns(1, 'Australia', 'India', 263, 10), inns(2, 'India', 'Australia', 262, 10)], lead: [[0, 0], [120, -263], [240, -1]], drops: [[60, -100]], turns: [[120, -263], [240, -1]],
  sessions: [{ day: 1, s: 1, a: 0, from: 0, to: -94, b: 120, balls: `w${'0'.repeat(118)}4`, out: ['Travis Head'], parts: [part(1, 'Australia', 94, 3, 4)], bat: ['Alex Carey', 20, 40, 0], bowl: ['Mohammed Shami', 1, 30] },
    { day: 3, s: 1, a: 120, from: -94, to: -1, b: 120, balls: '1'.repeat(120), out: [], parts: [part(1, 'Australia', 52, 9, -103), part(2, 'India', 14, 1, -10)], bat: ['Alex Carey', 20, 40, 0], bowl: null }],
  par: [{ n: 'Ravindra Jadeja', team: 'India', bat: 5, bowl: 74, all: 79.3, scores: ['26'], figs: ['3/68', '7/42'] }], stands: [{ inns: 2, wkt: 8, r: 114, b: 177, who: [['Axar Patel', 68], ['Ravichandran Ashwin', 37]] }],
  duels: [['Travis Head', 'Mohammed Shami', 26, 28, 2, 1], ['Alex Carey', 'Mohammed Shami', 40, 20, 0, 2]],
  splits: { 'Travis Head': { bat: { hand: 'LHB', kind: { pace: [90, 60, 1] }, age: { new: [40, 20, 1] }, zones: [[1, 6, 10], [2, 8, 20], [3, 9, 30]], cells: [['ON_THE_STUMPS', 'FULL', 9, 12, 1], ['OUTSIDE_OFFSTUMP', 'GOOD_LENGTH', 30, 12, 0]] } } }, ...more });
const get = (d, id, o) => testMatchCards(d, o).find((c) => c.id === id);
const clean = (cards) => cards.forEach((c) => [c, ...(c.views || [])].forEach((v) => { expect(v.svg).not.toMatch(/NaN|undefined|null/); expect(`${v.claim || ''}${v.note || ''}${v.extra || ''}`).not.toMatch(/undefined|null/); }));

describe('a Test’s cards', () => {
  test('every picture is complete, in order', () => { const c = testMatchCards(match()); clean(c); expect(c.map((x) => x.id)).toEqual(['lead', 'sessions', 'par', 'batting', 'bowling', 'stands', 'duels']); expect(get(match(), 'lead').claim).toBe('India won by 6 wickets'); });
  test('the labels on the lead are the innings’ own sums', () => { const { svg } = get(match({ innings: [...match().innings, inns(3, 'Australia', 'India', 113, 10)], turns: [[120, -263], [180, -1], [240, -114]] }), 'lead'); expect(svg).toContain('−263'); expect(svg).toContain('−1<'); });
  test('a session both sides batted in is two halves, and the bigger one is the headline', () => { const c = get(match(), 'sessions'); expect(c.svg).toContain('>52/9<'); expect(c.svg).toContain('>14/1<'); expect(c.svg).not.toContain('66/10'); expect(c.claim).toBe('Day 3, morning: Australia 52/9'); expect(get(match({ night: true }), 'sessions').claim).toBe('Day 3, 1st session: Australia 52/9'); });
  test('dismissals as a scorecard writes them', () => {
    expect(dismissal({ kind: 'c', helper: 'Srikar Bharat', bowler: 'Mohammed Shami' })).toBe('c Bharat b Shami'); expect(dismissal({ kind: 'c&b', bowler: 'Michael Neser' })).toBe('c & b Neser'); expect(dismissal({ kind: 'c', helper: 'Akash Deep', bowler: 'Washington Sundar' })).toBe('c Akash Deep b Washington');
    expect(dismissal({ kind: 'run out', helper: 'Axar Patel' })).toBe('run out (Axar)'); expect(dismissal(null)).toBe('not out'); expect(dismissal(null, false)).toBe('batting');
  });
  test('the scorecard keeps extras, falls and figures', () => { const b = get(match(), 'batting'); expect(b.extra).toBe('Extras 3 (b 1, nb 2). Fell: 1-10 Head.'); expect(b.claim).toBe('Australia 263'); expect(get(match(), 'bowling').svg).toContain('10-2-30-1'); });
  test('a match still being played: no par until it has a scale, the last innings first, the session “so far”', () => {
    const d = match({ over: false, winner: null, result: null, settled: false, par: [], state: { team: 'India', runs: 262, wickets: 9 } }); const c = testMatchCards(d); clean(c);
    expect(c.map((x) => x.id)).not.toContain('par'); expect(get(d, 'batting').start).toBe(1); expect(get(d, 'sessions').svg).toContain('so far'); expect(get(match(), 'batting', { innings: 2 }).start).toBe(1);
  });
  test('a long dismissal takes two lines, never a cut', () => {
    const i = inns(1, 'India', 'Australia', 109, 10); i.batting[0].out = { kind: 'c', helper: 'Steven Smith', bowler: 'Matthew Kuhnemann' }; const { svg } = get(match({ innings: [i, inns(2, 'Australia', 'India', 197, 10)] }), 'batting');
    expect(svg).toContain('>c Steven Smith<'); expect(svg).toContain('>b Kuhnemann<'); expect(svg).not.toContain('…');
  });
  test('one switch turns a player’s whole sheet', () => {
    const d = match(); const cell = { kind: { RHB: [60, 30, 1] }, age: { old: [60, 30, 1] }, zones: [], cells: [], hand: 'RHB' }; d.splits['Mohammed Shami'] = { bowl: cell, bat: { ...cell, kind: { pace: [9, 7, 0] } } }; d.duels.push(['Mohammed Shami', 'Mitchell Starc', 9, 7, 0, 9]);
    const bowling = playerCards(d, 'Mohammed Shami', { role: 'Bowling' }); const batting = playerCards(d, 'Mohammed Shami', { role: 'Batting' }); expect(bowling[0].views).toHaveLength(2); expect(bowling[1].views).toBeUndefined();
    expect(bowling[1].svg).toContain('Right-handers'); expect(batting[1].svg).toContain('Pace'); expect(bowling[1].svg).toContain('>none<');
  });
  test('a session and a player each open on their own', () => {
    const d = match(); clean([sessionCard(d, d.sessions[0]), sessionCard(d, d.sessions[1])]); expect(sessionCard(d, d.sessions[1]).note).toBe('India from 94 behind to 1 behind');
    const p = playerCards(d, 'Travis Head'); clean(p); expect(p.map((c) => c.id)).toEqual(['player', 'splits', 'zones', 'pitch']); expect(p[0].claim).toBe('Travis Head: 60 (90), 60 (90)'); expect(playerCards(d, 'Nobody Here')).toBeNull();
    const s = jest.fn(); get(d, 'sessions', { onSession: s }).hits.items[0].onClick(); expect(s).toHaveBeenCalledWith(d.sessions[0]);
  });
});
