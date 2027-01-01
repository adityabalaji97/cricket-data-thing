import { INK, clamp, num, svg, text } from './kit';
import { SIDE, span } from './periodCards';
import { due } from './periods';

/**
 * The one row, used for everything: how often (a bar, the field as a tick) and how well (a dot against the field, which is the line at nought), for each of two sides.
 *
 * How well is runs for every 100 balls better or worse than the field on the same balls. In Tests each out counts for 30 runs, about what a wicket takes off an
 * innings; in T20s and ODIs outs are left out of it, as they make the figure jump without telling more, and are said in words when luck can't explain them
 * (cricket review, 1 Jan 2027: it repeats from one half of a batter's innings to the other better than any other measure tried, in every format).
 * A thin row has a wide band and, under 30 balls (100 in Tests), its runs and balls instead of a figure; under 6 balls nothing is said at all (the tracking licence).
 */
const PRICE = { TEST: 30, ODI: 0, T20: 0 }; const SAYS = { TEST: 100, ODI: 30, T20: 30 }; const WIDER = { TEST: 1.6, ODI: 1.2, T20: 1.2 };
/** t: {b, r, w, ss, er, ew, es}: balls, runs, outs, squares, and the field's runs, outs and squares on them. se: how far luck moves the field, for the band;
    own: how far it moves this player, for setting one side against the other. */
export const worth = (t, format) => {
  if (!t || t.b < 6 || t.er == null) return null; const p = PRICE[format]; const m = t.er / t.b; const spread = Math.max((t.es || 0) / t.b - m * m, 0.2);
  const se = 100 * Math.sqrt((WIDER[format] ** 2 * spread + (1.15 * p) ** 2 * t.ew / t.b) / t.b); const mean = t.r / t.b; const mine = Math.max((t.ss || 0) / t.b - mean * mean, 0.2); const own = 100 * Math.sqrt((WIDER[format] ** 2 * mine + (1.15 * p) ** 2 * Math.max(t.w, 1) / t.b) / t.b); const [lo, hi] = due(t.ew, 1.1);
  return { v: 100 * (t.r - t.er - p * (t.w - t.ew)) / t.b, se, own, says: t.b >= SAYS[format], out: p ? 0 : t.w > hi ? 1 : t.w < lo ? -1 : 0 };
};
/** Whether two sides are clearly apart: bar times luck, with enough on both. */
export const apart = (a, b, format, bar, balls) => { const x = worth(a, format); const y = worth(b, format); return !!x && !!y && Math.abs(y.v - x.v) >= bar * Math.hypot(x.own, y.own) && (format === 'TEST' ? Math.min(a.w, b.w) >= 25 : Math.min(a.b, b.b) >= balls); };
/** The one rule for calling a row clearly different: the page's for any row the page has, and a higher bar for what is only found by going further in. key: 'kind=pace|length=FULL'. */
export const clearly = (a, b, format, key) => { const k = key.split('|').map((p) => p.split('=')[0]).sort().join(); const onPage = ['kind', 'type', 'phase', '', 'kind,length', 'kind,line', 'kind,shot'].includes(k); return apart(a, b, format, onPage ? 2.8 : 3.3, onPage ? 400 : 150); };
export const signed = (v) => { const r = Math.round(v); return r ? `${r > 0 ? '+' : '−'}${Math.abs(r)}` : '0'; };

const LABEL = 64; const BAR = 52; const A = 130; const Z = 308; const MID = (A + Z) / 2; const H = 68;
/**
 * groups: [{title, rows: [{name, n: balls each, share: [each], usual: [each] or null, plain: [words instead of a bar], well: [worth, worth] or null, apart, tap}]}].
 * heads: what the first column and the lane are called, above the first row. Rows without any well are shares only, with the share printed.
 */
export const rowsPic = (groups, then, now, { heads, unit = 'balls' } = {}) => {
  const all = groups.flatMap((g) => g.rows); const only = all.every((r) => !r.well); const wide = only ? 236 : BAR; const most = Math.max(...all.flatMap((r) => [...(r.share || []), ...(r.usual || [])]).filter((v) => v != null), 0.01);
  const far = clamp(1.12 * Math.max(...all.flatMap((r) => r.well || []).map((w) => (w?.says ? Math.abs(w.v) : 0)), 18), 20, 90); const X = (v) => MID + clamp(v / far, -1, 1) * (Z - A) / 2;
  let y = heads ? 20 : 0; let s = heads ? `${text(LABEL, 12, heads[0], '', 12.5)}${only ? '' : text(MID, 12, heads[1], 'text-anchor="middle"', 12.5)}` : '';
  const side = (r, k, at) => {
    const t = r.n[k]; const w = r.well?.[k]; const few = unit === 'balls' && t < 6; let d = text(0, at + 5, span(k ? now : then), '', 13.9);
    if (r.plain) d += text(LABEL, at + 5, r.plain[k] || '–', INK, 14.5);
    else if (r.share) { const u = r.usual?.[k]; d += `${few ? '' : `<rect x="${LABEL}" y="${at - 5}" width="${Math.max(2, r.share[k] / most * wide).toFixed(1)}" height="10" rx="3" fill="${SIDE[k]}"/>`}${u == null ? '' : `<line x1="${(LABEL + u / most * wide).toFixed(1)}" x2="${(LABEL + u / most * wide).toFixed(1)}" y1="${at - 8}" y2="${at + 8}" stroke="var(--ink)" stroke-width="2.5"/>`}`; }
    if (only) return d + text(380, at + 5, few ? (t ? 'under 6' : '–') : `${Math.round(r.share[k])}%`, `text-anchor="end" ${INK}`, 15);
    if (!w) { const q = r.raw?.[k]; return `${d}${few || !q ? text(380, at + 5, t ? 'under 6 balls' : '–', 'text-anchor="end"', 13.9) : text(380, at + 5, `${q.r} off ${num(q.b)}, ${q.w ? `${q.w} out` : 'not out'}`, `text-anchor="end" ${INK}`, 13.9)}`; } // too little by the field to measure against
    const lo = X(w.v === 0 ? -2 * w.se : -2 * w.se); const hi = X(2 * w.se);
    return `${d}<rect x="${lo.toFixed(1)}" y="${at - 7}" width="${(hi - lo).toFixed(1)}" height="14" rx="4" fill="var(--luck)"/><line x1="${A}" x2="${Z}" y1="${at}" y2="${at}" stroke="var(--line)" stroke-width="1.5"/><line x1="${MID}" x2="${MID}" y1="${at - 8}" y2="${at + 8}" stroke="var(--ink)" stroke-width="2.5"/><circle cx="${X(w.v).toFixed(1)}" cy="${at}" r="6.5" fill="${SIDE[k]}" stroke="${k ? 'var(--s2)' : 'var(--s1e)'}" stroke-width="1.5"/>${w.says || !r.raw ? text(380, at + 5, signed(w.v), `text-anchor="end" ${INK}`, 15) : text(380, at + 5, `${r.raw[k].r} off ${r.raw[k].b}`, 'text-anchor="end"', 12.5)}`;
  };
  const label = (r) => { const clear = now.name ? 'clearly different' : 'changed'; const outs = [0, 1].filter((k) => r.well?.[k]?.out).map((k) => `out ${r.well[k].out > 0 ? 'more' : 'less'}${now.name ? `, ${span(k ? now : then)}` : ` in ${span(k ? now : then)}`}`); return [r.apart && clear, outs.length === 2 && r.well[0].out === r.well[1].out ? `out ${r.well[0].out > 0 ? 'more' : 'less'} in both` : outs.join(', ')].filter(Boolean).join('; '); };
  groups.forEach((g) => {
    if (g.title) { s += `${text(0, y + 24, g.title, 'font-weight="600" style="fill:var(--lo)"', 14)}`; y += 32; }
    g.rows.forEach((r, i) => {
      const say = label(r); const size = (n) => (unit === 'balls' && n < 6 ? (n ? 'under 6' : '0') : num(n)); const balls = `${size(r.n[0])} and ${size(r.n[1])}${unit === 'balls' ? ' balls' : ''}`; const room = r.name.length * 8 + say.length * 6.8 + balls.length * 6.4 < 350;
      s += `<g${r.tap ? ` data-tap="${r.tap}" role="button" tabindex="0" aria-label="${r.name}: open"` : ''}>${r.tap ? `<rect class="tn-hit" x="-6" y="${y}" width="392" height="${H}" rx="6"/>` : ''}${i || g.title || heads ? `<line x2="380" y1="${y}" y2="${y}" stroke="var(--line)"/>` : ''}<text y="${y + 20}" font-size="14.5" ${INK}><tspan${r.tap ? ' text-decoration="underline" class="tn-go"' : ''}>${r.name}</tspan>${say ? `<tspan font-size="13.5" font-weight="400" style="fill:var(--med)">  ${say}</tspan>` : ''}</text>${room ? text(380, y + 20, balls, 'text-anchor="end" style="fill:var(--lo)"', 12.5) : ''}${side(r, 0, y + 36)}${side(r, 1, y + 56)}</g>`; y += H;
    });
  });
  return svg(`0 0 380 ${y}`, s, all.map((r) => `${r.name}: ${[then, now].map((w, k) => `${span(w)} ${r.well?.[k]?.says ? `${signed(r.well[k].v)} runs a hundred balls against the field` : r.share && only ? `${Math.round(r.share[k])}%` : 'too few to put a figure on'}`).join(', ')}`).join('; ')).replace('role="img"', all.some((r) => r.tap) ? 'role="group"' : 'role="img"');
};

/** Rows for a set of cuts: [{name, key, tap, sides: [t, t]}] → the one row. t.all: the field's share of the same tag. */
export const cuts = (list, format, { ticks = true, scored = true } = {}) => {
  const sum = [0, 1].map((k) => ({ b: list.reduce((t, q) => t + q.sides[k].b, 0) || 1, all: list.reduce((t, q) => t + (q.sides[k].all || 0), 0) || 1 })); const share = (q, k) => 100 * q.sides[k].b / sum[k].b;
  return list.filter((q) => Math.max(q.sides[0].b, q.sides[1].b) >= 6).sort((x, y) => share(y, 0) + share(y, 1) - share(x, 0) - share(x, 1)).map((q) => ({ name: q.name, tap: q.tap, n: q.sides.map((t) => t.b || (t.few ? 1 : 0)), share: [0, 1].map((k) => share(q, k)), usual: ticks ? [0, 1].map((k) => 100 * (q.sides[k].all || 0) / sum[k].all) : null, raw: scored ? q.sides : null, well: scored ? q.sides.map((t) => worth(t, format)) : null, apart: scored && clearly(q.sides[0], q.sides[1], format, q.key) }));
};

/** The figures everyone knows, then and now, the field's beside them. False shots (missed, edged or mistimed) where the server sends them: not in T20s. */
export const familiar = ([a, b], then, now, format) => {
  const av = (r, w) => (w ? (r / w).toFixed(0) : '–'); const sr = (r, n) => (n ? (100 * r / n).toFixed(0) : '–'); const has = (t) => t.b >= 6; const f = (t, mine, theirs) => (has(t) ? [mine, t.er == null ? '' : ` v ${theirs}`] : ['–', '']);
  const A1 = ['Average', (t) => f(t, t.w ? av(t.r, t.w) : `${t.r}*`, av(t.er, t.ew))]; const S1 = ['Strike rate', (t) => f(t, sr(t.r, t.b), sr(t.er, t.b))]; const rows = [...(format === 'TEST' ? [A1, S1] : [S1, A1]), ['Times out', (t) => f(t, `${t.w}`, t.ew == null ? '' : t.ew < 10 ? t.ew.toFixed(1) : t.ew.toFixed(0))], ...(a.miss || b.miss ? [['False shots', (t) => (t.miss ? [`${Math.round(t.miss[0])}%`, ` v ${Math.round(t.miss[1])}%`] : ['–', ''])]] : [])];
  return svg(`0 0 380 ${26 * rows.length + 26}`, `${text(238, 14, span(then), `text-anchor="end" ${INK}`, 13.9)}${text(380, 14, span(now), `text-anchor="end" ${INK}`, 13.9)}${rows.map(([n, of], i) => { const y = 40 + i * 26; return `<line x2="380" y1="${y - 18}" y2="${y - 18}" stroke="var(--line)"/>${text(0, y, n, '', 14.5)}${[a, b].map((t, k) => { const [v, u] = of(t); return `<text x="${k ? 380 : 238}" y="${y}" text-anchor="end" font-size="15" ${INK}>${v}<tspan font-size="13.5" font-weight="400" style="fill:var(--med)">${u}</tspan></text>`; }).join('')}`; }).join('')}`, rows.map(([n, of]) => `${n}: ${[a, b].map((t) => of(t).join('')).join(', then ')}`).join('; '));
};
