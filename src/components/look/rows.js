import { INK, clamp, num, svg, text } from './kit';
import { hue, month, of, span } from './periodCards';
import { due } from './periods';

/**
 * The one row, used for everything: how often (a bar, the field as a tick) and how well (a dot against the field, which is the line at nought), for each side: two, or one batter's three spells.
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

const A = 130; const Z = 308; const MID = (A + Z) / 2;
/**
 * groups: [{title, rows: [{name, n: balls each, share: [each], usual: [each] or null, plain: [words instead of a bar], well: [worth each] or null, apart: [whether each is clearly different from the one before], tap}]}].
 * heads: what the first column and the lane are called, above the first row. Rows without any well are shares only, with the share printed.
 */
export const rowsPic = (groups, sides, { heads, unit = 'balls' } = {}) => {
  const LABEL = sides.some((q) => q.label) ? 80 : 64; const BAR = 116 - LABEL; const many = sides.length; const H = 28 + 20 * many; const SIDE = hue(many);
  const all = groups.flatMap((g) => g.rows); const only = all.every((r) => !r.well); const wide = only ? 300 - LABEL : BAR; const most = Math.max(...all.flatMap((r) => [...(r.share || []), ...(r.usual || [])]).filter((v) => v != null), 0.01);
  const far = clamp(1.12 * Math.max(...all.flatMap((r) => r.well || []).map((w) => (w?.says ? Math.abs(w.v) : 0)), 18), 20, 90); const X = (v) => MID + clamp(v / far, -1, 1) * (Z - A) / 2;
  let y = heads ? 20 : 0; let s = heads ? `${text(LABEL, 12, heads[0], '', 12.5)}${only ? '' : text(MID, 12, heads[1], 'text-anchor="middle"', 12.5)}` : '';
  const side = (r, k, at) => {
    const t = r.n[k]; const w = r.well?.[k]; const few = unit === 'balls' && t < 6; let d = text(0, at + 5, span(sides[k]), '', 13.9);
    if (r.plain) d += text(LABEL, at + 5, r.plain[k] || '–', INK, 14.5);
    else if (r.share) { const u = r.usual?.[k]; d += `${few ? '' : `<rect x="${LABEL}" y="${at - 5}" width="${Math.max(2, r.share[k] / most * wide).toFixed(1)}" height="10" rx="3" fill="${SIDE[k]}"/>`}${u == null ? '' : `<line x1="${(LABEL + u / most * wide).toFixed(1)}" x2="${(LABEL + u / most * wide).toFixed(1)}" y1="${at - 8}" y2="${at + 8}" stroke="var(--ink)" stroke-width="2.5"/>`}`; }
    if (only) return d + text(380, at + 5, few ? (t ? 'under 6' : '–') : `${Math.round(r.share[k])}%`, `text-anchor="end" ${INK}`, 15);
    if (!w) { const q = r.raw?.[k]; return `${d}${few || !q ? text(380, at + 5, t ? 'under 6 balls' : '–', 'text-anchor="end"', 13.9) : text(380, at + 5, `${q.r} off ${num(q.b)}, ${q.w ? `${q.w} out` : 'not out'}`, `text-anchor="end" ${INK}`, 13.9)}`; } // too little by the field to measure against
    const lo = X(-2 * w.se); const hi = X(2 * w.se);
    return `${d}<rect x="${lo.toFixed(1)}" y="${at - 7}" width="${(hi - lo).toFixed(1)}" height="14" rx="4" fill="var(--luck)"/><line x1="${A}" x2="${Z}" y1="${at}" y2="${at}" stroke="var(--line)" stroke-width="1.5"/><line x1="${MID}" x2="${MID}" y1="${at - 8}" y2="${at + 8}" stroke="var(--ink)" stroke-width="2.5"/><circle cx="${X(w.v).toFixed(1)}" cy="${at}" r="6.5" fill="${SIDE[k]}" stroke="${k ? SIDE[many - 1] : 'var(--s1e)'}" stroke-width="1.5"/>${w.says || !r.raw ? text(380, at + 5, signed(w.v), `text-anchor="end" ${INK}`, 15) : text(380, at + 5, `${r.raw[k].r} off ${r.raw[k].b}`, 'text-anchor="end"', 12.5)}`;
  };
  const label = (r) => {
    const two = sides[1].name; const steps = sides.map((_, k) => k).filter((k) => r.apart?.[k]); const clear = !steps.length ? '' : two ? 'clearly different' : many === 2 ? 'changed' : steps.length > 1 ? 'changed twice' : `changed in ${month(sides[steps[0]][0])}`;
    const way = (k) => (r.well[k].out > 0 ? 'more' : 'less'); const outs = sides.map((_, k) => k).filter((k) => r.well?.[k]?.out); const same = outs.length === many && outs.every((k) => way(k) === way(0));
    return [clear, same ? `out ${way(0)} ${many === 2 ? 'in both' : 'all along'}` : outs.map((k) => `out ${way(k)}${two ? `, ${span(sides[k])}` : ` ${of(sides[k])}`}`).join(', ')].filter(Boolean).join('; ');
  };
  groups.forEach((g) => {
    if (g.title) { s += `${text(0, y + 24, g.title, 'font-weight="600" style="fill:var(--lo)"', 14)}`; y += 32; }
    g.rows.forEach((r, i) => {
      const say = label(r); const size = (n) => (unit === 'balls' && n < 6 ? (n ? 'under 6' : '0') : num(n)); const balls = `${r.n.slice(0, -1).map(size).join(', ')} and ${size(r.n[many - 1])}${unit === 'balls' ? ' balls' : ''}`; const room = r.name.length * 8 + say.length * 6.8 + balls.length * 6.4 < 350; const low = room ? 0 : 16; // no room beside the words: the balls go under them
      s += `<g${r.tap ? ` data-tap="${r.tap}" role="button" tabindex="0" aria-label="${r.name}: open"` : ''}>${r.tap ? `<rect class="tn-hit" x="-6" y="${y}" width="392" height="${H + low}" rx="6"/>` : ''}${i || g.title || heads ? `<line x2="380" y1="${y}" y2="${y}" stroke="var(--line)"/>` : ''}<text y="${y + 20}" font-size="14.5" ${INK}><tspan${r.tap ? ' text-decoration="underline" class="tn-go"' : ''}>${r.name}</tspan>${say ? `<tspan font-size="13.5" font-weight="400" style="fill:var(--med)">  ${say}</tspan>` : ''}</text>${text(380, y + 20 + low, balls, 'text-anchor="end" style="fill:var(--lo)"', 12.5)}${sides.map((_, k) => side(r, k, y + 36 + low + 20 * k)).join('')}</g>`; y += H + low;
    });
  });
  return svg(`0 0 380 ${y}`, s, all.map((r) => `${r.name}: ${sides.map((w, k) => `${span(w)} ${r.well?.[k]?.says ? `${signed(r.well[k].v)} runs a hundred balls against the field` : r.share && only ? `${Math.round(r.share[k])}%` : 'too few to put a figure on'}`).join(', ')}`).join('; ')).replace('role="img"', all.some((r) => r.tap) ? 'role="group"' : 'role="img"');
};

/** Which of a row's sides is clearly different from the one before it. */
export const changes = (sides, format, key) => sides.map((t, k) => k > 0 && clearly(sides[k - 1], t, format, key));

/** Rows for a set of cuts: [{name, key, tap, sides: [t, t]}] → the one row. t.all: the field's share of the same tag. */
export const cuts = (list, format, { ticks = true, scored = true } = {}) => {
  if (!list.length) return []; const each = list[0].sides.map((_, k) => k); const often = (q) => each.reduce((t, k) => t + share(q, k), 0);
  const sum = each.map((k) => ({ b: list.reduce((t, q) => t + q.sides[k].b, 0) || 1, all: list.reduce((t, q) => t + (q.sides[k].all || 0), 0) || 1 })); const share = (q, k) => 100 * q.sides[k].b / sum[k].b;
  return list.filter((q) => Math.max(...q.sides.map((t) => t.b)) >= 6).sort((x, y) => often(y) - often(x)).map((q) => ({ name: q.name, tap: q.tap, n: q.sides.map((t) => t.b || (t.few ? 1 : 0)), share: each.map((k) => share(q, k)), usual: ticks ? each.map((k) => 100 * (q.sides[k].all || 0) / sum[k].all) : null, raw: scored ? q.sides : null, well: scored ? q.sides.map((t) => worth(t, format)) : null, apart: scored ? changes(q.sides, format, q.key) : null }));
};

/** The figures everyone knows, then and now, the field's beside them. False shots (missed, edged or mistimed) where the server sends them: not in T20s. */
export const familiar = (list, sides, format) => {
  const at = (k) => 380 - (sides.length === 2 ? 142 : 98) * (sides.length - 1 - k);
  const av = (r, w) => (w ? (r / w).toFixed(0) : '–'); const sr = (r, n) => (n ? (100 * r / n).toFixed(0) : '–'); const has = (t) => t.b >= 6; const f = (t, mine, theirs) => (has(t) ? [mine, t.er == null ? '' : ` v ${theirs}`] : ['–', '']);
  const A1 = ['Average', (t) => f(t, t.w ? av(t.r, t.w) : `${t.r}*`, av(t.er, t.ew))]; const S1 = ['Strike rate', (t) => f(t, sr(t.r, t.b), sr(t.er, t.b))]; const rows = [...(format === 'TEST' ? [A1, S1] : [S1, A1]), ['Times out', (t) => f(t, `${t.w}`, t.ew == null ? '' : t.ew < 10 ? t.ew.toFixed(1) : t.ew.toFixed(0))], ...(list.some((t) => t.miss) ? [['False shots', (t) => (t.miss ? [`${Math.round(t.miss[0])}%`, ` v ${Math.round(t.miss[1])}%`] : ['–', ''])]] : [])];
  return svg(`0 0 380 ${26 * rows.length + 26}`, `${sides.map((q, k) => text(at(k), 14, span(q), `text-anchor="end" ${INK}`, 13.9)).join('')}${rows.map(([n, show], i) => { const y = 40 + i * 26; return `<line x2="380" y1="${y - 18}" y2="${y - 18}" stroke="var(--line)"/>${text(0, y, n, '', 14.5)}${list.map((t, k) => { const [v, u] = show(t); return `<text x="${at(k)}" y="${y}" text-anchor="end" font-size="15" ${INK}>${v}<tspan font-size="13.5" font-weight="400" style="fill:var(--med)">${u}</tspan></text>`; }).join('')}`; }).join('')}`, rows.map(([n, show]) => `${n}: ${list.map((t) => show(t).join('')).join(', then ')}`).join('; '));
};
