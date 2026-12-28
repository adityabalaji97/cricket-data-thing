/**
 * The new look's drawing kit. Every function returns an HTML or SVG string and keeps no state; colours are CSS variables
 * (look.css), so one picture works in both looks. Anything from the data goes through esc().
 */
export const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const num = (n) => Math.round(n).toLocaleString('en-GB');
export const sign = (n, d = 0) => { const a = Math.abs(n).toFixed(d); return (+a ? (n > 0 ? '+' : '−') : '') + a; };
export const ordinal = (n) => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th')}`;

export const INK = 'font-weight="600" style="fill:var(--ink)"';
export const text = (x, y, t, attrs = '', size = 14) => `<text x="${x}" y="${y}" font-size="${size}" ${attrs}>${esc(t)}</text>`;
export const svg = (box, inner, label = '') => `<svg viewBox="${box}" role="img" aria-label="${esc(label)}">${inner}</svg>`;
const f1 = (v) => v.toFixed(1);
let uid = 0;

/** Values by year, standing on `base`. rows: [{n, v, sure}]; sure=false fades a bar that rests on little. */
export const columns = (rows, { format = (v) => v, base = 0, label } = {}) => {
  const values = rows.map((r) => r.v);
  const lo = Math.min(base, ...values); const hi = Math.max(base, ...values);
  const Y = (v) => 150 - (v - lo) / ((hi - lo) || 1) * 122;
  const w = 372 / rows.length; const bw = Math.min(46, w - 6); const many = rows.length > 9;
  return svg('0 0 380 178', `<line x1="4" x2="376" y1="${Y(base)}" y2="${Y(base)}" stroke="var(--ring)"/>${rows.map((r, i) => {
    const y = Y(r.v); const x = 4 + i * w + w / 2;
    return `<rect x="${f1(x - bw / 2)}" width="${f1(bw)}" y="${f1(y)}" height="${f1(Math.max(2, Y(base) - y))}" rx="3" fill="var(--good)" opacity="${r.sure === false ? 0.4 : 1}"/>`
      + text(f1(x), f1(y - 6), format(r.v), `text-anchor="middle" ${INK}`, many ? 12.5 : 14)
      + (many && i % 2 ? '' : text(f1(x), 174, many ? `’${String(r.n).slice(2)}` : r.n, 'text-anchor="middle"', 13));
  }).join('')}`, label);
};

/** Bars from a centre line. rows: [{n, v, text, sure}]. `colour` replaces better/worse where neither side is good. */
export const gaps = (rows, { mid, max, colour, row = 40, left = 226, label } = {}) => {
  const M = Math.max(max || 0, ...rows.map((r) => Math.abs(r.v)), 1e-9);
  const k = Math.min(380 - left - 44, left - 120) / M; const h = rows.length * row;
  return svg(`0 0 380 ${h + 20}`, `<line x1="${left}" x2="${left}" y1="0" y2="${h}" stroke="var(--ring)" stroke-width="1.5"/>${rows.map((r, i) => {
    const y = i * row + row / 2; const up = r.v >= 0; const x = left + r.v * k;
    return text(0, y + 5, r.n, '', 14.5)
      + `<rect x="${f1(Math.min(left, x))}" y="${y - 7}" width="${f1(Math.max(2, Math.abs(x - left)))}" height="14" rx="3" fill="var(--${colour || (up ? 'good' : 'bad')})" opacity="${r.sure === false ? 0.4 : 1}"/>`
      + text(f1(x + (up ? 7 : -7)), y + 5, r.text, `text-anchor="${up ? 'start' : 'end'}" ${INK}`, 14.5);
  }).join('')}${text(left, h + 16, mid, 'text-anchor="middle"')}`, label);
};

/** Ranked bars from the left, each with its name over it. rows: [{n, sub, v, c}], c a colour name. */
export const bars = (rows, { format = (v) => v, label } = {}) => {
  const max = Math.max(...rows.map((r) => Math.abs(r.v)), 1e-9);
  return svg(`0 0 380 ${rows.length * 44}`, rows.map((r, i) => {
    const y = i * 44;
    return `<text y="${y + 16}" font-size="15" ${INK}>${esc(r.n)}${r.sub ? `<tspan dx="7" font-size="13" font-weight="400" style="fill:var(--med)">${esc(r.sub)}</tspan>` : ''}</text>`
      + text(380, y + 16, format(r.v), `text-anchor="end" ${INK}`, 15)
      + `<rect y="${y + 23}" width="${f1(Math.max(2, Math.abs(r.v) / max * 380))}" height="9" rx="3" fill="var(--${r.c || 'ink'})" opacity="${r.c ? 1 : 0.45}"/>`;
  }).join(''), label);
};

/** Two values a row as dots with their 95% range. rows: [{n, sub, a: {v, m}, b: {v, m}}]; the bar between is grey when the gap could be luck. */
export const duel = (rows, { digits = 1, label } = {}) => {
  const all = rows.flatMap((r) => [r.a.v, r.b.v]); const lo = Math.min(...all) - 0.6; const hi = Math.max(...all) + 0.6;
  const X = (v) => 124 + (v - lo) / (hi - lo) * 222;
  return svg(`0 0 380 ${rows.length * 50}`, rows.map((r, i) => {
    const y = i * 50 + 28; const clear = Math.abs(r.a.v - r.b.v) > Math.hypot(r.a.m, r.b.m);
    const lead = r.a.v < r.b.v ? 'a' : 'b'; // fewer runs an over is the better one
    const [l, h] = r.a.v < r.b.v ? [r.a, r.b] : [r.b, r.a];
    const dot = (o, c) => `<circle cx="${f1(X(o.v))}" cy="${y}" r="8" fill="var(--${c})" stroke="var(--card)" stroke-width="2"/>`;
    return text(0, y - 3, r.n, INK, 14.5) + text(0, y + 14, r.sub)
      + `<line x1="${f1(X(l.v))}" x2="${f1(X(h.v))}" y1="${y}" y2="${y}" stroke="var(--${clear ? lead : 'lo'})" stroke-width="${clear ? 6 : 2.5}" opacity=".5"/>`
      + dot(r.a, 'a') + dot(r.b, 'b')
      + text(f1(X(l.v) - 13), y + 5, l.v.toFixed(digits), `text-anchor="end" ${INK}`) + text(f1(X(h.v) + 13), y + 5, h.v.toFixed(digits), INK);
  }).join(''), label);
};

/** Where one ground stands: a tick for every ground, last to first, and a dot for this one. rows: [[name, value, rank, of]]. */
export const ranks = (rows, label) => svg(`0 0 380 ${rows.length * 50 - 8}`, rows.map(([name, value, rank, of], i) => {
  const y = i * 50; const X = (n) => f1(8 + (of - n) / Math.max(1, of - 1) * 364);
  return text(0, y + 15, name, INK, 15) + text(380, y + 15, `${value}, ${ordinal(rank)} of ${of}`, 'text-anchor="end"')
    + Array.from({ length: of }, (_, k) => `<line x1="${X(k + 1)}" x2="${X(k + 1)}" y1="${y + 24}" y2="${y + 36}" stroke="var(--lo)" opacity=".5" stroke-width="1.5"/>`).join('')
    + `<circle cx="${X(rank)}" cy="${y + 30}" r="8" fill="var(--accent)" stroke="var(--card)" stroke-width="2"/>`;
}).join(''), label);

/** One line over the overs, filled each side of zero. points: [{x, y}]. */
export const swing = (points, { note, value, from, to, label } = {}) => {
  uid += 1; const u = `hs${uid}`;
  const n = points[points.length - 1].x; const m = Math.max(5, ...points.map((p) => Math.abs(p.y))) + 1;
  const X = (x) => 8 + (x - points[0].x) / (n - points[0].x) * 364; const Y = (y) => 116 - y / m * 104;
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${f1(X(p.x))} ${f1(Y(p.y))}`).join('');
  const area = `${path}L372 116L8 116Z`;
  const side = (c, y) => `<clipPath id="${u}${c}"><rect y="${y}" width="380" height="126"/></clipPath><g clip-path="url(#${u}${c})"><path d="${area}" fill="var(--${c})" opacity=".22"/><path d="${path}" fill="none" stroke="var(--${c})" stroke-width="2.5" stroke-linejoin="round"/></g>`;
  return svg('0 0 380 246', `<line x1="8" x2="372" y1="116" y2="116" stroke="var(--ring)"/>${side('good', -10)}${side('bad', 116)}`
    + text(12, 18, note) + text(372, 18, value, `text-anchor="end" ${INK}`, 16) + text(8, 242, from) + text(372, 242, to, 'text-anchor="end"'), label);
};

/* The ground, seen from above with the batter facing down the page. wedges: 8 from third man round to fine leg, as a right-hander sees it: {size, tone}. */
const G = { x: 190, y: 143, r: 124 }; const BAT = { x: G.x - 0.68, y: G.y - 11.5 };
export const wheel = (wedges, label) => {
  const rad = (deg) => (deg - 180) * Math.PI / 180;
  const at = (deg, r) => [BAT.x + Math.sin(rad(deg)) * r, BAT.y + Math.cos(rad(deg)) * r];
  // How far the rope is from the bat in a direction.
  const rope = (deg) => { const vx = Math.sin(rad(deg)); const vy = Math.cos(rad(deg)); const cx = BAT.x - G.x; const cy = BAT.y - G.y; const b = cx * vx + cy * vy; return -b + Math.sqrt(b * b - cx * cx - cy * cy + G.r * G.r); };
  const reach = wedges.map((_, i) => Math.min(...[0, 9, 18, 27, 36, 45].map((d) => rope(i * 45 + d))));
  const q = Math.min(...wedges.map((w, i) => (w.size ? 0.95 * reach[i] / Math.sqrt(w.size) : Infinity)));
  const total = wedges.reduce((t, w) => t + w.size, 0) || 1; const big = Math.max(...wedges.map((w) => w.size));
  const petals = wedges.map((w, i) => {
    const r = q * Math.sqrt(w.size);
    const arc = Array.from({ length: 11 }, (_, e) => at(i * 45 + e * 4.5, r).map(f1).join());
    return `<polygon points="${f1(BAT.x)},${f1(BAT.y)} ${arc.join(' ')}" fill="color-mix(in oklab,var(--${w.tone < 0 ? 'bad' : 'good'}) ${Math.round(clamp(Math.abs(w.tone), 0, 1) * 85)}%,var(--mid))"/>`;
  }).join('');
  const gapsBetween = wedges.map((_, i) => { const [x, y] = at(i * 45, rope(i * 45)); return `<line x1="${f1(BAT.x)}" y1="${f1(BAT.y)}" x2="${f1(x)}" y2="${f1(y)}" stroke="var(--field)" stroke-width="2.4"/>`; }).join('');
  const labels = wedges.map((w, i) => {
    if (w.size / total < 0.1) return '';
    const top = w.size === big; const [x, y] = at(i * 45 + 22.5, rope(i * 45 + 22.5) + (top ? 17 : 14));
    return text(f1(x), f1(y + 6), `${Math.round(100 * w.size / total)}${top ? '%' : ''}`, `text-anchor="middle" font-weight="600" style="fill:var(--${top ? 'ink' : 'med'})"`, top ? 20 : 15);
  }).join('');
  return svg('0 0 380 290', `<circle cx="${G.x}" cy="${G.y}" r="${G.r}" fill="var(--field)" stroke="var(--ring)" stroke-width="1.2"/>${petals}${gapsBetween}${labels}<circle cx="${BAT.x}" cy="${BAT.y}" r="2.8" fill="var(--ink)"/>`, label);
};
