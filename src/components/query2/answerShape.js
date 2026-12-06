import { GROUP_WORDS, LENGTH_WORDS, LINE_WORDS, ZONE_WORDS, queryChips, valueWords } from './qbWords';

// Reads a query's result the way a person would (QUERY_BUILDER_PLAN.md Q2): which measure the question is about,
// which picture fits the result's shape, the one sentence that answers it, and the rows to list under the chart.

const TIME = ['year', 'season'];
const RANKED = ['batter', 'bowler', 'venue', 'batting_team', 'bowling_team', 'partnership', 'non_striker', 'competition', 'country'];
const RANK_FLOOR = 30;   // balls a row needs to be ranked when the query sets no minimum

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
  // Himanish Ganjoo's T20 Primer measures: signed, above or below an average player in the same game state.
  impact: { label: 'Impact', short: 'Impact', format: 'signed1', better: 'higher', signed: true },
  wpa: { label: 'WPA', short: 'WPA', format: 'signed2', better: 'higher', signed: true },
  raa: { label: 'Runs above average', short: 'RAA', format: 'signed1', better: 'higher', signed: true },
};

/** The measure a question's words name when the parser can't: "average score", "runs per innings" (13 Nov 2026:
 * "Average scores in powerplay of all teams in IPL 2026" was asked three ways and answered with strike rate). */
export const measureAsked = (text) => {
  const t = text || '';
  if (/\b(average|avg|mean)\s+(\w+\s+)?(score|total)s?\b|\b(score|total|runs)s?\s+(per|an?|each)\s+innings\b/i.test(t)) return 'runs_per_innings';
  // The Primer measures by name: "highest impact", "most WPA", "win probability added", "runs above average".
  if (/\bwpa\b|win\s+prob(ability)?\s+added/i.test(t)) return 'wpa';
  if (/\braa\b|runs\s+above\s+average/i.test(t)) return 'raa';
  // "the impact player era" / "impact subs" is a rule change, not the measure.
  if (/\bimpact\b(?!\s+(player|sub))/i.test(t)) return 'impact';
  return null;
};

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
export const metricOf = (r, key) => (key === 'economy' ? economy(r) : key === 'runs_per_innings' ? perInnings(r)
  : r[key] != null ? Number(r[key]) : null);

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

const measureFor = (perspective, groupBy) => {
  if ((groupBy || []).some((g) => ['match_id', 'innings', 'match_date'].includes(g))) return 'runs';
  return perspective === 'bowl' ? 'economy' : 'strike_rate';
};

/** A row's label from its group-by values, in plain words. */
export const rowLabel = (row, groupBy) => (groupBy || [])
  .map((g) => {
    const v = row[g];
    if (g === 'line') return LINE_WORDS[v] || v;
    if (g === 'length') return LENGTH_WORDS[v] || v;
    if (['bowl_kind', 'phase', 'wagon_zone', 'shot', 'bat_hand'].includes(g)) {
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

/** Which ranks a ranked answer lists: the top ten, or for a signed measure (Impact, WPA) the top seven and the three
 * lowest when they're below zero, so the players who cost their side aren't cut off the bottom. */
export const shownRanks = (rows, mKey, M) => {
  const n = rows.length;
  if (!M?.signed || n <= 10) return [...Array(Math.min(10, n)).keys()];
  const tail = [n - 3, n - 2, n - 1].filter((i) => (metricOf(rows[i], mKey) ?? 0) < 0);
  return [...Array(10 - tail.length).keys(), ...tail];
};

/**
 * The answer for a result: {type, measure, sentence:[[text, strong?]...], chart:{visual, payload}|null, rows, note}.
 * type: 'single' | 'time' | 'pitch' | 'ranked' | 'bars' | 'table'.
 */
export const ASKABLE = ['wickets', 'economy', 'strike_rate', 'average', 'dot_percentage', 'boundary_percentage', 'runs_per_innings',
  'impact', 'wpa', 'raa'];

export const shapeAnswer = (data, filters, groupBy, measure = null, hand = null) => {
  // A group with one value across every row (by batter when the question names one batter) says nothing: drop it.
  const g0 = groupBy || [];
  const g = g0.length > 1 ? g0.filter((k) => new Set((data || []).map((r) => r[k])).size > 1) : g0;
  const persp = perspectiveOf(filters, g0);
  // A count (wickets) ranks people; across categories (pace v spin) it mostly measures who bowled more, so a rate.
  const rankedShape = g.length === 1 && RANKED.includes(g[0]);
  const asked = ASKABLE.includes(measure) && (measure !== 'wickets' || rankedShape) ? measure : null;
  const mKey = asked || measureFor(persp, g);
  const M = MEASURES[mKey];
  // Runs an innings from the bowling side are runs conceded: lower is better.
  const lowerBetter = M.better === 'lower' || (mKey === 'runs_per_innings' && persp === 'bowl');
  const all = (data || []).filter((r) => r && (r.balls || 0) > 0);
  const subject = subjectOf(filters);
  const S = (t, b = false) => [t, b];
  // Rounded to 2 places first, as the charts' points are, so the sentence and a chart's label never differ by one
  // (Rinku Singh's 161.5 read 161 in the claim and 162 on the line).
  const num = (r) => { const m = metricOf(r, mKey); return m == null || Number.isNaN(m) ? null : Number(m.toFixed(2)); };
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
    const enough = listed.filter((r) => r.balls >= floor);
    const rows = enough.length ? enough : listed;
    const dropped = listed.length - rows.length;
    const first = rows[0]; const last = rows[rows.length - 1];
    const peak = rows.reduce((p, r) => ((lowerBetter ? metricOf(r, mKey) < metricOf(p, mKey) : metricOf(r, mKey) > metricOf(p, mKey)) ? r : p), rows[0]);
    const sentence = rows.length === 1
      ? [S(`${subject ? `${subject}, ` : ''}${first[g[0]]}: `), S(val(first), true), S(` ${M.short === 'SR' ? 'strike rate' : M.short}.`)]
      : [S(`${subject ? `${subject}: ` : ''}${M.label.toLowerCase()} `), S(val(last), true), S(` in ${last[g[0]]}, from ${val(first)} in ${first[g[0]]}`),
        S(peak !== last && peak !== first ? `; ${lowerBetter ? 'lowest' : 'highest'} ${val(peak)} in ${peak[g[0]]}.` : '.')];
    return {
      type: 'time', measure: mKey, sentence,
      chart: rows.length > 1 ? {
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
    const balls = cells.reduce((s, r) => s + r.balls, 0);
    const mid = mKey === 'economy' ? (6 * cells.reduce((s, r) => s + r.runs, 0)) / Math.max(1, balls)
      : (100 * cells.reduce((s, r) => s + r.runs, 0)) / Math.max(1, balls);
    const big = [...cells].sort((a, b) => b.balls - a.balls);
    const floor = 15;
    const enough = cells.filter((r) => r.balls >= floor);
    const best = enough.reduce((p, r) => (!p || (lowerBetter ? metricOf(r, mKey) < metricOf(p, mKey) : metricOf(r, mKey) > metricOf(p, mKey)) ? r : p), null);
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
          metric: { label: M.label, format: M.format === 'dec2' ? 'dec1' : 'int', higher_better: !lowerBetter, mid: Number(mid.toFixed(2)) },
          min_balls: floor, show_outs: true,
          cells: cells.map((r) => ({ line: r.line, length: r.length, value: Number(metricOf(r, mKey).toFixed(2)), balls: r.balls, outs: r.wickets })),
        },
      },
      rows: big.slice(0, 5).map((r) => ({ label: name(r), detail: detailOf(r, persp, mKey), value: val(r), row: r })),
      note: `${floor}+ balls a cell`,
    };
  }

  // One ranked dimension: the ranked list is the picture.
  if (g.length === 1 && RANKED.includes(g[0])) {
    const floor = filters?.min_balls ? 0 : RANK_FLOOR;
    const pool = all.filter((r) => r.balls >= floor);
    const rows = [...(pool.length ? pool : all)].sort((a, b) => (lowerBetter ? metricOf(a, mKey) - metricOf(b, mKey) : metricOf(b, mKey) - metricOf(a, mKey)));
    const top = rows[0]; const second = rows[1];
    const what = GROUP_WORDS[g[0]] || g[0];
    const how = mKey === 'economy' ? ['is the cheapest', `${val(top)} an over`] : mKey === 'wickets' ? ['has the most wickets', val(top)]
      : mKey === 'runs_per_innings' ? [lowerBetter ? 'concedes fewest' : 'scores most', `${val(top)} an innings`]
      : M.signed ? ['leads', `${M.short} ${val(top)}`]
      : [lowerBetter ? 'is lowest' : 'leads', `${M.label.toLowerCase()} ${val(top)}`];
    // Too close to call a leader: 3 strike-rate points, 0.3 an over, or about 2% of anything else.
    const gap = second ? Math.abs(num(top) - num(second)) : Infinity;
    const level = second && (mKey === 'strike_rate' ? gap <= 3 : mKey === 'economy' ? gap <= 0.3
      : gap <= 0.02 * Math.max(Math.abs(num(top)), Math.abs(num(second))));
    const label = mKey === 'economy' ? 'runs an over' : M.label.toLowerCase();
    const sentence = level
      ? [S(`${top[g[0]]} and ${second[g[0]]} are level: `), S(`${label} ${val(top)} and ${val(second)}`, true), S('.')]
      : [S(String(top[g[0]]), true), S(` ${how[0]}: ${how[1]}`),
        S(second ? `, then ${String(second[g[0]]).split(' ').slice(-1)[0]} (${val(second)}).` : '.')];
    return {
      type: 'ranked', measure: mKey, sentence,
      rows: shownRanks(rows, mKey, M).map((i) => {
        const r = rows[i];
        return { rank: i + 1, label: String(r[g[0]]), detail: detailOf(r, persp, mKey), value: val(r), num: metricOf(r, mKey), row: r };
      }),
      note: `${rows.length} ${what}s${floor ? `, ${floor}+ balls` : ''} · ${lowerBetter ? 'lower is better' : 'higher is better'}`,
    };
  }

  // Scoring zones: the scoring wheel, by share of runs. Zone 0 (no zone recorded, mostly dots) is left off the wheel
  // but counts towards the overall strike rate the wedges are coloured against.
  if (g.length === 1 && g[0] === 'wagon_zone') {
    const MIRROR = { 1: 7, 2: 6, 3: 5, 4: 4, 5: 3, 6: 2, 7: 1, 8: 8 };
    const zones = all.filter((r) => Number(r.wagon_zone) >= 1 && Number(r.wagon_zone) <= 8)
      .map((r) => ({ zone: Number(r.wagon_zone), runs: Number(r.runs || 0), balls: r.balls, strike_rate: Number(r.strike_rate || 0) }));
    const runs = zones.reduce((t, z) => t + z.runs, 0);
    if (runs > 0) {
      const sr = (100 * all.reduce((t, r) => t + Number(r.runs || 0), 0)) / Math.max(1, all.reduce((t, r) => t + r.balls, 0));
      const name = (z) => ZONE_WORDS[hand === 'LHB' ? MIRROR[z.zone] : z.zone];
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
    const order = { powerplay: 0, middle: 1, death: 2 };
    const rows = [...all].sort((a, b) => (g[0] === 'phase' ? (order[a.phase] ?? 9) - (order[b.phase] ?? 9) : b.balls - a.balls));
    const best = rows.reduce((p, r) => ((lowerBetter ? metricOf(r, mKey) < metricOf(p, mKey) : metricOf(r, mKey) > metricOf(p, mKey)) ? r : p), rows[0]);
    const worst = rows.reduce((p, r) => ((lowerBetter ? metricOf(r, mKey) > metricOf(p, mKey) : metricOf(r, mKey) < metricOf(p, mKey)) ? r : p), rows[0]);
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
          rows: rows.map((r) => ({ name: rowLabel(r, g), value: Number(metricOf(r, mKey).toFixed(2)), detail: detailOf(r, persp, mKey), highlight: r === best })),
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
