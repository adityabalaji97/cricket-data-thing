import { contest, regulars, squadCards, teamCards } from '../teamCards';

jest.mock('react-router-dom', () => ({ Link: () => null }), { virtual: true });

const side = (rank, more) => ({ rank, of: 10, ...more });
const shares = (n, from, to, v) => Array.from({ length: n }, (_, i) => (i >= from && i < to ? v : 0));
const names = ['Sanju Samson', 'Ruturaj Gaikwad', 'Ayush Mhatre', 'Shivam Dube', 'Dewald Brevis', 'Ravindra Jadeja', 'MS Dhoni'];
const page = (more = {}, n = 20) => ({ team: 'Chennai Super Kings', format: 'T20', played: 42, won: 17, lost: 25, window: { start_date: '2024-01-01', end_date: '2026-12-28' }, scope: { kind: 'league', label: 'IPL sides', competition: 'IPL' },
  rating: { now: 1469, rank: 8, of: 10, series: [{ date: '2024-03-22', elo: 1594 }, { date: '2025-03-26', elo: 1611 }, { date: '2026-05-01', elo: 1469 }] },
  phases: { powerplay: { bat: side(7, { raa_per_100: 7.9, strike_rate: 152, measure: 'raa' }), bowl: side(3, { economy: 9.28 }) }, middle: { bat: side(9, { raa_per_100: -0.04, strike_rate: 139, measure: 'raa' }), bowl: side(1, { economy: 8.41 }) } },
  results: { last: [{ match_id: '1', date: '2026-05-21', opp: 'Gujarat Titans', opp_short: 'GT', result: 'lost', score: '140' }, { match_id: '2', date: '2026-05-18', opp: 'Mumbai Indians', opp_short: 'MI', result: null, score: '180' }], batting_first: { won: 8, of: 22 }, chasing: { won: 9, of: 20 }, against: [{ team: 'Gujarat Titans', won: 2, lost: 3 }] },
  batting_order: names.map((batter, i) => ({ position: i + 1, batter, share: 30, innings: 12, strike_rate: 140, raa_per_100: i - 2 })),
  batting_overs: { overs: Array.from({ length: n }, (_, i) => i + 1), batters: names.map((name, i) => ({ name, balls: 100, shares: shares(n, i, n, 0.2) })) },
  bowling_overs: { overs: Array.from({ length: n }, (_, i) => i + 1), bowlers: [{ name: 'Noor Ahmad', balls: 600, shares: shares(n, 6, 16, 0.3) }, { name: 'Ravindra Jadeja', balls: 500, shares: shares(n, 7, 14, 0.2) }] },
  top: { bat: [{ name: 'Ayush Mhatre', runs: 441, balls: 240, strike_rate: 184, raa: 72 }], bowl: [{ name: 'Akeal Hosein', wickets: 8, balls: 148, economy: 8.03, dot_percentage: 39 }, { name: 'Noor Ahmad', wickets: 37, balls: 600, economy: 8.3, dot_percentage: 33 }], min_balls: { bat: 60, bowl: 120 } }, ...more });
const contender = (name, sr, holder) => ({ name, balls: 700, capped: holder, holder, m: { sr, bnd: 30, ctl: 70, bpd: 18 }, for: 'quick', against: 'risky' });
const xi = { team: 'India', as_of: '2026-12-24', last_opponent: 'Sri Lanka', recent: 8, slots: [{ n: 1, kind: 'bat', role: 'openers', label: 'Opener', holder: 'Abhishek Sharma', moved: '2 off 5', had: [], contenders: [contender('Abhishek Sharma', 201, true), contender('Priyansh Arya', 191, false)] }, { n: 2, kind: 'bat', role: 'openers', label: 'Opener', holder: 'New Face', moved: '1 off 1', had: [], contenders: [] }] };
const get = (cards, id) => cards.find((c) => c.id === id);
const clean = (cards) => cards.forEach((c) => [c, ...(c.views || [])].forEach((v) => { expect(v.svg).not.toMatch(/NaN|undefined|null/); }));

describe('the team page cards', () => {
  test('every picture is complete, and the best place heads the shared one', () => {
    const cards = teamCards(page()); clean(cards);
    expect(cards.map((c) => c.id)).toEqual(['phases', 'last', 'rating', 'the-xi', 'order', 'top', 'top-bowl', 'against']);
    expect(get(cards, 'phases').svg).toContain('RAA +7.9, 7th of 10'); expect(get(cards, 'last').sample).toBe('18 May to 21 May 2026');
    expect(get(cards, 'phases').claim).toBe('Middle overs, bowling: 1st of 10'); expect(get(cards, 'phases').sample).toBe('42 matches, 2024–26');
  });

  test('the last matches lead to their scorecards, and no result is not a loss', () => {
    const c = get(teamCards(page()), 'last'); expect(c.hits.items.map((h) => h.to)).toEqual(['/scorecard/1', '/scorecard/2']); expect(c.svg.match(/--bad/g)).toHaveLength(1);
  });

  test('a player who does both has both strips, and a tail-ender’s odd ball is not batting', () => {
    const r = regulars(page()); const of = (n) => r.find((p) => p.name === n);
    expect(of('Ravindra Jadeja').bat && of('Ravindra Jadeja').bowl).toBeTruthy(); expect(of('Noor Ahmad').bat).toBeNull(); expect(r.map((p) => p.name)).toEqual([...names, 'Noor Ahmad']);
  });

  test('an ODI innings runs to the fiftieth over, in fives', () => {
    const d = page({ format: 'ODI' }, 50); const svg = get(teamCards(d), 'the-xi').svg; clean(teamCards(d));
    expect(svg).toContain('>50<'); expect((svg.match(/<rect/g) || []).length).toBe(8 * 10 + 10); // eight rows of ten, one of them two strips
  });

  test('the last XI opens who else fits, only where there is somebody', () => {
    const onSlot = jest.fn(); const c = get(teamCards(page(), { xi, view: 'last', onSlot }), 'the-xi'); clean([c]);
    expect(c.start).toBe(1); c.views[1].hits.items[0].onClick(); expect(onSlot).toHaveBeenCalledWith(1); expect(c.views[1].hits.items[1].to).toContain('/player');
    expect(contest(xi.slots[0], 'sr').list.map((p) => p.name)).toEqual(['Abhishek Sharma', 'Priyansh Arya']);
  });

  test('Tests: runs a wicket, draws, and a batter never out there', () => {
    const r = (won, lost, drew) => ({ won, lost, drew, of: won + lost + drew }); const k = (value, rank) => ({ value, rank, of: 12 });
    const cards = teamCards({ team: 'India', format: 'TEST', played: 45, won: 21, lost: 17, drawn: 7, window: { start_date: '2022-01-01', end_date: '2026-12-28' }, scope: { label: 'Test sides' }, rating: null,
      wicket: { bat: { all: k(34.2, 2), pace: k(32.8, 3) }, bowl: { all: k(27.1, 3), spin: k(25.6, 1) } }, results: { last: [], home: r(13, 7, 1), away: r(8, 10, 6), batting_first: r(12, 9, 3), batting_second: r(9, 8, 4), abroad: [{ name: 'Australia', ...r(1, 3, 1) }], against: [{ name: 'England', ...r(6, 4, 1) }] },
      order: { tests: 10, rows: ['A One', 'B Two', 'Dhruv Jurel'].map((batter, i) => ({ position: i + 5, batter, innings: 5, average: i === 2 ? null : 30 })) }, top: { bat: [{ name: 'Shubman Gill', runs: 2600, average: 47.3 }], bowl: [{ name: 'Jasprit Bumrah', wickets: 135, average: 18.5 }], min_balls: { bat: 300, bowl: 400 } } });
    clean(cards); expect(cards.map((c) => c.id)).toEqual(['phases', 'order', 'top', 'top-bowl', 'against', 'abroad']);
    expect(get(cards, 'against').svg).toContain('21–17–7'); expect(get(cards, 'order').svg).toContain('>–<'); expect(get(cards, 'order').sample).toBe('last 10 Tests');
  });

  test('a side with results and nothing else still has a page', () => {
    const cards = teamCards(page({ phases: {}, batting_order: [], batting_overs: { overs: [], batters: [] }, bowling_overs: { overs: [], bowlers: [] }, top: { bat: [], bowl: [], min_balls: { bat: 60, bowl: 120 } } }));
    clean(cards); expect(cards.map((c) => c.id)).toEqual(['phases', 'last', 'rating', 'against']);
  });

  test('the squad: every card of the retention post, and the gap in its own direction', () => {
    const d = { as_of: '2026-12-28', deals: [{ ins: ['Jack Edwards'], outs: ['Khaleel Ahmed'], source: 'awaiting BCCI' }], unplayed: ['Shreyas Gopal'], cards: [
      { id: 'board', sample: 'IPL · 20 of 25 played', payload: { groups: [{ label: 'Openers', players: [{ name: 'S Samson', value: 0.14 }, { name: 'R Gaikwad', value: null }] }] } },
      { id: 'template', payload: { rows: [{ label: 'Openers', holders: 'S Samson', place: 75, playoff_place: 60, value_text: '41.5 avg · playoff 39.4' }, { label: 'Death pace', holders: 'A Kamboj', place: 40, playoff_place: 60, value_text: '10.23 an over · playoff 9.85' }] } },
      { id: 'value', payload: { points: [{ name: 'Sanju Samson', short: 'S Samson', x: 18, y: 0.14, highlight: true, label: true }, { name: 'P Veer', short: 'P Veer', x: 0.3, y: -0.13 }] } },
      { id: 'cases', payload: { cases: [{ name: 'Sanju Samson', price: '₹18 crore', for: '+38 runs above par off 491 balls', against: 'costs ₹18 crore' }] } }],
    fits: [{ key: 'death_pace', label: 'Death pace', measure: 'economy', lower_is_better: true, squad_value: 10.2, playoff_level: 9.8, free: [], outside: [{ name: 'Zakary Foulkes', value: 8.3, balls: 282 }, { name: 'Dear Bowler', value: 11, balls: 300 }] }] };
    const onGap = jest.fn(); const { cards, gaps } = squadCards(d, { onGap }); clean(cards); clean(gaps); expect(cards.map((c) => c.id)).toEqual(['squad', 'squad-template', 'squad-value']);
    expect(cards[0].extra).toBe('Trades: Edwards in, Khaleel out (awaiting BCCI)'); expect(cards[0].svg).toContain('S Gopal'); expect(cards[1].svg).toContain('average 41.5, playoff sides 39.4'); expect(cards[2].svg).toContain('+38 RAA');
    expect(cards[1].hits.items[0].onClick).toBeNull(); cards[1].hits.items[1].onClick(); expect(onGap).toHaveBeenCalledWith('death_pace');
    const x = [...gaps[0].svg.matchAll(/<circle cx="([\d.]+)"/g)].map((m) => Number(m[1])); expect(x[0]).toBeGreaterThan(x[1]);
  });

  test('a side outside the top 12 is ranked with them, its rating says what it counts, and names lose their country', () => {
    const d = page({ played: 2, scope: { kind: 'international', label: 'top-12 sides', competition: 'T20Is' }, rating: { ...page().rating, of: 13 } }); d.top.bowl[0].name = 'Ziaur Rahman (Afghanistan)'; const cards = teamCards(d);
    expect(get(cards, 'phases').note).toMatch(/^with the top 12/); expect(get(cards, 'phases').sample).toBe('2 v top-12 sides, 2024–26'); expect(get(cards, 'rating').sample).toBe('all 3 T20Is, 2024–26');
    expect(get(cards, 'top-bowl').svg).toContain('>Ziaur Rahman<'); expect(get(cards, 'top-bowl').hits.items[0].to).toContain('Afghanistan');
  });

  test('few balls go last, however good', () => {
    const c = (name, econ, small) => ({ name, balls: small ? 250 : 900, small, capped: true, m: { econ } });
    expect(contest({ kind: 'bowl', contenders: [c('New', 6.6, true), c('Old', 8.5), c('Mid', 7.5)] }, 'econ').list.map((p) => p.name)).toEqual(['Mid', 'Old', 'New']);
  });
});
