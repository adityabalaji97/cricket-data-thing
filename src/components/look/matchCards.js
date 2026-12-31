import { INK, clamp, num, ordinal, sign, svg, text } from './kit';
import { BH, HALO, RH, ab, batRows, bowlRows, cross, go, last, names, playerCards as testPlayer, underneath } from './testMatchCards';
import { matchupHref } from '../../utils/matchupLinks';

/** A T20's or an ODI's pictures, from GET /matches/{id}/page (services/match_page.py). The side that batted first is blue, the chasers orange;
    in the batting and the bowling, blue is only the bat. */
const f1 = (v) => v.toFixed(1);
const pct = (v) => `${sign(100 * v)}%`;
export const side = (d, team) => (d.innings[0].team === team ? 'p1' : 'p2');
export const score = (i) => `${i.runs}${i.wickets >= 10 ? '' : `/${i.wickets}`}`;
export const length = (d, i) => (d.hundred ? `${i.balls} balls` : `${i.overs} ov`);
export const plain = (t) => (t || '').replace(/ \(Men\)/g, '');
const poss = (t) => `${plain(t)}’${t.endsWith('s') ? '' : 's'}`;
/** A name of a side that must fit: its first letters when it's long. */
const tight = (d, team, room = 18) => { const t = plain(team); return t.length <= room ? t : ab(t) !== t ? ab(t) : t.split(' ').map((w) => w[0]).join(''); };

/** Names on a line, each moved up or down until it is clear of the others and of the edges. */
const place = (marks, top, foot) => { const put = []; marks.forEach((m) => { const w = m.words.length * 7.3; const x = clamp(m.x, w / 2 + 2, 378 - w / 2); const tries = [m.up ? -14 : 22, m.up ? 22 : -14, m.up ? -32 : 40, m.up ? 40 : -32, m.up ? -50 : 58]; const y = tries.map((t) => clamp(m.y + t, top, foot)).find((v) => put.every((p) => Math.abs(p.y - v) > 16 || Math.abs(p.x - x) > (p.w + w) / 2 + 6)) ?? clamp(m.y + tries[0], top, foot); put.push({ ...m, x, y, w }); }); return put; };

/** A side's chance after every ball: over the middle in its colour, under it in the other's. */
const chanceLine = (d) => {
  const P = d.line.points; const N = P.length - 1; const T = 8; const H = 196; const X = (b) => 4 + b / N * 372; const Y = (p) => T + (1 - p) * H; const mid = Y(0.5); const turn = X(d.line.turn); const other = d.innings.find((i) => i.team !== d.side)?.team; const c1 = side(d, d.side); const c2 = c1 === 'p1' ? 'p2' : 'p1';
  const path = P.map((p, i) => `${i ? 'L' : 'M'}${f1(X(i))} ${f1(Y(p))}`).join(''); const area = `${path}L${f1(X(N))} ${mid}L4 ${mid}Z`; const id = `mc${d.id}`;
  const half = (c, y, k) => `<clipPath id="${id}${k}"><rect y="${y}" width="380" height="${H / 2 + 10}"/></clipPath><g clip-path="url(#${id}${k})"><path d="${area}" fill="var(--${c})" opacity=".2"/><path d="${path}" fill="none" stroke="var(--${c})" stroke-width="2.5" stroke-linejoin="round"/></g>`;
  const names = place(d.line.swings.map((s) => ({ x: X((s.a + s.b) / 2), y: Y(P[s.b]), up: s.d > 0, words: Math.abs(s.own) > 1 ? last(s.who) : `${last(s.who)} ${sign(Math.abs(100 * s.own))}%` })), T + 12, T + H - 4);
  const rain = d.cut ? X(d.cut) : 0; const foot = T + H;
  return svg(`0 0 380 ${foot + 28}`, `<line x1="4" x2="376" y1="${mid}" y2="${mid}" stroke="var(--ring)"/><line x1="${f1(turn)}" x2="${f1(turn)}" y1="${T}" y2="${foot + 4}" stroke="var(--ring)" stroke-dasharray="2 5"/>${rain && d.target?.revised ? `<line x1="${f1(rain)}" x2="${f1(rain)}" y1="${T}" y2="${foot}" stroke="var(--med)" stroke-dasharray="1 4" stroke-width="1.5"/>${text(f1(rain + 5), foot - 6, 'new target', '', 13.9)}` : ''}${half(c1, T - 10, 'a')}${half(c2, mid, 'b')}${d.line.drops.map((b) => cross(X(b), Y(P[b]), 3)).join('')}${names.map((n) => text(f1(n.x), f1(n.y), n.words, `text-anchor="middle" font-weight="600" ${HALO}`, 14)).join('')}${d.tied ? `<circle cx="${f1(X(N))}" cy="${mid}" r="4" fill="var(--ink)"/>${text(368, mid - 8, 'tied', `text-anchor="end" font-weight="600" ${HALO}`, 14)}` : ''}`
    + d.innings.map((i, k) => text(f1(k ? (turn + 376) / 2 : (4 + turn) / 2), foot + 22, `${tight(d, i.team, 13.9)} batting`, 'text-anchor="middle"', 14)).join(''),
  `${d.side}’s chance of winning, ball by ball, against ${other}: ${d.line.swings.map((s) => `${s.who} ${sign(Math.abs(100 * s.own))}% in over ${s.o}`).join(', ')}`);
};

/** Both scores at the same ball: a cross a wicket, and the target where it stood. */
const scoreLines = (d) => {
  const most = Math.max(...d.paths.map((p) => p.runs.length - 1), ...(d.target ? [d.target.balls] : [])); const top = Math.max(...d.paths.map((p) => p.runs[p.runs.length - 1]), d.target?.runs || 0, 1); const T = 20; const H = 196; const R = 344; const X = (b) => 4 + b / most * (R - 4); const Y = (r) => T + (1 - r / top) * H; const base = T + H; const unit = d.hundred ? 1 : 6; const total = most / unit; const step = d.hundred ? 25 : total > 25 ? 10 : 5;
  const ticks = Array.from({ length: Math.floor(total / step) }, (_, k) => (k + 1) * step);
  const ends = place(d.paths.map((p, k) => { const n = p.runs.length - 1; return { x: X(n), y: Y(p.runs[n]), up: k === 0 || p.runs[n] >= d.paths[0].runs[d.paths[0].runs.length - 1], words: `${tight(d, d.innings[k].team, 11)} ${score(d.innings[k])}`, c: `p${k + 1}` }; }), 12, base - 4);
  const flag = d.target && (d.target.revised || d.target.short) ? `<line x1="4" x2="${f1(X(d.target.balls))}" y1="${f1(Y(d.target.runs))}" y2="${f1(Y(d.target.runs))}" stroke="var(--p2)" stroke-dasharray="2 4" stroke-width="1.5"/><circle cx="${f1(X(d.target.balls))}" cy="${f1(Y(d.target.runs))}" r="4" fill="var(--card)" stroke="var(--p2)" stroke-width="2"/>${text(6, f1(Y(d.target.runs) - 6), `target ${d.target.runs}`, HALO, 13.9)}` : '';
  return svg(`0 0 380 ${base + 22}`, `<line x1="4" x2="376" y1="${base}" y2="${base}" stroke="var(--ring)"/>${ticks.map((o) => `<line x1="${f1(X(o * unit))}" x2="${f1(X(o * unit))}" y1="${T}" y2="${base}" stroke="var(--line)" stroke-dasharray="2 5"/>${text(f1(X(o * unit)), base + 17, o, 'text-anchor="middle"', 13.9)}`).join('')}${flag}${d.paths.map((p, k) => `<path d="${p.runs.map((r, b) => `${b ? 'L' : 'M'}${f1(X(b))} ${f1(Y(r))}`).join('')}" fill="none" stroke="var(--p${k + 1})" stroke-width="2.6" stroke-linejoin="round"/>`).join('')}${d.paths.map((p, k) => p.falls.map(([b, r]) => cross(X(b), Y(r), 3.2, `p${k + 1}-t`)).join('')).join('')}${ends.map((e) => text(f1(e.x), f1(e.y), e.words, `text-anchor="middle" font-weight="600" ${HALO}`, 14)).join('')}`,
    d.innings.map((i) => `${plain(i.team)} ${score(i)} in ${length(d, i)}`).join('; '));
};

/** Who did most: a bar each way in the side's colour, what they did under the name, Impact at the end of the row. */
export const did = (r) => [r.bat && `${r.bat[0]}${r.bat[2] ? '' : '*'} (${r.bat[1]})`, r.bowl && `${r.bowl[0]}/${r.bowl[1]}`].filter(Boolean).join(', ');
const whoRows = (d, rows, tight) => {
  const model = !!d.line; const say = (v) => (model ? pct(v) : sign(v)); const M = Math.max(...rows.map((r) => Math.abs(r.v)), 1e-9); const low = Math.max(0, ...rows.filter((r) => r.v < 0).map((r) => -r.v)); const from = 146; const to = model ? 322 : 376; const pad = 42; const k = Math.min((to - from - pad - (low ? pad : 0)) / ((Math.max(...rows.map((r) => r.v), 0) + low) || M), 90 / M); const c = from + (low ? low * k + pad : 0); const H = tight ? 40 : 48; const up4 = tight ? 4 : 0; const head = model ? 18 : 0;
  return svg(`0 0 380 ${rows.length * H + head}`, `${model ? text(f1(c), 12, 'win chance added', 'text-anchor="middle"', 13.9) + text(380, 12, 'Impact', 'text-anchor="end"', 13.9) : ''}<line x1="${f1(c)}" x2="${f1(c)}" y1="${head}" y2="${rows.length * H + head}" stroke="var(--ring)" stroke-width="1.5"/>${rows.map((r, i) => {
    const y = head + i * H - up4; const w = Math.abs(r.v) * k; const up = r.v >= 0;
    return text(0, y + 21, r.n.length > 16 ? last(r.n) : r.n, INK, 14.5) + text(0, y + 38, did(r), '', 13.9) + `<rect x="${f1(up ? c : c - w)}" y="${y + 15}" width="${f1(Math.max(2, w))}" height="16" rx="3" fill="var(--${side(d, r.team)})"/>${text(f1(c + (up ? w + 6 : -w - 6)), y + 28, say(r.v), `text-anchor="${up ? 'start' : 'end'}" ${INK}`, 14.5)}${model ? text(380, y + 28, sign(r.im), 'text-anchor="end"', 14) : ''}`;
  }).join('')}`, rows.map((r) => `${r.n} ${say(r.v)}`).join(', '));
};

/** Each part of the innings, one side over the other: runs as a bar, wickets, and Impact where there is one. */
const phaseRows = (d) => {
  const most = Math.max(...d.phases.flatMap((p) => p.sides.map((s) => s[0])), 1); const model = !!d.line; const H = 74; const head = model ? 18 : 0; const room = model ? 150 : 200;
  return svg(`0 0 380 ${d.phases.length * H + head - 8}`, `${model ? text(380, 12, 'Impact', 'text-anchor="end"', 13.9) : ''}${d.phases.map((p, i) => {
    const y = head + i * H; const [a, b] = p.n; const cut = a !== b || p.sides[0][2] !== p.sides[1][2];
    return text(0, y + 24, a, INK, 14.5) + (a !== b ? text(0, y + 53, b, INK, 14.5) : '') + p.sides.map(([r, w, n, im], k) => { const at = y + 10 + k * 27; const wide = r / most * room; return `<rect x="84" y="${at}" width="${f1(Math.max(2, wide))}" height="17" rx="3" fill="var(--p${k + 1})"/>${n ? `<text x="${f1(84 + wide + 7)}" y="${at + 14}" font-size="14.5" ${INK}>${r}/${w}${cut ? `<tspan dx="6" font-size="13.9" style="fill:var(--med);font-weight:400">${d.hundred || n % 6 ? `${n} ${n === 1 ? 'ball' : 'balls'}` : `${n / 6} ov`}</tspan>` : ''}</text>` : text(92, at + 14, 'not reached', '', 13.9)}${model && n ? text(380, at + 14, sign(im), 'text-anchor="end"', 14) : ''}`; }).join('') + (i ? `<line x2="380" y1="${y}" y2="${y}" stroke="var(--line)"/>` : '');
  }).join('')}`, d.phases.map((p) => `${p.n[0]}: ${d.innings.map((v, k) => `${plain(v.team)} ${p.sides[k][0]} for ${p.sides[k][1]}`).join(', ')}`).join('; '));
};

const standRows = (d) => { const S = d.stands.slice(0, 6); const most = Math.max(...S.map((s) => s.r), 1); const H = 48; return svg(`0 0 380 ${S.length * H}`, S.map((s, i) => { const y = i * H; return `<text y="${y + 17}" font-size="15" ${INK}>${s.who.map((w) => last(w[0])).join(' &amp; ')}<tspan dx="7" font-size="13.9" font-weight="400" style="fill:var(--med)">${ordinal(s.wkt)} wicket, ${s.b} balls</tspan></text>${text(380, y + 17, `${s.r}${s.unbroken ? '*' : ''}`, `text-anchor="end" ${INK}`, 15)}<rect y="${y + 24}" width="${f1(Math.max(2, s.r / most * 380))}" height="10" rx="3" fill="var(--p${s.inns})"/>`; }).join(''), S.map((s) => `${s.who.map((w) => w[0]).join(' and ')} ${s.r}`).join(', ')); };
const duelRows = (d, duels) => { const H = 48; return svg(`0 0 380 ${duels.length * H}`, duels.map(([b, w, n, r], i) => { const y = i * H; return text(0, y + 20, `${last(w)} got ${last(b)}`, INK, 14.5) + text(0, y + 37, `${r} off ${n}`, '', 13.9) + go(y + 24); }).join(''), duels.map((q) => `${q[1]} got ${q[0]}`).join(', ')); };

/** One over: every ball under whoever faced it, and what it did to the chances. */
export const overTitle = (d, o) => (d.hundred ? `${tight(d, d.innings[o.inns - 1].team, 12)}, balls ${o.o * 5 - 4} to ${o.o * 5}` : `${tight(d, d.innings[o.inns - 1].team, 12)}, over ${o.o}`);
export const overCard = (d, o) => {
  const n = o.balls.length; const st = Math.min(54, 380 / n); const from = (380 - st * n) / 2; const groups = []; o.balls.forEach(([who], i) => { const g = groups[groups.length - 1]; if (g && g.who === who) g.n += 1; else groups.push({ who, a: i, n: 1 }); });
  const r = Math.min(21, st / 2 - 2); let prev = -99; let low = false;
  const names = groups.map((g) => { const words = last(g.who); const w = words.length * 6.8; const x = clamp(from + st * (g.a + g.n / 2), w / 2, 380 - w / 2); low = x - w / 2 < prev + 5 ? !low : false; prev = x + w / 2; return text(f1(x), low ? 32 : 15, words, 'text-anchor="middle"', 13.9); }).join('');
  const balls = o.balls.map(([, v], i) => { const x = from + st * (i + 0.5); const c = v === 'W' ? 'bad' : { 4: 'r4', 6: 'r6' }[v]; return `<circle cx="${f1(x)}" cy="64" r="${f1(r)}" fill="${c ? `var(--${c})` : 'var(--mid)'}"/>${text(f1(x), 69, v === '0' ? '·' : v, `text-anchor="middle" font-weight="600" style="fill:${c ? '#fff' : 'var(--ink)'}"`, v.length > 2 ? 13 : 15)}`; }).join('');
  const fell = o.balls.filter((b) => b[2]).map((b) => last(b[2])); const t = overTitle(d, o); const bowler = o.bowl.map(last).join(', ');
  return { id: 'over', title: t, claim: `${bowler}: ${o.r} runs${fell.length ? `, ${fell.join(' and ')} out` : ''}`, svg: svg('0 0 380 92', names + balls, `${t}: ${o.balls.map((b) => `${b[0]} ${b[1]}`).join(', ')}`), figs: [[`${o.r}/${o.w}`, 'runs, wickets'], [bowler, 'bowled it'], ...(o.d != null ? [[pct(o.d), `${tight(d, d.innings[o.inns - 1].team, 12)}’s chance`]] : [])], note: fell.length ? `Out: ${fell.join(', ')}` : '', sample: `${n} balls` };
};

export const matchCards = (d, { onOver = () => {}, onPlayer = () => {}, innings } = {}) => {
  if (d.broken) return [];
  names(d); const cards = []; const where = d.venue.split(',')[0]; const add = (c) => cards.push({ sample: where, claim: c.title, ...c }); const model = !!d.line; const both = d.innings.length > 1; const [A, B] = d.innings;
  const keys = d.innings.map((i, k) => ({ name: plain(i.team), mark: `p${k + 1}` }));
  const swing = d.line?.swings[0]; const low = model ? Math.min(...d.line.points) : 1;
  add({ id: 'went', part: 'went', title: 'How it went', what: `${plain(d.result)}${model && d.winner && low < 0.3 ? `, from ${Math.max(1, Math.round(100 * low))}%` : ''}`, claim: [plain(d.result), model && d.winner && low < 0.3 && `from ${Math.max(1, Math.round(100 * low))}%`].filter(Boolean).join(', '), svg: model ? chanceLine(d) : scoreLines(d), keys, note: model ? `${poss(d.side)} chance of winning; crosses: out` : `runs at each ${d.hundred ? 'ball' : 'over'}; crosses: out`,
    tap: model ? { label: 'Open an over', to: 0.88, at: (share) => { const ball = share == null ? swing?.a || 0 : clamp((share * 380 - 4) / 372, 0, 0.999) * d.balls; onOver([...d.overs].reverse().find((o) => o.a <= ball) || d.overs[0]); } } : null,
    about: model ? { what: `${swing ? `The three biggest swings, each with the player who gained most by it. ` : ''}${low < 0.5 && d.winner ? `${d.side} were down to ${Math.round(100 * low)}%. ` : ''}Touch the line to open an over.`, method: 'From the score, balls left, wickets and target, by Himanish Ganjoo’s T20 Primer.' } : d.target?.revised ? { what: `Rain changed the target, so the two lines aren’t a like-for-like race. ${plain(B.team)} needed ${d.target.runs}.` } : null });
  if (d.ranked.length) {
    const W = d.ranked; const rows = W.length > 9 ? [...W.slice(0, 6), ...W.slice(-2)] : W; const top = W[0];
    add({ id: 'who', part: 'who', title: 'Who did most', claim: `${top.n}: ${model ? `${pct(top.v)} win chance` : `${sign(top.v)} runs above the match`}`, svg: whoRows(d, rows), pic: whoRows(d, rows, true), keys, note: model ? 'win chance added, bat and ball together' : 'runs above the match, bat and ball together', hits: { from: model ? 18 / (rows.length * 48 + 18) : 0, to: 1, items: rows.map((r) => ({ label: r.n, onClick: () => onPlayer(r.n) })) },
      about: { what: model ? 'How much each player’s own balls moved their side’s chance of winning. Impact is runs added to the projected total, so it counts the same in a close game or a lost one. The six best and the two worst.' : `Runs made faster than this match’s average, or given away slower, with a wicket worth ${d.price} runs. It doesn’t know the pressure of the moment. The six best and the two worst.` } });
  }
  const at = innings && innings <= d.innings.length ? innings - 1 : 0; const views = (draw, list, h, more) => d.innings.map((i) => ({ name: tight(d, i.team, 13.9), svg: draw(i), hits: { from: 0, to: i[list].length * h / (i[list].length * h + more), items: i[list].map((p) => ({ label: p.n, onClick: () => onPlayer(p.n) })) }, sample: `${score(i)} in ${length(d, i)}` }));
  const bat = views((i) => batRows(i, true, { R: 256, rate: true, unit: d.hundred ? 5 : 1 }), 'batting', RH, 18).map((v, k) => ({ ...v, claim: `${plain(d.innings[k].team)} ${score(d.innings[k])}`, extra: `${underneath(d.innings[k])}${d.innings[k].missing > 0 ? ` ${num(d.innings[k].missing)} of the runs are missing from the ball data.` : d.innings[k].missing < 0 ? ` The ball data has ${num(-d.innings[k].missing)} runs too many.` : ''}` })); add({ id: 'batting', part: 'batting', title: 'Batting', ...bat[at], views: both ? bat : undefined, start: at, note: `bars: runs ${d.hundred ? 'every five balls' : 'an over'}; crosses: out` });
  const bowl = views((i) => bowlRows(i, { hundred: d.hundred }), 'bowling', BH, 0).map((v, k) => ({ ...v, name: tight(d, d.innings[k].against, 13.9), claim: `${plain(d.innings[k].against)} with the ball`, sample: `${tight(d, d.innings[k].team)} ${score(d.innings[k])}` })); add({ id: 'bowling', part: 'bowling', title: 'Bowling', ...bowl[at], views: both ? bowl : undefined, start: at, note: d.hundred ? 'wickets/runs (balls); brighter: more runs' : 'overs-maidens-runs-wickets; brighter: more runs' });
  if (d.phases) add({ id: 'phases', part: 'where', title: 'Phase by phase', claim: 'Phase by phase', svg: phaseRows(d), keys, note: 'runs and wickets', about: d.target?.revised ? { what: `${d.target_words}. Each side’s phases follow the overs it had.` } : null });
  const duels = d.duels.filter((q) => q[4] > 0).sort((p, q) => q[3] - p[3]).slice(0, 6);
  const pairs = d.stands.length ? [{ name: 'Together', svg: standRows(d), note: 'runs added; *: unbroken', hits: null, claim: `${d.stands[0].who.map((w) => last(w[0])).join(' and ')} added ${d.stands[0].r}` }, ...(duels.length ? [{ name: 'Who got whom', svg: duelRows(d, duels), note: 'runs off that bowler; touch for all their meetings', claim: 'Who got whom', hits: { from: 0, to: 1, items: duels.map((q) => ({ label: `${q[0]} v ${q[1]}: all their meetings`, to: matchupHref({ format: d.format, bat: q[0], bowl: q[1] }) })) } }] : [])] : [];
  if (pairs.length) add({ id: 'pairs', part: 'where', title: 'In pairs', keys: undefined, ...pairs[0], views: pairs.length > 1 ? pairs : undefined, start: 0 });
  return cards;
};
export const PARTS = [['went', 'How it went'], ['who', 'Who did most'], ['batting', 'Batting'], ['bowling', 'Bowling'], ['where', 'Phases']];

/** One player's match, as the Test page has it. */
export const playerCards = (d, name, opts) => testPlayer({ ...d, par: d.ranked.map((r) => ({ n: r.n, all: r.v, bat: r.of[0], bowl: r.of[1], im: r.im })) }, name, { ...opts, fmt: d.format, age: d.phase_names, against: (P) => (d.line ? `${pct(P.all)} win chance, Impact ${sign(P.im)}` : `${sign(P.all)} runs above the match`) });
