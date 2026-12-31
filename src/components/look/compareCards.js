import { INK, clamp, num, ordinal, sign, svg, text, wheel } from './kit';
import { TYPE, cap } from './matchupCards';
import { call } from './names';

/** Two players, side by side (GET /compare-page → cards). The first is always blue, the second always orange, whatever is being
    measured, so a colour is a person here and never good or bad. Right is better wherever there is a better. */
const f1 = (v) => v.toFixed(1);
const ink = (k) => `font-weight="600" style="fill:var(--${k}-t)"`;
const P = ['p1', 'p2'];
const dot = (x, y, k, r = 7) => `<circle cx="${f1(x)}" cy="${f1(y)}" r="${r}" fill="var(--${P[k]})" stroke="var(--card)" stroke-width="2"/>`;
/** Two labels on one line, each by its own mark, pushed apart only as far as they must be. */
const apart = (xs, ws, lo = 0, hi = 380) => {
  const [i, j] = xs[0] <= xs[1] ? [0, 1] : [1, 0]; const need = (ws[0] + ws[1]) / 2 + 10; const x = [...xs]; const push = Math.max(0, need - (x[j] - x[i])) / 2; x[i] -= push; x[j] += push;
  if (x[i] < lo + ws[i] / 2) { x[i] = lo + ws[i] / 2; x[j] = Math.max(x[j], x[i] + need); } if (x[j] > hi - ws[j] / 2) { x[j] = hi - ws[j] / 2; x[i] = Math.min(x[i], x[j] - need); }
  return x;
};

/** Both among everyone: a lane each a measure, the best on the right, each at his place in the pool; the pale band is where luck could have put him.
    rows: [[name, [value, value], [[place, of, best, worst], …]]] */
const places = (rows) => {
  const H = 64;
  return svg(`0 0 380 ${rows.length * H + 2}`, rows.map(([name, v, r], i) => {
    const y = i * H + 8; const X = ([k, of]) => 12 + (of - k) / Math.max(1, of - 1) * 356; const xs = r.map(X); const words = v.map((q, k) => `${q}, ${ordinal(r[k][0])}`); const at = apart(xs, words.map((w) => w.length * 7.2)); const lane = [y + 24, y + 33];
    return `${text(0, y + 13, name, INK, 14.5)}<line x1="190" x2="190" y1="${y + 18}" y2="${y + 39}" stroke="var(--ring)" stroke-width="1.5"/>${lane.map((ly) => `<line x1="1" x2="379" y1="${ly}" y2="${ly}" stroke="var(--line)" stroke-width="2" stroke-linecap="round"/>`).join('')}${r.map((q, k) => `<line x1="${f1(X([q[3], q[1]]))}" x2="${f1(X([q[2], q[1]]))}" y1="${lane[k]}" y2="${lane[k]}" stroke="var(--${P[k]})" stroke-width="6" stroke-linecap="round" opacity=".32"/>`).join('')}${dot(xs[1], lane[1], 1, 6)}${dot(xs[0], lane[0], 0, 6)}` + [0, 1].map((k) => text(f1(at[k]), y + 53, words[k], `text-anchor="middle" ${ink(P[k])}`, 13.5)).join('');
  }).join(''), rows.map(([n, v, r]) => `${n}: ${v[0]} (${ordinal(r[0][0])}) and ${v[1]} (${ordinal(r[1][0])})`).join('; '));
};

/** Back to back: one to the left, one to the right, what is counted in the middle. rows: [{n, a, b, sub}] */
const backs = (rows, f = (v) => `${Math.round(v)}%`) => {
  const M = Math.max(...rows.flatMap((r) => [r.a, r.b]), 1); const H = 38; const k = 82 / M;
  return svg(`0 0 380 ${rows.length * H - 4}`, rows.map((r, i) => {
    const y = i * H; const bar = (v, left) => { const w = Math.max(v ? 2 : 0, v * k); const x = left ? 128 - w : 252; return `<rect x="${f1(x)}" y="${y + 7}" width="${f1(w)}" height="20" rx="4" fill="var(--${left ? 'p1' : 'p2'})"/>${text(f1(left ? x - 6 : x + w + 6), y + 22, f(v), `text-anchor="${left ? 'end' : 'start'}" ${INK}`, 14.5)}`; };
    return bar(r.a, true) + bar(r.b, false) + text(190, y + (r.sub ? 16 : 22), r.n, 'text-anchor="middle" style="fill:var(--ink)"', 13.5) + (r.sub ? text(190, y + 30, r.sub, 'text-anchor="middle"', 11.5) : '');
  }).join(''), rows.map((r) => `${r.n}: ${f(r.a)} and ${f(r.b)}`).join('; '));
};

/** The same question in several situations: two marks a row, joined, the better on the right; a tick is the middle player of the pool.
    rows: [{n, a, b, mid, sure, sub}]; low: the smaller is the better. */
const spans = (rows, f, { low, zero } = {}) => {
  const all = rows.flatMap((r) => [r.a, r.b, r.mid]).filter((v) => v != null); if (zero) all.push(0); const lo = Math.min(...all); const hi = Math.max(...all); const X = (v) => { const t = (v - lo) / ((hi - lo) || 1); return 132 + (low ? 1 - t : t) * 226; }; const H = 56;
  return svg(`0 0 380 ${rows.length * H}`, `${rows.map((r, i) => {
    const y = i * H + 28; const xs = [X(r.a), X(r.b)]; const w = [r.a, r.b].map((v) => f(v)); const at = apart(xs, w.map((q) => q.length * 8), 112, 380); const near = Math.abs(xs[0] - xs[1]) < 9 ? 4 : 0;
    return `${i ? `<line x2="380" y1="${i * H}" y2="${i * H}" stroke="var(--line)" opacity=".6"/>` : ''}${text(0, y + (r.sub ? -2 : 5), r.n, INK, 14.5)}${r.sub ? text(0, y + 14, r.sub, '', 11.5) : ''}<line x1="126" x2="364" y1="${y - 6}" y2="${y - 6}" stroke="var(--line)" stroke-width="2"/>${r.mid == null ? '' : `<line x1="${f1(X(r.mid))}" x2="${f1(X(r.mid))}" y1="${y - 14}" y2="${y + 2}" stroke="var(--lo)" stroke-width="2"/>`}`
      + `<g opacity="${r.sure ? 1 : 0.5}"><line x1="${f1(xs[0])}" x2="${f1(xs[1])}" y1="${y - 6}" y2="${y - 6}" stroke="var(--ink)" stroke-width="3"/>${dot(xs[1], y - 6 + near, 1)}${dot(xs[0], y - 6 - near, 0)}</g>${[0, 1].map((k) => text(f1(at[k]), y + 19, w[k], `text-anchor="middle" ${ink(P[k])}`, 13.5)).join('')}`;
  }).join('')}`, rows.map((r) => `${r.n}: ${f(r.a)} and ${f(r.b)}`).join('; '));
};

/** Year by year, a line each; hollow where there is little to go on. rows: [year, a, b, sureA, sureB]; mid: a level to read them against. */
const twoLines = (rows, f, { low, mid } = {}) => {
  const V = rows.flatMap((r) => [r[1], r[2]]).filter((v) => v != null); if (mid != null) V.push(mid); const lo = Math.min(...V); const hi = Math.max(...V); const y0 = rows[0][0]; const y1 = rows[rows.length - 1][0];
  const X = (y) => 22 + (y - y0) / Math.max(1, y1 - y0) * 336; const Y = (v) => { const t = (v - lo) / ((hi - lo) || 1); return 26 + (low ? t : 1 - t) * 150; }; const every = rows.length > 8 ? 2 : 1;
  const L = [1, 2].map((k) => { const p = rows.filter((r) => r[k] != null); return `<path d="${p.map((r, i) => `${i ? 'L' : 'M'}${f1(X(r[0]))} ${f1(Y(r[k]))}`).join('')}" fill="none" stroke="var(--${P[k - 1]})" stroke-width="2.5" stroke-linejoin="round"/>${p.map((r) => `<circle cx="${f1(X(r[0]))}" cy="${f1(Y(r[k]))}" r="5" fill="var(--${r[k + 2] ? P[k - 1] : 'card'})" stroke="var(--${r[k + 2] ? 'card' : P[k - 1]})" stroke-width="2"/>`).join('')}`; }).join('');
  const taken = []; const tag = (k) => { const p = rows.filter((r) => r[k] != null); if (!p.length) return ''; const best = (p.some((r) => r[k + 2]) ? p.filter((r) => r[k + 2]) : p).reduce((m, r) => ((low ? r[k] < m[k] : r[k] > m[k]) ? r : m)); return [...new Set([best, p[p.length - 1]])].map((r) => { const x = clamp(X(r[0]), 18, 362); const o = r[3 - k]; const above = o == null || Y(r[k]) <= Y(o); const y = clamp(Y(r[k]) + (above ? -11 : 20), 12, 194); if (taken.some(([a, b]) => Math.abs(a - x) < 42 && Math.abs(b - y) < 14)) return ''; taken.push([x, y]); return text(f1(x), f1(y), f(r[k]), `text-anchor="middle" font-weight="600" style="fill:var(--${P[k - 1]}-t);paint-order:stroke;stroke:var(--card);stroke-width:4px"`, 13.5); }).join(''); };
  return svg('0 0 380 216', `${mid == null ? '' : `<line x1="8" x2="372" y1="${f1(Y(mid))}" y2="${f1(Y(mid))}" stroke="var(--ring)" stroke-dasharray="3 4"/>`}${L}${tag(1)}${tag(2)}${rows.filter((r, i) => (rows.length - 1 - i) % every === 0).map((r) => text(f1(X(r[0])), 212, r[0], 'text-anchor="middle"', 12.5)).join('')}`, rows.map((r) => `${r[0]}: ${r[1] == null ? 'none' : f(r[1])} and ${r[2] == null ? 'none' : f(r[2])}`).join('; '));
};

/** Those both have faced: his name in the middle, what each did either side. rows: [[name, [b, r, w], [b, r, w]]] */
const versus = (rows, bat) => {
  const H = 46; const say = ([b, r]) => `${r} off ${b}`; const out = (w) => (w ? `${w} ${bat ? 'out' : w === 1 ? 'wicket' : 'wickets'}` : bat ? 'not out' : 'no wicket');
  return svg(`0 0 380 ${rows.length * H}`, rows.map(([n, a, b], i) => { const y = i * H; return `${i ? `<line x2="380" y1="${y}" y2="${y}" stroke="var(--line)" opacity=".6"/>` : ''}${text(0, y + 20, say(a), INK, 14.5)}${text(0, y + 37, out(a[2]), '', 12.5)}${text(190, y + 28, call(n), 'text-anchor="middle" style="fill:var(--ink)"', 14.5)}${text(380, y + 20, say(b), `text-anchor="end" ${INK}`, 14.5)}${text(380, y + 37, out(b[2]), 'text-anchor="end"', 12.5)}`; }).join(''), rows.map(([n, a, b]) => `${n}: ${say(a)}, ${out(a[2])}, and ${say(b)}, ${out(b[2])}`).join('; '));
};
/** One figure each, large, in their own colours; faded, and said to be close, when the gap could be luck. */
const headline = ([a, b], [na, nb], what, close) => svg('0 0 380 74', `${text(0, 38, a, `${ink('p1')} fill-opacity="${close ? 0.5 : 1}"`, 36)}${text(380, 38, b, `text-anchor="end" ${ink('p2')} fill-opacity="${close ? 0.5 : 1}"`, 36)}${close ? text(190, 54, 'too close to call', `text-anchor="middle" ${INK}`, 14) : ''}${text(0, 62, na, '', 13)}${text(380, 62, nb, 'text-anchor="end"', 13)}${text(190, 34, what, 'text-anchor="middle"', 13)}`, `${what}: ${a} and ${b}`);
/** One picture over another. */
const over = (top, bottom, h) => { const box = (s) => Number(/viewBox="0 0 380 ([\d.]+)"/.exec(s)[1]); const inner = (s) => s.replace(/^<svg[^>]*>|<\/svg>$/g, ''); return svg(`0 0 380 ${h + box(bottom)}`, `${inner(top)}<g transform="translate(0 ${h})">${inner(bottom)}</g>`, `${/aria-label="([^"]*)"/.exec(top)[1]}; ${/aria-label="([^"]*)"/.exec(bottom)[1]}`); };

const SHOTS = { PULL_HOOK: 'Pull, hook', CUT: 'Cut', DRIVE: 'Drive', FLICK_GLANCE: 'Flick, glance', SWEEP: 'Sweep', REVERSE: 'Reverse', RAMP_SCOOP: 'Ramp, scoop', SLOG: 'Slog', WORK_PUSH: 'Push, dab', DEFENCE: 'Defence', LEAVE: 'Leave' };
const LENGTH = { SHORT: 'Short', SHORT_OF_A_GOOD_LENGTH: 'Back of a length', GOOD_LENGTH: 'Good', FULL: 'Full', YORKER: 'Yorker', FULL_TOSS: 'Full toss' };
const LINE = { WIDE_OUTSIDE_OFFSTUMP: 'Wide of off', OUTSIDE_OFFSTUMP: 'Outside off', ON_THE_STUMPS: 'At the stumps', DOWN_LEG: 'Down leg', WIDE_DOWN_LEG: 'Wide down leg' };
const AREA = { 8: 'Third man', 7: 'Point', 6: 'Cover', 5: 'Long-off', 4: 'Long-on', 3: 'Midwicket', 2: 'Square leg', 1: 'Fine leg' };
const PHASES = { powerplay: 'Powerplay', middle: 'Middle overs', death: 'Death overs', new: 'New ball', old: 'Old ball' };
const shares = (list, words, least = 0) => { const t = list.map((l) => l.reduce((n, q) => n + q[1], 0) || 1); const get = (k, c) => 100 * ((list[k].find((q) => String(q[0]) === c) || [])[1] || 0) / t[k]; return Object.keys(words).map((c) => ({ n: words[c], a: get(0, c), b: get(1, c) })).filter((r) => Math.max(r.a, r.b) > least); };

export const sides = (d) => { const s = d.names.map(call); return s[0] === s[1] ? d.names : s; };
/** The page's one figure, written out: Impact per 100 balls, a strike rate, an economy or an average. */
export const figure = (d, v) => (v == null ? '' : { im: sign(v, 1), sr: `${Math.round(v)}`, ec: v.toFixed(2), av: v.toFixed(1) }[d.main]);
export const compareCards = (d) => {
  const { a, b, format } = d; const cards = []; if (!a || !b) return cards; const t20 = format === 'T20'; const test = format === 'TEST'; const bat = d.role === 'bat'; const N = sides(d); const two = [a, b]; const keys = N.map((n, i) => ({ name: n, mark: P[i] }));
  const sample = two.map((p) => num(p.all.b)).join(' and ') + (bat ? ' balls faced' : ' balls bowled'); const add = (c) => { if (c.svg) cards.push({ sample, keys, claim: c.title, ...c }); }; const vs = N.join(' v ');
  const S1 = (v) => sign(v, 1); const F = { im: S1, raa: S1, waa: S1, wpa: S1, sr: (v) => `${Math.round(v)}`, ec: (v) => v.toFixed(2), av: (v) => v.toFixed(1), bw: (v) => `${Math.round(v)}`, dot: (v) => `${Math.round(v)}%`, bd: (v) => `${Math.round(v)}%`, fs: (v) => `${Math.round(v)}%` };
  const NAME = { im: 'Impact per 100 balls', raa: 'Runs above average per 100', waa: bat ? 'Wickets saved per 100' : 'Wickets above average per 100', wpa: 'Wins added', sr: 'Strike rate', ec: 'Economy', av: 'Average', bw: bat ? 'Balls per dismissal' : 'Balls per wicket', dot: 'Dots', bd: bat ? 'Boundaries' : 'Boundaries conceded', fs: bat ? 'False shots' : 'False shots drawn' };
  const M = (list) => list.filter((k) => two.every((p) => p.all[k] != null && p.rank[k])).map((k) => [NAME[k], two.map((p) => F[k](p.all[k])), two.map((p) => p.rank[k])]);
  const main = d.main; const f = main === 'im' ? S1 : F[main]; const low = ['ec', 'av'].includes(main) && !bat; const word = { im: 'Impact per 100 balls', sr: 'strike rate', ec: 'economy', av: 'average' }[main];
  const say = (k, w) => `${w}: ${two.map((p, i) => `${N[i]} ${F[k](p.all[k])}`).join(', ')}${Math.abs(a.all[k] - b.all[k]) > Math.hypot(a.e[k] || 0, b.e[k] || 0) ? '' : '. Too close to call'}`;
  const out = N.filter((_, i) => !two[i].in); const amongst = 'right is better; pale: how far luck could move it'; const from = `Places are among the ${d.pool} who ${bat ? 'faced' : 'bowled'} the most, ${num(d.floor)} balls or more${out.length ? `, and ${out.join(' and ')}` : ''}. The mark in the middle is the middle player.`;

  const worth = t20 ? M(['im', 'raa', 'waa', 'wpa']) : [];
  if (worth.length) add({ id: 'worth', what: '', title: 'Who’s worth more?', claim: say('im', 'Impact per 100 balls'), svg: places(worth), note: amongst, about: { what: `Against an average player in the same state of the game. Impact, in runs, counts both the scoring and the wickets. Wins added is the total over ${num(a.all.b)} and ${num(b.all.b)} balls, so playing more helps. ${from}` } });
  const rates = M(bat ? (test ? ['av', 'bw', 'sr', 'bd', 'fs'] : ['sr', 'av', 'bd', 'dot', 'fs']) : test ? ['av', 'bw', 'ec', 'dot', 'fs'] : ['ec', 'bw', 'av', 'dot', 'bd', 'fs']);
  const lead = bat ? (test ? 'av' : 'sr') : test ? 'av' : 'ec'; add({ id: 'rates', title: t20 ? 'The usual numbers' : 'Who’s got the better numbers?', claim: say(lead, NAME[lead]), svg: rates.length ? places(rates) : '', note: amongst, about: { what: from } });
  if (d.both) { const [p, q] = d.both; add({ id: 'both', title: 'With bat and ball', claim: `Impact a match, bat and ball: ${N[0]} ${S1(p[2][0])}, ${N[1]} ${S1(q[2][0])}${Math.abs(p[2][0] - q[2][0]) > Math.hypot(p[2][1], q[2][1]) ? '' : '. Too close to call'}`, svg: spans([['Batting', 0], ['Bowling', 1], ['Together', 2]].map(([n, i]) => ({ n, a: p[i][0], b: q[i][0], sure: Math.abs(p[i][0] - q[i][0]) > Math.hypot(p[i][1], q[i][1]) })), S1, { zero: true }), note: 'Impact a match, in runs; faded: could be luck', sample: `${p[3]} and ${q[3]} matches` }); }

  // Where each is the better one. A gap luck could make is faded.
  const spread = (p) => ({ im: p.sdi || 2.3, sr: p.sd || 1.7, ec: (p.sd || 1.7) }[main]); const se = (p) => (main === 'av' ? (p.w ? p.av / Math.sqrt(p.w) : Infinity) : (main === 'ec' ? 6 : 100) * spread(p) / Math.sqrt(p.b));
  const row = (n, p, q, mid) => (p && q && p.b >= d.least && q.b >= d.least && p[main] != null && q[main] != null ? { n, a: p[main], b: q[main], mid, z: Math.min(p.b, q.b) < 120 ? 0 : Math.abs(p[main] - q[main]) / Math.hypot(se(p), se(q)), sure: Math.min(p.b, q.b) >= 60 && Math.abs(p[main] - q[main]) > 1.96 * Math.hypot(se(p), se(q)), sub: `${num(p.b)} and ${num(q.b)} balls` } : null);
  const group = (key, words) => Object.keys(words).map((k) => row(words[k], a[key][k], b[key][k], d.mid[k])).filter(Boolean);
  const when = [...group('phase', PHASES), ...(bat ? [] : group('side', { RHB: 'To right-handers', LHB: 'To left-handers' })), ...(test ? group('inn', { home: 'At home', away: 'Away' }) : group('inn', bat ? { 1: 'Batting first', 2: 'Chasing' } : { 1: 'Bowling first', 2: 'Defending' }))];
  if (when.length > 1) { const sure = when.filter((r) => r.z > 2.8).sort((p, q) => q.z - p.z)[0]; /* a headline needs more than a bold row */ const up = (r) => ((r.a > r.b) !== low ? N[0] : N[1]); add({ id: 'when', title: 'Where is each one better?', claim: sure ? `${sure.n}: ${up(sure)} is clearly ahead` : when.some((r) => r.sure) ? `${vs}: where is each one better?` : `${vs}: little between them`, svg: spans(when, f, { low, zero: t20 }), note: `${word}; tick: the middle player; faded: could be luck${test && bat ? '; run-outs not counted' : ''}` }); }

  if (d.shared) {
    const X = d.shared; const val = (q) => (q.v == null ? '–' : f(q.v)); const gap = X.a.v == null || X.b.v == null ? 0 : Math.abs(X.a.v - X.b.v); const far = Math.hypot(X.a.e, X.b.e); const close = gap <= far; const dp = (v) => v.toFixed(main === 'ec' ? 2 : v < 10 && !t20 ? 1 : 0);
    add({ id: 'shared', title: `Against the same ${bat ? 'bowlers' : 'batters'}`, claim: `Against the same ${X.n} ${bat ? 'bowlers' : 'batters'}: ${N[0]} ${val(X.a)}, ${N[1]} ${val(X.b)}${close ? '. Too close to call' : ''}`, svg: over(headline([val(X.a), val(X.b)], N, word, close), versus(X.rows.slice(0, 6), bat), 86), sample: `${X.n} ${bat ? 'bowlers' : 'batters'} both ${bat ? 'faced' : 'bowled to'}`, note: 'counted equally for both', keys: undefined,
      about: { what: `Only ${bat ? 'bowlers' : 'batters'} both have ${bat ? 'faced' : 'bowled to'} for at least 6 balls. Each one counts the same for both players, by the smaller of their two ball counts, so neither gains from easier ${bat ? 'bowling' : 'wickets'}. The gap is ${dp(gap)}; luck alone could make one of ${dp(far)}.${test ? ' Run-outs not counted.' : ''}` } });
  }

  // What a day from each looks like.
  const bins = bat ? [['Under 10', 0, 9], ['10 to 29', 10, 29], ['30 to 49', 30, 49], ['50 to 99', 50, 99], ['100 or more', 100, 1e9]] : test ? [['None', 0, 0], ['One', 1, 1], ['Two', 2, 2], ['Three', 3, 3], ['Four', 4, 4], ['Five or more', 5, 99]] : [['None', 0, 0], ['One', 1, 1], ['Two', 2, 2], ['Three', 3, 3], ['Four or more', 4, 99]];
  const inns = two.map((p) => p.innings.map((q) => (bat ? q[0] : q[2]))); const part = (l, lo, hi) => 100 * l.filter((v) => v >= lo && v <= hi).length / (l.length || 1); const rows = bins.map(([n, lo, hi]) => ({ n, a: part(inns[0], lo, hi), b: part(inns[1], lo, hi) }));
  if (inns.every((l) => l.length > 9)) { const good = bat ? (l) => part(l, t20 ? 30 : 50, 1e9) : (l) => part(l, test ? 3 : 2, 99); add({ id: 'innings', title: bat ? 'How often do they score big?' : 'How often do they take wickets?', claim: `${bat ? (t20 ? '30 or more' : 'Fifty or more') : test ? 'Three wickets or more' : 'Two wickets or more'}: ${inns.map((l, i) => `${N[i]} ${Math.round(good(l))}%`).join(', ')}`, svg: backs(rows), note: `share of innings${bat ? '; not-outs as they stood' : ''}`, sample: `${inns[0].length} and ${inns[1].length} innings` }); }

  if (bat) {
    const T = Object.keys(TYPE).map((k) => { const mk = (p) => { const t = p.types[k]; return t && { b: t[0], im: t[3] == null ? null : 100 * t[3] / t[0], sr: 100 * t[1] / t[0], av: t[2] >= 5 ? t[1] / t[2] : null, w: t[2], sdi: p.all.sdi, sd: p.all.sd }; }; return row(cap(TYPE[k]), mk(a), mk(b)); }).filter(Boolean);
    if (T.length > 1) add({ id: 'types', title: 'By type of bowling', claim: `${vs}, by type of bowling`, svg: spans(T, f, { zero: t20 }), note: `${word}; faded: could be luck${test ? '; run-outs not counted' : ''}` });
    const petals = (p) => { const w = Array.from({ length: 8 }, () => ({ size: 0, tone: 0 })); p.zones.forEach(([z, , r]) => { w[8 - z] = { size: r, tone: 0 }; }); return w; };
    const areaViews = [{ name: 'Side by side', svg: backs(shares(two.map((p) => p.zones.map(([z, , r]) => [z, r])), AREA)), note: 'share of runs' }, ...two.map((p, i) => ({ name: N[i], svg: wheel(petals(p), `Where ${N[i]} scores`, { hand: p.hand }).replace(/fill="var\(--mid\)"/g, `fill="var(--${P[i]})"`), note: 'share of runs' }))];
    if (two.every((p) => p.zones.length > 5)) add({ id: 'areas', title: 'Where do they score?', claim: `Where ${N[0]} and ${N[1]} score`, ...areaViews[0], views: areaViews, start: 0 });
    const sh = shares([a.shots, b.shots], SHOTS, 2).sort((p, q) => q.a + q.b - p.a - p.b); if (two.every((p) => p.shots.reduce((t, q) => t + q[1], 0) > 0.5 * p.all.b)) add({ id: 'shots', title: 'The shots they play', claim: `The shots ${N[0]} and ${N[1]} play`, svg: backs(sh), note: 'share of balls' });
  } else if (two.every((p) => p.lengths.reduce((t, q) => t + q[1], 0) > 0.5 * p.all.b)) {
    const V = [{ name: 'Length', svg: backs(shares([a.lengths, b.lengths], LENGTH)) }, { name: 'Line', svg: backs(shares([a.lines, b.lines], LINE)) }]; add({ id: 'lands', title: 'Where do they bowl?', claim: `Where ${N[0]} and ${N[1]} bowl`, ...V[0], views: V, start: 0, note: 'share of balls' });
  }
  const years = [...new Set(two.flatMap((p) => p.years.map((y) => y[0])))].sort(); const least = test ? 300 : t20 ? 60 : 120; const yv = (p, y) => { const q = p.years.find((r) => r[0] === y); if (!q || q[1] < 30) return [null, false]; const v = main === 'im' ? q[4] : main === 'sr' ? 100 * q[2] / q[1] : main === 'ec' ? 6 * q[2] / q[1] : q[3] ? q[2] / q[3] : null; return [v, q[1] >= least * 2]; };
  const Y = years.map((y) => { const [p, q] = two.map((s) => yv(s, y)); return [y, p[0], q[0], p[1], q[1]]; }).filter((r) => r[1] != null || r[2] != null);
  if (Y.length > 1) add({ id: 'years', title: 'Year by year', claim: `${vs}, year by year`, svg: twoLines(Y, f, { low, mid: t20 ? 0 : null }), note: `${word}${t20 ? '; dashed: average' : low ? '; higher is better' : ''}; hollow: few balls` });
  return cards;
};
