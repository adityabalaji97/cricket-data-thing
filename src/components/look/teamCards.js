import { playerHref } from '../common/PlayerLink';
import { call } from './matchupCards';
import { INK, bars, clamp, gaps, num, ordinal, ranks, sign, svg, text, tint } from './kit';

/**
 * The team page's pictures, from GET /team-page, /intl-xi and /team-squad. Same card shape as groundCards.js. Blue is good and red bad;
 * in the innings picture blue bats and green bowls. A row that leads somewhere is a hit (Card.jsx).
 */
const PHASES = [['powerplay', 'Powerplay'], ['middle', 'Middle overs'], ['death', 'Death']];
const day = (iso) => { const d = new Date(`${iso.slice(0, 10)}T00:00:00`); return `${d.getDate()} ${d.toLocaleString('en', { month: 'short' })}`; };
const fit = (name, room = 15) => (name.length <= room ? name : call(name));
const rows = (items, H, extra = 0) => ({ from: 0, to: items.length * H / (items.length * H + extra), items });
const f1 = (v) => v.toFixed(1);
/** A dot a row on one scale, the better end always on the right: for figures where a longer bar would say the wrong thing, or say little.
    list: [{name, sub, v, c}]; way: 1 when more is better, -1 when less is. X is handed back for marks drawn across the rows. */
const ROW = 44;
const scale = (values, way) => { const lo = Math.min(...values); const hi = Math.max(...values); return (v) => { const t = hi === lo ? 0.5 : (v - lo) / (hi - lo); return 168 + (way > 0 ? t : 1 - t) * 182; }; };
const dotRows = (list, X, show, top = 0) => list.map((q, i) => {
  const y = top + i * ROW; const x = X(q.v); const left = x > 318;
  return text(0, y + 18, fit(q.name, 18), INK, 14.5) + text(0, y + 34, q.sub, '', 12.5) + `<line x1="160" x2="358" y1="${y + 22}" y2="${y + 22}" stroke="var(--line)" stroke-width="2"/><circle cx="${f1(x)}" cy="${y + 22}" r="7" fill="var(--${q.c || 'good'})" stroke="var(--card)" stroke-width="2"/>${text(f1(x + (left ? -12 : 12)), y + 27, show(q.v), `text-anchor="${left ? 'end' : 'start'}" font-weight="600" style="fill:var(--ink);paint-order:stroke;stroke:var(--card);stroke-width:5px"`, 14.5)}`;
}).join('');

/** Won, drawn and lost, as long as the matches played. list: [{name, won, lost, drew}] */
const record = (list) => {
  const most = Math.max(...list.map((r) => r.won + r.lost + (r.drew || 0)));
  return svg(`0 0 380 ${list.length * 40}`, list.map((r, i) => {
    const y = i * 40; const drew = r.drew || 0; let x = 0; const W = (n) => n / most * 380;
    return text(0, y + 15, r.name, INK, 15) + text(380, y + 15, r.drew == null ? `${r.won}–${r.lost}` : `${r.won}–${r.lost}–${drew}`, `text-anchor="end" ${INK}`, 15)
      + [[r.won, 'good'], [drew, 'ring'], [r.lost, 'bad']].map(([n, c]) => { const at = x; x += W(n); return n ? `<rect x="${f1(at)}" y="${y + 22}" width="${f1(Math.max(2, W(n) - 2))}" height="10" rx="3" fill="var(--${c})"/>` : ''; }).join('');
  }).join(''), list.map((r) => `${r.name} won ${r.won}, lost ${r.lost}${r.drew == null ? '' : `, drew ${r.drew}`}`).join('; '));
};

/** The rating after every match, with the years under it. */
const rating = (r) => {
  const P = r.series; const E = P.map((p) => p.elo); const lo = Math.min(...E); const hi = Math.max(...E); const pad = Math.max(10, (hi - lo) * 0.08);
  const X = (i) => 40 + i / Math.max(1, P.length - 1) * 326; const Y = (v) => 176 - (v - lo + pad) / (hi - lo + 2 * pad) * 156; const end = P.length - 1;
  const marks = []; P.forEach((p, i) => { const y = p.date.slice(0, 4); if (!marks.some((m) => m.y === y)) marks.push({ y, i }); });
  const every = Math.ceil(marks.length / 7); const line = P.map((p, i) => `${i ? 'L' : 'M'}${f1(X(i))} ${f1(Y(p.elo))}`).join(''); let last = -99;
  return svg('0 0 380 204', [lo, hi].map((v) => `<line x1="40" x2="366" y1="${f1(Y(v))}" y2="${f1(Y(v))}" stroke="var(--line)"/>${text(34, f1(Y(v) + 5), v, 'text-anchor="end"', 13)}`).join('')
    + `<path d="${line}L${f1(X(end))} 180L40 180Z" fill="var(--good)" opacity=".13"/><path d="${line}" fill="none" stroke="var(--good)" stroke-width="2.5" stroke-linejoin="round"/><circle cx="${f1(X(end))}" cy="${f1(Y(E[end]))}" r="6" fill="var(--good)" stroke="var(--card)" stroke-width="2"/>`
    + marks.filter((_, k) => k % every === 0).map(({ y, i }) => { const x = X(i); if (x - last < 46 || x > 352) return ''; last = x; return text(f1(x), 200, y, i ? 'text-anchor="middle"' : '', 13); }).join(''), `Rating ${E[0]} to ${E[end]}`);
};

/* The innings, over by over: a row a player, darker where more of that over is his. Fifty overs go in fives. */
const LEFT = 128;
const strip = (shares, n) => { // [share] a cell
  const g = n > 20 ? 5 : 1; return Array.from({ length: Math.ceil(n / g) }, (_, j) => { const part = shares.slice(j * g, j * g + g); return part.reduce((a, b) => a + b, 0) / g; });
};
const sum = (a) => (a || []).reduce((x, y) => x + y, 0);
export const innings = (list, n) => {
  const H = 40; const cells = Math.ceil(n / (n > 20 ? 5 : 1)); const cuts = n > 20 ? [2, 8] : [6, 15]; const w = (380 - LEFT - 8) / cells; // a gap after the powerplay and the middle overs
  const X = (j) => LEFT + j * w + cuts.filter((c) => j >= c).length * 4; const top = { bat: 0.01, bowl: 0.01 };
  const L = list.map((p) => ({ ...p, bat: p.bat && strip(p.bat, n), bowl: p.bowl && strip(p.bowl, n) }));
  L.forEach((p) => ['bat', 'bowl'].forEach((k) => { if (p[k]) top[k] = Math.max(top[k], ...p[k]); }));
  const band = (shares, k, y, h) => shares.map((v, j) => `<rect x="${f1(X(j))}" y="${y}" width="${f1(w - 1.5)}" height="${h}" rx="2" fill="${v > 0.004 ? `color-mix(in oklab,var(--${k === 'bat' ? 'a' : 'b'}) ${Math.round(12 + 88 * Math.sqrt(v / top[k]))}%,var(--mid))` : 'var(--mid)'}"/>`).join('');
  const ticks = n > 20 ? [[0, 1], [2, 11], [8, 41], [9, n]] : [[0, 1], [6, 7], [15, 16], [19, n]];
  return svg(`0 0 380 ${L.length * H + 18}`, L.map((p, i) => {
    const y = i * H; const both = p.bat && p.bowl;
    return text(0, y + (p.sub ? 16 : 23), fit(p.name), INK, 14) + (p.sub ? text(0, y + 31, p.sub, '', 12.5) : '')
      + (both ? band(p.bat, 'bat', y + 5, 14) + band(p.bowl, 'bowl', y + 20, 14) : p.bat || p.bowl ? band(p.bat || p.bowl, p.bat ? 'bat' : 'bowl', y + 5, 29) : text(LEFT, y + 25, 'too few balls to show', '', 13));
  }).join('') + ticks.map(([j, o]) => text(f1(X(j) + w / 2), L.length * H + 14, o, 'text-anchor="middle"', 12.5)).join(''), L.map((p) => `${p.name}${p.bat ? ' bats' : ''}${p.bat && p.bowl ? ' and' : ''}${p.bowl ? ' bowls' : ''}`).join(', '));
};

/** The regular in each batting spot, then the busiest bowlers, to eleven. */
export const regulars = (d) => {
  const shares = (g, k) => Object.fromEntries((g?.[k] || []).map((p) => [p.name, p.shares])); const bat = shares(d.batting_overs, 'batters'); const bowl = shares(d.bowling_overs, 'bowlers');
  const list = (d.batting_order || []).map((o) => ({ name: o.batter, order: o.position, bat: bat[o.batter], sub: `No. ${o.position}, ${o.innings === 1 ? 'once' : `${o.innings} times`}` }));
  [...(d.bowling_overs?.bowlers || [])].sort((a, b) => b.balls - a.balls).forEach((b) => { if (list.length < 11 && !list.some((p) => p.name === b.name)) list.push({ name: b.name }); });
  // A tailender's odd ball faced isn't batting, nor a batter's odd ball bowled bowling.
  return list.map((p) => ({ ...p, bat: p.order ? p.bat : sum(bat[p.name]) > 0.2 ? bat[p.name] : null, bowl: sum(bowl[p.name]) > 0.2 ? bowl[p.name] : null }));
};

export const MEASURE = { bat: [['sr', 'Strike rate', 0, 1], ['bnd', 'Boundaries', 0, 1, '%'], ['ctl', 'In control', 0, 1, '%'], ['bpd', 'Balls a wicket', 0, 1]], bowl: [['econ', 'Runs an over', 1, -1], ['dot', 'Dots', 0, 1, '%'], ['false', 'False shots', 0, 1, '%'], ['bpw', 'Balls a wicket', 0, -1]] };
const ROLE = { openers: 'opener', top: 'No. 3–4', middle: 'No. 5–7', 'powerplay|pace': 'powerplay pace', 'middle|spin': 'middle-overs spin', 'death|pace': 'death pace' };
/** The last XI, each against the others who do the same job: the bar is him, better on the right. */
const pressure = (slots) => {
  const H = 44; const at = { bat: [], bowl: [] }; const get = (s, c) => c.m[MEASURE[s.kind]?.[0][0]];
  slots.forEach((s) => (s.contenders || []).forEach((c) => { if (at[s.kind] && get(s, c) != null) at[s.kind].push(get(s, c)); }));
  const X = (s, v) => { const V = at[s.kind]; const [lo, hi] = [Math.min(...V), Math.max(...V)]; const t = (v - lo) / ((hi - lo) || 1); return LEFT + 24 + (s.kind === 'bat' ? t : 1 - t) * (356 - LEFT - 24); };
  return svg(`0 0 380 ${slots.length * H}`, slots.map((s, i) => {
    const y = i * H; const me = (s.contenders || []).find((c) => c.holder); const v = me && get(s, me);
    return text(0, y + 19, fit(s.holder), INK, 14) + text(0, y + 34, ROLE[s.role] || s.label, '', 12.5) + (at[s.kind] && s.contenders?.length ? `<line x1="${LEFT + 12}" x2="368" y1="${y + 29}" y2="${y + 29}" stroke="var(--line)" stroke-width="2"/>`
      + s.contenders.filter((c) => !c.holder && get(s, c) != null).map((c) => `<circle cx="${f1(X(s, get(s, c)))}" cy="${y + 29}" r="4.5" fill="var(--lo)" opacity=".55"/>`).join('')
      + (v == null ? '' : `<path d="M${f1(X(s, v))} ${y + 21}v16" stroke="var(--ink)" stroke-width="4" stroke-linecap="round"/>${text(f1(X(s, v)), y + 15, v.toFixed(s.kind === 'bat' ? 0 : 1), `text-anchor="middle" ${INK}`, 14.5)}`) : '');
  }).join(''), slots.map((s) => `${s.n} ${s.holder}`).join(', '));
};

const lastXI = (xi) => ({ name: 'Last XI', svg: pressure(xi.slots), note: 'strike rate, then runs an over; better on the right', keys: [{ name: 'in the side', mark: 'bar' }, { name: 'others in that role', mark: 'lo' }], sample: `all T20s since 2025, as of ${day(xi.as_of)}` });

/** One contender list for a slot, by one measure, for the sheet. */
export const contest = (slot, k) => {
  const [, , dp, way, unit = ''] = MEASURE[slot.kind].find((m) => m[0] === k); const list = slot.contenders.filter((c) => c.m[k] != null).sort((a, b) => way * (b.m[k] - a.m[k]));
  const L = list.map((c) => ({ name: c.name, v: c.m[k], sub: `${num(c.balls)} balls${c.small ? ', few' : ''}${c.capped ? '' : ', no T20Is'}`, c: c.holder ? 'good' : 'lo' }));
  return { list, svg: svg(`0 0 380 ${L.length * ROW}`, dotRows(L, scale(L.map((c) => c.v), way), (v) => v.toFixed(dp) + unit), L.map((c) => `${c.name} ${c.v.toFixed(dp)}${unit}`).join(', ')) };
};

export const teamCards = (d, { win, xi, onSlot, onView, view } = {}) => {
  const test = d.format === 'TEST'; const t20 = d.format === 'T20'; const w = d.window; const [a, b] = [w.start_date, w.end_date].map((q) => (q || '').slice(0, 4));
  const sample = `${d.played} ${test ? 'Tests' : 'matches'}, ${a}${!b || a === b ? '' : `–${b.slice(2)}`}`; const cards = []; const player = (n) => ({ label: n, to: playerHref(n, win) });
  const add = (c) => { if (c.svg) cards.push({ sample, claim: c.title, ...c }); }; const among = `among ${d.scope?.label}`;

  // Where they stand: one tick a side, first on the right.
  const S = [];
  if (d.rating) S.push(['Rating', d.rating.now, d.rating.rank, d.rating.of]);
  PHASES.forEach(([k, n]) => { const p = d.phases?.[k]; if (!p) return; S.push([`${n}, batting`, p.bat.measure === 'strike_rate' ? p.bat.strike_rate : sign(p.bat.raa_per_100, 1), p.bat.rank, p.bat.of]); });
  PHASES.forEach(([k, n]) => { const p = d.phases?.[k]; if (p) S.push([`${n}, bowling`, p.bowl.economy.toFixed(1), p.bowl.rank, p.bowl.of]); });
  if (d.wicket) [['bat', 'all', 'Batting'], ['bat', 'pace', 'Batting v pace'], ['bat', 'spin', 'Batting v spin'], ['bowl', 'all', 'Bowling'], ['bowl', 'pace', 'Pace bowling'], ['bowl', 'spin', 'Spin bowling']].forEach(([s, k, n]) => { const q = d.wicket[s]?.[k]; if (q) S.push([n, q.value.toFixed(1), q.rank, q.of]); });
  const ranked = S.filter((r) => r[0] !== 'Rating'); const best = [...ranked].sort((p, q) => p[2] / p[3] - q[2] / q[3])[0];
  if (S.length) add({ id: 'phases', title: 'Where they stand', claim: best && best[2] <= best[3] / 2 ? `${best[0]}: ${ordinal(best[2])} of ${best[3]}` : `Where they stand ${among}`, svg: ranks(S, S.map((r) => `${r[0]} ${r[1]}, ${r[2]} of ${r[3]}`).join('; ')),
    note: `${among}, first on the right`, about: { what: test ? 'Batting is runs for each wicket lost, more is better; bowling is runs for each wicket taken, fewer is better.' : `Batting is ${t20 && !ranked.some((r) => /^\d/.test(r[1]) && /batting/.test(r[0])) ? 'runs above average for every 100 balls (RAA), which allows for the state of the game' : 'strike rate'}; bowling is runs an over. The rating is Elo, after every match.` } });

  const res = d.results;
  if (res?.last?.length) {
    const L = res.last; const H = 40;
    add({ id: 'last', title: `Last ${L.length}`, claim: `Last ${L.length}`, note: 'latest first', hits: rows(L.map((m) => ({ label: `v ${m.opp}, ${m.result || 'no result'}: scorecard`, to: m.match_id ? `/scorecard/${m.match_id}` : null })), H), sample: `${day(L[L.length - 1].date)} to ${day(L[0].date)}`,
      svg: svg(`0 0 380 ${L.length * H}`, L.map((m, i) => {
        const y = i * H; const c = { won: 'good', lost: 'bad' }[m.result]; const tag = { won: 'W', lost: 'L', drew: 'D' }[m.result] || '–';
        return `<rect y="${y + 7}" width="26" height="26" rx="6" fill="var(--${c || 'mid'})"/>${text(13, y + 25, tag, `text-anchor="middle" font-weight="600" style="fill:${c ? '#fff' : 'var(--ink)'}"`, 15)}${text(38, y + 25, `v ${m.opp.length > 22 ? m.opp_short : m.opp}`, INK, 15)}${text(380, y + 25, m.score, 'text-anchor="end"', 14.5)}`;
      }).join(''), L.map((m) => `${m.result || 'no result'} v ${m.opp}`).join(', ')) });
  }
  if (d.rating?.series?.length > 2) add({ id: 'rating', title: 'Rating', claim: `Rated ${d.rating.now}, ${ordinal(d.rating.rank)} of ${d.rating.of}`, svg: rating(d.rating), note: `${d.rating.now} now, ${ordinal(d.rating.rank)} of ${d.rating.of}`, sample: `${d.rating.series.length} matches, ${a}${!b || a === b ? '' : `–${b.slice(2)}`}`, about: { what: 'Elo: a side gains for a win and loses for a defeat, more when it was the less likely result. It counts every match, not only those against the sides it is ranked with.' } });

  // The XI: who is in the game when, or the last side out against the others who could be in it.
  const reg = regulars(d); const n = d.batting_overs?.overs?.length || d.bowling_overs?.overs?.length || 0;
  if (reg.length > 5 && n >= 20) {
    const keys = [{ name: 'batting', mark: 'a' }, { name: 'bowling', mark: 'b' }]; const slot = (r) => xi?.slots.find((s) => s.holder === r.name) || null;
    const one = { name: 'Regulars', svg: innings(reg, n), note: 'stronger: more of the over', keys, hits: rows(reg.map((r) => player(r.name)), 40, 18), sample };
    const views = [one]; if (xi?.slots?.length) views.push({ ...lastXI(xi), hits: rows(xi.slots.map((s) => (s.contenders?.length ? { label: `${s.holder}: who else fits`, onClick: () => onSlot(s.n) } : player(s.holder))), 44) });
    const start = view === 'last' && views.length > 1 ? 1 : 0;
    add({ id: 'the-xi', title: 'The XI', claim: 'Who is in the game when', ...one, views, start, onView, slot, about: { what: `Regulars: whoever batted most often in each spot, then the busiest bowlers.${n > 20 ? ' Overs are in fives.' : ''}${views.length > 1 ? ` Last XI: the side v ${xi.last_opponent}; touch a player for who else fits.` : ''}` } });
    views.forEach((v, i) => { v.claim = i ? 'The last XI against who else fits' : 'Who is in the game when'; });
  }

  const order = d.batting_order || d.order?.rows || [];
  if (order.length > 2) {
    const O = order.map((o) => ({ ...o, n: `${o.position}  ${o.batter}` })); const par = t20 && O.some((o) => o.raa_per_100 != null); const H = 44;
    const L = O.filter((o) => !par || o.raa_per_100 != null);
    add({ id: 'order', title: 'The batting order', claim: 'The batting order', note: par ? 'runs above average per 100 balls' : test ? 'average in that spot' : 'strike rate',
      svg: par ? gaps(L.map((o) => ({ n: `${o.position} ${fit(o.batter, 17)}`, v: o.raa_per_100, text: sign(o.raa_per_100), sure: o.innings >= 10 })), { mid: 'average', left: 236, names: 172, label: L.map((o) => `${o.position} ${o.batter} ${sign(o.raa_per_100)}`).join(', ') })
        : bars(L.map((o) => ({ n: `${o.position} ${o.batter}`, sub: `${o.innings} innings`, v: test ? o.average || 0 : o.strike_rate, c: 'a' })), { format: (v) => (test ? (v ? v.toFixed(1) : '–') : v), label: L.map((o) => `${o.position} ${o.batter}`).join(', ') }),
      ...(test ? { sample: `last ${d.order.tests} Tests` } : {}), hits: rows(L.map((o) => player(o.batter)), par ? 40 : H, par ? 20 : 0), about: { what: `Each spot’s most regular batter.${par ? ' Faded: fewer than 10 innings there.' : ''}` } });
  }

  const T = d.top || {}; const raa = t20 && (T.bat || []).some((r) => r.raa != null);
  if (T.bat?.length) add({ id: 'top', title: 'Best with the bat', note: raa ? 'runs above average (RAA)' : 'runs', sample: `${T.min_balls.bat}+ balls, ${a}${!b || a === b ? '' : `–${b.slice(2)}`}`, hits: rows(T.bat.map((r) => player(r.name)), 44),
    svg: bars(T.bat.map((r) => ({ n: r.name, v: raa ? r.raa || 0 : r.runs, c: raa && r.raa < 0 ? 'bad' : 'good', sub: test ? (r.average == null ? 'never out' : `average ${f1(r.average)}`) : raa ? `${num(r.runs)} at ${r.strike_rate}` : `at ${r.strike_rate}` })), { format: raa ? (v) => sign(v) : num, label: T.bat.map((r) => r.name).join(', ') }) });
  if (T.bowl?.length) {
    add({ id: 'top-bowl', title: test ? 'Best with the ball' : 'Tightest bowlers', note: test ? 'wickets' : 'runs an over; better on the right', sample: `${T.min_balls.bowl}+ balls, ${a}${!b || a === b ? '' : `–${b.slice(2)}`}`, hits: rows(T.bowl.map((r) => player(r.name)), 44),
      svg: test ? bars(T.bowl.map((r) => ({ n: r.name, v: r.wickets, c: 'good', sub: r.average == null ? '' : `average ${f1(r.average)}` })), { label: T.bowl.map((r) => r.name).join(', ') })
        : svg(`0 0 380 ${T.bowl.length * ROW}`, dotRows(T.bowl.map((r) => ({ name: r.name, sub: `${r.wickets} wickets, ${r.dot_percentage}% dots`, v: r.economy })), scale(T.bowl.map((r) => r.economy), -1), f1), T.bowl.map((r) => `${r.name} ${f1(r.economy)}`).join(', ')) });
  }

  if (res) {
    const half = (name, r) => r?.of && { name, won: r.won, lost: r.lost ?? r.of - r.won, ...(test ? { drew: r.drew } : {}) };
    const list = [{ name: 'All', won: d.won, lost: d.lost, ...(test ? { drew: d.drawn } : {}) }, half('Home', res.home), half('Away', res.away), half('Batting first', res.batting_first), half('Chasing', res.chasing), half('Batting second', res.batting_second)].filter(Boolean); const words = test ? 'won–lost–drew' : 'won–lost';
    if (d.won + d.lost) add({ id: 'where-they-win', title: 'Where they win', claim: `Won ${d.won}, lost ${d.lost}${test ? `, drew ${d.drawn}` : ''}`, svg: record(list), note: words });
    if (res.abroad?.length) add({ id: 'abroad', title: 'Away, by country', svg: record(res.abroad.slice(0, 8)), note: words, sample: `${res.away.of} Tests away` });
    if (res.against?.length) add({ id: 'against', title: 'Against each side', svg: record(res.against.slice(0, 8).map((r) => ({ ...r, name: r.name || r.team }))), note: `${words}, most played first` });
  }
  return cards;
};

/* ---- the IPL squad (GET /team-squad) ---- */
const wins = (v) => sign(v, 2);
const board = (p) => { // a chip a player, coloured by the wins they added
  let y = 0; const out = p.groups.map((g) => {
    let x = 0; y += 16; const head = text(0, y, g.label); y += 8;
    const chips = g.players.map((q) => { const v = q.value == null ? '' : wins(q.value); const w = (q.name.length + v.length) * 7.5 + 24; if (x && x + w > 380) { x = 0; y += 36; } const s = `<rect x="${f1(x)}" y="${y}" width="${f1(w)}" height="30" rx="6" fill="${tint(clamp((q.value || 0) / 0.45, -1, 1))}"/>${text(f1(x + 8), y + 20, q.name, INK, 14)}${text(f1(x + w - 8), y + 20, v, 'text-anchor="end" style="fill:var(--ink)"', 13.5)}`; x += w + 6; return s; }).join('');
    y += 42; return head + chips;
  }).join('');
  return svg(`0 0 380 ${y - 6}`, out, p.groups.flatMap((g) => g.players.map((q) => `${q.name} ${q.value == null ? '' : wins(q.value)}`)).join(', '));
};
const template = (p) => {
  const H = 58; const X = (v) => 6 + clamp(v, 0, 100) * 3.68;
  return svg(`0 0 380 ${p.rows.length * H}`, p.rows.map((r, i) => {
    const y = i * H; const ok = r.place >= r.playoff_place;
    return text(0, y + 15, r.label, INK, 14.5) + text(380, y + 15, r.value_text.replace(' · playoff', ', playoff sides').replace(/ avg\b/, '').replace('wkts/4 ov', 'wickets in 4 overs').replace(' SR', ''), 'text-anchor="end"', 12.5)
      + `<line x1="6" x2="374" y1="${y + 31}" y2="${y + 31}" stroke="var(--line)" stroke-width="2"/><path d="M${f1(X(r.playoff_place))} ${y + 23}v16" stroke="var(--ink)" stroke-width="4" stroke-linecap="round"/><circle cx="${f1(X(r.place))}" cy="${y + 31}" r="7" fill="var(--${ok ? 'good' : 'bad'})" stroke="var(--card)" stroke-width="2"/>`;
  }).join(''), p.rows.map((r) => `${r.label}: ${r.value_text}`).join('; '));
};
const value = (p) => {
  const P = p.points; const mx = Math.max(...P.map((q) => q.x)); const V = P.map((q) => q.y); const lo = Math.min(-0.1, ...V); const hi = Math.max(0.1, ...V);
  const X = (v) => 14 + v / mx * 350; const Y = (v) => 28 + (hi - v) / (hi - lo) * 202; const boxes = P.map((q) => [X(q.x) - 6, Y(q.y) - 6, X(q.x) + 6, Y(q.y) + 6]);
  const clear = (q) => q[0] >= 0 && q[2] <= 380 && q[1] >= 0 && q[3] <= 246 && !boxes.some((o) => o[0] < q[2] && o[2] > q[0] && o[1] < q[3] && o[3] > q[1]);
  const rank = (q) => (q.highlight ? 9 : 0) + (q.label ? 4 : 0) + Math.abs(q.y) * 8; // names go where there is room, the telling ones first
  const names = [...P].sort((q, r) => rank(r) - rank(q)).map((q) => {
    const x = X(q.x); const y = Y(q.y); const w = q.short.length * 6.9; const at = [[x + 9, y + 4, 'start'], [x - 9, y + 4, 'end'], [x, y - 10, 'middle'], [x, y + 20, 'middle'], [x - 6, y - 10, 'start'], [x - 6, y + 20, 'start']].find(([tx, ty, s]) => { const l = s === 'start' ? tx : s === 'end' ? tx - w : tx - w / 2; return clear([l, ty - 11, l + w, ty + 3]); });
    if (!at) return ''; const [tx, ty, s] = at; const l = s === 'start' ? tx : s === 'end' ? tx - w : tx - w / 2; boxes.push([l, ty - 11, l + w, ty + 3]); return text(f1(tx), f1(ty), q.short, `text-anchor="${s}" ${q.highlight ? INK : ''}`, 13);
  }).join('');
  return svg('0 0 380 268', `<line x1="4" x2="376" y1="${f1(Y(0))}" y2="${f1(Y(0))}" stroke="var(--ring)"/>${P.map((q) => `<circle cx="${f1(X(q.x))}" cy="${f1(Y(q.y))}" r="6" fill="var(--${q.y < 0 ? 'bad' : 'good'})" stroke="var(--card)" stroke-width="1.5"/>`).join('')}${names}${text(4, 264, 'cheap')}${text(376, 264, `₹${mx} crore`, 'text-anchor="end"')}`, P.map((q) => `${q.name}: ₹${q.x} crore, ${wins(q.y)} wins`).join('; '));
};
const wrap = (s, most = 47) => s.split(' ').reduce((L, w) => { const k = L.length - 1; if ((`${L[k]} ${w}`).trim().length <= most) L[k] = `${L[k]} ${w}`.trim(); else L.push(w); return L; }, ['']);
const calls = (p) => {
  let y = 0; const body = p.cases.map((c, i) => {
    if (i) { y += 6; } const from = y; let s = (i ? `<line x2="380" y1="${y}" y2="${y}" stroke="var(--line)"/>` : '') + text(0, y + 20, c.name, INK, 16) + text(380, y + 20, c.price, `text-anchor="end" ${INK}`, 15); y = from + 26;
    [[c.for, 'good', 'M-5 0h10M0 -5v10'], [c.against, 'bad', 'M-5 0h10']].forEach(([t, k, mark]) => { wrap((t || '').replace(/; costs ₹[\d.]+ crore$/, '').replace(/runs above par/g, 'RAA')).forEach((l, j) => { y += 19; s += (j ? '' : `<path d="${mark}" transform="translate(6 ${y - 5})" stroke="var(--${k})" stroke-width="3" stroke-linecap="round"/>`) + text(20, y, l, '', 14); }); y += 5; });
    return s;
  }).join('');
  return svg(`0 0 380 ${y + 4}`, body, p.cases.map((c) => `${c.name}, ${c.price}. For: ${c.for}. Against: ${c.against}`).join(' '));
};
const FIT = { average: [1, 'average'], strike_rate: [0, 'strike rate'], wickets_per_24: [2, 'wickets in 4 overs'], economy: [1, 'runs an over'] };
const fits = (g) => {
  const [dp, unit] = FIT[g.measure] || [1, '']; const way = g.lower_is_better ? -1 : 1; const L = [...(g.free || []).map((q) => ({ ...q, sub: `${num(q.balls)} IPL balls` })), ...(g.outside || []).map((q) => ({ ...q, sub: `${num(q.balls)} T20 balls` }))].sort((p, q) => way * (q.value - p.value));
  const V = [g.playoff_level, ...(g.squad_value == null ? [] : [g.squad_value]), ...L.map((q) => q.value)]; const X = scale(V, way); const y1 = 22 + L.length * ROW;
  const [p, s] = [X(g.playoff_level), g.squad_value == null ? null : X(g.squad_value)]; const near = s != null && Math.abs(p - s) < 96; const left = s != null && s < p; const mark = (x, w, words, side, colour) => `<line x1="${f1(x)}" x2="${f1(x)}" y1="20" y2="${y1}" stroke="var(--${colour})" stroke-width="${w}" ${colour === 'ink' ? '' : 'stroke-dasharray="4 4"'}/>${text(f1(clamp(x, side === 'middle' ? 45 : 0, side === 'middle' ? 335 : 380)), 13, words, `text-anchor="${side}"`, 13)}`;
  const head = mark(p, 2, `playoff sides ${g.playoff_level.toFixed(dp)}`, near ? (left ? 'start' : 'end') : 'middle', 'ink') + (s == null ? '' : mark(s, 2, `theirs ${g.squad_value.toFixed(dp)}`, near ? (left ? 'end' : 'start') : 'middle', 'lo'));
  const name = g.label.replace('Middle & finishers (5-7)', 'Finishers').replace('Top order (3-4)', 'No. 3–4');
  return { name, claim: `${name}: who fits?`, note: `${unit}; better on the right`, hits: L.length ? { from: 22 / (y1 + 2), to: y1 / (y1 + 2), items: L.map((q) => ({ label: q.name, to: playerHref(q.name) })) } : null,
    svg: L.length ? svg(`0 0 380 ${y1 + 2}`, head + dotRows(L.map((q) => ({ name: q.name, sub: q.sub, v: q.value, c: way * (q.value - g.playoff_level) >= 0 ? 'good' : 'bad' })), X, (v) => v.toFixed(dp), 22), L.map((q) => `${q.name} ${q.value.toFixed(dp)}`).join(', ')) : svg('0 0 380 40', text(0, 24, 'Nobody in the auction pool does it yet', '', 14.5)) };
};

const surname = (n) => call(n).split(' ').slice(-1)[0];
export const squadCards = (d) => {
  const by = Object.fromEntries((d.cards || []).map((c) => [c.id, c])); const out = []; const asOf = `as of ${day(d.as_of)}`;
  const add = (id, k, title, draw, note, more = {}) => { const c = by[k]; if (!c) return; out.push({ id, title, claim: title, svg: draw(c.payload), note, sample: asOf, ...more }); };
  const deals = (d.deals || []).map((q) => `${q.ins.map(surname).join(', ')} in, ${q.outs.map(surname).join(', ')} out${/awaiting/.test(q.source || '') ? ' (awaiting BCCI)' : ''}`).join('; ');
  add('squad', 'board', 'The squad', board, 'wins added, IPL 2025–26', { extra: deals || null, about: { what: `Win probability added (WPA) with bat and ball at any IPL side; 1 is a match won. ${by.board?.sample.split(' · ').pop() || ''}.` } });
  add('squad-template', 'template', 'Against the sides that win', template, 'place among IPL sides, 2023–26; best on the right', { keys: [{ name: 'playoff sides', mark: 'bar' }, { name: 'at that level', mark: 'good' }, { name: 'short of it', mark: 'bad' }], about: { what: `Each job in the side, on IPL 2024–26 form at any side. ${(by.template?.payload.rows || []).map((r) => `${r.label}: ${r.holders}`).join('. ')}.` } });
  add('squad-value', 'value', 'Worth the price?', value, 'up: more wins added; right: dearer', { about: { what: '2026 squad prices (Cricbuzz) against win probability added (WPA) in IPL 2025–26.' } });
  add('squad-cases', 'cases', 'Three calls', calls, 'RAA: runs above average', {});
  const F = (d.fits || []).slice(0, 4).map(fits);
  if (F.length) out.push({ id: 'fits', title: 'Who fits the gaps', claim: 'Who fits the gaps', ...F[0], views: F, sample: `auction pool, ${asOf}`, about: { what: 'From the auction pool: IPL record first, then all T20s, which are not adjusted for the standard of the league.' } });
  return out;
};
