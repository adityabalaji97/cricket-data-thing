import { getTeamAbbr } from '../../utils/teamAbbreviations';
import { catchMap } from './fieldingCards';
import { LENGTHS, LINES, bars, num, ordinal, pitch, shadeAverage, shadeRate, sign, wheel } from './kit';
import { call } from './names';
import { cloud, lately, stand } from './playerDraw';

/**
 * The player page's pictures, from GET /player-page, the answer first: {id, part, title, claim, svg | views, keys, note, sample} for Card.
 * Teal is the player; blue is better for them than usual and red worse; the usual is the pool's, those with the most balls.
 */
export const PARTS = [['worth', 'How good'], ['when', 'When'], ['against', 'Weak spots'], ['scoring', 'Runs'], ['field', 'Field']];
/** Links to the cards of the old page land on the picture that shows the same thing. */
export const MOVED = { start: 'when', phases: 'when', hands: 'when', 'bowling-types': 'against', 'pace-map': 'against', pitch: 'against', dismissals: 'outs', wickets: 'outs', 'shot-mix': 'scoring',
  'scoring-against': 'scoring', 'shots-against': 'scoring', 'plays-like': 'like', fielding: 'field' };

const WEDGE = { 1: 7, 2: 6, 3: 5, 4: 4, 5: 3, 6: 2, 7: 1, 8: 0 };
const SHOT = { PULL_HOOK: 'Pull, hook', CUT: 'Cut', DRIVE: 'Drive', FLICK_GLANCE: 'Flick, glance', SWEEP: 'Sweep', REVERSE: 'Reverse', RAMP_SCOOP: 'Ramp, scoop', SLOG: 'Slog', WORK_PUSH: 'Push, dab' };
const TYPE = [['rap', 'Right-arm pace', 'pace'], ['lap', 'Left-arm pace', 'pace'], ['off', 'Off spin', 'spin'], ['leg', 'Leg spin', 'spin'], ['sla', 'Left-arm orthodox', 'spin'], ['lws', 'Left-arm wrist', 'spin']];
const NAME = { powerplay: 'Powerplay', middle: 'Middle', death: 'Death', new: 'New ball', old: 'Old ball', 'pace bowler': 'v pace', 'spin bowler': 'v spin', RHB: 'v right-handers', LHB: 'v left-handers', 1: 'First innings', 2: 'Second innings', home: 'Home', away: 'Away' };
const LONG = { powerplay: 'in the powerplay', middle: 'in the middle overs', death: 'at the death', new: 'with the new ball', old: 'with the old ball', 'pace bowler': 'against pace', 'spin bowler': 'against spin', RHB: 'against right-handers', LHB: 'against left-handers' };
const short = (t) => { const s = getTeamAbbr(t); return s && s.length < 5 ? s : (t || '').slice(0, 3).toUpperCase(); };
const median = (l) => { const s = l.filter((v) => v != null).sort((a, b) => a - b); return s[Math.floor(s.length / 2)]; };
export const FMT = { T20: 'T20s', ODI: 'ODIs', TEST: 'Tests' };

/** Only what luck wouldn't explain is said to add or cost. */
const wins = (v, e) => (Math.abs(v) < e ? 'Close to even' : v > 0 ? 'Adds wins' : 'Costs wins');

export const playerCards = (d) => {
  if (!d.me) return [];
  const bat = d.role === 'bat'; const t20 = d.format === 'T20'; const test = d.format === 'TEST'; const p = d.me; const who = call(d.name); const crowd = bat ? 'batters' : 'bowlers';
  const scope = `${d.scope === 'strong' ? 'strong sides' : test ? '' : 'all games'}`; const to = (d.end || new Date().toISOString()).slice(0, 4); const from = `${d.since}`.slice(0, 4); const span = from === to ? from : `${from}\u2060–\u2060${to.slice(2)}`; const S = [`${num(p.all.b)} balls`, scope, span].filter(Boolean).join(', ');
  const main = d.main; const low = main === 'ec' || (main === 'av' && !bat); const show = (v) => (main === 'im' ? sign(v) : main === 'ec' ? v.toFixed(1) : v.toFixed(main === 'av' ? 1 : 0)); const unit = { im: 'Impact, 100 balls', sr: 'strike rate', ec: 'runs an over', av: 'average' }[main];
  const luck = (f) => ({ im: 196 * (f.sdi || 0) / Math.sqrt(f.b), sr: 196 * f.sd / Math.sqrt(f.b), ec: 11.76 * f.sd / Math.sqrt(f.b), av: f.w ? f.av * 1.96 / Math.sqrt(f.w) : 0 }[main]);
  const few = (b, w) => (main === 'av' ? w < 10 : b < 120); const odi = d.format === 'ODI';
  const R = p.rank; const a = p.all; const [xk, yk] = t20 ? ['raa', 'waa'] : bat ? ['sr', 'av'] : ['ec', 'bw']; const ix = d.axes.indexOf(xk) + 1; const iy = d.axes.indexOf(yk) + 1;
  const words = t20 ? (bat ? { right: 'scores faster than par', up: 'harder to get out' } : { right: 'saves more runs', up: 'takes more wickets' }) : bat ? { right: 'scores faster', up: 'higher average' } : { right: 'fewer runs an over', up: 'quicker wickets' };
  words.show = (v, on) => (t20 ? sign(v, on === 'y' ? 1 : 0) : on === 'x' && !bat ? v.toFixed(1) : v.toFixed(0)); const key = t20 ? 'wpa' : odi ? (bat ? 'sr' : 'ec') : 'av'; const place = d.ranked && R[key] ? `${ordinal(R[key][0])} of ${R[key][1]} ${crowd}` : '';
  const title = d.headline;
  const o = d.other; const says = [d.says.best && ['Best', d.says.best, 'good'], d.says.weakest && ['Weakest', d.says.weakest, 'bad']].filter(Boolean);
  const figs = t20 ? (bat ? [[sign(a.wpa, 1), 'wins added'], [Math.round(a.sr), 'strike rate'], [a.av?.toFixed(0) ?? '–', 'average']] : [[sign(a.wpa, 1), 'wins added'], [a.ec.toFixed(1), 'an over'], [a.bw?.toFixed(0) ?? '–', 'balls a wicket']])
    : bat ? [[num(a.r), 'runs'], [a.av.toFixed(1), 'average'], [Math.round(a.sr), 'strike rate']] : [[num(a.w), 'wickets'], [a.av.toFixed(1), 'average'], [a.ec.toFixed(1), 'an over']];
  const worth = { id: 'worth', part: 'worth', title, what: [t20 ? `${sign(a.wpa, 1)} wins added` : figs.slice(bat ? 1 : 0, 2).map(([v, n]) => `${v} ${n}`).join(', '), place].filter(Boolean).join(': '), claim: /^[A-Z]/.test(title) ? `${who} ${title[0].toLowerCase()}${title.slice(1)}` : `${who}: ${title}`, figs, keys: [{ name: who, mark: 'past' }, { name: `the ${d.peers.length} ${crowd} with most balls`, mark: 'lo' }], sample: S, says: says.map(([w, [n, v, u], c]) => ({ w, c, text: `${LONG[n]}: ${show(v)}, usually ${show(u)}` })),
    second: o && { role: o.role, text: t20 && o.rank.wpa ? `${o.role === 'bat' ? 'With the bat' : 'With the ball'}, ${wins(o.all.wpa, 1.96 * o.all.sdw * Math.sqrt(o.all.b)).toLowerCase()}: ${ordinal(o.rank.wpa[0])} of ${o.rank.wpa[1]}` : `${o.role === 'bat' ? 'With the bat' : 'With the ball'}, averages ${o.all.av?.toFixed(1)}: ${ordinal(o.rank.av?.[0] || 0)} of ${o.rank.av?.[1]}` },
    about: { what: `Better is right and up. The cross is how far luck could move ${who}${place ? `: anywhere from ${ordinal(R[key][2])} to ${ordinal(R[key][3])}` : ''}. The dashed lines are the middle player.` },
    svg: cloud({ x: a[xk], y: a[yk] ?? 0, ex: p.e[xk] || 0, ey: p.e[yk] || 0, name: who }, d.peers.map((q) => [q[ix], q[iy]]).filter((q) => q[0] != null && q[1] != null), words, { hollow: !d.ranked, flipX: !t20 && !bat, flipY: !t20 && !bat, label: title }) };

  const ref = { im: median(d.peers.map((q) => q[4])), sr: median(d.peers.map((q) => q[1])), ec: median(d.peers.map((q) => q[1])), av: bat ? median(d.peers.map((q) => q[2])) : median(d.peers.map((q) => (q[1] && q[2] ? q[1] * q[2] / 6 : null))) }[main];
  const yearly = p.years.filter((y) => y[1] >= 12).map(([y, b, r, w, im]) => { const v = { im, sr: 100 * r / b, ec: 6 * r / b, av: w ? r / w : null }[main]; const e = { im: 196 * (a.sdi || 0) / Math.sqrt(b), sr: 196 * a.sd / Math.sqrt(b), ec: 11.76 * a.sd / Math.sqrt(b), av: w ? v * 1.96 / Math.sqrt(w) : 0 }[main]; return v == null ? null : { n: `${y}`, sub: main === 'av' ? `${w} ${bat ? 'outs' : 'wickets'}` : `${num(b)} balls`, v, e, mid: ref, t: show(v), few: few(b, w) }; }).filter(Boolean);
  const years = { id: 'years', part: 'worth', title: 'Year by year', keys: [{ name: who, mark: 'past' }, { name: 'usual', mark: 'bar' }], note: unit, sample: S, svg: stand(yearly, { low, label: 'by year' }) };
  const games = d.recent; const last = { id: 'recent', part: 'worth', title: `Last ${games.length} games`, keys: t20 ? [{ name: 'helped win', mark: 'good' }, { name: 'hurt', mark: 'bad' }] : undefined, note: bat ? 'runs, balls under' : 'wickets, runs under', sample: `every ${FMT[d.format].slice(0, -1)}`,
    svg: lately(games.map((g) => ({ h: bat ? g.r : g.w, top: bat ? `${g.r}${g.w ? '' : '*'}` : `${g.w}`, under: bat ? `(${g.b})` : `${g.r}`, v: short(g.v), tone: g.wpa })), 'recent games') };
  const part = (rows, src) => rows.filter((k) => src[k] && src[k][main] != null && src[k].b >= (test ? 120 : 30)).map((k) => { const f = src[k]; return { n: NAME[k], sub: main === 'av' ? `${f.w} ${bat ? 'outs' : 'wickets'}` : `${num(f.b)} balls`, v: f[main], e: luck(f), mid: d.mid[k], t: show(f[main]), few: few(f.b, f.w) }; });
  const views = [['Phase', part(test ? ['new', 'old'] : ['powerplay', 'middle', 'death'], p.phase)], [bat ? 'Pace, spin' : 'Left, right', part(bat ? ['pace bowler', 'spin bowler'] : ['RHB', 'LHB'], p.side)]];
  if (bat && Object.keys(d.stages).length) views.push(['Start', ['1-10', '11-20', '21-30', '31+'].filter((k) => d.stages[k]?.[0] >= 60).map((k) => { const [b, r, , im, sd] = d.stages[k]; const u = d.usual.stages[k]; const v = t20 ? im : 100 * r / b; return { n: `Balls ${k.replace('-', ' to ')}`, sub: `${num(b)} balls`, v, e: t20 ? 196 * sd / Math.sqrt(b) : 196 * a.sd / Math.sqrt(b), mid: t20 ? u[3] : 100 * u[1] / u[0], t: show(v), few: b < 120 }; })]);
  views.push([test ? 'Home, away' : 'Innings', part(test ? ['home', 'away'] : ['1', '2'], p.inn)]);
  const when = { id: 'when', part: 'when', title: `When ${who} is best and worst`, keys: years.keys, note: unit, sample: S, views: views.filter((v) => v[1].length > 1).map(([name, rows]) => ({ name, svg: stand(rows, { low, label: name }) })) };

  // Coloured from the player's side: blue is better for them than for the pool on the same ball, area or shot.
  const way = bat ? 1 : -1; const tone = (v, u, b, scale) => way * shadeRate(v, u, b, scale, a.sd);
  const grid = (k) => { const rows = d.cells[k]; if (!rows?.length) return null; const M = Object.fromEntries(rows.map((q) => [`${q[0]}|${q[1]}`, q]));
    return pitch((l, n) => { const q = M[`${LINES[l]}|${LENGTHS[n]}`]; const u = d.usual.cells[`${k} bowler|${LINES[l]}|${LENGTHS[n]}`]; if (!q || !u) return null; const [, , b, r, w] = q; const sr = 100 * r / b; const us = 100 * u[1] / u[0]; if (test) { const av = w ? r / w : null; return { v: av == null ? '–' : av.toFixed(0), sub: num(b), tone: av == null ? 0 : u[2] < 5 || !av ? 0 : way * shadeAverage(av, u[1] / u[2], w), outs: w }; } return { v: bat ? Math.round(sr) : (6 * r / b).toFixed(1), sub: num(b), tone: tone(sr, us, b, 60), outs: w }; }, { hand: bat ? p.hand : 'RHB', scale: test && bat ? ['below usual', 'above'] : bat ? ['slower', 'faster'] : test ? ['above usual', 'below'] : ['dearer', 'cheaper'], label: `${k} by line and length` }); };
  const types = bat && TYPE.filter(([k]) => p.types[k]?.[0] >= (test ? 120 : 40)).map(([k, n, kind]) => { const [b, r, w, im] = p.types[k]; const f = p.side[`${kind} bowler`]; const v = { im: im == null ? null : 100 * im / b, sr: 100 * r / b, av: w ? r / w : null }[main]; const e = { im: 196 * (f.sdi || 0) / Math.sqrt(b), sr: 196 * f.sd / Math.sqrt(b), av: w ? v * 1.96 / Math.sqrt(w) : 0 }[main]; return v == null ? null : { n, sub: main === 'av' ? `${w} outs` : `${num(b)} balls`, v, e, mid: ((q) => (!q ? null : { im: q[3] == null ? null : 100 * q[3] / q[0], sr: 100 * q[1] / q[0], av: q[2] ? q[1] / q[2] : null }[main]))(d.usual.types[k]), t: show(v), few: few(b, w) }; }).filter(Boolean);
  const gv = [bat && types.length > 1 && { name: 'By type', keys: years.keys, note: unit, svg: stand(types, { low, label: 'by type of bowling' }) }, grid('pace') && { name: bat ? 'Pace' : 'Where', keys: undefined, note: `${test ? 'average' : bat ? 'strike rate' : 'an over'}, × ${bat ? 'out' : 'wicket'}, pale: small or unsure`, svg: grid('pace') }, grid('spin') && { name: bat ? 'Spin' : 'Where', keys: undefined, note: `${test ? 'average' : bat ? 'strike rate' : 'an over'}, × ${bat ? 'out' : 'wicket'}, pale: small or unsure`, svg: grid('spin') }].filter(Boolean);
  const against = gv.length > 0 && { id: 'against', part: 'against', title: bat ? `How to bowl to ${who}` : `Where ${who} bowls`, sample: S, views: gv };
  const ways = Object.entries(d.outs).filter(([k]) => bat || k !== 'Run out'); const all = ways.reduce((t, [, n]) => t + n, 0); const U = Object.entries(d.usual.outs).filter(([k]) => bat || k !== 'Run out'); const allU = U.reduce((t, [, n]) => t + n, 0);
  const how = all >= 10 && { id: 'outs', part: 'against', title: bat ? `How ${who} gets out` : `How ${who} takes wickets`, note: 'share of wickets', sample: `${all} ${bat ? 'times out' : 'wickets'}, ${span}`,
    svg: bars(['Caught', 'Bowled', 'LBW', 'Stumped', 'Run out'].filter((k) => (bat || k !== 'Run out') && (d.outs[k] || (d.usual.outs[k] || 0) / allU > 0.02)).map((k) => ({ n: k, sub: `usually ${Math.round(100 * (d.usual.outs[k] || 0) / allU)}%`, v: 100 * (d.outs[k] || 0) / all, c: 'r2' })), { format: (v) => `${Math.round(v)}%`, label: 'ways out' }) };
  const area = (h, kind) => { // kind: pace or spin only
    const z = {}; const U = {}; d.zones[h].forEach(([q, k, b, r]) => { if (kind && k !== kind) return; const m = z[q] || (z[q] = [0, 0]); m[0] += b; m[1] += r; const u = d.usual.zones[`${h}|${k} bowler|${q}`]; if (u) { const x = U[q] || (U[q] = [0, 0]); x[0] += b; x[1] += b * u[1] / u[0]; } }); // the usual, at this player's mix of pace and spin
    const total = Object.values(z).reduce((t, q) => t + q[1], 0); if (!total || Object.values(z).reduce((t, q) => t + q[0], 0) < 100) return null; const w = Array.from({ length: 8 }, () => ({ size: 0, tone: 0 }));
    Object.entries(z).forEach(([q, [b, r]]) => { if (b >= 6) w[WEDGE[q]] = { size: r, tone: U[q]?.[0] ? tone(100 * r / b, 100 * U[q][1] / U[q][0], b, 45) : 0 }; }); const c = d.caught[h];
    return wheel(w, `Runs by area${kind ? ` against ${kind}` : ''}, and where the catches went`, { hand: h, total, catches: (c?.at || []).filter((q) => !kind || q[2] === kind), scale: bat ? ['slower than usual', 'faster'] : ['costs more than usual', 'less'] }).replace(/>(\d+) caught</, (m, n) => (!kind && +n < c.all ? `>${n} of ${c.all} caught<` : m));
  };
  const hands = Object.keys(d.zones).sort((x) => (x === 'RHB' ? -1 : 1)); const wheels = bat ? [['Areas', p.hand in d.zones ? p.hand : hands[0]], ['v pace', p.hand in d.zones ? p.hand : hands[0], 'pace'], ['v spin', p.hand in d.zones ? p.hand : hands[0], 'spin']] : hands.map((h) => [h === 'RHB' ? 'Right-handers' : 'Left-handers', h]);
  const wv = wheels.filter(([, h]) => h).map(([name, h, kind]) => ({ name, keys: undefined, note: 'size: runs, pale: small or unsure', svg: area(h, kind) })).filter((v) => v.svg);
  const kindShare = (k) => (p.side[`${k} bowler`]?.b || 0) / a.b; const shots = p.shots.filter(([k, b]) => SHOT[k] && b >= 60).sort((x, y) => y[2] - x[2]).slice(0, 7).map(([k, b, r]) => { const own = bat ? [['pace', kindShare('pace')], ['spin', kindShare('spin')]] : [[d.cells.pace && !(d.cells.spin?.length > d.cells.pace.length) ? 'pace' : 'spin', 1]]; let u = 0; let t = 0; own.forEach(([q, s]) => { const x = d.usual.shots[`${q} bowler|${k}`]; if (x) { u += s * 100 * x[1] / x[0]; t += s; } }); const v = 100 * r / b; return { n: SHOT[k], sub: `${Math.round(100 * r / a.r)}% of runs`, v, e: 196 * a.sd / Math.sqrt(b), mid: t ? u / t : null, t: `${Math.round(v)}`, few: b < 60 }; });
  if (shots.length > 2) wv.push({ name: 'Shots', keys: [{ name: who, mark: 'past' }, { name: `the same shot ${bat ? 'by others' : 'off others'}`, mark: 'bar' }], note: 'strike rate', svg: stand(shots, { low: !bat, label: 'by shot' }) });
  const scoring = wv.length > 0 && { id: 'scoring', part: 'scoring', title: bat ? `Where ${who} scores and is caught` : `Where ${who} is hit`, sample: S, views: wv };
  const f = d.field; const fl = f?.map?.points?.length > 4 && f.map.bands && { id: 'field', part: 'field', title: `${num(f.catches)} career catches, ${f.per_match.toFixed(1)} a game`, note: '', sample: `every ${FMT[d.format].slice(0, -1)} since ${f.since}`, svg: catchMap(f.map.points, f.map.bands) };
  return [worth, last, years, when, against, how, scoring, fl].filter(Boolean).map((c) => ({ claim: `${d.name}: ${c.title}`, note: '', ...c }));
};
