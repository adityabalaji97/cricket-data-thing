import { matchupHref } from '../../utils/matchupLinks';
import { playerHref } from '../common/PlayerLink';
import { INK, bars, clamp, figures, num, sign, svg, text, tint } from './kit';
import { call } from './names';

/** A Test's pictures, from GET /matches/{id}/test-page. Same card shape as the other pages'. Blue is the batting side's, red the bowling side's; on the lead, blue is
    ahead and red behind. `go` marks a row that opens something. */
const f1 = (v) => v.toFixed(1);
const HALO = 'style="fill:var(--ink);paint-order:stroke;stroke:var(--card);stroke-width:5px"';
const cross = (x, y, r = 4, c = 'ink', w = 2) => `<path d="M${f1(x - r)} ${f1(y - r)}l${2 * r} ${2 * r}m0 ${-2 * r}l${-2 * r} ${2 * r}" stroke="var(--card)" stroke-width="${w + 2.4}"/><path d="M${f1(x - r)} ${f1(y - r)}l${2 * r} ${2 * r}m0 ${-2 * r}l${-2 * r} ${2 * r}" stroke="var(--${c})" stroke-width="${w}" stroke-linecap="round"/>`;
const go = (y) => `<path class="hs-go" d="M370 ${y - 5}l5 5l-5 5" fill="none" stroke="var(--med)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;
const SHORT = { 'New Zealand': 'NZ', Australia: 'Aus', India: 'Ind', England: 'Eng', Pakistan: 'Pak', 'South Africa': 'SA', 'Sri Lanka': 'SL', 'West Indies': 'WI', Bangladesh: 'Ban', Afghanistan: 'Afg', Zimbabwe: 'Zim', Ireland: 'Ire' };
export const ab = (t) => SHORT[t] || t;
export const total = (i) => `${i.runs}${i.wickets >= 10 ? '' : `/${i.wickets}`}${i.declared ? 'd' : ''}`;
const WHEN = ['', 'first session', 'second session', 'last session'];
export const when = (s) => `Day ${s.day}, ${WHEN[s.s] || `session ${s.s}`}`;
const label = (d, k) => { const same = d.innings.filter((i) => i.team === d.innings[k].team); return `${ab(d.innings[k].team)}${same.length > 1 ? (same[0] === d.innings[k] ? ' 1st' : ' 2nd') : ''}`; };

/** The match as one line: how far ahead `side` were after every over, a cross for each wicket, the days under it. */
const leadLine = (d) => {
  const P = d.lead; const N = d.balls; const hi = Math.max(...P, 20); const lo = Math.min(...P, 0); const T = 30; const H = 176; const X = (b) => 6 + b / N * 368; const Y = (v) => T + (hi - v) / (hi - lo || 1) * H; const z = Y(0);
  const pts = P.map((v, i) => `${i ? 'L' : 'M'}${f1(X(Math.min(N, i * 6)))} ${f1(Y(v))}`).join('');
  const side = (c, y, h) => `<clipPath id="tl${c}${d.id}"><rect x="0" y="${f1(y)}" width="380" height="${f1(Math.max(0, h))}"/></clipPath><g clip-path="url(#tl${c}${d.id})"><path d="${pts}L${f1(X(N))} ${f1(z)}L6 ${f1(z)}Z" fill="var(--${c})" opacity=".22"/><path d="${pts}" fill="none" stroke="var(--${c})" stroke-width="2.5" stroke-linejoin="round"/></g>`;
  const days = []; d.sessions.forEach((s) => { const q = days[days.length - 1]; if (q?.d === s.day) q.b = s.a + s.b; else days.push({ d: s.day, a: s.a, b: s.a + s.b }); });
  let from = 0; const names = d.innings.map((i, k) => { const m = (X(from) + X(d.turns[k])) / 2; const wide = X(d.turns[k]) - X(from); from = d.turns[k]; return wide < 34 ? '' : text(f1(m), T + H + 24, `${ab(i.team)} ${total(i)}`, `text-anchor="middle" ${INK}`, wide < 76 ? 11.5 : 13.5); }).join('');
  const marks = d.turns.slice(0, -1).map((t) => { const v = P[Math.min(P.length - 1, Math.round(t / 6))]; return text(f1(clamp(X(t), 22, 358)), f1(v >= 0 ? Y(v) - 9 : Y(v) + 18), v ? sign(v) : 'level', `text-anchor="middle" font-weight="600" ${HALO}`, 14); }).join('');
  return svg(`0 0 380 ${T + H + 50}`, `${days.slice(1).map((q) => `<line x1="${f1(X(q.a))}" x2="${f1(X(q.a))}" y1="10" y2="${T + H + 48}" stroke="var(--ring)" stroke-dasharray="2 5"/>`).join('')}<line x1="6" x2="374" y1="${f1(z)}" y2="${f1(z)}" stroke="var(--ring)"/>${side('good', 0, z)}${side('bad', z, 400)}${d.drops.map(([b, v]) => cross(X(b), Y(v), 3)).join('')}${marks}${names}${days.map((q) => (X(q.b) - X(q.a) < 30 ? '' : text(f1((X(q.a) + X(q.b)) / 2), T + H + 44, `Day ${q.d}`, 'text-anchor="middle"', 13))).join('')}`,
    `${d.side} ahead by ${P[P.length - 1]} at the end; ${d.innings.map((i) => `${i.team} ${total(i)}`).join(', ')}`);
};

/** Every session: its runs and wickets, blue where the bat had it and red where the ball did. */
const grid = (d) => {
  const days = [...new Set(d.sessions.map((s) => s.day))]; const most = Math.max(...d.sessions.map((s) => s.s), 3); const w = 326 / most; const H = 52;
  return svg(`0 0 380 ${days.length * H + 20}`, `${['Morning', 'Afternoon', 'Evening'].slice(0, most).map((n, i) => text(f1(54 + i * w + w / 2), 13, n, 'text-anchor="middle"', 12.5)).join('')}${days.map((day, r) => text(0, 20 + r * H + 30, `Day ${day}`, INK, 14.5) + Array.from({ length: most }, (_, i) => {
    const s = d.sessions.find((q) => q.day === day && q.s === i + 1); const x = 54 + i * w; const y = 20 + r * H; if (!s) return `<rect x="${f1(x)}" y="${y}" width="${f1(w - 4)}" height="${H - 5}" rx="5" fill="none" stroke="var(--line)" stroke-dasharray="3 4"/>`;
    return `<rect x="${f1(x)}" y="${y}" width="${f1(w - 4)}" height="${H - 5}" rx="5" fill="${tint(clamp(s.worth / 90, -1, 1))}"/>${text(f1(x + w / 2 - 2), y + 23, `${s.r}/${s.w}`, `text-anchor="middle" ${INK}`, 18)}${text(f1(x + w / 2 - 2), y + 39, s.teams.map((t) => ab(t[1])).filter((t, k, a) => a.indexOf(t) === k).join(', '), 'text-anchor="middle" style="fill:var(--ink)"', 12)}`;
  }).join('')).join('')}`, d.sessions.map((s) => `${when(s)}: ${s.r} for ${s.w}`).join('; '));
};

/** Every ball of a session: height by its runs, a cross and a name for each wicket. */
const strip = (s) => {
  const n = s.balls.length; const st = 380 / n; const B = 118; let k = 0; const last = [-99, -99, -99, -99]; let out = '';
  const marks = [...s.balls].map((c, i) => {
    const x = i * st; if (c === 'w') { const name = call(s.out[k]); k += 1; const w = name.length * 7.2 + 6; const a = clamp(x + st / 2 - w / 2, 0, 380 - w); let row = last.findIndex((l) => l < a); if (row < 0) row = last.indexOf(Math.min(...last)); last[row] = a + w; const y = 14 + row * 16; out += `<line x1="${f1(x + st / 2)}" x2="${f1(x + st / 2)}" y1="${y + 5}" y2="${B - 16}" stroke="var(--lo)" stroke-width=".8"/>${text(f1(a + w / 2), y, name, `text-anchor="middle" font-weight="600" ${HALO}`, 13)}${cross(x + st / 2, B - 9, 4.5)}`; return ''; }
    const r = Number(c) || 0; const h = r ? { 1: 9, 2: 15, 3: 19, 4: 28, 5: 32 }[r] || 40 : 3; return `<rect x="${f1(x)}" width="${f1(Math.max(1, st * 0.78))}" y="${B - h}" height="${h}" fill="var(--${r ? `r${r >= 6 ? 6 : r >= 4 ? 4 : r >= 2 ? 2 : 1}` : 'lo'})" opacity="${r ? 1 : 0.5}"/>`;
  }).join('');
  return `<line x1="0" x2="380" y1="${B}" y2="${B}" stroke="var(--line)"/>${marks}${out}`;
};
export const sessionCard = (d, s) => {
  const [n, r, b, gone] = s.bat; const w = s.bowl; const figs = figures([[`${s.r}/${s.w}`, `in ${Math.round(s.b / 6)} overs`], [`${r}${gone ? '' : '*'}`, `${call(n)} (${b})`], ...(w ? [[`${w[1]}/${w[2]}`, call(w[0])]] : [])], [], '').replace(/^<svg[^>]*>|<\/svg>$/g, '');
  return { id: 'session', title: when(s), claim: `${when(s)}: ${s.r}/${s.w}`, svg: svg('0 0 380 200', `${strip(s)}<g transform="translate(0 126)">${figs}</g>`, `${when(s)}: ${s.r} for ${s.w}; out: ${s.out.join(', ') || 'nobody'}`),
    note: `${d.side} from ${s.from >= 0 ? `${s.from} ahead` : `${-s.from} behind`} to ${s.to >= 0 ? `${s.to} ahead` : `${-s.to} behind`}`, sample: `${num(s.b)} balls` };
};

/** What each player was worth: runs over the match's own price for a wicket. The bar is bat and ball together, the ball's part paler. */
const worth = (rows) => {
  const M = Math.max(...rows.map((r) => Math.abs(r.all)), 1); const c = 248; const k = Math.min(84, 380 - c - 46) / M; const H = 46;
  return svg(`0 0 380 ${rows.length * H}`, `<line x1="${c}" x2="${c}" y1="0" y2="${rows.length * H}" stroke="var(--ring)" stroke-width="1.5"/>${rows.map((r, i) => {
    const y = i * H; const w = Math.abs(r.all) * k; const up = r.all >= 0;
    return text(0, y + 19, r.n.length > 15 ? call(r.n) : r.n, INK, 14.5) + text(0, y + 36, [r.scores.join(' & '), r.figs.join(' & ')].filter(Boolean).join(', '), '', 11.5) + `<rect x="${f1(up ? c : c - w)}" y="${y + 15}" width="${f1(Math.max(2, w))}" height="15" rx="3" fill="var(--${up ? 'good' : 'bad'})"/>${text(f1(c + (up ? w + 6 : -w - 6)), y + 28, sign(r.all), `text-anchor="${up ? 'start' : 'end'}" ${INK}`, 14.5)}`;
  }).join('')}`, rows.map((r) => `${r.n} ${sign(r.all)}`).join(', '));
};

/** An innings as its batters: a bar for each over they scored in, a cross where they fell. */
const RH = 42; const L = 132; const R = 292;
const batRows = (i) => {
  const X = (o) => L + o / i.last * (R - L); const w = Math.max(1.1, (R - L) / i.last * 0.8);
  const every = i.last > 80 ? 40 : i.last > 40 ? 20 : 10; const ticks = Array.from({ length: Math.floor((i.last - 1) / every) }, (_, k) => (k + 1) * every);
  return svg(`0 0 380 ${i.batting.length * RH + 18}`, `${ticks.map((o) => `<line x1="${f1(X(o))}" x2="${f1(X(o))}" y1="0" y2="${i.batting.length * RH}" stroke="var(--line)" stroke-dasharray="2 4"/>${text(f1(X(o)), i.batting.length * RH + 14, o, 'text-anchor="middle"', 12)}`).join('')}${i.batting.map((p, k) => {
    const y = k * RH; const b = y + 31; const out = p.ov.find((o) => o[2]); const from = p.ov[0]?.[0] ?? 0; const to = p.ov[p.ov.length - 1]?.[0] ?? from;
    return text(0, y + 18, call(p.n), INK, 14.5) + text(0, y + 33, p.how ? `${p.how}${p.by ? `, ${call(p.by)}` : ''}`.replace(/^(.{22}).+/, '$1…') : 'not out', '', 11.5) + `<line x1="${f1(X(from))}" x2="${f1(X(to) + w)}" y1="${b}" y2="${b}" stroke="var(--ring)" stroke-width="1.5"/>${p.ov.map(([o, r]) => (r ? `<rect x="${f1(X(o))}" width="${f1(w)}" y="${f1(b - Math.min(20, 1.6 * r + 2))}" height="${f1(Math.min(20, 1.6 * r + 2))}" fill="var(--a)"/>` : '')).join('')}${out ? cross(X(out[0]) + w / 2, y + 8, 3.2, 'ink', 1.7) : ''}${text(334, y + 26, `${p.r}${p.how ? '' : '*'}`, `text-anchor="end" ${INK}`, 18)}${text(364, y + 26, p.b, 'text-anchor="end"', 13)}${go(y + 21)}`;
  }).join('')}`, i.batting.map((p) => `${p.n} ${p.r} off ${p.b}, ${p.how || 'not out'}`).join('; '));
};
const bowlRows = (i) => {
  const X = (o) => L + o / i.last * (R - L - 14); const w = Math.max(1.4, (R - L - 14) / i.last * 0.9);
  return svg(`0 0 380 ${i.bowling.length * RH}`, i.bowling.map((q, k) => {
    const y = k * RH; return text(0, y + 18, call(q.n), INK, 14.5) + text(0, y + 33, `${q.o} ${q.o === '1' ? 'over' : 'overs'}${q.m ? `, ${q.m} ${q.m === 1 ? 'maiden' : 'maidens'}` : ''}`, '', 11.5) + q.ov.map(([o, r, wk]) => `<rect x="${f1(X(o))}" width="${f1(w)}" y="${y + 17}" height="16" fill="${r === 0 ? 'var(--bad)' : `color-mix(in oklab,var(--good) ${Math.min(90, 12 + r * 8)}%,var(--mid))`}" opacity="${r === 0 ? 0.55 : 1}"/>${wk ? cross(X(o) + w / 2, y + 9, 3.2, 'ink', 1.7) : ''}`).join('') + text(364, y + 27, `${q.w}/${q.r}`, `text-anchor="end" ${INK}`, 17) + go(y + 21);
  }).join(''), i.bowling.map((q) => `${q.n} ${q.w} for ${q.r}`).join('; '));
};

export const testMatchCards = (d, { onSession = () => {}, onPlayer = () => {} } = {}) => {
  const cards = []; const where = d.venue.split(',')[0]; const sample = `${num(d.balls)} balls, ${where}`; const add = (c) => { if (c.svg) cards.push({ sample, claim: c.title, ...c }); }; const end = d.lead[d.lead.length - 1];
  const top = Math.max(...d.lead); const low = Math.min(...d.lead);
  const S = d.sessions; const hitAt = (s) => ({ label: `${when(s)}: ${s.r} for ${s.w}`, onClick: () => onSession(s) });
  add({ id: 'lead', title: d.winner ? `How ${d.side} won it` : `How far ahead ${d.side} were`, claim: d.result, svg: leadLine(d), note: `runs ${ab(d.side)} were ahead by; crosses: wickets`, hits: S.length ? { from: 0, to: 1, across: S.map((s) => `${s.b}fr`).join(' '), items: S.map(hitAt) } : null,
    about: { what: `The two sides’ runs, added up as they came. ${d.winner && low < 0 ? `${d.side} were as many as ${-low} behind. ` : ''}${top > end ? `The most ${d.side} led by was ${top}. ` : ''}Touch a session to open it.` } });
  if (S.length) {
    const days = [...new Set(S.map((s) => s.day))]; const most = Math.max(...S.map((s) => s.s), 3); const big = [...S].sort((p, q) => p.worth - q.worth)[0];
    const items = days.flatMap((day) => Array.from({ length: most }, (_, i) => { const s = S.find((q) => q.day === day && q.s === i + 1); return s ? hitAt(s) : { label: `no play, day ${day}` }; }));
    add({ id: 'sessions', title: 'Session by session', claim: `${when(big)}: ${big.r}/${big.w}`, svg: grid(d), keys: [{ name: 'the bat’s session', mark: 'good' }, { name: 'the ball’s', mark: 'bad' }], note: `runs and wickets; a wicket cost ${Math.round(d.price)} here`, hits: { from: 20 / (days.length * 52 + 20), to: 1, across: `repeat(${most},1fr)`, left: 14, items } });
  }
  const W = d.worth.filter((r) => Math.abs(r.all) >= 10); const best = W.slice(0, 7); const worst = W.length > 9 ? W.slice(-2) : [];
  add({ id: 'worth', title: 'Who made the difference?', claim: `${d.worth[0].n}: ${sign(d.worth[0].all)} runs`, svg: worth([...best, ...worst]), note: `runs, with a wicket worth ${Math.round(d.price)}, as it was here`, hits: { from: 0, to: 1, items: [...best, ...worst].map((r) => ({ label: r.n, onClick: () => onPlayer(r.n) })) },
    about: { what: `A batter’s runs, less this match’s average for each time out; a bowler’s wickets at that price, less the runs they gave away. The seven best and the two worst. It is not the T20 Impact, which has no Test version.` } });
  const inns = (draw, list, h, extra) => d.innings.map((i, k) => ({ name: label(d, k), svg: draw(i), hits: { from: 0, to: i[list].length * h / (i[list].length * h + extra), items: i[list].map((p) => ({ label: p.n, onClick: () => onPlayer(p.n) })) }, claim: `${i.team} ${total(i)}${i.follow_on ? ', following on' : ''}`, sample: `${i.overs} overs, ${where}` }));
  const B = inns(batRows, 'batting', RH, 18); add({ id: 'batting', title: 'The batting', ...B[0], views: B, start: 0, note: 'bars: runs an over; crosses: out' });
  const Q = inns(bowlRows, 'bowling', RH, 0).map((v, k) => ({ ...v, name: label(d, k).replace(/^/, 'v '), claim: `${d.innings[k].against} with the ball` })); add({ id: 'bowling', title: 'The bowling', ...Q[0], views: Q, start: 0, note: 'an over each; red: maidens, bluer: dearer; crosses: wickets' });
  add({ id: 'stands', title: 'The partnerships', svg: bars(d.stands.slice(0, 6).map((s) => ({ n: s.who.map((w) => call(w[0])).join(' & '), sub: `${ab(d.innings[s.inns - 1].team)}, wicket ${s.wkt}, ${num(s.b)} balls`, v: s.r, c: 'a' })), { format: (v) => v, label: 'Partnerships' }), note: 'runs added together' });
  const duels = d.duels.filter((q) => q[4] > 0 && q[2] >= 12).slice(0, 6);
  if (duels.length) add({ id: 'duels', title: 'Who got whom?', svg: svg(`0 0 380 ${duels.length * 46}`, duels.map(([b, w, n, r, o], i) => { const y = i * 46; return text(0, y + 19, `${call(w)} to ${call(b)}`, INK, 14.5) + text(0, y + 36, `${r} off ${n}`, '', 12.5) + Array.from({ length: o }, (_, k) => cross(350 - k * 20, y + 23, 5.5, 'bad', 2.6)).join('') + go(y + 23); }).join(''), duels.map((q) => `${q[1]} got ${q[0]} ${q[4]}`).join(', ')), note: 'crosses: times out in this match', hits: { from: 0, to: 1, items: duels.map((q) => ({ label: `${q[0]} v ${q[1]}: all their meetings`, to: matchupHref({ format: 'TEST', bat: q[0], bowl: q[1] }) })) } });
  return cards;
};

/** One player's match: against each opponent, with the ball then the bat. */
export const playerCard = (d, name) => {
  const w = d.worth.find((r) => r.n === name); if (!w) return null; const faced = d.duels.filter((q) => q[0] === name).sort((p, q) => q[2] - p[2]); const bowled = d.duels.filter((q) => q[1] === name).sort((p, q) => q[4] - p[4] || q[2] - p[2]).slice(0, 11);
  const rows = (list, who) => { const most = Math.max(...list.map((q) => q[2])); return svg(`0 0 380 ${list.length * 40}`, list.map((q, i) => { const y = i * 40; return text(0, y + 25, call(q[who]), INK, 14.5) + `<rect x="128" y="${y + 14}" width="${f1(Math.max(2, q[2] / most * 130))}" height="13" rx="3" fill="var(--mid)"/><rect x="128" y="${y + 14}" width="${f1(Math.max(0, Math.min(1, q[3] / q[2]) * q[2] / most * 130))}" height="13" rx="3" fill="var(--a)"/>${text(330, y + 25, `${q[3]} off ${q[2]}`, 'text-anchor="end"', 13.5)}${q[4] ? cross(346, y + 20, 4.5, 'bad', 2.4) : ''}${q[4] > 1 ? text(356, y + 25, `×${q[4]}`, INK, 12.5) : ''}${go(y + 20)}`; }).join(''), list.map((q) => `${q[who]} ${q[3]} off ${q[2]}`).join(', ')); };
  const mk = (n, list, who) => list.length && { name: n, svg: rows(list, who), hits: { from: 0, to: 1, items: list.map((q) => ({ label: `${q[0]} v ${q[1]}`, to: matchupHref({ format: 'TEST', bat: q[0], bowl: q[1] }) })) } };
  const V = [mk('Batting', faced, 1), mk('Bowling', bowled, 0)].filter(Boolean); if (V.length > 1 && w.bowl > w.bat) V.reverse(); if (!V.length) return null;
  return { id: 'player', title: name, claim: `${name}: ${[w.scores.join(' & '), w.figs.join(' & ')].filter(Boolean).join(', ')}`, ...V[0], views: V.length > 1 ? V : undefined, start: 0, note: 'runs off balls; cross: out; 6+ balls', sample: d.venue.split(',')[0], extra: `${[w.scores.join(' & '), w.figs.join(' & ')].filter(Boolean).join(', ')}: ${sign(w.all)} runs to the match`, href: playerHref(name, { fmt: 'TEST' }) };
};
