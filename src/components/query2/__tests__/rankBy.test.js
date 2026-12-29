import { askedOrder, cantRank, choices, caveat, fullMembers, speedMark, wantsFinished, dropFloor, forMeasure, isRanking, namedMeasure, rankFor, usualMeasure } from '../rankBy';
import { MEASURES, shapeAnswer } from '../answerShape';

const IPL = { leagues: ['IPL'] };

test('the measure a question names, without its conditions', () => {
  const says = {
    'Most sixes in the IPL': 'sixes', 'most hundreds in ODIs': 'hundreds', 'Most IPL fifties': 'fifties', 'most 5-wicket hauls': 'five_fors',
    'Highest impact per inning in T20I from 2016 min 15 innings': 'impact_per_innings', 'Best economy at the death, 300+ balls': 'economy',
    'Best control % for ODI batters with avg 40+, strike rate 90+ and minimum 1000 balls': 'control_percentage', 'MOST RUNS IN IPL SINCE 2024': 'runs',
    'Most runs minimum 400': 'runs', 'Highest individual score in the IPL': 'highest', 'most dot balls': 'dots',
    'fastest century in the IPL': 'strike_rate', 'slowest scorers in the powerplay': 'strike_rate', 'most 50+ scores in ODIs': 'fifty_plus', 'Wins added per match': 'wpa_per_innings', 'lowest totals in the IPL': 'runs',
    'Dot ball % in the powerplay': 'dot_percentage', 'Highest batting impact since 2015 minimum 1500 runs': 'impact',
  };
  Object.entries(says).forEach(([q, m]) => expect([q, namedMeasure(q)]).toEqual([q, m]));
  ['Best death bowlers in IPL since 2024', 'Pathirana vs Natarajan', 'best number 8 batsmen', 'Best spinners in the last 5 years'].forEach((q) => expect([q, namedMeasure(q)]).toEqual([q, null]));
});

test('every measure named has a label', () => {
  ['bat', 'bowl'].forEach((p) => choices(['batter', 'bowler'], IPL, p, 'T20').forEach((k) => expect(MEASURES[k]).toBeTruthy()));
});

test('which end comes first', () => {
  expect(askedOrder('lowest economy in the IPL', 'economy', 'bowl')).toBe('asc');
  expect(askedOrder('worst economy in the IPL', 'economy', 'bowl')).toBe('desc');
  expect(askedOrder('most economical bowlers', 'economy', 'bowl')).toBe('asc');
  expect(askedOrder('least expensive bowlers', 'economy', 'bowl')).toBe('asc');
  expect(askedOrder('top bowlers by economy', 'economy', 'bowl')).toBeNull();
  expect(rankFor(['bowler'], IPL, 'economy', null, 'bowl')).toEqual({ by: 'economy', order: 'asc' });
  expect(askedOrder('most sixes conceded', 'sixes', 'bowl')).toBe('desc');
  expect(askedOrder('worst strike rate at the death', 'strike_rate', 'bat')).toBe('asc');
  expect(askedOrder('worst death bowlers in IPL', 'impact', 'bowl')).toBe('asc');
  expect(askedOrder('highest strike rate bowlers', 'balls_per_dismissal', 'bowl')).toBe('asc');
  expect(speedMark('fastest hundred in the IPL').minRuns).toBe(100);
  expect(speedMark('slowest half-centuries').minRuns).toBe(50);
  expect(cantRank('most ducks in the IPL')).toMatch(/Ducks/);
  expect(cantRank('Fastest to 5000 runs in ODIs')).toBeTruthy();
  expect(cantRank('Most sixes in the IPL')).toBeNull();
  expect(cantRank('Fewest balls to 1000 runs')).toBeTruthy();
  expect(caveat('most ducks in IPL')).toMatch(/^Ducks/);
  expect(caveat('fastest century in the IPL')).toMatch(/strike rate/);
  expect(caveat('most runs in IPL')).toBeNull();
  expect(wantsFinished({ by: 'runs', order: 'asc' }, ['match_id', 'innings', 'batting_team'])).toBe(true);
  expect(wantsFinished({ by: 'runs', order: 'desc' }, ['match_id', 'innings', 'batting_team'])).toBe(false);
});

test('what is a ranking, and its usual measure', () => {
  expect(isRanking(['batter'], IPL)).toBe(true);
  expect(isRanking(['batter', 'year'], IPL)).toBe(true);
  expect(isRanking(['batter', 'year'], { batters: ['Virat Kohli'] })).toBe(false);
  expect(isRanking(['phase'], IPL)).toBe(false);
  expect(isRanking(['batter', 'line', 'length'], { batters: ['Dewald Brevis'] })).toBe(false);
  expect(usualMeasure(['bowler'], IPL, 'bowl', 'T20')).toBe('impact');
  expect(usualMeasure(['batter'], { batters: ['A', 'B'] }, 'bat', 'T20')).toBe('impact_per_100');
  expect(usualMeasure(['batter'], { batters: ['A', 'B', 'C', 'D'] }, 'bat', 'T20')).toBe('impact');
  expect(usualMeasure(['batter'], {}, 'bat', 'ODI')).toBe('average');
  expect(usualMeasure(['batter'], { leagues: ["Men's Hundred"] }, 'bat', 'T20')).toBeNull();
});

test('full members on ODI rates, everyone on totals, and never over a filter', () => {
  expect(fullMembers({ by: 'average' }, ['batter'], {}, 'bat', 'ODI')).toBe('batting_teams');
  expect(fullMembers({ by: 'economy' }, ['bowler'], {}, 'bowl', 'ODI')).toBe('bowling_teams');
  expect(fullMembers({ by: 'runs' }, ['batter'], {}, 'bat', 'ODI')).toBeNull();
  expect(fullMembers({ by: 'average' }, ['batter'], { batting_teams: ['Nepal'] }, 'bat', 'ODI')).toBeNull();
  expect(fullMembers({ by: 'strike_rate' }, ['batter'], IPL, 'bat', 'T20')).toBeNull();
});

test('most hundreds is by player, and a minimum nobody asked for is dropped', () => {
  expect(forMeasure({ min_runs: 100, leagues: ['IPL'] }, ['match_id', 'innings', 'batter'], 'hundreds')).toEqual({ filters: { min_runs: null, min_wickets: null, leagues: ['IPL'] }, groupBy: ['batter'] });
  expect(dropFloor({ min_balls: 20 }, 'Most sixes in the IPL', ['batter']).min_balls).toBeNull();
  expect(dropFloor({ min_balls: 100 }, 'Best strike rate, 100+ balls', ['batter']).min_balls).toBe(100);
  expect(dropFloor({ min_balls: 20 }, null, ['batter']).min_balls).toBe(20);
});

const row = (batter, x) => ({ batter, balls: 1000, runs: 1500, wickets: 40, strike_rate: 150, dot_percentage: 30, innings_count: 50, ...x });

test('the screenshot of 29 December: most sixes ranks by sixes', () => {
  const a = shapeAnswer([row('Vaibhav Sooryavanshi', { sixes: 96, strike_rate: 229 }), row('Chris Gayle', { sixes: 358 }), row('Rohit Sharma', { sixes: 324 })],
    IPL, ['batter'], 'sixes', null, 'T20', { by: 'sixes', order: 'desc' }, 739);
  expect(a.rows.map((r) => [r.label, r.value])).toEqual([['Chris Gayle', '358'], ['Rohit Sharma', '324'], ['Vaibhav Sooryavanshi', '96']]);
  expect(a.sentence.map((x) => x[0]).join('')).toBe('Chris Gayle leads: 358 sixes, then Sharma (324).');
  expect(a.note).toBe('739 batters');
});

test('a season or a match is one row of a ranking', () => {
  const seasons = shapeAnswer([row('David Warner', { year: 2016, impact: 191.2 }), row('Vaibhav Sooryavanshi', { year: 2026, impact: 242.9 })],
    IPL, ['batter', 'year'], 'impact', null, 'T20', { by: 'impact', order: 'desc' }, 1834);
  expect(seasons.rows[0].label).toBe('Vaibhav Sooryavanshi · 2026');
  const match = { date: '2013-04-23', teams: ['Royal Challengers Bengaluru', 'Pune Warriors'] };
  const innings = shapeAnswer([row('Chris Gayle', { match_id: '1', innings: 1, runs: 175, balls: 66, match }), row('Brendon McCullum', { match_id: '2', innings: 1, runs: 158, balls: 73 })],
    IPL, ['match_id', 'innings', 'batter'], 'runs', null, 'T20', { by: 'runs', order: 'desc' }, 18805);
  expect(innings.rows[0]).toMatchObject({ label: 'Chris Gayle', value: '175', detail: expect.stringMatching(/^66 balls · RCB v .+ · 23 Apr 2013$/) });
  expect(innings.note).toBe('18,805 innings');
});

test('level on a count, and the wrong end asked for', () => {
  const a = shapeAnswer([row('A One', { hundreds: 2 }), row('B Two', { hundreds: 2 }), row('C Three', { hundreds: 2 })], IPL, ['batter'], 'hundreds', null, 'T20', { by: 'hundreds', order: 'desc' }, 3);
  expect(a.sentence.map((x) => x[0]).join('')).toBe('3 are level: 2 hundreds each.');
  const w = shapeAnswer([row('A One', { strike_rate: 90 }), row('B Two', { strike_rate: 120 })], IPL, ['batter'], 'strike_rate', null, 'T20', { by: 'strike_rate', order: 'asc', min_balls: 300 }, 80);
  expect(w.sentence.map((x) => x[0]).join('')).toBe('A One is lowest: strike rate 90, then Two (120).');
  expect(w.minBalls).toBe(300);
});
