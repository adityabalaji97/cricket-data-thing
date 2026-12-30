import { BANDS, bandShares } from '../fielding/CatchMap';
import { GROUP_WORDS, LENGTH_WORDS, LINE_WORDS, ZONE_WORDS, conditionOrder, fieldersOf, isCatchMap, queryChips, valueWords } from './qbWords';
import { COUNTS, forSide, hasImpact, lowerIsBetter, namedMeasure, isRanking, usualMeasure } from './rankBy';
import { getTeamAbbr } from '../../utils/teamAbbreviations';
import { getMirroredZone } from '../../utils/wagonZones';

// Reads a query's result the way a person would (QUERY_BUILDER_PLAN.md Q2): which measure the question is about,
// which picture fits the result's shape, the one sentence that answers it, and the rows to list under the chart.

const TIME = ['year', 'season'];
const RANKED = ['batter', 'bowler', 'venue', 'batting_team', 'bowling_team', 'partnership', 'non_striker', 'competition', 'country'];
const RANK_FLOOR = 30;   // balls a row needs to be ranked when the query sets no minimum
const RANK_LIST = 100;   // rows a ranked answer lists; the card scrolls after ten

export const MEASURES = {
  strike_rate: { label: 'Strike rate', short: 'SR', format: 'int', better: 'higher' },
  economy: { label: 'Runs an over', short: 'an over', format: 'dec2', better: 'lower' },
  runs: { label: 'Runs', short: 'runs', format: 'int', better: 'higher' },
  average: { label: 'Average', short: 'avg', format: 'dec1', better: 'higher' },
  dot_percentage: { label: 'Dot %', short: 'dots', format: 'pct0', better: 'lower' },
  boundary_percentage: { label: 'Boundary %', short: 'boundaries', format: 'pct0', better: 'higher' },
  wickets: { label: 'Wickets', short: 'wkts', format: 'int', better: 'higher' },
  // A team's score: runs (extras included) over innings. The query builder's rows carry innings_count (Q9).
  runs_per_innings: { label: 'Runs an innings', short: 'an innings', format: 'dec1', better: 'higher' },
  catches: { label: 'Catches', short: 'catches', format: 'int', better: 'higher' },
  // Himanish Ganjoo's T20 Primer measures: signed, above or below an average player in the same game state.
  impact: { label: 'Impact', short: 'Impact', format: 'signed1', better: 'higher', signed: true },
  wpa: { label: 'WPA', short: 'WPA', format: 'signed2', better: 'higher', signed: true },
  raa: { label: 'Runs above average', short: 'RAA', format: 'signed1', better: 'higher', signed: true },
  waa: { label: 'Wickets above average', short: 'WAA', format: 'signed1', better: 'higher', signed: true },
  impact_per_100: { label: 'Impact per 100 balls', short: 'Impact per 100', format: 'signed1', better: 'higher', signed: true },
  impact_per_innings: { label: 'Impact an innings', short: 'Impact an innings', format: 'signed1', better: 'higher', signed: true },
  raa_per_100: { label: 'RAA per 100 balls', short: 'RAA per 100', format: 'signed1', better: 'higher', signed: true },
  // Totals (rankBy.COUNTS), and what one of them is called.
  sixes: { label: 'Sixes', short: 'sixes', one: 'six', format: 'int', better: 'higher' },
  fours: { label: 'Fours', short: 'fours', one: 'four', format: 'int', better: 'higher' },
  boundaries: { label: 'Boundaries', short: 'boundaries', one: 'boundary', format: 'int', better: 'higher' },
  dots: { label: 'Dot balls', short: 'dot balls', one: 'dot ball', format: 'int', better: 'lower' },
  balls: { label: 'Balls', short: 'balls', one: 'ball', format: 'int', better: 'higher' },
  innings_count: { label: 'Innings', short: 'innings', one: 'innings', format: 'int', better: 'higher' },
  hundreds: { label: 'Hundreds', short: 'hundreds', one: 'hundred', format: 'int', better: 'higher' },
  fifty_plus: { label: 'Scores of 50 or more', short: 'scores of 50+', one: 'score of 50+', format: 'int', better: 'higher' },
  wpa_per_innings: { label: 'WPA an innings', short: 'WPA an innings', format: 'signed2', better: 'higher', signed: true },
  fifties: { label: 'Fifties', short: 'fifties', one: 'fifty', format: 'int', better: 'higher' },
  five_fors: { label: 'Five-wicket hauls', short: 'five-wicket hauls', one: 'five-wicket haul', format: 'int', better: 'higher' },
  highest: { label: 'Highest score', short: 'highest score', format: 'int', better: 'higher' },
  balls_per_dismissal: { label: 'Balls a wicket', short: 'balls a wicket', format: 'dec1', better: 'higher' },
  control_percentage: { label: 'Control %', short: 'control', format: 'pct0', better: 'higher' },
};

/** The measure a question's words name when the parser can't: "average score", "runs per innings" (13 Nov 2026:
 * "Average scores in powerplay of all teams in IPL 2026" was asked three ways and answered with strike rate). */
export const measureAsked = namedMeasure;

export const fmtValue = (v, format) => {
  if (v == null || Number.isNaN(Number(v))) return '–';
  const n = Number(v);
  if (format === 'dec2') return n.toFixed(2);
  if (format === 'dec1') return n.toFixed(1);
  if (format === 'pct0') return `${Math.round(n)}%`;
  if (format === 'signed1' || format === 'signed2') return `${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(n).toFixed(format === 'signed1' ? 1 : 2)}`;
  return Math.round(n).toLocaleString('en-US');
};

const economy = (r) => (r.economy != null ? Number(r.economy) : r.balls ? (6 * r.runs) / r.balls : null);
const perInnings = (r) => (r.innings_count ? Number(r.runs || 0) / Number(r.innings_count) : null);
export const metricOf = (r, key) => (key === 'economy' ? economy(r) : key === 'catches' ? Number(r.wickets || 0) : key === 'runs_per_innings' ? perInnings(r)
  : key === 'wpa_per_innings' ? (r.wpa != null && r.innings_count ? Number(r.wpa) / Number(r.innings_count) : null)
  : r[key] != null ? Number(r[key]) : null);

/** A row's measure to 2 places, or null: a batter never out has no average (Kohli in Tests by line and length, which
 * crashed the page on 27 Dec 2026). */
const value2 = (r, key) => { const m = metricOf(r, key); return m == null || Number.isNaN(m) ? null : Number(m.toFixed(2)); };
/** The best (or worst) row by a measure; rows without one don't compete. */
const extreme = (rows, key, lowest) => rows.filter((r) => value2(r, key) != null)
  .reduce((p, r) => (!p || (lowest ? metricOf(r, key) < metricOf(p, key) : metricOf(r, key) > metricOf(p, key)) ? r : p), null);
/** What the measure is over all the rows together: what a pitch map's cells are coloured against. */
const overall = (rows, key) => {
  const sum = (f) => rows.reduce((s, r) => s + Number(f(r) || 0), 0);
  const per = (a, b) => (b ? a / b : 0);
  if (key === 'economy') return per(6 * sum((r) => r.runs), sum((r) => r.balls));
  if (key === 'strike_rate') return per(100 * sum((r) => r.runs), sum((r) => r.balls));
  if (key === 'average') return per(sum((r) => r.runs), sum((r) => r.wickets));
  const known = rows.filter((r) => value2(r, key) != null);
  return per(known.reduce((s, r) => s + metricOf(r, key) * r.balls, 0), known.reduce((s, r) => s + r.balls, 0));
};
const MIN_OUTS = 5;   // an average from fewer dismissals is mostly luck: not called the best

/** Batting or bowling: who the question is about. */
export const perspectiveOf = (filters, groupBy) => {
  const f = filters || {}; const g = groupBy || [];
  if (f.metrics_perspective === 'bowling') return 'bowl';
  if (f.metrics_perspective === 'batting') return 'bat';
  // Splits by who bowled (pace or spin, bowling type, bowler) read from the bowling side unless a batter is named.
  const bowlingSide = (f.bowlers || []).length || ['bowler', 'bowling_team', 'bowl_kind', 'bowl_style'].some((k) => g.includes(k));
  const battingSide = (f.batters || []).length || g.includes('batter') || g.includes('batting_team') || g.includes('partnership');
  return bowlingSide && !battingSide ? 'bowl' : 'bat';
};

// A Test batter is judged on his average, and it's the one that compares across formats; a T20's strike rate stays.
const measureFor = (perspective, groupBy, fmt, f = {}) => {
  // A ground on its own is known by its totals.
  if (f.venue && !(groupBy || []).length && !['batters', 'bowlers', 'players', 'batting_teams', 'bowling_teams', 'teams', 'line', 'length', 'bowl_kind', 'bowl_style'].some((k) => (f[k] || []).length) && f.over_min == null && f.over_max == null) return 'runs_per_innings';
  if ((groupBy || []).some((g) => ['match_id', 'match_date'].includes(g))) return 'runs';
  if ((groupBy || []).join() === 'innings' && f.venue && !(f.batters || []).length && !(f.bowlers || []).length) return 'runs_per_innings'; // first innings against second: a total means nothing added up
  if (perspective !== 'bowl' && ['TEST', 'ALL'].includes(fmt)) return 'average';
  if (perspective === 'bowl' && fmt === 'TEST') return 'average';
  return perspective === 'bowl' ? 'economy' : 'strike_rate';
};

/** A T20 split (phase, type, year) leads with Impact, where nearly all its balls have one; where on the pitch or the field is read by scoring. */
const splitImpact = (g, rows, filters, fmt, persp) => {
  if (rows.some((r) => r.metrics_perspective && r.metrics_perspective !== (persp === 'bowl' ? 'bowling' : 'batting'))) return null; // its sign would be the other side's
  if (!g.length || !hasImpact(filters, fmt) || g.some((k) => ['line', 'length', 'wagon_zone', 'shot', 'dismissal', 'control', 'match_id', 'innings', 'match_date'].includes(k))) return null;
  const [all, have] = rows.reduce(([a, b], r) => [a + r.balls, b + (r.metric_balls || 0)], [0, 0]);
  return rows.length > 1 && have > 0.9 * all ? 'impact_per_100' : null;
};

/** A row's label from its group-by values, in plain words. */
export const rowLabel = (row, groupBy) => (groupBy || [])
  .map((g) => {
    const v = row[g];
    if (g === 'line') return LINE_WORDS[v] || v;
    if (g === 'length') return LENGTH_WORDS[v] || v;
    if (['bowl_kind', 'bowl_style', 'phase', 'wagon_zone', 'shot', 'bat_hand', 'innings', 'format', 'home_away', 'in_sena', 'opponent_strength', 'ball_colour', 'lead', 'test_day', 'test_session', 'required_rate',
      'wickets_down_bucket', 'crease_combo'].includes(g)) {
      const w = valueWords(g, v); return g === 'bowl_kind' ? w.replace(/^v /, '') : w;
    }
    return v == null || v === '' ? '–' : String(v);
  })
  .join(' · ');

const detailOf = (r, perspective, mKey = null) => {
  const parts = [`${Number(r.balls || 0).toLocaleString('en-US')} balls`];
  if (mKey === 'runs_per_innings' && r.innings_count) parts.unshift(`${r.innings_count} innings`);
  if (perspective === 'bowl') { if (r.wickets != null) parts.push(`${r.wickets} wkts`); } else if (r.wickets != null) parts.push(`${r.wickets} out`);
  if (r.dot_percentage != null) parts.push(`${Math.round(r.dot_percentage)}% dots`);
  return parts.join(' · ');
};

/** The subject in a few words, from the query's names ("Kohli", "IPL 2026 bowlers"). */
const subjectOf = (filters) => {
  const f = filters || {};
  const names = [...(f.batters || []), ...(f.players || []), ...(f.bowlers || [])];
  if (names.length === 1) return names[0];
  if (names.length === 2) return `${names[0].split(' ').slice(-1)[0]} and ${names[1].split(' ').slice(-1)[0]}`;
  const teams = [...(f.batting_teams || []), ...(f.bowling_teams || []), ...(f.teams || [])];
  if (teams.length === 1) return teams[0];
  if (f.venue) return `At ${f.venue}`;
  return null;
};

/**
 * The answer for a result: {type, measure, sentence:[[text, strong?]...], chart:{visual, payload}|null, rows, note}.
 * type: 'single' | 'time' | 'pitch' | 'ranked' | 'bars' | 'table'.
 */
export const ASKABLE = Object.keys(MEASURES).filter((k) => k !== 'catches');

/** Where catches were taken: a dot a spot, and each band's share. */
const catchMap = (data, filters) => {
  const rows = (data || []).filter((r) => (r.wickets || 0) > 0);
  const points = rows.filter((r) => Number(r.wagon_x) || Number(r.wagon_y)).map((r) => ({ x: Number(r.wagon_x), y: Number(r.wagon_y), n: Number(r.wickets) }));
  const plotted = points.reduce((a, p) => a + p.n, 0);
  const total = rows.reduce((a, r) => a + Number(r.wickets), 0);
  if (!plotted) return { type: 'empty', measure: 'wickets', sentence: [[total ? 'None of these catches has a recorded spot.' : 'No catches matched. Try widening the dates or removing a filter.', false]], rows: [] };
  const shares = bandShares(points);
  const [top, label] = [...BANDS].sort((a, b) => shares[b[0]] - shares[a[0]])[0];
  const scope = queryChips(filters, []).filter((c) => c.key !== 'dismissal').map((c) => c.label).join(', ');
  return {
    type: 'catches', measure: 'wickets', points, shares, rows: [],
    sentence: [[scope ? `${scope}: ` : '', false], [`${shares[top]}% of catches ${{ behind: 'behind the bat', infield: 'in the infield', deep: 'in the deep' }[top] || label}`, true], ['.', false]],
    note: `${plotted.toLocaleString('en-US')} of ${total.toLocaleString('en-US')} catches have a recorded spot`,
  };
};

/** Who took them, or a fielder's split: counts, most first (a year or a day in its own order). */
const catchCounts = (data, filters, g0) => {
  const rows = (data || []).filter((r) => (r.wickets || 0) > 0);
  const n = (r) => Number(r.wickets);
  const total = rows.reduce((a, r) => a + n(r), 0);
  const caught = (filters?.dismissal || []).join() === 'caught';
  const word = (k) => (caught ? `catch${k === 1 ? '' : 'es'}` : `dismissal${k === 1 ? '' : 's'}`);
  if (!total) return { type: 'empty', measure: 'catches', sentence: [['No catches matched. Try widening the dates or removing a filter.', false]], rows: [] };
  const g = g0.length > 1 ? g0.filter((k) => new Set(rows.map((r) => r[k])).size > 1) : g0;
  const scope = queryChips(filters, []).filter((c) => c.key !== 'dismissal').map((c) => c.label).join(', ');
  const head = scope ? `${scope}: ` : '';
  const inOrder = g.length === 1 && (TIME.includes(g[0]) ? (a, b) => Number(a[g[0]]) - Number(b[g[0]]) : conditionOrder(g[0]) && ((a, b) => conditionOrder(g[0]).indexOf(String(a[g[0]])) - conditionOrder(g[0]).indexOf(String(b[g[0]]))));
  const most = [...rows].sort((a, b) => n(b) - n(a));
  const listed = inOrder ? [...rows].sort(inOrder) : most;
  const label = (r) => rowLabel(r, g);
  if (!g.length || rows.length === 1) {
    return { type: 'single', measure: 'catches', rows: [], sentence: [[g.length ? `${head}${label(rows[0])}, ` : head, false], [`${total.toLocaleString('en-US')} ${word(total)}`, true], ['.', false]] };
  }
  const level = most.filter((r) => n(r) === n(most[0]));
  return {
    type: 'ranked', measure: 'catches',
    sentence: [[head, false], [level.length > 2 ? `${level.length} level on ${n(most[0])}` : `${level.map(label).join(' and ')} ${level.length > 1 ? 'are level on' : inOrder ? 'has' : 'has the most,'} ${n(most[0])}`, true],
      [`, of ${total.toLocaleString('en-US')} ${word(total)} in all.`, false]],
    rows: listed.slice(0, RANK_LIST).map((r, i) => ({ rank: inOrder ? '' : i + 1, label: label(r), detail: `${Math.round((100 * n(r)) / total)}% of them`, value: n(r).toLocaleString('en-US'), num: n(r), row: r })),
    note: 'Where Cricsheet names the fielder: about four matches in five',
  };
};

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const dayOf = (iso) => { const [y, m, d] = String(iso).split('-').map(Number); return `${d} ${MONTHS[m - 1]} ${y}`; };
const PEOPLE_FIRST = ['batter', 'bowler', 'partnership', 'non_striker', 'batting_team', 'bowling_team', 'venue'];

/** A ranked row's name: who first, then what splits them ("David Warner · 2016"); a match is named in the line under it. */
const rankedLabel = (r, g) => {
  const parts = g.filter((k) => !['match_id', 'innings', 'match_date'].includes(k));
  const order = [...PEOPLE_FIRST.filter((k) => parts.includes(k)), ...parts.filter((k) => !PEOPLE_FIRST.includes(k))];
  if (order.length) return order.map((k) => rowLabel(r, [k])).join(' · ');
  return r.match ? r.match.teams.join(' v ') : rowLabel(r, g);
};
const rankedDetail = (r, g, persp, mKey) => {
  const n = (v) => Number(v || 0).toLocaleString('en-US');
  if (g.includes('match_id')) {
    const people = g.some((k) => PEOPLE_FIRST.includes(k));
    const figures = persp === 'bowl' ? `${r.wickets}-${r.runs} (${n(r.balls)} balls)` : mKey === 'runs' ? `${n(r.balls)} balls` : `${r.runs} (${r.balls})`;
    return [figures, r.match && people ? r.match.teams.map((t) => ({ 'United States of America': 'USA', 'United Arab Emirates': 'UAE' }[t] || getTeamAbbr(t) || t)).join(' v ') : null, r.match ? dayOf(r.match.date) : null].filter(Boolean).join(' · ');
  }
  if (mKey === 'hundreds') return `${n(r.innings_count)} innings · ${r.fifties} fifties`;
  if (mKey === 'fifties') return `${n(r.innings_count)} innings · ${r.hundreds} hundreds`;
  if (mKey === 'fifty_plus') return `${n(r.innings_count)} innings · ${r.hundreds} hundreds`;
  if (mKey === 'highest') return `${n(r.innings_count)} innings · ${n(r.runs)} runs`;
  if (mKey === 'five_fors') return `${n(r.innings_count)} innings · ${n(r.wickets)} wkts`;
  if (mKey === 'runs') return `${n(r.balls)} balls · SR ${Math.round(r.strike_rate || 0)}`;
  if (mKey === 'balls' || mKey === 'innings_count') return `${n(r.innings_count)} innings · ${n(r.runs)} runs`;
  return detailOf(r, persp, mKey);
};
const lastName = (label) => { const [who, ...rest] = label.split(' · '); return [who.replace(/\s*\(.*\)$/, '').split(' ').slice(-1)[0], ...rest].join(', '); };

// The first full year of ball-by-ball data: a record before it is only partly here (Muralidaran's five-fors).
const SINCE = { ODI: 2000, TEST: 2000 };
/** The ranked list. `rank` is what the server ranked by: {by, order, min_balls}; `total` how many it ranked. */
const rankedAnswer = (all, g, persp, mKey, filters, rank, total, fmt) => {
  const M = MEASURES[mKey];
  const S = (t, b = false) => [t, b];
  const lower = lowerIsBetter(mKey, persp);
  const asc = rank ? rank.order === 'asc' : lower;
  const val = (r) => fmtValue(value2(r, mKey), M.format);
  const floor = rank ? (rank.min_balls || 0) : filters?.min_balls || COUNTS.includes(mKey) || M.signed ? 0 : RANK_FLOOR;
  const pool = all.filter((r) => r.balls >= floor && value2(r, mKey) != null);
  const rows = [...(pool.length ? pool : all)].sort((a, b) => (asc ? 1 : -1) * (metricOf(a, mKey) - metricOf(b, mKey)) || b.balls - a.balls);
  const top = rows[0]; const second = rows[1];
  const name = (r) => rankedLabel(r, g);
  const count = COUNTS.includes(mKey) && mKey !== 'highest';
  const figure = (r) => (count ? `${val(r)} ${metricOf(r, mKey) === 1 && M.one ? M.one : M.short === 'wkts' ? 'wickets' : M.short}`
    : mKey === 'economy' ? `${val(r)} an over` : mKey === 'runs_per_innings' ? `${val(r)} an innings`
      : `${M.signed ? M.short : M.label.toLowerCase()} ${val(r)}`);
  const usual = asc === lower;
  const verb = mKey === 'economy' ? (asc ? 'is the cheapest' : 'is the most expensive')
    : mKey === 'runs_per_innings' && usual ? (lower ? 'concedes fewest' : 'scores most')
      : usual && !lower ? 'leads' : asc ? (count ? 'has the fewest' : 'is lowest') : count ? 'has the most' : 'is highest';
  // Too close to call a leader: a count only when it's equal, 3 strike-rate points, 0.3 an over, about 2% of anything else.
  const gap = second ? Math.abs(value2(top, mKey) - value2(second, mKey)) : Infinity;
  const level = second && (COUNTS.includes(mKey) ? gap === 0 : mKey === 'strike_rate' ? gap <= 3 : mKey === 'economy' ? gap <= 0.3
    : gap <= 0.02 * Math.max(Math.abs(value2(top, mKey)), Math.abs(value2(second, mKey))));
  const same = COUNTS.includes(mKey) ? rows.filter((r) => metricOf(r, mKey) === metricOf(top, mKey)).length : 0;
  const sentence = same > 2 ? [S(`${same.toLocaleString('en-US')} are level: `), S(`${figure(top)} each`, true), S('.')]
    : level ? [S(`${name(top)} and ${name(second)} are level: `), S(COUNTS.includes(mKey) ? `${figure(top)} each` : `${figure(top)} and ${val(second)}`, true), S('.')]
      : [S(name(top), true), S(` ${verb}: ${figure(top)}`), S(second ? `, then ${lastName(name(second))} (${val(second)}).` : '.')];
  const what = g.includes('match_id') ? 'inning' : GROUP_WORDS[g.find((k) => PEOPLE_FIRST.includes(k)) || g[0]] || g[0];
  const n = total && pool.length ? total : rows.length;
  return {
    type: 'ranked', measure: mKey, order: asc ? 'asc' : 'desc', lower, sentence,
    rows: rows.slice(0, RANK_LIST).map((r, i) => ({ rank: i + 1, label: name(r), detail: rankedDetail(r, g, persp, mKey), value: val(r), num: metricOf(r, mKey), row: r })),
    minBalls: rank?.min_balls || null,
    note: `${n.toLocaleString('en-US')} ${what}s${floor > 1 ? `, ${floor}+ balls` : ''}${M.signed || COUNTS.includes(mKey) ? '' : ` · ${lower ? 'lower' : 'higher'} is better`}${!filters?.start_date && (SINCE[fmt] || M.signed) && !g.includes('match_id') ? ` · since ${SINCE[fmt] || 2015}` : ''}`,
  };
};

/** `rank` is what the server ranked by (metadata.rank) and `total` how many groups it ranked. */
export const shapeAnswer = (data, filters, groupBy, measure = null, hand = null, fmt = 'T20', rank = null, total = null) => {
  // A group with one value across every row (by batter when the question names one batter) says nothing: drop it.
  const g0 = groupBy || [];
  if (isCatchMap(g0)) return catchMap(data, filters);
  if (g0.includes('fielder') || fieldersOf(filters).length) return catchCounts(data, filters, g0);
  const g = g0.length > 1 ? g0.filter((k) => new Set((data || []).map((r) => r[k])).size > 1) : g0;
  const persp = perspectiveOf(filters, g0);
  // A count (wickets) ranks people; across categories (pace v spin) it mostly measures who bowled more, so a rate.
  const rankedShape = isRanking(g, filters, measure);
  const rows0 = (data || []).filter((r) => r && (r.balls || 0) > 0);
  const known = (k) => k && ASKABLE.includes(k) && (!rows0.length || rows0.some((r) => metricOf(r, k) != null)) ? k : null;
  const countable = rankedShape || !g.length || rows0.length === 1 || (g.length === 1 && TIME.includes(g[0]));
  const asked = known(forSide(measure, persp, g));
  const named = asked && (!COUNTS.includes(asked) || countable) ? asked : null;
  const mKey = named || (rankedShape && rows0.length > 1 && known(rank?.by || usualMeasure(g, filters, persp, fmt))) || splitImpact(g, rows0, filters, fmt, persp) || measureFor(persp, g, fmt, filters || {});
  const M = MEASURES[mKey];
  // Runs an innings from the bowling side are runs conceded: lower is better.
  const lowerBetter = lowerIsBetter(mKey, persp);
  const all = (data || []).filter((r) => r && (r.balls || 0) > 0 && r.crease_combo !== 'unknown');
  const subject = subjectOf(filters);
  const S = (t, b = false) => [t, b];
  // Rounded to 2 places first, as the charts' points are, so the sentence and a chart's label never differ by one
  // (Rinku Singh's 161.5 read 161 in the claim and 162 on the line).
  const num = (r) => value2(r, mKey);
  const val = (r) => fmtValue(num(r), M.format);

  if (!all.length) return { type: 'empty', measure: mKey, sentence: [S('Nothing matched this question. Try widening the dates or removing a filter.')], rows: [] };

  // No grouping, or one row of a ranking or a split: the value, stated with its scope ("Virat Kohli, IPL, v spin:
  // strike rate 125 from 2,697 balls"), not "X leads" over a single bar.
  if (!g.length || (all.length === 1 && !(g.length === 1 && TIME.includes(g[0])))) {
    const r = all[0];
    const names = [...(filters?.batters || []), ...(filters?.bowlers || []), ...(filters?.players || [])];
    // A person or side leads the line; a category (a phase, pace or spin) follows the scope.
    const ranked = g.length === 1 && RANKED.includes(g[0]);
    const who = g.length ? (g.length === 1 && g[0] === 'bowl_kind' ? `v ${rowLabel(r, g)}` : rowLabel(r, g)) : subject;
    const scope = queryChips(filters, []).map((c) => c.label).filter((l) => l !== who && (g.length || !names.includes(l)));
    const head = (!g.length || ranked ? [who, ...scope] : [...scope, who]).filter(Boolean).join(', ');
    const what = mKey === 'economy' ? `${val(r)} an over` : mKey === 'wickets' ? `${val(r)} wickets`
      : COUNTS.includes(mKey) && mKey !== 'highest' ? `${val(r)} ${num(r) === 1 && M.one ? M.one : M.short}`
      : `${M.label.toLowerCase()} ${val(r)}`;
    return {
      type: 'single', measure: mKey,
      sentence: [S(head ? `${head}: ` : ''), S(what, true),
        S(` from ${Number(r.balls).toLocaleString('en-US')} balls${persp === 'bowl' ? `, ${r.wickets} wickets` : `, ${Number(r.runs || 0).toLocaleString('en-US')} runs`}.`)],
      rows: [], tiles: r,
    };
  }

  // By year or season, alone: a line.
  if (g.length === 1 && TIME.includes(g[0])) {
    const listed = [...all].sort((a, b) => Number(a[g[0]]) - Number(b[g[0]]));
    // A year needs 30 balls to be a point on the line or a word in the claim (Rinku Singh's 2020 was one ball, a dip to
    // 100). Every year stays in the list below. A query that sets its own minimum keeps it.
    const floor = filters?.min_balls ? 0 : RANK_FLOOR;
    const enough = listed.filter((r) => r.balls >= floor && num(r) != null);
    const rows = enough.length ? enough : listed;
    const dropped = listed.length - rows.length;
    const first = rows[0]; const last = rows[rows.length - 1];
    const peak = extreme(rows, mKey, lowerBetter) || rows[0];
    const sentence = rows.length === 1
      ? [S(`${subject ? `${subject}, ` : ''}${first[g[0]]}: `), S(val(first), true), S(` ${M.short === 'SR' ? 'strike rate' : M.short}.`)]
      : [S(`${subject ? `${subject}: ` : ''}${M.label.toLowerCase()} `), S(val(last), true), S(` in ${last[g[0]]}, from ${val(first)} in ${first[g[0]]}`),
        S(peak !== last && peak !== first ? `; ${lowerBetter ? 'lowest' : 'highest'} ${val(peak)} in ${peak[g[0]]}.` : '.')];
    return {
      type: 'time', measure: mKey, sentence,
      chart: rows.length > 1 && enough.length ? {
        visual: 'metric_lines',
        payload: {
          x: { label: '', ticks: rows.map((r) => Number(r[g[0]])) },
          y: { label: M.label, format: M.format === 'dec2' ? 'dec1' : 'int', zero: false },
          series: [{ name: subject || M.label, points: rows.map((r) => ({ x: Number(r[g[0]]), y: num(r) })), highlight: true }],
        },
      } : null,
      rows: listed.map((r) => ({ label: String(r[g[0]]), detail: detailOf(r, persp, mKey), value: val(r), row: r })),
      note: dropped ? `${M.label}${lowerBetter ? ' · lower is better' : ''} · years under ${floor} balls ${rows.length > 1 ? 'left off the line' : 'not counted'}` : undefined,
    };
  }

  // Line and length: a pitch map.
  if (g.length === 2 && g.includes('line') && g.includes('length')) {
    const cells = all.filter((r) => LINE_WORDS[r.line] && LENGTH_WORDS[r.length]);
    const mid = overall(cells, mKey);
    const big = [...cells].sort((a, b) => b.balls - a.balls);
    const floor = 15;
    const best = extreme(cells.filter((r) => r.balls >= floor && (mKey !== 'average' || (r.wickets || 0) >= MIN_OUTS)), mKey, lowerBetter);
    const name = (r) => `${LINE_WORDS[r.line]}, ${LENGTH_WORDS[r.length].toLowerCase()}`;
    const sentence = [S(`${subject ? `${subject}: ` : ''}most balls on ${name(big[0])} (${big[0].balls}, ${val(big[0])} ${M.short === 'SR' ? 'SR' : M.short}).`)];
    if (best && best !== big[0]) sentence.push(S(` ${lowerBetter ? 'Cheapest' : 'Best'}: ${name(best)}, `), S(val(best), true), S('.'));
    return {
      type: 'pitch', measure: mKey, sentence,
      chart: {
        visual: 'pitch_map',
        payload: {
          hand: 'RHB', lines: ['WIDE_OUTSIDE_OFFSTUMP', 'OUTSIDE_OFFSTUMP', 'ON_THE_STUMPS', 'DOWN_LEG'],
          lengths: ['YORKER', 'FULL', 'GOOD_LENGTH', 'SHORT_OF_A_GOOD_LENGTH', 'SHORT'],
          metric: { label: M.label, format: M.format === 'dec2' ? 'dec1' : 'int', higher_better: !lowerBetter, mid: Number(mid.toFixed(2)),
            // One 243 from three dismissals would wash every other cell out: an average's shades run to 60% either side.
            ...(mKey === 'average' ? { span: 0.6 * mid } : {}) },
          min_balls: floor, show_outs: true,
          cells: cells.map((r) => ({ line: r.line, length: r.length, value: num(r), balls: r.balls, outs: r.wickets })),
        },
      },
      rows: big.slice(0, 5).map((r) => ({ label: name(r), detail: detailOf(r, persp, mKey), value: val(r), row: r })),
      note: `${floor}+ balls a cell${mKey === 'average' && cells.some((r) => r.balls >= floor && num(r) == null) ? ' · “not out”: never dismissed there' : ''}`,
    };
  }

  // A ranking: the ranked list is the picture.
  if (rankedShape) return rankedAnswer(all, g, persp, mKey, filters, rank && rank.by === mKey ? rank : null, total, fmt);

  // Scoring zones: the scoring wheel, by share of runs. Zone 0 (no zone recorded, mostly dots) is left off the wheel
  // but counts towards the overall strike rate the wedges are coloured against.
  if (g.length === 1 && g[0] === 'wagon_zone') {
    const zones = all.filter((r) => Number(r.wagon_zone) >= 1 && Number(r.wagon_zone) <= 8)
      .map((r) => ({ zone: Number(r.wagon_zone), runs: Number(r.runs || 0), balls: r.balls, strike_rate: Number(r.strike_rate || 0) }));
    const runs = zones.reduce((t, z) => t + z.runs, 0);
    if (runs > 0) {
      const sr = (100 * all.reduce((t, r) => t + Number(r.runs || 0), 0)) / Math.max(1, all.reduce((t, r) => t + r.balls, 0));
      const name = (z) => ZONE_WORDS[hand === 'LHB' ? getMirroredZone(z.zone) : z.zone];
      const byShare = [...zones].sort((a, b) => b.runs - a.runs);
      const fast = zones.filter((z) => z.balls >= 20).sort((a, b) => b.strike_rate - a.strike_rate)[0];
      const share = (z) => `${Math.round((100 * z.runs) / runs)}%`;
      const sentence = [S(`${subject ? `${subject}: ` : ''}most runs through `), S(`${name(byShare[0]).toLowerCase()} (${share(byShare[0])})`, true),
        S(byShare[1] ? `, then ${name(byShare[1]).toLowerCase()} (${share(byShare[1])})` : ''),
        S(fast && fast !== byShare[0] ? `; fastest through ${name(fast).toLowerCase()}, strike rate ${Math.round(fast.strike_rate)}.` : '.')];
      return {
        type: 'zones', measure: 'strike_rate', sentence, zones, hand, overallSr: sr,
        rows: byShare.slice(0, 4).map((z) => ({ label: name(z), detail: `${z.balls} balls · SR ${Math.round(z.strike_rate)}`, value: share(z) })),
        note: `Share of runs by area${hand ? ` (${hand === 'LHB' ? 'left' : 'right'}-handed)` : ''} · ${hand ? '' : 'as each batter sees the field · '}zone not recorded left off`,
      };
    }
  }

  // A few categories (phase, pace or spin, length...): bars.
  if (g.length === 1 && all.length <= 12) {
    const inOrder = conditionOrder(g[0]);
    const order = { powerplay: 0, middle: 1, death: 2, new_ball: 0, old_ball: 1, second_new_ball: 2 };
    const rows = [...all].sort((a, b) => (inOrder ? inOrder.indexOf(String(a[g[0]])) - inOrder.indexOf(String(b[g[0]])) : g[0] === 'phase' ? (order[a.phase] ?? 9) - (order[b.phase] ?? 9)
      : g[0] === 'innings' ? a.innings - b.innings : b.balls - a.balls));
    // Home is set against away: a handful of games on neutral grounds isn't the comparison.
    const both = g[0] === 'home_away' ? rows.filter((r) => r.home_away !== 'neutral') : [];
    const compared = both.length === 2 ? both : rows;
    const best = extreme(compared, mKey, lowerBetter) || rows[0];
    const worst = extreme(compared, mKey, !lowerBetter) || rows[0];
    const lab = (r) => rowLabel(r, g);
    const sentence = mKey === 'economy'
      ? [S(`${subject ? `${subject}: ` : ''}`), S(`${lab(best)} went for ${val(best)} an over`, true), S(best !== worst ? `, ${lab(worst)} ${val(worst)}.` : '.')]
      : [S(`${subject ? `${subject}: ` : ''}${M.label.toLowerCase()} `), S(`${val(best)} (${lab(best)})`, true),
        S(best !== worst ? `, ${val(worst)} (${lab(worst)}).` : '.')];
    return {
      type: 'bars', measure: mKey, sentence,
      chart: {
        visual: 'metric_bars',
        payload: {
          metric: { label: M.label, format: M.format === 'dec2' ? 'dec2' : 'int' }, label_width: 130,
          rows: rows.map((r) => ({ name: rowLabel(r, g), value: num(r), detail: detailOf(r, persp, mKey), highlight: r === best })),
        },
      },
      rows: [],
    };
  }

  // Anything else (two dimensions, long lists): the rows, ranked by balls.
  const rows = [...all].sort((a, b) => b.balls - a.balls);
  return {
    type: 'table', measure: mKey,
    sentence: [S(`${rows.length} rows by ${g.map((x) => GROUP_WORDS[x] || x).join(' and ')}. The biggest: `), S(rowLabel(rows[0], g), true),
      S(`, ${val(rows[0])} ${M.short === 'SR' ? 'SR' : M.short} from ${rows[0].balls} balls.`)],
    rows: rows.slice(0, 12).map((r) => ({ label: rowLabel(r, g), detail: detailOf(r, persp, mKey), value: val(r), row: r })),
  };
};
