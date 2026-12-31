import { INK, clamp, svg, text } from './kit';

/**
 * The match preview's own drawings (previewCards.js decides what goes in them). Same rules as kit.js: strings, no state,
 * colours as CSS variables. Teal is what has happened before, blue and orange are the two sides and nothing else.
 */
const f1 = (v) => v.toFixed(1);
const L = 6; const R = 374;
const mid = 'text-anchor="middle"'; const end = 'text-anchor="end"';
const track = (y) => `<line x1="${L}" x2="${R}" y1="${y}" y2="${y}" stroke="var(--line)" stroke-width="2"/>`;
const tick = (x, y, word) => `<line x1="${f1(x)}" x2="${f1(x)}" y1="${y}" y2="${y + 10}" stroke="var(--ink)" stroke-width="2"/>${text(f1(clamp(x, 50, 330)), y + 25, word, mid, 13)}`;

/** A row's name and its figure, over the line it sits on. */
export const head = (y, name, value) => text(0, y, name, INK, 15) + (value ? text(380, y, value, end) : '');

/** A dot a game; those that would hide each other stand one above another, centred on the line. */
const pile = (xs, y) => {
  const groups = []; [...xs].sort((a, b) => a - b).forEach((x) => { const g = groups[groups.length - 1]; if (g && x - g[0] < 7) g.push(x); else groups.push([x]); });
  return groups.map((g) => { const step = Math.min(8, 18 / Math.max(1, g.length - 1)); return g.map((x, i) => `<circle cx="${f1(x)}" cy="${f1(y + (i - (g.length - 1) / 2) * step)}" r="4.4" fill="var(--r2)" stroke="var(--card)" stroke-width="1"/>`).join(''); }).join('');
};

/** Totals on one scale: the middle half thick, the middle eight in ten thin, a cut at the middle one. usual: {v, word}, a tick; dots: single games, under it; each: every game, over a faint bar, when there are few. */
export const spread = (y, d, { usual, dots = [], each } = {}) => {
  const all = [d.p10, d.p90, ...dots, ...(each || []), ...(usual ? [usual.v] : [])]; const pad = (Math.max(...all) - Math.min(...all)) * 0.05 || 10;
  const lo = Math.min(...all) - pad; const hi = Math.max(...all) + pad; const X = (v) => L + (v - lo) / (hi - lo) * (R - L);
  const push = Math.max(0, 74 - (X(d.hi) - X(d.lo))) / 2; // the two ends' figures never touch
  return track(y) + `<line x1="${f1(X(d.p10))}" x2="${f1(X(d.p90))}" y1="${y}" y2="${y}" stroke="var(--ring)" stroke-width="5" stroke-linecap="round"/>`
    + `<rect x="${f1(X(d.lo))}" width="${f1(X(d.hi) - X(d.lo))}" y="${y - 9}" height="18" rx="5" fill="var(--r2)" opacity="${each ? 0.25 : 0.85}"/>${each ? pile(each.map(X), y) : `<line x1="${f1(X(d.mid))}" x2="${f1(X(d.mid))}" y1="${y - 9}" y2="${y + 9}" stroke="var(--card)" stroke-width="3"/>`}`
    + text(f1(X(d.lo) - push - 5), y - 14, d.lo, INK, 19) + text(f1(X(d.hi) + push + 5), y - 14, d.hi, `${end} ${INK}`, 19)
    + dots.map((v) => `<circle cx="${f1(X(v))}" cy="${y + 19}" r="4.5" fill="var(--ink)"/>`).join('')
    + (usual ? tick(X(usual.v), y + (dots.length ? 27 : 12), usual.word) : '');
};

/** A share of 100 with its 95% range. */
export const share = (y, value, { range, usual } = {}) => {
  const X = (v) => L + v / 100 * (R - L);
  return track(y) + (range ? `<rect x="${f1(X(range[0]))}" width="${f1(X(range[1]) - X(range[0]))}" y="${y - 7}" height="14" rx="7" fill="var(--r2)" opacity=".28"/>` : '')
    + `<circle cx="${f1(X(value))}" cy="${y}" r="8.5" fill="var(--r2)" stroke="var(--card)" stroke-width="2"/>${usual ? tick(X(usual.v), y + 11, usual.word) : ''}`;
};

/** Who looks stronger, in five steps from the first side to the second. */
export const steps = (y, step, [a, b]) => [-2, -1, 0, 1, 2].map((s, i) => `<rect x="${22 + i * 68}" y="${y - 9}" width="64" height="18" rx="5" fill="var(--${s === step ? (s < 0 ? 'p1' : s > 0 ? 'p2' : 'ink') : 'mid'})"/>`).join('')
  + text(22, y + 27, a, 'font-weight="600" style="fill:var(--p1-t)"') + text(190, y + 27, 'level', mid, 13) + text(358, y + 27, b, `${end} font-weight="600" style="fill:var(--p2-t)"`);

/** Shares of a count in one bar, each with its number under it. cells: [{n, word, c, o}]. */
export const split = (y, name, cells) => {
  const shown = cells.filter((q) => q.n); const all = shown.reduce((t, q) => t + q.n, 0); let x = 0; let taken = -9;
  return head(y, name) + shown.map((q, i) => {
    const w = q.n / all * 380; const at = x; x += w; const word = `${q.n} ${q.word}`; const half = word.length * 3.6;
    const cx = Math.max(taken + 8 + half, clamp(at + w / 2, half, 380 - half)); taken = cx + half; // words never run into each other
    return `<rect x="${f1(at)}" y="${y + 9}" width="${f1(Math.max(2, w - 2))}" height="18" rx="4" fill="var(--${q.c})" opacity="${q.o}"/>${text(f1(Math.min(cx, 380 - half)), y + 43, word, `${mid} ${i === 0 ? INK : ''}`)}`;
  }).join('');
};
/** Won, drew, lost: one bar in a side's colour. */
export const record = (y, name, r, c) => (r.n ? split(y, name, [{ n: r.won, word: 'won', c, o: 1 }, { n: r.drew, word: 'drew', c: 'ring', o: 0.75 }, { n: r.lost, word: 'lost', c, o: 0.32 }]) : head(y, name, 'none'));
/** The same, thin, for a side's latest games. */
export const lately = (y, name, r, c) => {
  let x = 160;
  return text(0, y + 9, name) + [['won', c, 1], ['drew', 'ring', 0.75], ['lost', c, 0.32]].filter(([k]) => r[k]).map(([k, colour, o]) => {
    const w = r[k] / r.n * 164; const at = x; x += w; return `<rect x="${f1(at)}" y="${y}" width="${f1(w - 2)}" height="10" rx="3" fill="var(--${colour})" opacity="${o}"/>`;
  }).join('') + text(380, y + 9, [r.won, ...(r.drew ? [r.drew] : []), r.lost].join('–'), `${end} ${INK}`);
};

/** Both sides on a line a row, better to the right; zero: the average, a thin line. rows: [{head}] or [{n, a, b}]. */
export const lanes = (rows, { format, zero, label }) => {
  const V = rows.filter((r) => !r.head).flatMap((r) => [r.a, r.b]).concat(zero == null ? [] : [zero]);
  const lo = Math.min(...V); const hi = Math.max(...V); const pad = (hi - lo) * 0.13 || 1; const X = (v) => 122 + (v - lo + pad) / (hi - lo + 2 * pad) * 250;
  let y = 0; const body = rows.map((r) => {
    const t = y; y += r.head ? 26 : 44; if (r.head) return text(0, t + 19, r.head, 'font-weight="600"', 13.5);
    const xa = X(r.a); const xb = X(r.b); const gap = Math.abs(xa - xb); const near = gap < 9; const push = Math.max(0, 34 - gap) / 2; const s = xa <= xb ? -1 : 1; const same = format(r.a) === format(r.b);
    const dot = (x, k) => `<circle cx="${f1(x)}" cy="${t + 29 + (near ? (k === 'p1' ? -5 : 5) : 0)}" r="${near ? 5.5 : 7.5}" fill="var(--${k})" stroke="var(--card)" stroke-width="2"/>`;
    const word = (x, v, k) => text(f1(clamp(x, 134, 364)), t + 15, v, `${mid} font-weight="600" style="fill:var(--${k})"`, 13.5);
    return (zero == null ? '' : `<line x1="${f1(X(zero))}" x2="${f1(X(zero))}" y1="${t + 20}" y2="${t + 40}" stroke="var(--ring)" stroke-width="1.5"/>`)
      + text(0, t + 34, r.n, INK, 14.5) + `<line x1="122" x2="372" y1="${t + 29}" y2="${t + 29}" stroke="var(--line)"/><line x1="${f1(xa)}" x2="${f1(xb)}" y1="${t + 29}" y2="${t + 29}" stroke="var(--${r.a > r.b ? 'p1' : 'p2'})" stroke-width="5" opacity=".4"/>${dot(xb, 'p2')}${dot(xa, 'p1')}`
      + (same ? word((xa + xb) / 2, `both ${format(r.a)}`, 'ink') : word(xa + s * push, format(r.a), 'p1-t') + word(xb - s * push, format(r.b), 'p2-t'));
  }).join('');
  return svg(`0 0 380 ${y}`, body, label);
};

/** What each innings of a Test comes to. rows: [{innings, lo, mid, hi, p10, p90, here: [totals]}]. */
export const inningsBands = (rows, label) => {
  const hi = Math.max(...rows.flatMap((r) => [r.p90, ...r.here])) || 1; const X = (v) => 78 + v / hi * 296;
  return svg(`0 0 380 ${rows.length * 59 - (rows.some((r) => r.here.length) ? 0 : 12)}`, rows.map((r, i) => {
    const y = i * 59 + 30; const push = Math.max(0, 30 - (X(r.hi) - X(r.lo))) / 2;
    return text(0, y + 5, ['First', 'Second', 'Third', 'Fourth'][r.innings - 1], INK, 14.5)
      + `<line x1="${f1(X(r.p10))}" x2="${f1(X(r.p90))}" y1="${y}" y2="${y}" stroke="var(--ring)" stroke-width="4" stroke-linecap="round"/><rect x="${f1(X(r.lo))}" width="${f1(X(r.hi) - X(r.lo))}" y="${y - 8}" height="16" rx="5" fill="var(--r2)" opacity=".85"/><line x1="${f1(X(r.mid))}" x2="${f1(X(r.mid))}" y1="${y - 8}" y2="${y + 8}" stroke="var(--card)" stroke-width="3"/>`
      + text(f1(X(r.lo) - push), y - 13, r.lo, `${mid} ${INK}`) + text(f1(X(r.hi) + push), y - 13, r.hi, `${mid} ${INK}`)
      + r.here.map((v) => `<line x1="${f1(X(v))}" x2="${f1(X(v))}" y1="${y + 11}" y2="${y + 23}" stroke="var(--ink)" stroke-width="3" stroke-linecap="round"/>`).join('');
  }).join(''), label);
};

/** How two players have met: runs in the batter's side's colour, a cross for each time out. rows: [{n, runs, balls, outs, c}]. */
export const contests = (rows) => {
  const most = Math.max(...rows.map((r) => r.runs), 1); const room = 380 - 9 - Math.max(...rows.map((r) => r.outs)) * 13;
  return svg(`0 0 380 ${rows.length * 52 - 12}`, rows.map((r, i) => {
    const y = i * 52; const w = Math.max(2, r.runs / most * Math.min(280, room));
    return text(0, y + 16, r.n, INK, 15) + text(380, y + 16, `${r.runs} off ${r.balls}`, `${end} ${INK}`, 15) + `<rect y="${y + 25}" width="${f1(w)}" height="12" rx="3" fill="var(--${r.c})"/>`
      + Array.from({ length: r.outs }, (_, k) => `<path d="M${f1(w + 9 + k * 13)} ${y + 26.5}l9 9m0 -9l-9 9" stroke="var(--ink)" stroke-width="2.3" stroke-linecap="round"/>`).join('');
  }).join(''), rows.map((r) => `${r.n} ${r.runs} off ${r.balls}, out ${r.outs}`).join('; '));
};
