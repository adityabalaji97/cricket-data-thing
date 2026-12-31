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
/** A colour for -1 (bad) to 1 (good). Small gaps get a visible tint, and the strongest still carries dark or light ink. */
export const tint = (tone) => (tone ? `color-mix(in oklab,var(--${tone < 0 ? 'bad' : 'good'}) ${Math.round(clamp(Math.abs(tone), 0, 1) ** 0.65 * 72)}%,var(--mid))` : 'var(--mid)');
/** How strongly to colour a gap against the usual: by its size (0 to 1, 1 the biggest worth telling apart), held back while luck could
    explain it. z: the gap in standard errors. Every spot gets a colour; a pale one is small or unsure. */
export const shade = (gap, size, z) => (gap ? Math.sign(gap) * clamp(size, 0.12, 1) * (0.3 + 0.7 * Math.min(1, Math.abs(z) / 1.96) ** 1.5) : 0);
/** The same for two strike rates off `balls` (a ball's runs vary by about 1.75), and for a batter's two averages over `outs`, whose luck is a share of itself. */
export const shadeRate = (v, usual, balls, scale, sd = 1.75) => shade(v - usual, Math.abs(v - usual) / scale, (v - usual) / (100 * sd / Math.sqrt(balls)));
export const shadeAverage = (v, usual, outs) => { const g = Math.log(v / usual); return shade(g, Math.abs(g) * 1.2, g * Math.sqrt(outs)) * Math.min(1, outs / 5) ** 2; }; // an average from a few outs is hardly one
let uid = 0;
/** Whose colour is whose: the bowler's name, the scale, the batter's name. */
const ramp = ([from, to], y, x) => {
  uid += 1; const w0 = from.length * 7.6 + 11; const x0 = x ?? 190 - (w0 + 40 + to.length * 7.4) / 2;
  return `<linearGradient id="hs${uid}"><stop stop-color="${tint(-1)}"/><stop offset=".5" stop-color="var(--mid)"/><stop offset="1" stop-color="${tint(1)}"/></linearGradient>${text(f1(x0), y, from)}<rect x="${f1(x0 + w0)}" y="${y - 8}" width="34" height="9" rx="4" fill="url(#hs${uid})"/>${text(f1(x0 + w0 + 40), y, to)}`;
};

/** Values by year, standing on `base`. rows: [{n, v, sure}]; sure=false fades a bar that rests on little. */
export const columns = (rows, { format = (v) => v, base = 0, label, tall = 178 } = {}) => {
  const values = rows.map((r) => r.v);
  const lo = Math.min(base, ...values); const hi = Math.max(base, ...values);
  const foot = tall - 28; const Y = (v) => foot - (v - lo) / ((hi - lo) || 1) * (foot - 28);
  const w = 372 / rows.length; const bw = Math.min(46, w - 6); const many = rows.length > 9;
  return svg(`0 0 380 ${tall}`, `<line x1="4" x2="376" y1="${Y(base)}" y2="${Y(base)}" stroke="var(--ring)"/>${rows.map((r, i) => {
    const y = Y(r.v); const x = 4 + i * w + w / 2;
    return `<rect x="${f1(x - bw / 2)}" width="${f1(bw)}" y="${f1(y)}" height="${f1(Math.max(2, Y(base) - y))}" rx="3" fill="var(--good)" opacity="${r.sure === false ? 0.4 : 1}"/>`
      + text(f1(x), f1(y - 6), format(r.v), `text-anchor="middle" ${INK}`, many ? 12.5 : 14)
      + (many && i % 2 ? '' : text(f1(x), tall - 4, many ? `’${String(r.n).slice(2)}` : r.n, 'text-anchor="middle"', 13));
  }).join('')}`, label);
};

/** Bars from a centre line. rows: [{n, v, text, sure}]. `colour` replaces better/worse where neither side is good. */
export const gaps = (rows, { mid, max, colour, row = 40, left = 226, names = 120, label } = {}) => {
  const M = Math.max(max || 0, ...rows.map((r) => Math.abs(r.v)), 1e-9);
  const k = Math.min(380 - left - 44, left - names) / M; const h = rows.length * row;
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

const cross = (x, y, r, fine) => { const d = `M${f1(x - r)} ${f1(y - r)}l${2 * r} ${2 * r}m0 ${-2 * r}l${-2 * r} ${2 * r}`; return `<path d="${d}" stroke="var(--field)" stroke-width="${fine ? 2.6 : 4.8}" fill="none"/><path d="${d}" stroke="var(--ink)" stroke-width="${fine ? 1.3 : 2}" stroke-linecap="round" fill="none"/>`; };

/** Big figures, then smaller ones under a rule: [[value, words]] each. */
export const figures = (big, small, label) => {
  const row = (list, y, size, gap, font) => list.map(([v, words], i) => { // the ends sit on the card's edges
    const x = list.length > 1 ? i * 380 / (list.length - 1) : 0; const side = `text-anchor="${i === 0 ? 'start' : i === list.length - 1 ? 'end' : 'middle'}"`; const at = f1(i === 0 || i === list.length - 1 ? x : 380 * (i + 0.5) / list.length);
    return `<text x="${at}" y="${y}" ${side} style="fill:var(--ink);font-size:${size};${font}">${esc(v)}</text>${text(at, y + gap, words, side, 14.5)}`;
  }).join('');
  return svg(`0 0 380 ${small.length ? 134 : 66}`, row(big, 36, 'calc(30.5px*var(--hs))', 22, 'font-family:var(--fd);font-weight:var(--wt)') + (small.length ? `<line x2="380" y1="78" y2="78" stroke="var(--line)"/>${row(small, 106, '21px', 20, 'font-weight:600')}` : ''), label);
};

/* The ground, seen from above with the batter facing down the page. wedges: 8 from third man round to fine leg, as a right-hander sees it:
   {size, tone}. A left-hander's is the mirror image. total: what the shares are of, when some areas are left out. catches: [[x, y]], as in lines(). */
const G = { x: 190, y: 143, r: 124 }; const BAT = { x: G.x - 0.68, y: G.y - 11.5 }; const GRID = G.r / 183;
const spot = ([x, y]) => [G.x + (x - 181) * GRID, G.y + (y - 181) * GRID];
const caught = (catches) => (catches.length ? `${catches.map((c) => cross(...spot(c), catches.length > 70 ? 2.4 : 4, catches.length > 70)).join('')}${cross(6, 11, 4)}${text(17, 16, `${catches.length} caught`)}` : '');
const sides = (hand) => ['Off', 'Leg'].map((w, i) => text((i === 0) === (hand === 'LHB') ? 380 : 0, 246, w, (i === 0) === (hand === 'LHB') ? 'text-anchor="end"' : '')).join('');
const key = (items) => { // one row under the ground: [[mark, words]]
  let x = 0; const all = items.map(([mark, words]) => { const at = x; x += 17 + words.length * 6.7 + 13; return [mark, words, at]; }); const from = Math.max(0, (380 - x + 13) / 2);
  return all.map(([mark, words, at]) => `<g transform="translate(${f1(from + at)} 0)"><line x1="0" x2="11" y1="294" y2="294" stroke="var(--${mark})" stroke-width="4" stroke-linecap="round"/></g>${text(f1(from + at + 17), 299, words, '', 13.5)}`).join('');
};

/* A line for every scoring shot, coloured by its runs, and a cross for every catch. shots: [[x, y, runs]], catches: [[x, y]], on the feed's 0-363
   grid, a fixed view of the ground, so a left-hander needs no mirroring. Fours stop at the rope and sixes clear it. */
export const lines = (shots, catches, label, hand) => {
  const kinds = [[1, 'one', 'ones'], [2, '2s, 3s', '2s, 3s'], [4, 'four', 'fours'], [6, 'six', 'sixes']]; const kind = (r) => (r >= 6 ? 6 : r >= 4 ? 4 : r >= 2 ? 2 : 1);
  const by = kinds.map(([k]) => shots.filter((b) => kind(b[2]) === k)); const thin = clamp((shots.length - 50) / 150, 0, 1);
  const width = { 1: 1.8 - 0.8 * thin, 2: 2 - 0.6 * thin, 4: 2.4 - 0.7 * thin, 6: 3 - 0.8 * thin };
  const drawn = kinds.map(([k], i) => `<g stroke="var(--r${k})" stroke-width="${width[k].toFixed(2)}" stroke-opacity="${k === 1 ? (0.9 - 0.35 * thin).toFixed(2) : 1}" stroke-linecap="round">${by[i].map(([x, y]) => {
    const dx = x - 181; const dy = y - 181; const d = Math.hypot(dx, dy) || 1; const t = k === 6 ? (G.r + 10) / GRID / d : k === 4 ? 183 / d : Math.min(1, 178 / d);
    const X = G.x + dx * t * GRID; const Y = G.y + dy * t * GRID;
    return Math.hypot(X - BAT.x, Y - BAT.y) < 6 ? '' : `<line x1="${f1(BAT.x)}" y1="${f1(BAT.y)}" x2="${f1(X)}" y2="${f1(Y)}"/>`;
  }).join('')}</g>`).join('');
  const words = kinds.map(([k, one, many], i) => [`r${k}`, `${by[i].length} ${by[i].length === 1 ? one : many}`]).filter((_, i) => by[i].length);
  return svg('0 0 380 304', `<circle cx="${G.x}" cy="${G.y}" r="${G.r}" fill="var(--field)" stroke="var(--ring)" stroke-width="1.2"/>${drawn}${caught(catches)}${sides(hand)}<circle cx="${BAT.x}" cy="${BAT.y}" r="2.8" fill="var(--ink)"/>${key(words)}`, label);
};

export const wheel = (wedges, label, { hand, total: whole, catches = [], scale } = {}) => {
  const rad = (deg) => (deg - 180) * (hand === 'LHB' ? -1 : 1) * Math.PI / 180;
  const at = (deg, r) => [BAT.x + Math.sin(rad(deg)) * r, BAT.y + Math.cos(rad(deg)) * r];
  // How far the rope is from the bat in a direction.
  const rope = (deg) => { const vx = Math.sin(rad(deg)); const vy = Math.cos(rad(deg)); const cx = BAT.x - G.x; const cy = BAT.y - G.y; const b = cx * vx + cy * vy; return -b + Math.sqrt(b * b - cx * cx - cy * cy + G.r * G.r); };
  const reach = wedges.map((_, i) => Math.min(...[0, 9, 18, 27, 36, 45].map((d) => rope(i * 45 + d))));
  const q = Math.min(...wedges.map((w, i) => (w.size ? 0.95 * reach[i] / Math.sqrt(w.size) : Infinity)));
  const total = whole || wedges.reduce((t, w) => t + w.size, 0) || 1; const big = Math.max(...wedges.map((w) => w.size));
  const petals = wedges.map((w, i) => {
    const r = q * Math.sqrt(w.size);
    const arc = Array.from({ length: 11 }, (_, e) => at(i * 45 + e * 4.5, r).map(f1).join());
    return `<polygon points="${f1(BAT.x)},${f1(BAT.y)} ${arc.join(' ')}" fill="${tint(w.tone)}"/>`;
  }).join('');
  const gapsBetween = wedges.map((_, i) => { const [x, y] = at(i * 45, rope(i * 45)); return `<line x1="${f1(BAT.x)}" y1="${f1(BAT.y)}" x2="${f1(x)}" y2="${f1(y)}" stroke="var(--field)" stroke-width="2.4"/>`; }).join('');
  const labels = wedges.map((w, i) => {
    if (w.size / total < 0.1) return '';
    const top = w.size === big; const mid = i * 45 + 22.5; const [x, y] = at(mid, rope(mid) + (top ? 15 + 12 * Math.abs(Math.sin(rad(mid))) : 14));
    return text(f1(x), f1(y + 6), `${Math.round(100 * w.size / total)}%`, `text-anchor="middle" font-weight="600" style="fill:var(--${top ? 'ink' : 'med'})"`, top ? 20 : 15);
  }).join('');
  return svg(`0 0 380 ${scale ? 304 : 290}`, `<circle cx="${G.x}" cy="${G.y}" r="${G.r}" fill="var(--field)" stroke="var(--ring)" stroke-width="1.2"/>${petals}${gapsBetween}${labels}${caught(catches)}${sides(hand)}<circle cx="${BAT.x}" cy="${BAT.y}" r="2.8" fill="var(--ink)"/>${scale ? ramp(scale, 299) : ''}`, label);
};

/* The pitch from behind the bowler, stumps at the top. cell(line, length) gives {v, sub, tone, outs} or null, a cross for each out; lines 0-4 run from wide outside off to
   wide down leg, lengths 0-5 from short to full toss, and a left-hander's off side is on the other side. */
const LENGTH_WORDS = ['Short', '', 'Good', 'Full', 'Yorker', 'Full toss']; const LINE_WORDS = ['Wide', 'Off', 'Stumps', 'Leg', 'Wide'];
/** A cross for each time out, centred on x; more than five are a number. */
export const outs = (x, y, n, room = 38) => { if (n > 5) return text(f1(x), y + 4, `${n} out`, `text-anchor="middle" ${INK}`, 13.9); const step = Math.min(9, room / Math.max(1, n)); return Array.from({ length: n || 0 }, (_, i) => `<path d="M${f1(x + (i - (n - 1) / 2) * step - 2.6)} ${y - 2.6}l5.2 5.2m0 -5.2l-5.2 5.2" stroke="var(--ink)" stroke-width="1.7" stroke-linecap="round"/>`).join(''); };
export const pitch = (cell, { hand, scale, label } = {}) => {
  const top = 30; const row = 43; const edge = (y, f) => { const h = 88 + (y - top) / 258 * 62; return 214 - h + 2 * h * f; };
  const left = hand === 'LHB'; const pad = 0.007; let s = '';
  for (let r = 0; r < 6; r += 1) {
    const y = top + r * row; const len = 5 - r;
    for (let c = 0; c < 5; c += 1) {
      const q = cell(left ? 4 - c : c, len); const k = q ? clamp(Math.abs(q.tone), 0, 1) : 0;
      const at = [[y, c / 5 + pad, 1], [y, (c + 1) / 5 - pad, 1], [y + row, (c + 1) / 5 - pad, -1], [y + row, c / 5 + pad, -1]].map(([yy, f, d]) => `${f1(edge(yy, f))},${yy + d}`).join(' ');
      const x = f1((edge(y, (c + 0.5) / 5) + edge(y + row, (c + 0.5) / 5)) / 2);
      s += `<polygon points="${at}" fill="${tint(q?.tone)}"/>`
        + (q ? text(x, y + 23, q.v, `text-anchor="middle" ${INK}`, 16) + text(x, y + 38, q.sub, `text-anchor="middle" style="fill:var(--${k > 0.15 ? 'ink' : 'med'})"`, 13.9) + outs(+x, y + 6, q.outs) : '');
    }
    s += len === 1 ? text(0, y + 19, 'Back of') + text(0, y + 34, 'a length') : text(0, y + 26, LENGTH_WORDS[len]);
  }
  s += `<line x1="${f1(edge(top + row, -0.03))}" x2="${f1(edge(top + row, 1.03))}" y1="${top + row}" y2="${top + row}" stroke="var(--ink)" stroke-width="2"/>`
    + [-8, 0, 8].map((d) => `<line x1="${214 + d}" x2="${214 + d}" y1="4" y2="27" stroke="var(--ink)" stroke-width="3" stroke-linecap="round"/>`).join('')
    + LINE_WORDS.map((w, i) => text(f1(edge(288, ((left ? 4 - i : i) + 0.5) / 5)), 306, w, 'text-anchor="middle"')).join('');
  s += ramp(scale, 14, 0);
  return svg('0 0 380 312', s, label);
};
export const LINES = ['WIDE_OUTSIDE_OFFSTUMP', 'OUTSIDE_OFFSTUMP', 'ON_THE_STUMPS', 'DOWN_LEG', 'WIDE_DOWN_LEG'];
export const LENGTHS = ['SHORT', 'SHORT_OF_A_GOOD_LENGTH', 'GOOD_LENGTH', 'FULL', 'YORKER', 'FULL_TOSS'];
