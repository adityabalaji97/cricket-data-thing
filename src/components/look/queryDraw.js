import { INK, clamp, esc, num, svg, text, tint } from './kit';

/** The query builder's own drawings (queryCards.js decides what goes in them). Same rules as kit.js: strings, no state, colours as CSS
    variables. Teal is what was asked about, the white tick is the usual. */
const f1 = (v) => v.toFixed(1); const S = 13.9; const end = 'text-anchor="end"'; const mid = 'text-anchor="middle"';
const go = (y) => `<path class="hs-go" d="M371 ${y - 5}l5 5l-5 5" fill="none" stroke="var(--med)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;

/** One thing, a measure a row, each on its own scale and better to the right: a dot with how far luck could move it, and a tick for the usual.
    rows: [{n, v, lo, hi, mid, t, m, low, few}]; lo, hi: the range; m: the usual in words. */
export const lanes = (rows, label) => {
  const H = 50;
  return svg(`0 0 380 ${rows.length * H}`, rows.map((r, i) => {
    const y = i * H + 25; const near = [r.v, r.mid].filter((q) => q != null); const reach = Math.max(r.lo == null ? 0 : r.v - r.lo, r.hi == null ? 0 : r.hi - r.v, Math.abs((r.mid ?? r.v) - r.v), Math.abs(r.v) * 0.04, 1e-6); const lo = Math.min(...near) - reach * 1.15; const hi = Math.max(...near) + reach * 1.15;
    const X = (v) => { const k = clamp((v - lo) / (hi - lo), 0, 1); return 136 + (r.low ? 1 - k : k) * 172; }; const a = X(r.lo ?? r.v); const b = X(r.hi ?? r.v);
    return text(0, y - 1, r.n, INK, 14.5) + (r.mid == null ? '' : text(0, y + 16, `usually ${r.m}`, '', S)) + `<line x1="136" x2="308" y1="${y}" y2="${y}" stroke="var(--line)" stroke-width="2"/>`
      + (r.lo != null ? `<rect x="${f1(Math.min(a, b))}" width="${f1(Math.abs(b - a))}" y="${y - 5}" height="10" rx="5" fill="var(--r2)" opacity=".28"/>` : '')
      + (r.mid == null ? '' : `<line x1="${f1(X(r.mid))}" x2="${f1(X(r.mid))}" y1="${y - 11}" y2="${y + 11}" stroke="var(--ink)" stroke-width="2.4"/>`)
      + `<circle cx="${f1(X(r.v))}" cy="${y}" r="7" fill="var(--${r.few ? 'card' : 'r2'})" stroke="var(--${r.few ? 'r2' : 'card'})" stroke-width="${r.few ? 2.6 : 2}"/>` + text(380, y + 6, r.t, `${end} ${INK}`, 17);
  }).join(''), label);
};

/** Two players, a measure a row: a dot each, and the better figure in full ink. rows: [{n, a, b, e, ta, tb, low}]; e: how far
    luck could move the gap, which sets the scale, so a gap that means little is drawn small. */
export const versus = (rows, label) => {
  const H = 50;
  return svg(`0 0 380 ${rows.length * H}`, rows.map((r, i) => {
    const y = i * H + 25; const half = Math.max(Math.abs(r.a - r.b) * 0.62, (r.e || 0) * 1.1, Math.abs(r.a) * 0.02, 1e-6); const lo = (r.a + r.b) / 2 - half; const hi = (r.a + r.b) / 2 + half; const X = (v) => { const k = (v - lo) / (hi - lo); return 178 + (r.low ? 1 - k : k) * 132; }; const best = (r.a > r.b) !== Boolean(r.low);
    const side = (v, x, on, anchor) => text(x, y + 6, v, `${anchor} ${on ? INK : ''}`, 16);
    return text(0, y + 5, r.n, INK, 14.5) + `<line x1="${f1(X(r.a))}" x2="${f1(X(r.b))}" y1="${y}" y2="${y}" stroke="var(--line)" stroke-width="3"/><circle cx="${f1(X(r.a))}" cy="${y}" r="7.5" fill="var(--p1)" stroke="var(--card)" stroke-width="2"/><circle cx="${f1(X(r.b))}" cy="${y}" r="7.5" fill="var(--p2)" stroke="var(--card)" stroke-width="2"/>`
      + side(r.ta, 166, best, end) + side(r.tb, 380, !best, end);
  }).join(''), label);
};

/** A measure over the years: his line, a dot a year that is bigger with more balls, and the usual as a dashed line. points: [{x, v, m, b}]. */
export const years = (points, { show, low, label } = {}) => {
  const all = points.flatMap((p) => [p.v, p.m]).filter((v) => v != null); const pad = (Math.max(...all) - Math.min(...all)) * 0.12 || 1; const lo = Math.min(...all) - pad; const hi = Math.max(...all) + pad; const T = 26; const B = 208;
  const w = 364 / points.length; const X = (i) => 8 + w * (i + 0.5); const Y = (v) => (low ? T + (v - lo) / (hi - lo) * (B - T) : B - (v - lo) / (hi - lo) * (B - T)); const path = (k) => points.map((p, i) => [i, p[k]]).filter((q) => q[1] != null).map(([i, v], n) => `${n ? 'L' : 'M'}${f1(X(i))} ${f1(Y(v))}`).join('');
  const most = Math.max(...points.map((p) => p.b)); const V = points.map((p) => p.v); const top = V.indexOf((low ? Math.min : Math.max)(...V)); const worst = V.indexOf((low ? Math.max : Math.min)(...V)); const said = new Set([top, points.length - 1, 0, ...(points.length < 9 ? points.map((_, i) => i) : [worst])]); const every = Math.ceil(points.length / 10);
  return svg('0 0 380 236', `<line x1="0" x2="380" y1="${B + 6}" y2="${B + 6}" stroke="var(--ring)"/><path d="${path('m')}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-dasharray="3 4" opacity=".8"/><path d="${path('v')}" fill="none" stroke="var(--r2)" stroke-width="2.6" stroke-linejoin="round"/>${points.map((p, i) => `<circle cx="${f1(X(i))}" cy="${f1(Y(p.v))}" r="${f1(3.4 + 4.6 * Math.sqrt(p.b / most))}" fill="var(--r2)" stroke="var(--card)" stroke-width="2"/>`).join('')}${points.map((p, i) => (said.has(i) ? text(f1(clamp(X(i), 14, 366)), f1(Y(p.v) + (p.m != null && Y(p.m) < Y(p.v) ? 22 : -12)), show(p.v), `${mid} font-weight="600" style="fill:var(--ink);paint-order:stroke;stroke:var(--card);stroke-width:5px"`, 14.5) : '')).join('')}${points.map((p, i) => ((points.length - 1 - i) % every ? '' : text(f1(X(i)), B + 24, points.length > 6 ? `’${String(p.x).slice(-2)}` : p.x, mid, S))).join('')}`, label);
};

/** A ranking: a bar each, and a thin line for how far luck could move a rate. rows: [{rank, n, sub, v, e, t}]; tight: closer rows, for a shared picture. */
export const ladder = (rows, { signed, label, tight } = {}) => {
  const M = Math.max(...rows.map((r) => Math.abs(r.v) + (signed ? 0 : 0)), 1e-9); const H = tight ? 41 : 50; const edge = tight ? 380 : 362; const neg = signed && rows.some((r) => r.v < 0); const from = 24; const wide = tight ? 356 : 332; const zero = neg ? from + wide / 2 : from; const k = (neg ? wide / 2 : wide) / M;
  return svg(`0 0 380 ${rows.length * H}`, rows.map((r, i) => {
    const y = i * H; const w = Math.max(3, Math.abs(r.v) * k); const x = r.v >= 0 ? zero : zero - w; const lo = clamp(zero + (r.v - r.e) * k, from, edge); const hi = clamp(zero + (r.v + r.e) * k, from, edge);
    return text(16, y + 19, r.rank, end, S) + `<text x="${from}" y="${y + 19}" font-size="15" ${INK}>${esc(r.n)}<tspan dx="7" font-size="${S}" font-weight="400" style="fill:var(--med)">${esc(r.sub)}</tspan></text>` + text(edge, y + 19, r.t, `${end} ${INK} `, 16) + `<rect x="${f1(x)}" y="${y + (tight ? 25 : 28)}" width="${f1(w)}" height="8" rx="3" fill="var(--${r.v < 0 ? 'lo' : 'r2'})"/>${r.e ? `<path d="M${f1(lo)} ${y + (tight ? 29 : 32)}H${f1(hi)}" stroke="var(--ink)" stroke-width="1.6" opacity=".75"/>` : ''}` + (r.go === false ? '' : go(y + 14));
  }).join(''), label);
};

/** Two splits at once: a square each, coloured against its own usual, with its balls. rows, cols: [words]; cell(r, c): {t, sub, tone} or null. */
export const grid = (rows, cols, cell, { label } = {}) => {
  const L = 92; const w = (380 - L) / cols.length; const H = 48; const T = 40; const words = (s, room) => { const max = Math.floor(room / 7); if (s.length <= max) return [s]; const at = s.lastIndexOf(' ', max); return at > 0 ? [s.slice(0, at), s.slice(at + 1, at + 1 + max)] : [s.slice(0, max)]; };
  return svg(`0 0 380 ${T + rows.length * H}`, cols.map((c, i) => words(c, w).map((q, j, a) => text(f1(L + w * (i + 0.5)), (a.length > 1 ? 14 : 28) + j * 16, q, mid, S)).join('')).join('') + rows.map((r, j) => {
    const y = T + j * H; const lines = words(r, L - 4);
    return lines.map((q, k) => text(0, y + (lines.length > 1 ? 20 : 28) + k * 16, q, INK, 14.2)).join('') + cols.map((_, i) => { const q = cell(j, i); const x = L + w * i; return `<rect x="${f1(x + 1.5)}" y="${y + 1.5}" width="${f1(w - 3)}" height="${H - 3}" rx="5" fill="${q ? tint(q.tone) : 'none'}"${q ? '' : ' stroke="var(--line)"'}/>${q ? text(f1(x + w / 2), y + 22, q.t, `${mid} ${INK}`, 16) + text(f1(x + w / 2), y + 39, q.sub, `${mid} style="fill:var(--${Math.abs(q.tone || 0) > 0.15 ? 'ink' : 'med'})"`, S) : ''}`; }).join('');
  }).join(''), label);
};
export const balls = (n) => `${num(n)} b`;
