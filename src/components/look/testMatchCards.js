import { matchupHref } from '../../utils/matchupLinks';
import { INK, LENGTHS, LINES, bars, clamp, esc, figures, num, ordinal, pitch, sign, svg, text, tint, wheel } from './kit';
import { call } from './names';

/** A Test's pictures, from GET /matches/{id}/page. Same card shape as the other pages'. Blue and red are only ever bat and ball;
    anything else is in plain ink. `go` marks a row that opens something. */
const f1 = (v) => v.toFixed(1);
export const HALO = 'style="fill:var(--ink);paint-order:stroke;stroke:var(--card);stroke-width:5px"';
export const cross = (x, y, r = 4, c = 'ink', w = 2) => `<path d="M${f1(x - r)} ${f1(y - r)}l${2 * r} ${2 * r}m0 ${-2 * r}l${-2 * r} ${2 * r}" stroke="var(--card)" stroke-width="${w + 2.4}"/><path d="M${f1(x - r)} ${f1(y - r)}l${2 * r} ${2 * r}m0 ${-2 * r}l${-2 * r} ${2 * r}" stroke="var(--${c})" stroke-width="${w}" stroke-linecap="round"/>`;
export const go = (y) => `<path class="hs-go" d="M370 ${y - 5}l5 5l-5 5" fill="none" stroke="var(--med)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;
const SHORT = { 'New Zealand': 'NZ', Australia: 'Aus', India: 'Ind', England: 'Eng', Pakistan: 'Pak', 'South Africa': 'SA', 'Sri Lanka': 'SL', 'West Indies': 'WI', Bangladesh: 'Ban', Afghanistan: 'Afg', Zimbabwe: 'Zim', Ireland: 'Ire' };
export const ab = (t) => SHORT[t] || t;
export const total = (i) => `${i.runs}${i.wickets >= 10 ? '' : `/${i.wickets}`}${i.declared ? 'd' : ''}`;
const PART = { day: ['Morning', 'Afternoon', 'Evening'], night: ['1st session', '2nd session', '3rd session'] };
export const when = (s, night) => `Day ${s.day}, ${((night ? PART.night : PART.day)[s.s - 1] || `session ${s.s}`).toLowerCase()}`;
let doubles = {}; // two of a name in the match being drawn: each with an initial, or by first name where the initials clash too
const short = (n) => { const w = call((n || '').replace(/\s*\(.*\)$/, '')); return w === 'Deep' || w === 'Sundar' ? n.split(' ').slice(0, w === 'Deep' ? 2 : 1).join(' ') : w; };
export const last = (n) => doubles[n] || short(n);
/** A name in full where it fits, and otherwise its initial and surname. */
export const fullName = (n, room = 18) => { const w = (n || '').replace(/\s*\(.*\)$/, ''); return w.length <= room ? w : `${w[0]} ${w.split(' ').slice(1).join(' ')}`.length <= room ? `${w[0]} ${w.split(' ').slice(1).join(' ')}` : last(n); };
/** Call before drawing a match: whose short names clash. */
export const names = (d) => { const by = {}; d.innings.forEach((i) => [...i.batting, ...i.bowling].forEach((p) => { (by[short(p.n)] ||= new Set()).add(p.n); })); doubles = {}; Object.entries(by).forEach(([w, who]) => { if (who.size > 1) { const same = new Set([...who].map((n) => n[0])).size < who.size; who.forEach((n) => { doubles[n] = n.startsWith(w) ? n : same ? n.split(' ')[0] : `${n[0]} ${w}`; }); } }); };
const score = (p) => `${p.r}/${p.w}`;
const overs = (b) => Math.max(1, Math.round(b / 6));
const labelOf = (d, k) => { const same = d.innings.filter((i) => i.team === d.innings[k].team); return `${ab(d.innings[k].team)}${same.length > 1 ? (same[0] === d.innings[k] ? ' 1st' : ' 2nd') : ''}`; };
/** "c Carey b Starc", as a scorecard has it. */
export const dismissal = (o, over = true) => { if (!o) return over ? 'not out' : 'batting'; const b = o.bowler ? ` b ${last(o.bowler)}` : ''; const h = o.helper ? last(o.helper) : '';
  return { c: h ? `c ${h}${b}` : `caught${b}`, st: `st ${h}${b}`, 'c&b': `c & b ${last(o.bowler)}`, b: b.trim(), lbw: `lbw${b}`, 'hit wicket': `hit wicket${b}`, 'run out': `run out${h ? ` (${h})` : ''}` }[o.kind]?.replace('  ', ' ') || o.kind; };

/** The match as one line: how far ahead `side` were after every over, a cross for each wicket, the days under it. */
const leadLine = (d) => {
  const P = d.lead; const N = d.balls; const V = P.map((q) => q[1]); const hi = Math.max(...V, 20); const lo = Math.min(...V, 0); const T = 34; const H = 172; const X = (b) => 6 + b / N * 368; const Y = (v) => T + (hi - v) / (hi - lo || 1) * H; const z = Y(0); const other = d.innings.find((i) => i.team !== d.side)?.team;
  const pts = P.map(([b, v], i) => `${i ? 'L' : 'M'}${f1(X(b))} ${f1(Y(v))}`).join(''); const days = []; d.sessions.forEach((s) => { const q = days[days.length - 1]; if (q?.d === s.day) q.b = s.a + s.b; else days.push({ d: s.day, a: s.a, b: s.a + s.b }); });
  let from = 0; let end = -99; let low = false; const names = d.innings.map((i, k) => { const words = `${ab(i.team)} ${total(i)}`; const w = words.length * 6.9; const x = clamp((X(from) + X(d.turns[k][0])) / 2, w / 2, 380 - w / 2); from = d.turns[k][0]; low = x - w / 2 < end + 5 ? !low : false; end = Math.max(end, x + w / 2); return text(f1(x), T + H + (low ? 47 : 32), words, `text-anchor="middle" ${INK}`, 13.9); }).join('');
  const two = names.includes(`y="${T + H + 47}"`); const base = T + H + (two ? 66 : 52);
  const marks = d.turns.slice(0, d.over ? -1 : undefined).map(([b, v]) => text(f1(clamp(X(b), 20, 360)), f1(clamp(Math.abs(v) < (hi - lo) * 0.1 ? (v >= 0 ? z + 16 : z - 11) : v >= 0 ? Y(v) - 10 : Y(v) + 19, 13, T + H + 17)), v ? (other ? sign(v) : v) : 'level', `text-anchor="middle" font-weight="600" ${HALO}`, 14)).join('');
  // Whose lead it is, in the shade where there is room for the words.
  const zone = (t, up) => { const q = t && P.reduce((m, p) => ((up ? p[1] - m[1] : m[1] - p[1]) > 0 ? p : m)); return q && (up ? q[1] : -q[1]) > (hi - lo) * 0.3 ? text(f1(clamp(X(q[0]), 40, 340)), f1(up ? z - 8 : z + 17), `${ab(t)} ahead`, 'text-anchor="middle" style="fill:var(--med)"', 13.9) : ''; };
  return svg(`0 0 380 ${base + 6}`, `${days.slice(1).map((q) => `<line x1="${f1(X(q.a))}" x2="${f1(X(q.a))}" y1="16" y2="${base + 4}" stroke="var(--ring)" stroke-dasharray="2 5"/>`).join('')}<path d="${pts}L${f1(X(N))} ${f1(z)}L6 ${f1(z)}Z" fill="var(--ink)" opacity=".1"/><line x1="6" x2="374" y1="${f1(z)}" y2="${f1(z)}" stroke="var(--ring)"/>${other ? zone(d.side, true) + zone(other, false) : ''}<path d="${pts}" fill="none" stroke="var(--ink)" stroke-width="2.5" stroke-linejoin="round"/>${d.drops.map(([b, v]) => cross(X(b), Y(v), 3)).join('')}${marks}${names}${days.map((q) => (X(q.b) - X(q.a) < 34 ? '' : text(f1((X(q.a) + X(q.b)) / 2), base, `Day ${q.d}`, 'text-anchor="middle"', 13.9))).join('')}`,
    `${d.side} ahead by ${V[V.length - 1]} at the end; ${d.innings.map((i) => `${i.team} ${total(i)}`).join(', ')}`);
};

/** Every session, in the halves of the sides that batted: blue where the batters were on top, red the bowlers, grey neither. */
const CLOSE = 15; const GH = 56;
const grid = (d) => {
  const days = [...new Set(d.sessions.map((s) => s.day))]; const most = Math.max(...d.sessions.map((s) => s.s), 3); const w = 326 / most; const live = d.over ? null : d.sessions[d.sessions.length - 1]; const names = d.night ? ['1st', '2nd', '3rd'] : PART.day;
  return svg(`0 0 380 ${days.length * GH + 20}`, `${names.slice(0, most).map((n, i) => text(f1(54 + i * w + w / 2), 13, n, 'text-anchor="middle"', 13.9)).join('')}${days.map((day, r) => text(0, 20 + r * GH + 32, `Day ${day}`, INK, 14.5) + Array.from({ length: most }, (_, i) => {
    const s = d.sessions.find((q) => q.day === day && q.s === i + 1); const x = 54 + i * w; const y = 20 + r * GH; const W = w - 4; const h = GH - 5; if (!s) return `<rect x="${f1(x)}" y="${y}" width="${f1(W)}" height="${h}" rx="5" fill="none" stroke="var(--line)" stroke-dasharray="3 4"/>`;
    const n = s.parts.length; const each = (W - (n - 1) * 2) / n;
    return s.parts.map((p, k) => { const px = x + k * (each + 2); const tone = Math.abs(p.worth) < CLOSE ? 0 : clamp(p.worth / 90, -1, 1); return `<rect x="${f1(px)}" y="${y}" width="${f1(each)}" height="${h}" rx="5" fill="${s === live ? 'none' : tint(tone)}"${s === live ? ' stroke="var(--ink)" stroke-width="1.4"' : ''}/>${text(f1(px + each / 2), y + 25, score(p), `text-anchor="middle" ${INK}`, n > 1 ? 13.5 : 18)}${text(f1(px + each / 2), y + 41, s === live && k === n - 1 ? 'so far' : ab(p.team), 'text-anchor="middle" style="fill:var(--ink)"', 13.9)}`; }).join('') + `<path class="hs-go" d="M${f1(x + W - 9)} ${y + 6}l3.5 3.5l-3.5 3.5" fill="none" stroke="var(--ink)" stroke-width="1.6" opacity=".6"/>`;
  }).join('')).join('')}`, d.sessions.map((s) => `${when(s, d.night)}: ${s.parts.map((p) => `${p.team} ${p.r} for ${p.w}`).join(', ')}`).join('; '));
};

/** Every ball of a session: height by its runs, a cross and a name for each wicket. */
const strip = (s) => {
  const n = s.balls.length; const st = 380 / n; const B = 118; let k = 0; const ends = [-99, -99, -99, -99]; let out = '';
  const marks = [...s.balls].map((c, i) => {
    const x = i * st; if (c === 'w') { const name = last(s.out[k]); k += 1; const w = name.length * 7.2 + 6; const a = clamp(x + st / 2 - w / 2, 0, 380 - w); let row = ends.findIndex((l) => l < a); if (row < 0) row = ends.indexOf(Math.min(...ends)); ends[row] = a + w; const y = 14 + row * 16; out += `<line x1="${f1(x + st / 2)}" x2="${f1(x + st / 2)}" y1="${y + 5}" y2="${B - 16}" stroke="var(--lo)" stroke-width=".8"/>${text(f1(a + w / 2), y, name, `text-anchor="middle" font-weight="600" ${HALO}`, 13.9)}${cross(x + st / 2, B - 9, 4.5)}`; return ''; }
    const r = Number(c) || 0; const h = r ? { 1: 9, 2: 15, 3: 19, 4: 28, 5: 32 }[r] || 40 : 3; return `<rect x="${f1(x)}" width="${f1(Math.max(1, st * 0.78))}" y="${B - h}" height="${h}" fill="var(--${r ? `r${r >= 6 ? 6 : r >= 4 ? 4 : r >= 2 ? 2 : 1}` : 'lo'})" opacity="${r ? 1 : 0.5}"/>`;
  }).join('');
  return `<line x1="0" x2="380" y1="${B}" y2="${B}" stroke="var(--line)"/>${marks}${out}`;
};
export const sessionCard = (d, s) => {
  const [n, r, b, out] = s.bat; const w = s.bowl; const best = [[`${r}${out ? '' : '*'}`, `${last(n)} (${b})`], ...(w ? [[`${w[1]}/${w[2]}`, last(w[0])]] : [])]; const sides = s.parts.map((p) => [score(p), `${ab(p.team)}, ${overs(p.b)} ${overs(p.b) === 1 ? 'over' : 'overs'}`]);
  const figs = figures(s.parts.length > 1 ? sides : [...sides, ...best], s.parts.length > 1 ? best : [], '').replace(/^<svg[^>]*>|<\/svg>$/g, ''); const t = when(s, d.night); const big = [...s.parts].sort((p, q) => Math.abs(q.worth) - Math.abs(p.worth))[0];
  return { id: 'session', title: t, claim: `${t}: ${big.team} ${score(big)}`, svg: svg(`0 0 380 ${s.parts.length > 1 ? 264 : 200}`, `${strip(s)}<g transform="translate(0 126)">${figs}</g>`, `${t}: ${s.parts.map((p) => `${p.team} ${p.r} for ${p.w}`).join(', ')}; out: ${s.out.join(', ') || 'nobody'}`),
    note: `${d.side} from ${s.from >= 0 ? `${s.from} ahead` : `${-s.from} behind`} to ${s.to >= 0 ? `${s.to} ahead` : `${-s.to} behind`}`, sample: `${num(s.b)} balls` };
};

/** Runs above par, bat and ball together: one plain bar a player, whose side under the name. */
const parRows = (rows) => {
  const M = Math.max(...rows.map((r) => Math.abs(r.all)), 1); const c = 248; const k = Math.min(74, 380 - c - 46) / M; const H = 50;
  return svg(`0 0 380 ${rows.length * H}`, `<line x1="${c}" x2="${c}" y1="0" y2="${rows.length * H}" stroke="var(--ring)" stroke-width="1.5"/>${rows.map((r, i) => {
    const y = i * H; const w = Math.abs(r.all) * k; const up = r.all >= 0;
    return text(0, y + 21, r.n.length > 15 ? last(r.n) : r.n, INK, 14.5) + text(0, y + 38, `${ab(r.team)}: ${[r.scores.join(' & '), r.figs.join(' & ')].filter(Boolean).join(', ')}`, '', 13.9) + `<rect x="${f1(up ? c : c - w)}" y="${y + 17}" width="${f1(Math.max(2, w))}" height="15" rx="3" fill="var(--${up ? 'ink' : 'lo'})" opacity="${up ? 0.8 : 0.6}"/>${text(f1(c + (up ? w + 6 : -w - 6)), y + 30, sign(r.all), `text-anchor="${up ? 'start' : 'end'}" ${INK}`, 14.5)}`;
  }).join('')}`, rows.map((r) => `${r.n} ${sign(r.all)}`).join(', '));
};

/** An innings as its batters: a bar for each over they scored in, a cross where they fell. */
export const RH = 54; const L = 146;
/** A long dismissal goes on a second line, the bowler's half; it is never cut. */
const outOf = (p, over) => (!p.out && p.hurt ? 'retired hurt' : dismissal(p.out, over));
const twoLines = (how) => { const at = how.length > 19 ? how.lastIndexOf(' b ') : -1; return at > 0 ? [how.slice(0, at), how.slice(at + 1)] : [how]; };
export const batRows = (i, over, { R = 282, rate, unit = 1 } = {}) => {
  const X = (o) => L + o / i.last * (R - L); const w = Math.max(1.1, (R - L) / i.last * 0.8); const every = i.last > 80 ? 40 : i.last > 40 ? 20 : i.last > 20 ? 10 : 5; const ticks = Array.from({ length: Math.floor((i.last - 1) / every) }, (_, k) => (k + 1) * every);
  return svg(`0 0 380 ${i.batting.length * RH + 18}`, `${ticks.map((o) => `<line x1="${f1(X(o))}" x2="${f1(X(o))}" y1="0" y2="${i.batting.length * RH}" stroke="var(--line)" stroke-dasharray="2 4"/>${text(f1(X(o)), i.batting.length * RH + 14, o * unit, 'text-anchor="middle"', 13.9)}`).join('')}${i.batting.map((p, k) => {
    const y = k * RH; const b = y + 38; const out = p.ov.find((o) => o[2]); const from = p.ov[0]?.[0] ?? 0; const to = p.ov[p.ov.length - 1]?.[0] ?? from; const how = outOf(p, over); const hits = [rate && p.b > 0 && `SR ${Math.round(100 * p.r / p.b)}`, p.f && `${p.f}×4`, p.s && `${p.s}×6`].filter(Boolean).join(' ');
    return text(0, y + 22, fullName(p.n), INK, 15) + twoLines(how).map((t, j) => text(0, y + 37 + j * 13, t, '', 13.9)).join('') + `<line x1="${f1(X(from))}" x2="${f1(X(to) + w)}" y1="${b}" y2="${b}" stroke="var(--ring)" stroke-width="1.5"/>${p.ov.map(([o, r]) => (r ? `<rect x="${f1(X(o))}" width="${f1(w)}" y="${f1(b - Math.min(24, 1.8 * r + 2))}" height="${f1(Math.min(24, 1.8 * r + 2))}" fill="var(--a)"/>` : '')).join('')}${out ? cross(X(out[0]) + w / 2, y + 10, 3.4, 'ink', 1.7) : ''}${text(328, y + 25, `${p.r}${p.out ? '' : '*'}`, `text-anchor="end" ${INK}`, 19)}${text(362, y + 25, p.b, 'text-anchor="end"', 13.9)}${hits ? text(362, y + 42, hits, 'text-anchor="end"', 13.9) : ''}${go(y + 27)}`;
  }).join('')}`, i.batting.map((p) => `${p.n} ${outOf(p, over)} ${p.r} off ${p.b}`).join('; '));
};
/** The bowlers' figures as a scorecard has them, over a strip of their overs: the lighter the over, the more it cost. */
export const BH = 76;
export const bowlRows = (i, { hundred } = {}) => {
  const X = (o) => o / i.last * 352; const w = Math.max(1.6, 352 / i.last * 0.9); const H = BH;
  return svg(`0 0 380 ${i.bowling.length * H}`, i.bowling.map((q, k) => {
    const y = k * H; const more = [q.b ? (hundred ? `${(q.r / q.b * 5).toFixed(1)} per five` : `${(q.r / q.b * 6).toFixed(1)} an over`) : '', q.dots != null && `${q.dots} ${q.dots === 1 ? 'dot' : 'dots'}`, q.nb && `${q.nb} nb`, q.wd && `${q.wd} w`].filter(Boolean).join(', ');
    return text(0, y + 21, fullName(q.n, 26), INK, 15) + text(0, y + 37, more, '', 13.9) + text(362, y + 22, hundred ? `${q.w}/${q.r} (${q.b})` : `${q.o}-${q.m}-${q.r}-${q.w}`, `text-anchor="end" ${INK}`, 17) + `<line x1="0" x2="352" y1="${y + 65}" y2="${y + 65}" stroke="var(--line)"/>` + q.ov.map(([o, r, wk]) => `<rect x="${f1(X(o))}" width="${f1(w)}" y="${y + 54}" height="11" fill="color-mix(in oklab,var(--ink) ${Math.min(85, 14 + r * 9)}%,var(--mid))"/>${wk ? cross(X(o) + w / 2, y + 48, 3, 'ink', 1.7) : ''}`).join('') + go(y + 30);
  }).join(''), i.bowling.map((q) => `${q.n} ${q.o}-${q.m}-${q.r}-${q.w}`).join('; '));
};
export const underneath = (i) => { const e = i.extras; const parts = [['b', e.b], ['lb', e.lb], ['w', e.w], ['nb', e.nb], ['pen', e.pen]].filter((q) => q[1]).map(([k, v]) => `${k} ${v}`).join(', ');
  return `Extras ${e.all}${parts ? ` (${parts})` : ''}. ${i.falls.length ? `Fell: ${i.falls.map(([r, k, n]) => `${k}-${r} ${last(n)}`).join(', ')}.` : ''}`; };

/** innings: which one the scorecards open on; the last, for a match still being played. */
export const testMatchCards = (d, { onSession = () => {}, onPlayer = () => {}, innings } = {}) => {
  names(d); const cards = []; const where = d.venue.split(',')[0]; const sample = `${num(d.balls)} balls, ${where}`; const add = (c) => { if (c.svg) cards.push({ sample, claim: c.title, ...c }); }; const V = d.lead.map((q) => q[1]); const end = V[V.length - 1];
  const S = d.sessions; const hitAt = (s) => ({ label: `${when(s, d.night)}: ${s.parts.map((p) => `${p.team} ${p.r} for ${p.w}`).join(', ')}`, onClick: () => onSession(s) }); const top = Math.max(...V); const low = Math.min(...V);
  add({ id: 'lead', what: d.result || undefined, title: d.winner ? `How ${d.side} won it` : d.innings.length === 1 ? `${d.side}’s innings` : `${d.side}’s lead`, claim: d.result || (d.innings.length === 1 ? `${d.side} ${total(d.innings[0])}` : '') || `${d.side} ${end >= 0 ? `${end} ahead` : `${-end} behind`}`, svg: leadLine(d), note: 'crosses: wickets', hits: S.length ? { from: 0, to: 1, across: S.map((s) => `${s.b}fr`).join(' '), items: S.map(hitAt) } : null,
    about: { what: `The two sides’ runs, added up as they came. ${low < 0 ? `${d.side} were as many as ${-low} behind. ` : ''}${top > Math.max(0, end) ? `The most they led by was ${top}. ` : ''}Touch a session to open it.` } });
  if (S.length) {
    const days = [...new Set(S.map((s) => s.day))]; const most = Math.max(...S.map((s) => s.s), 3); const big = S.flatMap((s) => s.parts.map((p) => ({ s, p }))).sort((x, y) => Math.abs(y.p.worth) - Math.abs(x.p.worth))[0];
    const items = days.flatMap((day) => Array.from({ length: most }, (_, i) => { const s = S.find((q) => q.day === day && q.s === i + 1); return s ? hitAt(s) : { label: `no play, day ${day}` }; }));
    add({ id: 'sessions', title: 'Session by session', claim: `${when(big.s, d.night)}: ${big.p.team} ${score(big.p)}`, svg: grid(d), keys: [{ name: 'batters on top', mark: 'good' }, { name: 'bowlers on top', mark: 'bad' }], note: 'touch one for every ball', hits: { from: 20 / (days.length * GH + 20), to: 1, across: `repeat(${most},1fr)`, left: 14, items },
      about: { what: `Runs, less what those wickets usually cost: about ${d.prices[0]} for a No. 4 ${d.settled ? 'here' : 'in Tests'}, ${d.prices[1]} for a No. 11. Grey: within ${CLOSE} either way.` } });
  }
  if (d.par.length) {
    const W = d.par.filter((r) => Math.abs(r.all) >= 10); const rows = [...W.slice(0, 7), ...(W.length > 9 ? W.slice(-2) : [])];
    add({ id: 'par', title: `Runs above par${d.over ? '' : ', so far'}`, claim: `${d.par[0].n}: ${sign(d.par[0].all)} runs above par${d.over ? '' : ' so far'}`, svg: parRows(rows), note: 'bat and ball together', hits: { from: 0, to: 1, items: rows.map((r) => ({ label: r.n, onClick: () => onPlayer(r.n) })) },
      about: { what: `A batter’s runs, less the price of each time out; a bowler’s wickets at their prices, less the runs they gave away. A wicket’s price depends on who was out: about ${d.prices[0]} for a No. 4 here, ${d.prices[1]} for a No. 11. It doesn’t count time, so a match-saving innings can look small. The seven best and the two worst.` } });
  }
  const inns = (draw, list, h, extra) => d.innings.map((i, k) => ({ name: labelOf(d, k), svg: draw(i, d.over), hits: { from: 0, to: i[list].length * h / (i[list].length * h + extra), items: i[list].map((p) => ({ label: p.n, onClick: () => onPlayer(p.n) })) }, sample: `${total(i)} in ${i.overs} overs` })); const at = innings && innings <= d.innings.length ? innings - 1 : d.over ? 0 : d.innings.length - 1;
  const B = inns(batRows, 'batting', RH, 18).map((v, k) => ({ ...v, claim: `${d.innings[k].team} ${total(d.innings[k])}${d.innings[k].follow_on ? ', following on' : ''}`, extra: underneath(d.innings[k]) })); add({ id: 'batting', title: 'The batting', ...B[at], views: B, start: at, note: 'bars: runs an over; crosses: out' });
  const Q = inns(bowlRows, 'bowling', BH, 0).map((v, k) => ({ ...v, name: `v ${v.name}`, claim: `${d.innings[k].against} with the ball` })); add({ id: 'bowling', title: 'The bowling', ...Q[at], views: Q, start: at, note: 'overs-maidens-runs-wickets; brighter: more runs' });
  add({ id: 'stands', title: 'The partnerships', claim: `${d.stands[0].who.map((w) => last(w[0])).join(' and ')} added ${d.stands[0].r}`, svg: bars(d.stands.slice(0, 6).map((s) => ({ n: s.who.map((w) => last(w[0])).join(' & '), sub: `${ab(d.innings[s.inns - 1].team)}, ${ordinal(s.wkt)} wicket, ${num(s.b)} balls`, v: s.r, c: 'a' })), { format: (v) => v, label: 'Partnerships' }), note: 'runs added together' });
  const duels = d.duels.filter((q) => q[4] > 0 && (q[4] > 1 || (q[2] >= 12 && q[5] <= 7))).slice(0, 6); const H = 52;
  if (duels.length) add({ id: 'duels', title: 'Who got whom?', claim: duels[0][4] > 1 ? `${last(duels[0][1])} got ${last(duels[0][0])} ${duels[0][4] === 2 ? 'twice' : `${duels[0][4]} times`}` : 'Who got whom?', svg: svg(`0 0 380 ${duels.length * H}`, duels.map(([b, w, n, r, o], i) => { const y = i * H; return text(0, y + 22, `${last(w)} to ${last(b)}`, INK, 14.5) + text(0, y + 39, `${r} off ${n}`, '', 13.9) + Array.from({ length: o }, (_, k) => cross(350 - k * 20, y + 26, 5.5, 'ink', 2.6)).join('') + go(y + 26); }).join(''), duels.map((q) => `${q[1]} got ${q[0]} ${q[4]}`).join(', ')), note: 'crosses: times out in this match', hits: { from: 0, to: 1, items: duels.map((q) => ({ label: `${q[0]} v ${q[1]}: all their meetings`, to: matchupHref({ format: 'TEST', bat: q[0], bowl: q[1] }) })) } });
  return cards;
};

const AGE = { new: 'New ball, its first 20 overs', old: 'Old ball' }; const KIND = { pace: 'Pace', spin: 'Spin', RHB: 'Right-handers', LHB: 'Left-handers' };
/** One player's match, opened from any row: against each opponent, then the splits, where the runs went and where it pitched. */
export const playerCards = (d, name, { role, onRole, fmt = 'TEST', age = AGE, against = (P) => `${sign(P.all)} against par` } = {}) => {
  names(d);
  const w = d.innings.flatMap((i) => [...i.batting.filter((p) => p.n === name).map((p) => `${p.r}${p.out ? '' : '*'} (${p.b})`), ...i.bowling.filter((q) => q.n === name).map((q) => `${q.w}/${q.r}`)]); if (!w.length) return null; const P = d.par.find((r) => r.n === name); const sp = d.splits[name] || {}; const where = d.venue.split(',')[0]; const first = P && P.bowl > P.bat ? 'bowl' : 'bat'; const roles = [first, first === 'bat' ? 'bowl' : 'bat'].filter((k) => sp[k]);
  const rows = (list, who) => { const most = Math.max(...list.map((q) => q[2]), 1); const H = 48; return svg(`0 0 380 ${list.length * H}`, list.map((q, i) => { const y = i * H; return text(0, y + 29, last(q[who]), INK, 14.5) + `<rect x="138" y="${y + 18}" width="${f1(Math.max(2, q[2] / most * 116))}" height="13" rx="3" fill="var(--mid)"/><rect x="138" y="${y + 18}" width="${f1(Math.min(q[3], q[2]) / most * 116)}" height="13" rx="3" fill="var(--a)"/>${text(326, y + 29, `${q[3]} off ${q[2]}`, 'text-anchor="end"', 13.9)}${q[4] ? cross(341, y + 24, 4.5, 'ink', 2.4) : ''}${q[4] > 1 ? text(350, y + 29, `×${q[4]}`, INK, 13.9) : ''}${go(y + 24)}`; }).join(''), list.map((q) => `${q[who]} ${q[3]} off ${q[2]}`).join(', ')); };
  const table = (o, words) => { const list = Object.keys(words); const H = 34; return !list.some((k) => o[k]) ? null : { list, svg: (y0) => list.map((k, i) => { const [b, r, x] = o[k] || [0, 0, 0]; const y = y0 + i * H; return text(0, y + 21, words[k], '', 14) + text(300, y + 21, b ? `${r} off ${b}` : 'none', `text-anchor="end" ${INK}`, 14.5) + (x ? text(372, y + 21, `${x} out`, `text-anchor="end" ${INK}`, 14) : ''); }).join('') }; };
  const views = (id, title, draw, note) => { const v = roles.map((k) => { const s = draw(k); return s && { name: k === 'bat' ? 'Batting' : 'Bowling', svg: s, note: typeof note === 'function' ? note(k) : note, hits: null }; }).filter(Boolean); return v.length ? { only: v.length === 1 && v[0].name, id, title, claim: `${name}: ${title.toLowerCase()}`, ...v[0], views: v.length > 1 ? v : undefined, start: 0, sample: where } : null; };
  const faced = (k) => d.duels.filter((q) => q[k === 'bat' ? 0 : 1] === name).sort((p, q) => (k === 'bat' ? q[2] - p[2] : q[4] - p[4] || q[2] - p[2])).slice(0, 11);
  const v = views('player', name, (k) => { const list = faced(k); return list.length ? rows(list, k === 'bat' ? 1 : 0) : ''; }, 'runs off balls; cross: out');
  const hit = (k) => { const list = faced(k); return { from: 0, to: 1, items: list.map((q) => ({ label: `${q[0]} v ${q[1]}`, to: matchupHref({ format: fmt, bat: q[0], bowl: q[1] }) })) }; };
  if (v) { const names = roles.filter((k) => faced(k).length); v.hits = hit(names[0]); if (v.views) v.views = v.views.map((x, i) => ({ ...x, hits: hit(names[i]) })); v.claim = `${name}: ${w.join(', ')}`; v.extra = `${w.join(', ')}${P ? `. ${against(P)}` : ''}`; if (v.views) { v.start = Math.max(0, v.views.findIndex((x) => x.name === role)); v.onView = (i) => onRole?.(v.views[i].name); } }
  /* One switch, on the first card, turns the whole sheet. */
  const shown = v?.views ? v.views[v.start].name : null; const turned = (c) => { if (!c?.views) return c && shown && c.only !== shown ? null : c; const x = c.views.find((q) => q.name === (shown || c.views[0].name)); return { ...c, ...x, name: undefined, views: undefined }; };
  const split = views('splits', 'Split up', (k) => { const a = table(sp[k].kind, k === 'bat' ? { pace: KIND.pace, spin: KIND.spin } : { RHB: KIND.RHB, LHB: KIND.LHB }); const b = table(sp[k].age, age); if (!a && !b) return ''; const h = (a?.list.length || 0) * 34; return svg(`0 0 380 ${h + (b ? b.list.length * 34 + 10 : 0)}`, `${a ? a.svg(0) : ''}${b ? `<line x2="380" y1="${h + 5}" y2="${h + 5}" stroke="var(--line)"/>${b.svg(h + 10)}` : ''}`, 'Splits'); }, 'runs off balls');
  const field = views('zones', 'Where the runs went', (k) => { const z = sp[k].zones; if (z.length < 3) return ''; const W = Array.from({ length: 8 }, () => ({ size: 0, tone: 0 })); z.forEach(([q, , r]) => { W[8 - q] = { size: r, tone: 0.45 }; }); return wheel(W, 'Runs by area', { hand: k === 'bat' ? sp[k].hand : 'RHB', total: z.reduce((t, q) => t + q[2], 0) }); }, (k) => `size: runs; areas with 6+ balls${k === 'bowl' ? '; left-handers flipped' : ''}`);
  const land = views('pitch', 'Where it pitched', (k) => { const c = {}; sp[k].cells.forEach(([l, e, b, r, o]) => { c[`${LINES.indexOf(l)},${LENGTHS.indexOf(e)}`] = [b, r, o]; }); return Object.keys(c).length < 2 ? '' : pitch((l, e) => { const q = c[`${l},${e}`]; return q ? { v: q[1], sub: `off ${q[0]}`, outs: q[2], tone: q[2] ? -0.5 : 0.12 } : null; }, { hand: k === 'bat' ? sp[k].hand : 'RHB', scale: ['wickets', 'none'], label: 'Line and length' }); }, 'runs off balls; crosses: out; 6+ balls');
  return [v, ...[split, field, land].map(turned)].filter(Boolean);
};
