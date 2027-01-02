import { INK, clamp, lines, num, svg, text, wheel } from './kit';
import { TYPE } from './matchupCards';
import { call } from './names';
import { total } from './periods';
import { changes, cuts, rowsPic, worth } from './rows';

/**
 * The sides as pictures: one player in two periods or three, or two players over the same years. Every row is the same thing for each: a tick for the field, a pale band for
 * what luck alone would give on that many balls, and a dot for the player. Every row with 6 balls is shown, with its balls and outs; a thin one has a wide band.
 * A side is [from, to]: years, or days, and then .label is its short name ("to May ’25", "since") and .full its whole one; for a player, .name. Colours are --s1, --sm and --s2 (see .tn-two).
 */
const f1 = (v) => v.toFixed(1); export const cap = (s) => s[0].toUpperCase() + s.slice(1);
export const month = (d) => (d.length > 4 ? `${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.slice(5, 7) - 1]} ’${d.slice(2, 4)}` : d);
export const span = (s) => s.name || s.label || (s[0] === s[1] ? s[0] : `${s[0]}–${s[1].slice(2)}`);
export const of = (s) => (s.label ? s.label : `${s.name ? 'for' : 'in'} ${span(s)}`);
export const show = (key, v) => (key === 'fs' || key === 'share' ? `${v.toFixed(0)}%` : key === 'ra' ? `${Math.round(v) > 0 ? '+' : Math.round(v) < 0 ? '−' : ''}${Math.abs(Math.round(v))}` : v.toFixed(0));
/** The colour of each of n sides, and its mark in the key. */
export const hue = (n) => (n > 2 ? ['var(--s1)', 'var(--sm)', 'var(--s2)'] : ['var(--s1)', 'var(--s2)']);
export const keysOf = (sides) => [...sides.map((s, k) => ({ name: span(s), mark: s.name ? `p${k + 1}` : !k ? 'then' : k < sides.length - 1 ? 'mid' : 'past' })), { name: 'the field', mark: 'bar' }];
export const LENGTHS = { FULL: 'Full', GOOD_LENGTH: 'Good length', SHORT_OF_A_GOOD_LENGTH: 'Back of a length', SHORT: 'Short', YORKER: 'Yorkers', FULL_TOSS: 'Full tosses' };
export const SHOTS = { PULL_HOOK: 'Pull, hook', CUT: 'Cut', DRIVE: 'Drive', FLICK_GLANCE: 'Flick, glance', SWEEP: 'Sweep', REVERSE: 'Reverse sweep', RAMP_SCOOP: 'Ramp, scoop', SLOG: 'Slog', WORK_PUSH: 'Push, dab', DEFENCE: 'Defence', LEAVE: 'Leave' };
export const shotsIn = (format) => (format === 'T20' ? SHOTS : { ...SHOTS, DEFENCE: 'Defence, push' }); // a push and a block weren't told apart before 2018
export const LINES = { OFF: 'Outside off', STUMPS: 'At the stumps', LEG: 'Down leg' }; // wide or not isn't told apart: the feed redrew that edge in 2018
export const AREAS = { 8: 'Third man', 7: 'Point', 6: 'Cover', 5: 'Long-off', 4: 'Long-on', 3: 'Midwicket', 2: 'Square leg', 1: 'Fine leg' };

/** Grounds next to each other, one a side and a third under them (hand: each side's), from the site's own full-width ones: their small print is left off and written again at a size to read. */
const PAIR = 212;
const grounds = (each, spans, hand, under, size) => svg(`0 0 380 ${each.length > 2 ? 2 * PAIR + 18 : PAIR}`, each.map((one, i) => {
  const c = [94, 286, 190][i]; const inner = one.replace(/^<svg[^>]*>|<\/svg>$/g, '').replace(/<text x="(0|380)" y="246"[^>]*>(Off|Leg)<\/text>/g, '').replace(/<path d="M2\.0 7\.0l8[^>]*\/>/g, '').replace(/<text x="17" y="16"[^>]*>[^<]*<\/text>/, '').replace(/font-size="(15|20)"/g, `font-size="${f1(14.5 / size)}"`);
  const [l, r] = hand[i] === 'LHB' ? ['Leg', 'Off'] : ['Off', 'Leg'];
  return `<g${i > 1 ? ` transform="translate(0 ${PAIR + 18})"` : ''}>${text(c, 14, span(spans[i]), `text-anchor="middle" ${INK}`, 15)}<g transform="translate(${f1(c - 190 * size)} ${f1(108 - 143 * size)}) scale(${size})">${inner}</g>${text(c - 90, 206, l, '', 13.9)}${text(c + 90, 206, r, 'text-anchor="end"', 13.9)}${under ? text(c, 206, under[i], `text-anchor="middle" ${INK}`, 13.9) : ''}</g>`;
}).join(''), each.map((one, i) => `${span(spans[i])}: ${(/aria-label="([^"]*)"/.exec(one) || [])[1]}${under ? `, ${under[i]}` : ''}`).join('; '));
/** Where the runs went in each period: [{area: runs}, …]. tap(area): what tapping it opens, if anything. */
export const areaPair = (runs, sides, hand, tap) => { const pic = grounds(runs.map((t, i) => { let a = 0; return wheel(Array.from({ length: 8 }, (_, n) => ({ size: t[8 - n] || 0, tone: 0 })), 'where the runs came', { hand: hand[i] }).replace(/fill="var\(--mid\)"/g, `fill="${hue(runs.length)[i]}"`).replace(/<polygon /g, (m) => { a += 1; const go = tap && tap(9 - a); return go ? `<polygon data-tap="${go}" role="button" tabindex="${i ? 0 : -1}" aria-label="${AREAS[9 - a]}: open" ` : m; }); }), sides, hand, null, 0.5); return tap ? pic.replace('role="img"', 'role="group"') : pic; };
/** Year by year over the field's. onYear: tapping a year starts "now" there. */
const yearly = (page, sides, of, unit, onYear) => {
  const test = unit === 'av'; const then = sides[0]; const now = sides[sides.length - 1]; const Y = Object.keys(page.years).filter((y) => y >= then[0].slice(0, 4) && y <= now[1].slice(0, 4)); const colours = hue(sides.length);
  // A year that a day cuts through belongs to no one spell.
  const colour = (y) => { const k = sides.findIndex((s, i) => (now.label ? (!i || `${y}-01-01` >= s[0]) && (i === sides.length - 1 || `${y}-12-31` <= s[1]) : y >= s[0] && y <= s[1])); return k < 0 ? 'var(--ring)' : colours[k]; };
  const at = Y.map((y) => ({ y, ...of(y) })).filter((q) => Number.isFinite(q.v) && Number.isFinite(q.u)); if (at.length < 3) return null;
  const solid = at.filter((q) => !q.thin); const use = solid.length ? solid : at; const hi = Math.max(...use.map((q) => q.v), ...at.map((q) => q.u)); const lo = test ? 0 : Math.min(...use.map((q) => q.v), ...at.map((q) => q.u)); const room = (hi - lo) * 0.14; const top = hi + room; const low = test ? 0 : lo - room;
  const step = 344 / (at.length - 1); const X = (i) => 18 + i * step; const T = 22; const F = 172; const V = (v) => F - (clamp(v, low, top) - low) / (top - low) * (F - T); const from = sides.length > 2 || now.label ? -1 : at.findIndex((q) => q.y >= now[0]); const cut = from > 0 ? X(from) - step / 2 : 0; const every = at.length > 9 ? 2 : 1;
  const line = (k) => at.map((q, i) => `${i ? 'L' : 'M'}${f1(X(i))} ${f1(V(q[k]))}`).join('');
  return {
    svg: svg('0 0 380 200', `${cut ? `<rect x="${f1(cut)}" y="6" width="${f1(380 - cut)}" height="${F - 2}" rx="6" fill="var(--s2)" opacity=".1"/>` : ''}<path d="${line('u')}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-dasharray="2 4"/><path d="${line('v')}" fill="none" stroke="var(--ring)" stroke-width="2"/>${at.map((q, i) => `<circle cx="${f1(X(i))}" cy="${f1(V(q.v))}" r="${q.thin ? 4 : 6}" fill="${q.thin ? 'var(--card)' : colour(q.y)}" stroke="var(--s2)" stroke-width="1.5"/>${q.thin && at.length > 8 ? '' : text(f1(X(i)), f1(V(q.v) + (q.v < q.u - 2 ? 21 : -11)), show(unit, q.v), `text-anchor="middle" ${INK}`, 13.9)}${(at.length - 1 - i) % every ? '' : text(f1(X(i)), 194, `’${q.y.slice(2)}`, 'text-anchor="middle"', 13.9)}`).join('')}`,
      at.map((q) => `${q.y}: ${show(unit, q.v)}, the field ${show(unit, q.u)}`).join('; ')),
    hits: { from: 0.03, to: 1, across: at.map((_, i) => `${f1(i && i < at.length - 1 ? step : 18 + step / 2)}fr`).join(' '), items: at.map((q, i) => (i ? { label: `Split at ${q.y}`, onClick: () => onYear(q.y) } : { label: q.y })) },
  };
};

const HALF = { TEST: 5, ODI: 7, T20: 7 };
/** One batter match by match: each spell's own figure as a step, over the run of a few matches either side of each, and the field's. page.form: [[day, balls, runs, outs, the field's runs and outs]]. */
const stepped = (page, sides, unit, onWhen) => {
  const last = sides.length - 1; const day = (s, k) => (s.label ? s[k] : `${s[k]}-${k ? '12-31' : '01-01'}`); const M = (page.form || []).filter((m) => m[0] >= day(sides[0], 0) && m[0] <= day(sides[last], 1)); const h = HALF[page.format]; if (M.length < 4 * h) return null;
  const over = (list) => { const t = list.reduce((a, m) => a.map((v, i) => v + m[i + 1]), [0, 0, 0, 0, 0]); return unit === 'av' ? { v: t[2] ? t[1] / t[2] : NaN, u: t[3] / t[4] } : { v: 100 * t[1] / t[0], u: 100 * t[3] / t[0] }; };
  const run = M.map((_, i) => over(M.slice(Math.max(0, i - h), i + h + 1))); const parts = sides.map((s) => { const list = M.map((m, i) => [m, i]).filter(([m]) => m[0] >= day(s, 0) && m[0] <= day(s, 1)); return list.length ? { from: list[0][1], to: list[list.length - 1][1], ...over(list.map(([m]) => m)) } : null; });
  const all = [...run, ...parts.filter(Boolean)].flatMap((q) => [q.v, q.u]).filter(Number.isFinite); const hi = Math.max(...all); const lo = unit === 'av' ? 0 : Math.min(...all); const V = (v) => 168 - (v - lo) / (hi - lo) * 140; const w = 380 / M.length; const X = (i) => (i + 0.5) * w; const C = hue(sides.length);
  const line = (k) => { let on = false; return run.map((q, i) => { if (!Number.isFinite(q[k])) { on = false; return ''; } const d = `${on ? 'L' : 'M'}${f1(X(i))} ${f1(V(q[k]))}`; on = true; return d; }).join(''); };
  let free = -99; const years = M.map((m, i) => [m[0].slice(0, 4), i]).filter(([y], i) => !i || M[i - 1][0].slice(0, 4) !== y).map(([y, i]) => { if (X(i) < free) return ''; free = X(i) + 30; return text(f1(Math.min(X(i) - w / 2, 356)), 194, `’${y.slice(2)}`, '', 13.9); }).join('');
  const step = (p, k) => (p && Number.isFinite(p.v) ? `<rect x="${f1(p.from * w)}" y="6" width="${f1((p.to - p.from + 1) * w)}" height="170" fill="${C[k]}" opacity=".13"/><line x1="${f1(p.from * w + 1)}" x2="${f1((p.to + 1) * w - 1)}" y1="${f1(V(p.v))}" y2="${f1(V(p.v))}" stroke="${C[k]}" stroke-width="5"/>${text(f1(clamp((p.from + p.to + 1) * w / 2, 16, 364)), f1(V(p.v) - 9), show(unit, p.v), `text-anchor="middle" ${INK} stroke="var(--card)" stroke-width="4" paint-order="stroke"`, 16)}` : '');
  return { svg: svg('0 0 380 200', `<path d="${line('v')}" fill="none" stroke="var(--ring)" stroke-width="1.5"/><path d="${line('u')}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-dasharray="2 4"/>${parts.map(step).join('')}${years}`, parts.map((p, k) => p && `${span(sides[k])}: ${show(unit, p.v)}, the field ${show(unit, p.u)}`).filter(Boolean).join('; ')), sample: `${M.length} matches`, tap: { label: 'Choose other periods', to: 1, at: onWhen } };
};

/** Two players year by year: a line each, and the field's. hollow: a thin year. */
const duo = (Y, then, now, of2, unit) => {
  const ys = [...new Set(Object.keys(Y).map((y) => y.slice(1)))].sort(); const P = [then, now].map((s2) => ys.map((y) => { const k = s2[0][0] + y; const q = Y[k] && of2(k); return q && Number.isFinite(q.v) ? { ...q, y } : null; })); const all = P.flat().filter(Boolean); if (ys.length < 2 || !all.length) return null;
  const hi = Math.max(...all.map((q) => Math.max(q.v, q.u))) * 1.1; const lo = unit === 'av' ? 0 : Math.min(...all.map((q) => Math.min(q.v, q.u))) * 0.95; const X = (i) => 18 + i * 344 / (ys.length - 1); const V2 = (v) => 172 - (v - lo) / (hi - lo) * 150;
  return { svg: svg('0 0 380 200', `${P.map((l, k) => `<path d="${l.map((q, i) => q && `${f1(X(i))} ${f1(V2(q.v))}`).filter(Boolean).map((d, i) => `${i ? 'L' : 'M'}${d}`).join('')}" fill="none" stroke="${hue(2)[k]}" stroke-width="2.5"/>`).join('')}${P.map((l, k) => l.map((q, i) => (q ? `<circle cx="${f1(X(i))}" cy="${f1(V2(q.v))}" r="5.5" fill="${q.thin ? 'var(--card)' : hue(2)[k]}" stroke="${hue(2)[k]}" stroke-width="2"/>${text(f1(X(i)), f1(V2(q.v) + (P[1 - k][i] && P[1 - k][i].v > q.v ? 20 : -11)), show(unit, q.v), `text-anchor="middle" ${INK}`, 13.9)}` : '')).join('')).join('')}${ys.map((y, i) => text(f1(X(i)), 194, `’${y.slice(2)}`, 'text-anchor="middle"', 13.9)).join('')}`, P.map((l, k) => `${span([then, now][k])}: ${l.filter(Boolean).map((q) => `${q.y} ${show(unit, q.v)}`).join(', ')}`).join('; ')) };
};

const ROLE = { open: 'opening', '3 or 4': 'at No. 3 or 4', '5 or lower': 'at No. 5 or lower' };
/** What was different besides the batting: his place in the order, when it changed. */
export const around = (page) => {
  const P = (page.order || []).map((m) => { const all = Object.values(m).reduce((a, n) => a + n, 0); const [k, n] = Object.entries(m).sort((a, b) => b[1] - a[1])[0] || ['', 0]; return [k, n / (all || 1)]; });
  return P.length === 2 && P[0][0] !== P[1][0] && P[0][1] >= 0.55 && P[1][1] >= 0.55 ? `Mostly ${ROLE[P[0][0]]} then, mostly ${ROLE[P[1][0]]} since` : '';
};

const eight = ([, b, r2, w, ss, er, ew, es]) => [[b, r2, w, 0, 0, 0, 0, ss], [b, er, ew, 0, 0, 0, 0, es]];
/** One batter's spells, [first, last] each: years as they are; days with the names a row and the heading have room for. */
const spells = (list, career) => list.map(([a, b], i) => {
  const s = [String(a), String(b)]; if (s[0].length < 5) return s; const end = i === list.length - 1; const near = !end && list.some(([, z], j) => j !== i && j < list.length - 1 && month(z) === month(s[1])); const till = near ? `${+s[1].slice(8)} ${month(s[1])}` : month(s[1]);
  return Object.assign(s, { label: end ? 'since' : `to ${till}`, full: end ? `since ${month(s[0])}` : `${s[0] === career?.[0] ? s[0].slice(0, 4) : month(s[0])}–${till}` });
});
/** GET /sides-page as the page draws it: each side a [first, last] year or day; two batters' years are told apart by an A or a B in front, and their sides have names. */
export const pageOf = (d) => {
  const two = d.names.length > 1 ? d.names : null; const last = (n) => n.split(' ').pop(); const brief = (n) => (call(n).length < 10 ? call(n) : last(n)); // a row has room for one word: what the other cards call him, where that is one
  const short = two && (brief(two[0]) === brief(two[1]) ? two.map((n) => `${n[0]} ${last(n)}`) : two.map(brief)); const years = {};
  d.years.forEach((list, i) => Object.entries(list).forEach(([y, rows]) => { years[`${two ? 'AB'[i] : ''}${y}`] = { cells: rows.map((q) => [q[0], '', ...eight(q)]) }; }));
  const sides = !two ? spells(d.sides, d.days) : d.sides.map((_, i) => { const Y = Object.keys(d.years[i]); return Object.assign([`${'AB'[i]}${Y[0]}`, `${'AB'[i]}${Y[Y.length - 1]}`], { name: short[i] }); });
  return { name: two ? short.join(' or ') : d.names[0], two, format: d.format, hand: d.hands, years, sides, nodes: d.nodes, more: d.more, ways: d.ways, usualWays: d.usual_ways, caught: d.caught, order: d.order, form: d.form, breaks: d.breaks || [] };
};

const PHASES = { TEST: { new: 'New ball', old: 'Old ball' }, ODI: { powerplay: 'Powerplay', middle: 'Middle overs', death: 'Death' }, T20: { powerplay: 'Powerplay', middle: 'Middle overs', death: 'Death' } };
const KINDS = [['pace', 'v pace'], ['spin', 'v spin']];
/** One side of a node (behind.js). */
const fromNode = (v) => (v?.length > 2 ? { b: v[0], r: v[1], w: v[2], ss: v[3], er: v[4], ew: v[5], es: v[7], all: v[6] } : { b: 0, few: !!v?.[0], r: 0, w: 0, er: null, all: v?.[1] || 0 });

/**
 * The page, five cards. page: pageOf the server's answer.
 * open: cards showing every row. onYear(y): start "now" at y. onWhen(): choose the periods. A card with {more: n} has n rows held back, by length and never by what they say.
 */
export const periodCards = (page, { open = {}, onYear, onWhen } = {}) => {
  const F = page.format; const test = F === 'TEST'; const Y = page.years; const { sides, nodes } = page; const now = sides[sides.length - 1]; const two = !!now.name; const cards = []; const balls = (n) => `${num(n)} balls`; const played = two ? total(Y, sides[0]).b + total(Y, now).b : Object.values(Y).reduce((t, q) => t + q.cells.reduce((a, [, , me]) => a + me[0], 0), 0);
  const keys = keysOf(sides); const luck = [...keys, { name: 'luck', mark: 'luck' }]; const add = (c) => cards.push({ sample: balls(played), keys: luck, ...c }); const word = test ? 'average' : 'strike rate'; const hint = 'tap a row to see what’s behind it';
  const many = (id, title, views, rest) => { const v = views.filter(Boolean); if (v.length) add({ id, title, ...v[0], views: v.length > 1 ? v : undefined, start: 0, ...rest }); };
  /** Every side on a cut. */
  const at = (key) => (nodes[key] || sides.map(() => [0, 0])).map(fromNode);

  const by = (pick) => (y) => { const t = total(Y, [y, y], pick); return test ? { v: t.w ? t.r / t.w : NaN, u: t.er / t.ew, thin: t.w < 8 } : { v: 100 * t.r / t.b, u: 100 * t.er / t.b, thin: t.b < 150 }; };
  const V = [[now.label ? 'By year' : 'All', by()], ...KINDS.map(([k, n]) => [n, by((q) => q === k)])].map(([name, of2]) => { const d = two ? duo(Y, sides[0], now, of2, test ? 'av' : 'sr') : yearly(page, sides, of2, test ? 'av' : 'sr', onYear); return d && { name, ...d }; }).filter(Boolean);
  const steps = two ? null : stepped(page, sides, test ? 'av' : 'sr', onWhen); if (steps) V[now.label ? 'unshift' : 'push']({ name: 'By match', ...steps, note: `${word}; thin line: ${2 * HALF[F] + 1} matches at a time` });
  if (V.length) add({ id: 'years', title: now.label ? 'Over the years' : 'Year by year', ...V[0], views: V.map((v) => ({ note: `${word}${two ? '; hollow: a thin year' : '; tap a year to split there'}`, hits: undefined, tap: undefined, ...v })), start: 0, keys: two ? keys.slice(0, 2) : keys,
    ...(two ? {} : { about: { what: 'The periods can be whole years or start on any day: tap the years in the heading. “Where it changed” is offered when the batter’s matches, set against the field’s, split into clearly better and worse spells.', method: 'Every possible day is tried, with at least 12 matches on each side. The split is offered only if the same matches in a shuffled order split that cleanly less than 1 time in 100. The day itself is a best guess, and as the days are picked for being the biggest change, the change looks a little bigger than it is.' } }) });

  // The whole of it, and its big parts, with the figure everyone knows beside the one the rest of the page uses.
  const plain = (t) => (t.b < 6 ? null : test ? (t.w ? (t.r / t.w).toFixed(0) : `${t.r}*`) : (100 * t.r / t.b).toFixed(0)); const whole = (name, key) => { const t = at(key); return { name, tap: key, n: t.map((q) => q.b), plain: t.map(plain), raw: t, well: t.map((q) => worth(q, F)), apart: changes(t, F, key) }; };
  const unit = test ? 'Runs for every 100 balls better or worse than the field, each time out counting as 30 runs, about what a wicket is worth.' : 'Runs for every 100 balls better or worse than the field. Getting out isn’t counted in it, and is said in words when it happens more or less than luck explains.';
  add({ id: 'overall', title: 'Overall', svg: rowsPic([{ rows: [whole('Every ball', ''), ...KINDS.map(([k]) => whole(`Against ${k}`, `kind=${k}`)), ...Object.entries(PHASES[F]).map(([k, n]) => whole(n, `phase=${k}`))].filter((q) => Math.max(...q.n) >= 6) }], sides, { heads: [word, 'runs per 100 balls, v the field'] }), note: hint,
    about: { what: `${unit} The field is the year’s 150 busiest batters who bat the same way round, on the same balls: the same year, kind of bowling, part of the innings${test ? ' and country' : ''}.`, method: `The pale band is where luck alone would put an ordinary batter on that many balls, 95 times in 100: wide when there are few. A dot outside it is worth a look, however few the balls.${F === 'T20' ? '' : ' Behind a row, false shots are balls missed, edged or mistimed, and the field’s are for playing the same shots.'} “${two ? 'Clearly different' : 'Changed'}” is a higher bar: the two sides are nearly three times as far apart as luck makes them, about once in 100 by chance or rarer, with at least ${test ? '25 outs' : '400 balls'} on both. ` } });

  const fold = (groups, id) => { const most = groups.length > 1 ? 5 : 9; const more = open[id] ? 0 : groups.reduce((t, g) => t + Math.max(0, g.rows.length - most), 0); return { groups: open[id] || more < 2 ? groups : groups.map((g) => ({ ...g, rows: g.rows.slice(0, most) })), more: more < 2 ? 0 : more }; };
  const view = (name, groups, heads, note) => { const g = groups.filter((q) => q.rows.length); if (!g.length) return null; const c = fold(g, 'faced'); return { name, svg: rowsPic(c.groups, sides, { heads }), more: c.more, note }; }; const heads = ['how often', 'runs per 100 balls, v the field'];
  const types = Object.keys(TYPE).filter((k) => k !== 'pace' && k !== 'spin').map((k) => ({ name: cap(TYPE[k]), key: `type=${k}`, tap: `type=${k}`, sides: at(`type=${k}`) }));
  const split = (dim, words) => KINDS.map(([k, n]) => ({ title: n, rows: cuts(Object.keys(words).map((c) => { const key = [`kind=${k}`, `${dim}=${c}`].sort().join('|'); return { name: words[c], key, tap: `kind=${k}|${dim}=${c}`, sides: at(key) }; }), F) }));
  const extra = (list) => list.map(([t, l, c, ...got]) => { const key = [`type=${t}`, `length=${l}`, `line=${c}`].sort().join('|'); const two2 = at(key); return { name: `${cap(TYPE[t])}, ${LENGTHS[l].toLowerCase()}, ${LINES[c].toLowerCase()}`, tap: `type=${t}|length=${l}|line=${c}`, n: got.map((q) => q[0]), share: got.map(([b, usual]) => (b >= 6 ? b / (usual || 1) : 0)), usual: got.map(() => 1), raw: two2, well: two2.map((q) => worth(q, F)) }; });
  const { more } = page; const note = hint;
  many('faced', 'Balls faced', [view('Type', [{ rows: cuts(types, F, { ticks: false }) }], heads, note), view('Length', split('length', LENGTHS), heads, note), view('Line', split('line', LINES), heads, note), view('Shot', split('shot', shotsIn(F)), heads, note),
    more && view('Given more', two ? sides.map((s, k) => ({ title: span(s), rows: extra(more[k]) })) : [{ rows: extra(more[more.length - 1]) }], ['v others', heads[1]], `balls given more often than other batters get from the same type of bowler${two ? '' : ` ${of(now)}`}`)],
  { about: { what: `The bar is how often, out of all the balls of that kind; its tick is how often the field gets it or plays it, from the same types of bowler in the same year${test ? ' and country' : ''}. The dot is how well: ${unit.charAt(0).toLowerCase()}${unit.slice(1)}`, method: 'A figure needs 30 balls (100 in Tests); a thinner row still has its dot and a wide band. “Given more” shows what happens, not what a captain meant: getting more of a ball and doing badly on it has been no better a sign of trouble ahead than doing badly alone.' } });

  // The ground: where the runs come, and where the catches go.
  const where = { what: 'Nobody records where the fielders stood, so this shows where the ball went, not why. A captain who moves a fielder changes it as much as the batter does.' };
  const areas = (k, name) => { const key = (z) => [k && `kind=${k}`, `zone=${z}`].filter(Boolean).join('|'); const T = sides.map((_, i2) => Object.fromEntries(Object.keys(AREAS).map((z) => [z, at(key(z))[i2].r]))); if (T.some((t) => Object.values(t).reduce((a, n) => a + n, 0) < 30)) return null; return { name, svg: areaPair(T, sides, page.hand, key), note: 'share of runs; tap an area' }; };
  many('areas', 'Scoring areas', [areas('', 'All'), ...KINDS.map(([k, n]) => areas(k, n))], { about: where, keys: undefined });
  const catches = (k, name) => { const C = page.caught.map((list) => list.filter((q) => !k || q[0] === k).map(([, x, y]) => [x, y])); if (!C.every((c) => c.length)) return null; return { name, sample: `${C.reduce((t, c) => t + c.length, 0)} catches`, svg: grounds(C.map((c) => lines([], c, 'where the catches were taken')), sides, page.hand, C.map((c) => `${c.length} caught`), 0.7), note: 'from above, batter facing down' }; };
  const all2 = (q) => q.n.reduce((a, n) => a + n, 0); const sum = (o) => Object.values(o).reduce((a, n) => a + n, 0) || 1; const ways = ['Caught', 'Bowled', 'LBW', 'Run out', 'Stumped'].map((k) => ({ name: k, n: page.ways.map((o) => o[k] || 0), share: page.ways.map((o) => 100 * (o[k] || 0) / sum(o)), usual: page.usualWays.map((o) => 100 * (o[k] || 0) / sum(o)) })).filter((q) => all2(q)).sort((x, y) => all2(y) - all2(x));
  many('out', 'How out', [ways.length > 1 && { name: 'Ways', keys, svg: rowsPic([{ rows: ways }], sides, { unit: 'outs' }), sample: `${num(ways.reduce((t, q) => t + all2(q), 0))} outs`, note: 'share of outs' }, catches('', 'Catches'), catches('pace', 'off pace'), catches('spin', 'off spin')], { about: where, keys: undefined });
  return cards;
};
