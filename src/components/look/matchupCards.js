import { getMirroredZone } from '../../utils/wagonZones';
import { INK, LENGTHS, LINES, bars, clamp, figures, lines, num, outs, pitch, sign, svg, text, wheel } from './kit';

/** The batter v bowler page's pictures, from GET /matchup. Same card shape as groundCards.js. Blue (good) is the batter and red (bad) the bowler, everywhere. */

// "Sharma" could be anyone: the first name where many share the surname, unless it is only initials.
const SHARED = new Set(['Sharma', 'Singh', 'Khan', 'Kumar', 'Patel', 'Ali', 'Ahmed', 'Yadav', 'Iyer', 'Malik', 'Shah', 'Hussain', 'Smith', 'Williams', 'Jones', 'Mohammad', 'Rahman', 'Islam', 'Hasan', 'Pandya', 'Marsh', 'Azam', 'Afridi', 'Zaman', 'Ashraf', 'Jadhav']);
export const call = (name) => {
  const w = (name || '').split(' '); const last = w[w.length - 1];
  if (w.length > 2 && /^(de|du|van|der)$/i.test(w[w.length - 2])) return w.slice(1).join(' ');
  if (!SHARED.has(last) || w.length < 2) return last;
  return /^[A-Z]{1,3}$/.test(w[0]) || last === 'Smith' || last === 'Marsh' ? name : w[0];
};

const MEASURES = [ // key, name, decimals, unit, narrowest span worth drawing apart
  ['average', 'Average', 1, '', 16], ['strike_rate', 'Strike rate', 0, '', 30], ['dot_percentage', 'Dots', 0, '%', 14],
  ['boundary_percentage', 'Boundaries', 0, '%', 10], ['false_shot_percentage', 'False shots', 0, '%', 12], ['balls_per_dismissal', 'Balls a wicket', 0, '', 14],
];

/** One line a row, every number on its own marker: the white bar is when they meet, the dots what each is used to. rows: [{name, o, a, b, X, f, under, sub, crosses}];
    under: they meet it less than this, so the bar is hollow. */
const FROM = 118; const TO = 366;
const tracks = (rows, label) => {
  const H = 56;
  return svg(`0 0 380 ${rows.length * H}`, rows.map(({ name, o, a, b, X, f, under, sub, crosses }, i) => {
    const y = i * H; const near = Math.abs(X(a) - X(b)) < 11 ? 4.5 : 0; // close dots sit one over the other
    const dot = (v, c) => `<circle cx="${X(v).toFixed(1)}" cy="${y + 28 + (c === 'good' ? -near : near)}" r="${near ? 5 : 6.5}" fill="var(--${c})" stroke="var(--card)" stroke-width="2"/>`;
    // The two usual figures sit under their dots, nudged apart when the dots are close.
    const low = [[X(a), a, 'good'], [X(b), b, 'bad']].sort((p, q) => p[0] - q[0]); const push = Math.max(0, 40 - (low[1][0] - low[0][0])) / 2;
    low[0][0] -= push; low[1][0] += push; const at = X(o ?? under);
    return text(0, y + (sub ? 26 : 33), name, INK, 14.5) + (sub ? text(0, y + 43, sub, '', 13) : '') + (crosses ? outs(76 + Math.min(crosses, 4) * 4.5, y + 38.5, crosses, 36) : '') + text(Math.min(at, 362).toFixed(1), y + 14, o == null ? `<${f(Math.ceil(under))}` : f(o), `text-anchor="middle" ${INK}`, 16)
      + `<line x1="${FROM}" x2="${TO}" y1="${y + 28}" y2="${y + 28}" stroke="var(--line)" stroke-width="2"/>${dot(a, 'good')}${dot(b, 'bad')}`
      + (o == null ? `<rect x="${(at - 3).toFixed(1)}" y="${y + 18.5}" width="6" height="19" rx="3" fill="var(--card)" stroke="var(--ink)" stroke-width="1.8"/>` : `<path d="M${at.toFixed(1)} ${y + 20}v16" stroke="var(--ink)" stroke-width="4" stroke-linecap="round"/>`)
      + low.map(([x, v, c]) => text(x.toFixed(1), y + 49, f(v), `text-anchor="middle" font-weight="600" style="fill:var(--${c}-t)"`)).join('');
  }).join(''), label);
};

/** Each measure on its own scale, more on the right. */
const usual = (d, bat, bowl) => {
  const [o, a, b] = [d.overall, d.batter_usual, d.bowler_usual];
  const rows = MEASURES.filter(([k]) => [o, a, b].every((q) => q[k] != null));
  return !rows.length ? '' : tracks(rows.map(([k, name, dp, unit, span]) => {
    const V = [a[k], b[k], o[k]]; const wide = Math.max(...V) - Math.min(...V);
    const extra = Math.max(0, span - wide) / 2; const lo = Math.min(...V) - extra; const hi = Math.max(...V) + extra; const pad = (hi - lo) * 0.08;
    return { name, o: o[k], a: a[k], b: b[k], f: (v) => v.toFixed(dp) + unit, X: (v) => FROM + (v - lo + pad) / (hi - lo + 2 * pad) * (TO - FROM) };
  }), rows.map(([k, name, dp]) => `${name} ${o[k].toFixed(dp)}, ${bat} usually ${a[k].toFixed(dp)}, ${bowl} usually ${b[k].toFixed(dp)}`).join('; '));
};

const SHOT = { PULL_HOOK: ['Pull, hook', 'pulls'], CUT: ['Cut', 'cuts'], DRIVE: ['Drive', 'drives'], FLICK_GLANCE: ['Flick, glance', 'flicks'], SWEEP: ['Sweep', 'sweeps'], REVERSE: ['Reverse', 'reverses'],
  RAMP_SCOOP: ['Ramp, scoop', 'ramps'], SLOG: ['Slog', 'slogs'], WORK_PUSH: ['Push, dab', 'pushes'], DEFENCE: ['Defence', 'blocks'], LEAVE: ['Leave', 'leaves'] };
/** The shots played, all on one scale of balls, the ones clearly off somebody's usual first. */
const shotCard = (mix, bat, bowl) => {
  const gap = (r) => (r.share == null ? mix.under / 2 : r.share); const far = (r) => Math.abs(gap(r) - r.batter) + Math.abs(gap(r) - r.bowler);
  const rows = mix.rows.filter((r) => r.share != null || r.more.some(Boolean)).sort((p, q) => q.more.filter(Boolean).length - p.more.filter(Boolean).length || far(q) - far(p)).slice(0, 7);
  const max = Math.max(...rows.flatMap((r) => [r.share || 0, r.batter, r.bowler, r.share == null ? mix.under : 0])); const X = (v) => FROM + 8 + v / max * (TO - FROM - 16);
  const top = rows.find((r) => r.more[0] && r.more[0] === r.more[1] && Math.min(Math.abs(gap(r) - r.batter), Math.abs(gap(r) - r.bowler)) >= 5); const name = (r) => SHOT[r.shot][0];
  return { claim: top ? `${top.more[0] > 0 ? 'More' : 'Fewer'} ${SHOT[top.shot][1]} than either is used to` : `The shots ${bat} plays to ${bowl}`,
    svg: tracks(rows.map((r) => ({ name: name(r), o: r.share, a: r.batter, b: r.bowler, under: mix.under, sub: r.runs == null ? '' : `${r.runs} off ${r.balls}`, crosses: r.wickets, X, f: (v) => `${Math.round(v)}%` })),
      rows.map((r) => `${name(r)} ${r.share == null ? `under ${Math.ceil(mix.under)}` : r.share}%${r.runs == null ? '' : ` (${r.runs} off ${r.balls}, ${r.wickets} out)`}, ${bat} usually ${r.batter}%, ${bowl} usually faces ${r.bowler}%`).join('; ')) };
};

/** Runs a year with a cross for every time out and the balls under it, the empty years kept. */
const byYear = (years) => {
  const all = []; for (let y = years[0].year; y <= years[years.length - 1].year; y += 1) all.push(years.find((q) => q.year === y) || { year: y, runs: 0, balls: 0, wickets: 0 });
  const max = Math.max(...all.map((y) => y.runs), 1); const most = Math.max(...all.map((y) => y.wickets)); const w = 372 / all.length;
  const step = Math.min(13, 60 / Math.max(1, most)); const many = all.length > 9;
  return svg('0 0 380 206', `<line x1="4" x2="376" y1="166" y2="166" stroke="var(--ring)"/>${all.map((y, i) => {
    const x = 4 + i * w + w / 2; const h = y.balls ? Math.max(2, y.runs / max * 82) : 0; const bw = Math.min(34, w - 5);
    let s = !y.balls ? text(x.toFixed(1), 160, '–', 'text-anchor="middle"') : h ? `<rect x="${(x - bw / 2).toFixed(1)}" width="${bw.toFixed(1)}" y="${(166 - h).toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="var(--good)"/>${text(x.toFixed(1), (161 - h).toFixed(1), y.runs, `text-anchor="middle" ${INK}`, many ? 13 : 14)}` : '';
    for (let k = 0; k < y.wickets; k += 1) s += `<path d="M${(x - 4).toFixed(1)} ${(138 - h - k * step).toFixed(1)}l8 8m0 -8l-8 8" stroke="var(--ink)" stroke-width="2.2" stroke-linecap="round"/>`;
    return s + (many && i % 2 ? '' : text(x.toFixed(1), 184, `’${String(y.year).slice(2)}`, 'text-anchor="middle"', 13)) + (y.balls ? text(x.toFixed(1), 201, y.balls, 'text-anchor="middle"', 12.5) : '');
  }).join('')}`, years.map((y) => `${y.year}: ${y.runs} off ${y.balls}, out ${y.wickets}`).join('; '));
};

// Fewest balls that make a square. The feed's licence keeps out anything under six; a Test average needs more to mean something.
const LEAST = { TEST: 15 }; const least = (f) => LEAST[f] || 6;
const RATES_FROM = 30; // balls between them before a rate is set against a usual one
const LINES_UP_TO = 250; // scoring shots; past this the areas come first

export const matchupCards = (d) => {
  const o = d.overall; const bat = call(d.batter); const bowl = call(d.bowler); const test = d.format === 'TEST'; const cards = [];
  const who = `${bat} v ${bowl}`; const sample = `${num(o.balls)} balls, ${d.since}${d.until === d.since ? '' : `–${String(d.until).slice(2)}`}`;
  const add = (c) => { if (c.svg || c.figs) cards.push({ sample, claim: c.title, ...c }); };

  // T20s lead with what it was worth; the other formats have no par, so the scorebook leads.
  const rated = o.impact != null && o.raa != null && o.wpa != null; const only = o.wickets === 1 && d.dismissals?.length === 1 ? d.dismissals[0].how : '';
  const worth = [[sign(o.impact), 'Impact'], [sign(o.raa), 'RAA'], ...(o.waa == null ? [] : [[sign(o.waa, 1), 'WAA']]), [`${sign(100 * o.wpa)}%`, 'win chance']];
  const book = [[num(o.runs), 'runs'], [num(o.balls), 'balls'], ...(test ? [[o.average == null ? '–' : o.average.toFixed(1), 'average']] : [[Math.round(o.strike_rate), 'strike rate']]), [o.wickets, only ? `out, ${only === 'LBW' ? only : only.toLowerCase()}` : 'out']];
  const more = [...(o.dots == null ? [] : [[num(o.dots), 'dots']]), [o.fours, o.fours === 1 ? 'four' : 'fours'], [o.sixes, o.sixes === 1 ? 'six' : 'sixes'], [o.innings, 'innings']];
  add({ id: 'matchup', title: 'What it adds up to', claim: rated ? `${bat} ${sign(o.impact)} Impact off ${bowl}` : o.wickets > 2 ? `${bowl} gets ${bat} every ${Math.round(o.balls / o.wickets)} balls` : `${['Never out', 'Out once', 'Out twice'][o.wickets]} in ${num(o.balls)} ${o.balls === 1 ? 'ball' : 'balls'}`,
    svg: figures(rated ? worth : book, rated ? book : more, [...(rated ? worth : []), ...book, ...(rated ? [] : more)].map(([v, n]) => `${v} ${n}`).join(', ')),
    note: [...(rated ? [`${o.innings} innings, ${o.fours} ${o.fours === 1 ? 'four' : 'fours'}, ${o.sixes} ${o.sixes === 1 ? 'six' : 'sixes'}`] : []), ...(d.format === 'T20' && d.since < 2015 ? ['Impact from 2015'] : [])].join('; '),
    about: rated ? { what: `From ${bat}’s side, against an average batter in the same state of the game: RAA is the extra runs, WAA the wickets saved, and Impact, in runs, counts what both were worth to the total. Win chance is the total swing; 100% is a match won.` } : null });

  // The bar is this pair; the dots are what each is used to.
  const keys = o.balls >= RATES_FROM && d.batter_usual && d.bowler_usual ? [{ name: `${bat} v ${d.batter_usual.against}`, mark: 'good' }, { name: `${bowl} v ${d.bowler_usual.against}`, mark: 'bad' }, { name: who, mark: 'bar' }] : null;
  if (keys) {
    add({ id: 'usual', title: 'Against what each is used to', claim: 'Against what each is used to', svg: usual(d, bat, bowl), keys, note: 'over the same years' });
  }

  const min = least(d.format); const cells = {}; (d.cells || []).forEach((c) => { cells[`${LINES.indexOf(c.line)},${LENGTHS.indexOf(c.length)}`] = c; });
  const big = Object.values(cells).some((c) => c.balls >= 100); const own = test ? o.average ?? o.runs : o.strike_rate;
  const never = test && Object.values(cells).some((c) => c.balls >= min && !c.wickets) ? '; *: never out there' : '';
  if (Object.values(cells).some((c) => c.balls >= min)) {
    add({ id: 'pitch', title: `Where ${bowl} bowls to ${bat}`, claim: `Where ${bowl} bowls`, note: test ? `average; ${o.average == null ? 'never out' : `${Math.round(o.average)} overall`}${big ? '; below: balls' : ''}${never}` : `strike rate; ${Math.round(own)} overall${big ? '; below: balls' : ''}`,
      about: { what: `Squares with ${min} balls or more; a cross is a time out. Bluer where ${bat}’s ${test ? 'average' : 'strike rate'} beats their overall figure off ${bowl}, redder where it falls short, stronger with more ${test ? 'wickets' : 'balls'}.` },
      svg: pitch((l, e) => {
        const c = cells[`${l},${e}`]; if (!c || c.balls < min) return null;
        const v = test ? (c.wickets ? c.runs / c.wickets : null) : c.strike_rate; const sub = `${c.balls}${big ? '' : ' balls'}`;
        if (v == null) return { v: `${c.runs}*`, sub, tone: 0 };
        return { v: Math.round(v), sub, outs: c.wickets, tone: clamp((v - own) / (test ? 35 : 60), -1, 1) * Math.min(1, test ? c.wickets / 6 : c.balls / (c.balls + 15)) };
      }, { hand: d.hand, scale: [bowl, bat], label: Object.values(cells).filter((c) => c.balls >= min).map((c) => `${c.length} ${c.line}: ${c.runs} off ${c.balls}, ${c.wickets} out`).join('; ').toLowerCase().replace(/_/g, ' ').replace(/offstump/g, 'off stump') }) });
  }

  // Where he scores: a line a shot, or the runs by area; the catches are on both.
  const zones = d.zones || []; const shots = d.shots || []; const catches = d.catches || []; const views = [];
  const placed = shots.reduce((t, q) => t + q[2], 0); const held = d.dismissals?.find((q) => q.how === 'Caught')?.count || 0;
  if (shots.length + catches.length >= 5) views.push({ name: 'Lines', svg: lines(shots, catches, `${shots.length} scoring shots: ${[[1, 1, 'ones'], [2, 3, 'twos and threes'], [4, 5, 'fours'], [6, 9, 'sixes']].map(([l, h, w]) => `${shots.filter((q) => q[2] >= l && q[2] <= h).length} ${w}`).join(', ')}; ${catches.length} catches`, d.hand), note: placed < 0.95 * o.runs ? `a spot for ${placed} of the ${num(o.runs)} runs` : 'one line per scoring shot' });
  if (zones.reduce((t, z) => t + z.balls, 0) >= 30 && zones.length > 3) {
    const wedges = Array.from({ length: 8 }, () => ({ size: 0, tone: 0 }));
    // Zones are numbered by their place on the plot; the wheel wants the batter's side, from third man.
    zones.forEach((z) => { const side = d.hand === 'LHB' ? getMirroredZone(z.zone) : z.zone; wedges[8 - side] = { size: z.runs, tone: clamp((z.strike_rate - o.strike_rate) / 50, -1, 1) }; });
    views.push({ name: 'Areas', svg: wheel(wedges, `Share of ${bat}’s runs by area, and ${catches.length} catches`, { hand: d.hand, total: o.runs, catches, scale: [bowl, bat] }), note: 'size: runs; colour: strike rate' });
  }
  if (views.length) {
    const start = views.length > 1 && shots.length > LINES_UP_TO ? 1 : 0; // Lines is always the first button
    add({ id: 'scoring', title: `Where ${bat} scores${held ? ' and is caught' : ''}`, claim: `Where ${bat} scores${held ? ' and is caught' : ''}`, svg: views[start].svg, note: views[start].note, views, start,
      about: { what: `${held ? `${catches.length} of ${held} catches off ${bowl} have a spot. ` : ''}Areas need six balls; their numbers are the share of ${bat}’s runs off ${bowl}.` } });
  }

  if (d.shot_mix?.rows.some((r) => r.share != null) && keys) {
    add({ id: 'shots', title: `The shots ${bat} plays to ${bowl}`, ...shotCard(d.shot_mix, bat, bowl), keys, note: `share of ${d.shot_mix.balls < o.balls ? `the ${num(d.shot_mix.balls)} balls with a shot recorded` : 'balls'}${d.shot_mix.rows.some((r) => r.wickets) ? '; crosses: out' : ''}`,
      about: { what: 'Shots clearly off what one of them is used to come first; the gaps lower down may be chance. A share with < is a shot played to fewer than six balls.' } });
  }

  if ((d.years || []).length > 1) add({ id: 'years', title: 'Year by year', claim: 'Year by year', svg: byYear(d.years), note: `runs; below: balls${d.years.some((y) => y.wickets) ? '; crosses: out' : ''}` });
  if (d.dismissals?.reduce((t, q) => t + q.count, 0) > 1) add({ id: 'outs', title: `How ${bat} got out`, claim: `How ${bat} got out`, svg: bars(d.dismissals.map((q) => ({ n: q.how, v: q.count, c: q.how === 'Run out' ? 'lo' : 'bad' })), { label: d.dismissals.map((q) => `${q.how} ${q.count}`).join(', ') }), note: d.dismissals.some((q) => q.how === 'Run out') ? `run-outs are not ${bowl}’s wickets` : 'times out' });
  const score = [`${num(o.runs)} off ${num(o.balls)}`, o.wickets ? `out ${o.wickets === 1 ? 'once' : `${o.wickets} times`}` : 'never out'];
  return cards.map((c) => ({ ...c, who, score: c.id === 'matchup' ? null : score }));
};

