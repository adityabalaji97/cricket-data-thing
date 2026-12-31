import { PARTS, catchMap } from './fieldingCards';
import { LENGTHS, LINES, clamp, figures, num, pitch, shade, shadeAverage, shadeRate, sign, wheel } from './kit';
import { call } from './names';
import { stand } from './playerDraw';
import { balls, grid, ladder, lanes, versus, years } from './queryDraw';
import { MEASURES, metricOf, rowLabel } from '../query2/answerShape';
import { COUNTS, lowerIsBetter } from '../query2/rankBy';
import { GROUP_WORDS, conditionOrder } from '../query2/qbWords';

/**
 * Any answer as a card (components/query2/QueryPage.jsx): a line that answers the question and one picture. `answer` is answerShape.js's reading of
 * the result; `usual` is what the others do under the same filters (services/usual.py), and comes a moment later.
 * What may be claimed (cricket review, 31 Dec 2026): "faster" or "cheaper" only on ENOUGH balls and beyond a 95% range; under FEW balls the runs
 * and balls alone; the best of a split or a grid only 2.8 standard errors clear.
 */
const FEW = { T20: 30, ODI: 60, TEST: 120, ALL: 60 }; const CELL = { T20: 20, ODI: 30, TEST: 60, ALL: 30 }; const ENOUGH = 120; const OUTS = 10; const CLEAR = 2.8 / 1.96;
const SAY = { int: (v) => num(v), dec1: (v) => v.toFixed(1), dec2: (v) => v.toFixed(1), pct0: (v) => `${Math.round(v)}%`, signed1: (v) => sign(v, 1), signed2: (v) => sign(v, 2) };
const NAME = { runs_per_innings: 'Runs an innings', strike_rate: 'Strike rate', economy: 'Runs an over', impact_per_100: 'Impact per 100', average: 'Average', balls_per_dismissal: 'Balls a wicket', dot_percentage: 'Dots', boundary_percentage: 'Boundaries', control_percentage: 'In control' };
const show = (k, v) => (v == null ? 'none' : SAY[MEASURES[k].format](v));
const PER_OUT = ['average', 'balls_per_dismissal'];

// Impact varies by the phase (measured since 2024), and for batters and bowlers alike.
const PHASE_SD = { powerplay: 3.2, middle: 2.6, death: 2.4 }; let onePhase = null; // the phase a query is held to, if it is
const INNS_SD = { T20: 30, ODI: 60, TEST: 120 }; let format = 'T20';
/** How far luck could move a row's measure, at 95%. */
export const spread = (r, k) => {
  const b = Number(r.balls) || 0; const v = metricOf(r, k); if (!b || v == null) return null; const share = (p, n) => 196 * Math.sqrt(Math.max(p * (1 - p), 0.0009) / n);
  if (k === 'strike_rate' || k === 'economy') { const m = r.runs / b; const rest = Math.max(0, r.runs - 4 * (r.fours || 0) - 6 * (r.sixes || 0)); const sd = Math.sqrt(Math.max(0.2, (16 * (r.fours || 0) + 36 * (r.sixes || 0) + 1.25 * rest) / b - m * m)); return (k === 'economy' ? 6 : 100) * 1.96 * sd / Math.sqrt(b); }
  if (PER_OUT.includes(k)) return r.wickets ? v * Math.min(0.95, 1.96 / Math.sqrt(r.wickets)) : null;
  if (k === 'impact_per_100' || k === 'raa_per_100') return r.metric_balls ? 196 * (PHASE_SD[r.phase] || PHASE_SD[onePhase] || 2.7) / Math.sqrt(r.metric_balls) : null;
  if (['dot_percentage', 'boundary_percentage'].includes(k)) return share(v / 100, b);
  if (k === 'runs_per_innings') return r.innings_count ? 1.96 * INNS_SD[format] / Math.sqrt(r.innings_count) : null;
  if (k === 'control_percentage') return r.control_tagged ? share(v / 100, r.control_tagged) : null;
  return null;
};
const enough = (r, k) => (PER_OUT.includes(k) ? r.wickets >= OUTS : (k.startsWith('impact') ? r.metric_balls : r.balls) >= ENOUGH);
/** The range itself: an average's is lopsided, being a share of itself. */
const range = (r, k) => { const v = metricOf(r, k); const e = spread(r, k); if (e == null) return {}; if (!PER_OUT.includes(k)) return { lo: v - e, hi: v + e }; const f = Math.exp(1.96 / Math.sqrt(r.wickets)); return { lo: v / f, hi: v * f }; };
/** -1 to 1: how good a figure is beside the usual, held back while it could be luck. */
const tone = (r, k, usual, persp) => {
  const v = metricOf(r, k); if (v == null || usual == null) return 0; const way = lowerIsBetter(k, persp) ? -1 : 1; const luck = (spread(r, k) || 0) / 1.96;
  if (PER_OUT.includes(k)) return usual > 0 && v > 0 ? way * shadeAverage(v, usual, r.wickets) : 0;
  if (k === 'strike_rate') return way * shadeRate(v, usual, r.balls, 45); if (k === 'economy') return way * shadeRate(v / 6 * 100, usual / 6 * 100, r.balls, 45);
  return luck ? way * shade(v - usual, Math.abs(v - usual) / (k.startsWith('impact') || k.startsWith('raa') ? 40 : 20), (v - usual) / luck) * Math.min(1, Math.sqrt(r.balls / ENOUGH)) : 0; // Impact swings hard: two dozen balls stay pale
};

const WORD = { strike_rate: ['faster', 'slower'], economy: ['dearer', 'cheaper'] };
/** "Kohli strikes at 127", "Bumrah goes for 7.8 an over". */
const does = (who, k, v, s = show(k, v)) => { return { strike_rate: `${who} strikes at ${s}`, economy: `${who} goes for ${s} an over`, average: `${who} averages ${s}`, balls_per_dismissal: `${who} takes a wicket every ${s} balls`, impact_per_100: `${who}: Impact ${s} per 100 balls`, runs_per_innings: `${who}: ${s} runs an innings` }[k] || `${who}: ${COUNTS.includes(k) && k !== 'highest' ? `${s} ${v === 1 && MEASURES[k].one ? MEASURES[k].one : MEASURES[k].short === 'wkts' ? 'wickets' : MEASURES[k].short}` : `${MEASURES[k].label.toLowerCase()} ${s}`}`; };
const against = (r, k, u) => { const m = u?.[k]; if (m == null) return ''; const v = metricOf(r, k); const e = spread(r, k); if (show(k, m) === show(k, v)) return ', the usual'; const w = e != null && Math.abs(v - m) > e && enough(r, k) && WORD[k]; return w ? `, ${w[v > m ? 0 : 1]} than the usual ${show(k, m)}` : `, usually ${show(k, m)}`; };

const plural = (n, one) => `${num(n)} ${one}${n === 1 ? '' : 's'}`;
const facts = (r, persp) => `${plural(r.runs || 0, 'run')}, ${plural(r.balls, 'ball')}, ${persp === 'bowl' ? plural(r.wickets || 0, 'wicket') : `${num(r.wickets || 0)} out`}`;
/** The one asked about, short: a player's surname, or the side. */
const whoOf = (f, persp) => { const one = (persp === 'bowl' ? f.bowlers : f.batters) || []; const p = one.length === 1 ? one : [...(f.batters || []), ...(f.bowlers || [])]; if (p.length === 1) return call(p[0]); return [...(f.batting_teams || []), ...(f.bowling_teams || [])][0] || (f.venue ? f.venue.split(',')[0] : ''); };
const LEAD = { bat: { T20: ['strike_rate', 'impact_per_100', 'average', 'dot_percentage', 'boundary_percentage', 'control_percentage'], ODI: ['strike_rate', 'average', 'dot_percentage', 'boundary_percentage', 'control_percentage'], TEST: ['average', 'strike_rate', 'balls_per_dismissal', 'dot_percentage', 'control_percentage'] },
  bowl: { T20: ['economy', 'impact_per_100', 'balls_per_dismissal', 'dot_percentage', 'boundary_percentage', 'control_percentage'], ODI: ['economy', 'balls_per_dismissal', 'average', 'dot_percentage', 'boundary_percentage'], TEST: ['average', 'economy', 'balls_per_dismissal', 'dot_percentage', 'boundary_percentage'] } };

/** ctx: {filters, groupBy, usual, fmt, persp, onRow, all: how many rows of a ranking to draw}. */
export const queryCard = (answer, data, { filters, groupBy, usual, fmt = 'T20', persp, onRow, hand, rows: listed = 10 } = {}) => {
  const k = answer.measure; const who = whoOf(filters, persp); const rows = (data || []).filter((r) => r && !r.is_summary && (r.balls || 0) > 0 && !(groupBy.length && groupBy.some((g) => /unknown/i.test(String(r[g])) || r[g] == null))); // what nobody recorded is nobody's best
  // `what` is empty: the question itself heads the shared picture.
  const card = (c) => { const title = c.title.replace(/^[a-z]/, (q) => q.toUpperCase()); return { id: 'answer', what: '', claim: title, ...c, title }; }; const total = (rs) => rs.reduce((t, r) => t + Number(r.balls), 0); const sample = `${balls(total(rows)).replace(' b', ' balls')}`; const keys = usual?.of && { keys: [{ name: who || 'asked', mark: 'past' }, { name: 'usual', mark: 'bar' }] };
  const U = new Map((usual?.rows || []).map((r) => [(usual.group_by || []).map((g) => String(r[g])).join('|'), r])); const usualOf = (r) => U.get((usual?.group_by || []).map((g) => String(r[g])).join('|')); const of = { player: 'players', team: 'sides', ground: 'grounds' }[usual?.of];
  const about = { what: usual?.of ? `The usual is what ${usual.others} other ${of}${usual.of === 'player' ? ' with the most balls here' : ''} do under the same filters, year for year. The band is how far luck could move a figure.` : 'The band is how far luck could move a figure.' };
  const low = lowerIsBetter(k, persp);

  if (answer.type === 'empty') return null;
  format = fmt === 'ALL' ? 'T20' : fmt; const [o1, o2] = [filters.over_min, filters.over_max].map((o) => (o == null ? null : Number(o))); onePhase = fmt !== 'T20' ? null : o2 != null && o2 <= 5 ? 'powerplay' : o1 != null && o1 >= 15 ? 'death' : o1 != null && o1 >= 6 && o2 != null && o2 <= 14 ? 'middle' : null;
  if (rows[0]?.avg_total != null) { // a side's innings, not its balls
    const g = groupBy.find((q) => new Set(rows.map((r) => r[q])).size > 1); if (!g) return null; const T = (r) => r.avg_total.toFixed(0); const name = filters.batting_teams?.length === 1 ? filters.batting_teams[0] : 'Sides'; const inns = `${num(rows.reduce((t, r) => t + r.innings_count, 0))} innings`;
    if (['year', 'season'].includes(g)) { const P = [...rows].sort((a, b) => String(a[g]).localeCompare(String(b[g]))); const [a, z] = [P[0], P[P.length - 1]]; return card({ title: `${name} average ${T(z)} an innings in ${z[g]}, from ${T(a)} in ${a[g]}`, svg: years(P.map((r) => ({ x: r[g], v: r.avg_total, m: null, b: r.innings_count })), { show: (v) => v.toFixed(0), label: 'Average total' }), note: 'average total', sample: inns }); }
    const R = [...rows].sort((a, b) => b.avg_total - a.avg_total); return card({ title: `${rowLabel(R[0], [g])}: ${T(R[0])} an innings, the highest`, svg: ladder(R.slice(0, listed).map((r, i) => ({ rank: i + 1, n: rowLabel(r, [g]), sub: `${num(r.innings_count)} inns`, v: r.avg_total, t: T(r), go: false })), { label: 'Average total' }), note: 'average total', sample: inns, more: R.length > listed ? R.length : 0 });
  }
  if (answer.type === 'catches') { const s = Object.fromEntries(PARTS.map(([p]) => [p, answer.shares[p]])); return card({ title: answer.sentence.map((q) => q[0]).join('').replace(/\.$/, ''), svg: catchMap(answer.points, s), note: 'from above, batter facing down', sample: answer.note }); }

  if (answer.type === 'single' && answer.tiles) {
    const r = answer.tiles; const u = usualOf(r) || (usual?.rows?.length === 1 ? usual.rows[0] : null); const head = who || (groupBy.length ? rowLabel(r, groupBy.filter((g) => g !== 'format')) : '') || 'Everyone'; const few = r.balls < FEW[fmt] || (fmt === 'TEST' && persp === 'bat' && r.wickets < 1);
    const totals = k === 'runs_per_innings'; // a ground's or a side's innings: more is better for batting
    const list = [...new Set([...(NAME[k] ? [k] : []), ...(totals ? ['economy', 'balls_per_dismissal', 'dot_percentage', 'boundary_percentage'] : LEAD[persp][fmt] || LEAD[persp].ODI)])].filter((m) => metricOf(r, m) != null && (m !== 'impact_per_100' || r.metric_balls >= FEW.T20));
    if (few) return card({ title: `${head}: ${persp === 'bowl' ? `${r.wickets}/${r.runs}` : num(r.runs)} off ${plural(r.balls, 'ball')}`, svg: figures([[num(r.runs), 'runs'], [num(r.balls), 'balls'], [num(r.wickets || 0), persp === 'bowl' ? 'wickets' : 'out']], [], 'Figures'), note: 'too few balls to say more', sample, few: true, whole: true });
    if (usual && !u) { const f = list.map((m) => [show(m, metricOf(r, m)), NAME[m].toLowerCase()]); return card({ title: does(head, k, metricOf(r, k)), svg: figures(f.slice(0, 3), f.slice(3, 6), 'Figures'), note: facts(r, persp), sample: '', whole: true }); }
    return card({ title: does(head, k, metricOf(r, k)) + (NAME[k] ? against(r, k, u) : ''), svg: lanes(list.map((m) => ({ n: NAME[m], v: metricOf(r, m), ...range(r, m), mid: u?.[m] ?? null, t: show(m, metricOf(r, m)), m: show(m, u?.[m]), low: !totals && lowerIsBetter(m, persp), few: !enough(r, m) })), 'Against the usual'), ...(u ? keys : {}), note: `${facts(r, persp)}`, sample: totals ? 'right: better for batting' : 'right is better', about, whole: true });
  }

  if (answer.type === 'time') {
    const g = groupBy.find((q) => ['year', 'season'].includes(q)); const P = [...rows].sort((a, b) => String(a[g]).localeCompare(String(b[g]))).filter((r) => metricOf(r, k) != null && (r.balls >= (filters.min_balls ? 0 : FEW[fmt]) || rows.length === 1)).map((r) => ({ x: r[g], v: metricOf(r, k), m: usualOf(r)?.[k] ?? null, b: r.balls }));
    if (P.length > 1) { const last = P[P.length - 1]; const Q = rows.filter((r) => enough(r, k) && metricOf(r, k) != null).map((r) => ({ x: r[g], v: metricOf(r, k) })); const best = Q.length ? Q.reduce((p, q) => ((q.v > p.v) !== low ? q : p)) : last; return card({ title: `${does(who || 'Everyone', k, last.v)} in ${last.x}${last.m != null ? `, usually ${show(k, last.m)}` : ''}${best.x !== last.x ? `; best ${show(k, best.v)} in ${best.x}` : ''}`, svg: years(P, { show: (v) => show(k, v), low, label: `${MEASURES[k].label} by ${g}` }), ...(P.some((p) => p.m != null) ? keys : {}), note: `${MEASURES[k].label}, up is better${P.length < rows.length ? `; years under ${FEW[fmt]} balls left out` : ''}`, sample, about }); }
  }

  if (answer.type === 'pitch') {
    const at = {}; rows.forEach((r) => { if (LINES.includes(r.line) && LENGTHS.includes(r.length)) at[`${LINES.indexOf(r.line)},${LENGTHS.indexOf(r.length)}`] = r; }); const cells = Object.values(at).filter((r) => r.balls >= CELL[fmt]); const all = total(cells); const flat = PER_OUT.includes(k) ? cells.reduce((t, r) => t + r.runs, 0) / Math.max(1, cells.reduce((t, r) => t + r.wickets, 0)) : cells.reduce((t, r) => t + metricOf(r, k) * r.balls, 0) / Math.max(1, all);
    const main = [...cells].sort((a, b) => b.balls - a.balls)[0]; const own = (r) => usualOf(r)?.[k] ?? null; const base = (r) => own(r) ?? (usual?.of ? null : flat); if (main) return card({ title: best2(cells, k, own, persp, who, (r) => `${WHERE[r.length] || ''} ${LINE[r.line] || ''}`.trim()) || `${does(who || 'Batters', k, metricOf(main, k))} on the ball ${persp === 'bowl' ? 'bowled' : 'faced'} most, ${WHERE[main.length]} ${LINE[main.line]}`, svg: pitch((l, e) => { const r = at[`${l},${e}`]; const v = r && metricOf(r, k); return r && r.balls >= CELL[fmt] ? { v: v == null ? '–' : show(k, v), sub: balls(r.balls), outs: r.wickets, tone: usual ? tone(r, k, base(r), persp) : 0 } : null; }, { hand: hand || 'RHB', scale: ['worse', 'better'], label: 'Line and length' }), note: `${MEASURES[k].label}; against ${usual?.of ? `the usual on that ball` : 'the average here'}; pale: small or unsure; crosses: out`, sample, about });
  }

  if (answer.type === 'zones') {
    const z = answer.zones; const left = answer.hand === 'LHB'; const runs = z.reduce((t, q) => t + q.runs, 0); const u = (q) => usualOf({ wagon_zone: q.zone })?.strike_rate ?? null; const W = Array.from({ length: 8 }, () => ({ size: 0, tone: 0 })); z.forEach((q) => { const at = left ? 9 - q.zone : q.zone; const base = u(q) ?? answer.overallSr; W[8 - at] = { size: q.runs, tone: !usual ? 0 : (persp === 'bowl' ? -1 : 1) * shadeRate(q.strike_rate, base, q.balls, 60) }; });
    const most = [...z].sort((p, q) => q.runs - p.runs)[0]; const quick = z.filter((q) => q.balls >= FEW[fmt]).sort((p, q) => q.strike_rate - p.strike_rate)[0]; const area = (q) => rowLabel({ wagon_zone: left ? 9 - q.zone : q.zone }, ['wagon_zone']).toLowerCase();
    return card({ title: `${persp === 'bowl' && who ? `${who} is hit` : `${who || 'Batters'} ${who ? 'scores' : 'score'}`} most through ${area(most)} (${Math.round(100 * most.runs / runs)}%)${quick && quick !== most ? `, fastest through ${area(quick)}` : ''}`, svg: wheel(W, 'Runs by area', { hand: answer.hand || 'RHB', total: runs, scale: persp === 'bowl' ? ['dearer', 'cheaper'] : ['slower', 'faster'] }), note: `size: runs; colour: strike rate against ${usual?.of ? 'the usual there' : 'the average here'}`, sample, about });
  }

  if (answer.type === 'ranked') {
    const two = (filters.batters || filters.bowlers || []).length === 2 && answer.rows.length === 2 && groupBy.every((g) => ['batter', 'bowler', 'format'].includes(g));
    if (two && answer.rows[0].row) { const names = persp === 'bowl' && (filters.bowlers || []).length ? filters.bowlers : filters.batters; const by = persp === 'bowl' ? 'bowler' : 'batter'; const [a, b] = [...answer.rows].map((q) => q.row).sort((p, q) => names.indexOf(p[by]) - names.indexOf(q[by])); const list = [...new Set([...(NAME[k] ? [k] : []), ...(LEAD[persp][fmt] || LEAD[persp].ODI)])].filter((m) => metricOf(a, m) != null && metricOf(b, m) != null); const lead = answer.rows[0].row; const [e1, e2] = [spread(a, k), spread(b, k)]; const clear = e1 == null || Math.abs(metricOf(a, k) - metricOf(b, k)) > Math.hypot(e1, e2);
      return card({ title: clear ? `${call(lead[by])} is ahead: ${MEASURES[k].label.toLowerCase().replace(/^impact/, 'Impact')} ${show(k, metricOf(lead, k))} to ${show(k, metricOf(lead === a ? b : a, k))}` : `${call(a[by])} and ${call(b[by])} are too close to call`, svg: versus(list.map((m) => ({ n: NAME[m], a: metricOf(a, m), b: metricOf(b, m), e: Math.hypot(spread(a, m) || 0, spread(b, m) || 0), ta: show(m, metricOf(a, m)), tb: show(m, metricOf(b, m)), low: lowerIsBetter(m, persp) })), 'Side by side'), keys: [{ name: call(a[by]), mark: 'p1' }, { name: call(b[by]), mark: 'p2' }], note: 'right is better; dots close together: could be luck', sample: `${balls(a.balls)} and ${balls(b.balls)}`, whole: true }); }
    const R = answer.rows.slice(0, listed); const counted = COUNTS.includes(k) || k === 'catches' || !answer.rows[0].row; const e = (q) => (counted ? null : spread(q.row, k)); const top = answer.rows[0]; const tied = counted || e(top) == null ? 0 : answer.rows.slice(1).filter((q) => e(q) != null && Math.abs(q.num - top.num) < Math.hypot(e(q), e(top))).length; const unit = MEASURES[k].label.toLowerCase().replace(/^(impact|wpa|raa)/, (w) => ({ impact: 'Impact', wpa: 'WPA', raa: 'RAA' }[w]));
    const near = answer.rows.slice(1).filter((q) => e(q) != null && Math.abs(q.num - top.num) < Math.hypot(e(q), e(top))); const title = tied > 10 ? `No clear leader: ${call(top.label.split(' · ')[0])} ${top.value}, and ${tied} others could be level` : tied ? `${does(top.label, k, top.num, top.value)}; ${tied > 3 ? `${tied} others` : and(near.map((q) => call(q.label.split(' · ')[0])))} could be level` : groupBy.includes('match_id') ? `${answer.order === 'asc' ? 'Lowest' : 'Highest'}: ${/^\d+$/.test(top.label) ? '' : `${top.label}, `}${top.value} ${MEASURES[k].short}${top.row?.match ? ` (${top.row.match.teams.join(' v ')}, ${top.row.match.date.slice(0, 4)})` : ''}` : answer.sentence.map((q) => q[0]).join('').replace(/\.$/, '');
    const level = tied ? `${tied} ${tied === 1 ? 'other' : 'others'} could be level with the first` : '';
    return card({ title, what: level, ...(() => { const L = R.map((q) => ({ rank: q.rank, n: q.label, sub: short(q), v: q.num, e: e(q), t: q.value, go: Boolean(onRow?.(q)) })); const o = { signed: MEASURES[k].signed, label: unit }; return { svg: ladder(L, o), pic: ladder(L.slice(0, 12).map((q) => ({ ...q, go: false })), { ...o, tight: true }) }; })(), hits: { from: 0, to: 1, items: R.map((q) => ({ label: q.label, ...(onRow?.(q) || {}) })) }, note: `${MEASURES[k].label}${R.some((q) => e(q)) ? '; thin line: luck' : ''}`, sample: String(answer.note || '').split(' · ').filter((q) => !/is better$/.test(q)).join(', '), more: answer.rows.length > R.length ? answer.rows.length : 0 });
  }

  const g = groupBy.filter((q) => new Set(rows.map((r) => r[q])).size > 1);
  if (g.length === 1 && !['match_id', 'match_date'].includes(g[0])) {
    const order = conditionOrder(g[0]); const PH = ['powerplay', 'middle', 'death', 'new_ball', 'old_ball', 'second_new_ball']; const S0 = [...rows].sort((a, b) => (order ? order.indexOf(String(a[g[0]])) - order.indexOf(String(b[g[0]])) : g[0] === 'phase' ? PH.indexOf(a.phase) - PH.indexOf(b.phase) : b.balls - a.balls)).filter((r) => metricOf(r, k) != null).slice(0, 12); const cut = rows.length > S0.length;
    const base = (r) => usualOf(r)?.[k] ?? null; const name = (r) => { const w = rowLabel(r, g); return w[0].toUpperCase() + w.slice(1); }; const title = best2(S0, k, base, persp, who, (r) => rowLabel(r, g).toLowerCase(), usual?.of === 'ground') || ends(S0, k, low, who, (r) => rowLabel(r, g).toLowerCase());
    return card({ title, svg: stand(S0.map((r) => ({ n: name(r).slice(0, 17), sub: balls(r.balls).replace(' b', ' balls'), v: metricOf(r, k), e: spread(r, k), mid: base(r), t: show(k, metricOf(r, k)), few: r.balls < FEW[fmt] })), { low, label: MEASURES[k].label }), ...(S0.some((r) => base(r) != null) ? keys : {}), note: `${MEASURES[k].label}, right is better; hollow: few balls`, sample: cut ? `${S0.length} of ${rows.length}, most balls first` : sample, about });
  }
  if (g.length === 2) {
    const vals = (q) => [...new Set(rows.map((r) => String(r[q])))]; let [a, b] = g; if (vals(a).length < vals(b).length) [a, b] = [b, a]; const time = (q) => ['year', 'season'].includes(q); const sort = (q) => { const v = vals(q); const o = conditionOrder(q) || (q === 'phase' && ['powerplay', 'middle', 'death', 'new_ball', 'old_ball', 'second_new_ball']); const n = (x) => total(rows.filter((r) => String(r[q]) === x)); return time(q) ? v.sort().slice(-12) : o ? v.sort((x, y) => o.indexOf(x) - o.indexOf(y)) : v.sort((x, y) => n(y) - n(x)).slice(0, 10); };
    if (time(a) && !time(b) && vals(b).length > 6 && vals(a).length <= 6) [a, b] = [b, a]; const A = sort(a); const B = sort(b);
    if (B.length <= 6) {
      const cell = (i, j) => rows.find((r) => String(r[a]) === A[i] && String(r[b]) === B[j]); const base = (r) => usualOf(r)?.[k] ?? null; const flat = rows.reduce((t, r) => t + (metricOf(r, k) || 0) * r.balls, 0) / Math.max(1, total(rows)); const word = (q, v) => { const w = q === 'batter' || q === 'bowler' ? call(v) : rowLabel({ [q]: q === 'wagon_zone' || q === 'innings' ? Number(v) : v }, [q]); return w[0].toUpperCase() + w.slice(1).replace(/ overs$/, ''); };
      const seen = rows.filter((r) => A.includes(String(r[a])) && B.includes(String(r[b]))); const t2 = best2(seen, k, base, persp, who, (r) => `${word(b, r[b]).toLowerCase()} ${time(a) ? 'in ' : ''}${word(a, r[a])}`) || `${who ? `${who}: ` : ''}${who ? lowerFirst(MEASURES[k].label) : MEASURES[k].label} by ${GROUP_WORDS[a]} and ${GROUP_WORDS[b]}`;
      return card({ title: t2, svg: grid(A.map((v) => word(a, v)), B.map((v) => word(b, v)), (i, j) => { const r = cell(i, j); if (!r || r.balls < 6) return null; const v = metricOf(r, k); return { t: v == null ? '–' : show(k, v), sub: balls(r.balls), tone: usual && r.balls >= CELL[fmt] ? tone(r, k, usual?.of ? base(r) : flat, persp) : 0 }; }, { label: `${MEASURES[k].label} by ${GROUP_WORDS[a]} and ${GROUP_WORDS[b]}` }), keys: [{ name: 'better', mark: 'good' }, { name: 'worse', mark: 'bad' }], note: `${MEASURES[k].label} against ${usual?.of ? 'the usual there' : 'the average here'}; pale: small or unsure`, sample: vals(a).length > A.length ? `${time(a) ? 'last' : 'busiest'} ${A.length} of ${vals(a).length}` : sample, about });
    }
  }
  return null; // three splits or more, or two long ones: the table is the answer
};
const and = (w) => (w.length > 1 ? `${w.slice(0, -1).join(', ')} and ${w[w.length - 1]}` : w[0]);
const lowerFirst = (t) => (/^(Impact|WPA|RAA)/.test(t) ? t : t.charAt(0).toLowerCase() + t.slice(1));
/** "Rinku: Impact per 100 from −25.5 (middle overs) to +14.9 (death overs)". */
const ends = (rows, k, low, who, name) => { const R = rows.filter((r) => r.balls >= FEW[format]).sort((a, b) => (low ? -1 : 1) * (metricOf(a, k) - metricOf(b, k))); const [a, z] = [R[0], R[R.length - 1]]; const what = who ? `${who}: ${lowerFirst(MEASURES[k].label)}` : MEASURES[k].label; return !a || a === z ? what : show(k, metricOf(a, k)) === show(k, metricOf(z, k)) ? `${what} ${show(k, metricOf(a, k))} either way` : `${what} from ${show(k, metricOf(a, k))} (${name(a)}) to ${show(k, metricOf(z, k))} (${name(z)})`; };
const LINE = { WIDE_OUTSIDE_OFFSTUMP: 'wide of off', OUTSIDE_OFFSTUMP: 'outside off', ON_THE_STUMPS: 'on the stumps', DOWN_LEG: 'down leg', WIDE_DOWN_LEG: 'wide down leg' }; const WHERE = { YORKER: 'yorkers', FULL: 'full balls', GOOD_LENGTH: 'good length', SHORT_OF_A_GOOD_LENGTH: 'back of a length', SHORT: 'short balls', FULL_TOSS: 'full tosses' };
const short = (q) => String(q.detail || '').split(' · ').slice(0, 1).join('').replace(' balls', ' b');
/** The row furthest from its usual, when it is far beyond luck: "Kohli's best: death overs, 190 (usually 150)". */
const best2 = (rows, k, usual, persp, who, name, ground) => {
  const way = lowerIsBetter(k, persp) ? -1 : 1; const Z = rows.map((r) => { const v = metricOf(r, k); const m = usual(r); const e = spread(r, k); return { r, v, m, z: v == null || m == null || !e || !enough(r, k) ? 0 : way * (PER_OUT.includes(k) ? Math.log(v / m) * Math.sqrt(r.wickets) / 1.96 : (v - m) / e) }; }).filter((q) => Math.abs(q.z) > CLEAR).sort((p, q) => Math.abs(q.z) - Math.abs(p.z));
  if (!Z.length) return ''; const { r, v, m, z } = Z[0]; if (ground) return `${name(r).replace(/^[a-z]/, (c) => c.toUpperCase())} at ${who}: ${lowerFirst(MEASURES[k].label)} ${show(k, v)}, usually ${show(k, m)}`; const lead = who ? `${who}’s ${z > 0 ? 'best' : 'weak spot'}` : z > 0 ? 'Best' : 'Worst'; return `${lead}: ${name(r)}, ${show(k, v)}, usually ${show(k, m)}`;
};
export const testing = { does, against, tone, clamp };
