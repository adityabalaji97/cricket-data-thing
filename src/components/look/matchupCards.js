import { getMirroredZone } from '../../utils/wagonZones';
import { INK, LENGTHS, LINES, bars, clamp, gaps, num, pitch, sign, svg, text, wheel } from './kit';

/** The batter v bowler page's pictures, from GET /matchup. Same card shape as groundCards.js. */

// "Sharma" could be anyone: the first name where many share the surname, unless it is only initials.
const SHARED = new Set(['Sharma', 'Singh', 'Khan', 'Kumar', 'Patel', 'Ali', 'Ahmed', 'Yadav', 'Iyer', 'Malik', 'Shah', 'Hussain', 'Smith', 'Williams', 'Jones', 'Mohammad', 'Rahman', 'Islam', 'Hasan', 'Pandya', 'Marsh', 'Azam', 'Afridi', 'Zaman', 'Ashraf', 'Jadhav']);
export const call = (name) => {
  const w = (name || '').split(' '); const last = w[w.length - 1];
  if (w.length > 2 && /^(de|du|van|der)$/i.test(w[w.length - 2])) return w.slice(1).join(' ');
  if (!SHARED.has(last) || w.length < 2) return last;
  return /^[A-Z]{1,3}$/.test(w[0]) || last === 'Smith' || last === 'Marsh' ? name : w[0];
};

const MEASURES = [ // key, name, +1 when higher suits the batter, decimals, unit, narrowest span worth drawing apart
  ['average', 'Average', 1, 1, '', 16], ['strike_rate', 'Strike rate', 1, 0, '', 30], ['dot_percentage', 'Dots', -1, 0, '%', 14],
  ['boundary_percentage', 'Boundaries', 1, 0, '%', 10], ['false_shot_percentage', 'False shots', -1, 0, '%', 12], ['balls_per_dismissal', 'Balls a wicket', 1, 0, '', 14],
];

/** Each measure on one line: the batter's usual, the bowler's usual, and a bar for when they meet. The batter's good side is the right. */
const usual = (d, bat, bowl) => {
  const [o, a, b] = [d.overall, d.batter_usual, d.bowler_usual];
  const rows = MEASURES.filter(([k]) => [o, a, b].every((q) => q[k] != null));
  if (!rows.length) return '';
  return svg(`0 0 380 ${rows.length * 54 + 18}`, rows.map(([k, name, side, dp, unit, span], i) => {
    const y = i * 54; const V = [a[k], b[k], o[k]]; const wide = Math.max(...V) - Math.min(...V);
    const extra = Math.max(0, span - wide) / 2; const lo = Math.min(...V) - extra; const hi = Math.max(...V) + extra; const pad = (hi - lo) * 0.14;
    const X = (v) => { const t = (v - lo + pad) / (hi - lo + 2 * pad); return (12 + (side > 0 ? t : 1 - t) * 356).toFixed(1); };
    const f = (v) => v.toFixed(dp) + unit; const dot = (v, c) => `<circle cx="${X(v)}" cy="${y + 33}" r="6.5" fill="var(--${c})" stroke="var(--card)" stroke-width="2"/>`;
    return text(0, y + 15, name, INK, 15) + text(290, y + 15, f(o[k]), `text-anchor="end" ${INK}`, 16)
      + text(335, y + 15, f(a[k]), 'text-anchor="end" font-weight="600" style="fill:var(--a)"') + text(380, y + 15, f(b[k]), 'text-anchor="end" font-weight="600" style="fill:var(--b)"')
      + `<line x1="4" x2="376" y1="${y + 33}" y2="${y + 33}" stroke="var(--line)" stroke-width="2"/>${dot(a[k], 'a')}${dot(b[k], 'b')}<path d="M${X(o[k])} ${y + 24}v18" stroke="var(--ink)" stroke-width="4" stroke-linecap="round"/>`;
  }).join('') + text(4, rows.length * 54 + 12, `${bowl}’s way`) + text(376, rows.length * 54 + 12, `${bat}’s way`, 'text-anchor="end"'),
  rows.map(([k, name]) => `${name} ${o[k]}, ${bat} usually ${a[k]}, ${bowl} usually ${b[k]}`).join('; '));
};

/** Runs a year with a cross for every time out, the empty years kept. */
const byYear = (years) => {
  const all = []; for (let y = years[0].year; y <= years[years.length - 1].year; y += 1) all.push(years.find((q) => q.year === y) || { year: y, runs: 0, balls: 0, wickets: 0 });
  const max = Math.max(...all.map((y) => y.runs), 1); const most = Math.max(...all.map((y) => y.wickets)); const w = 372 / all.length;
  const step = Math.min(13, 60 / Math.max(1, most)); const many = all.length > 9;
  return svg('0 0 380 196', `<line x1="4" x2="376" y1="166" y2="166" stroke="var(--ring)"/>${all.map((y, i) => {
    const x = 4 + i * w + w / 2; const h = y.balls ? Math.max(2, y.runs / max * 82) : 0; const bw = Math.min(34, w - 5);
    let s = h ? `<rect x="${(x - bw / 2).toFixed(1)}" width="${bw.toFixed(1)}" y="${(166 - h).toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="var(--a)"/>${text(x.toFixed(1), (161 - h).toFixed(1), y.runs, `text-anchor="middle" ${INK}`, many ? 13 : 14)}` : '';
    for (let k = 0; k < y.wickets; k += 1) s += `<path d="M${(x - 4).toFixed(1)} ${(138 - h - k * step).toFixed(1)}l8 8m0 -8l-8 8" stroke="var(--ink)" stroke-width="2.2" stroke-linecap="round"/>`;
    return s + (many && i % 2 ? '' : text(x.toFixed(1), 184, `’${String(y.year).slice(2)}`, 'text-anchor="middle"', 13));
  }).join('')}`, years.map((y) => `${y.year}: ${y.runs} off ${y.balls}, out ${y.wickets}`).join('; '));
};

export const matchupCards = (d) => {
  const o = d.overall; const bat = call(d.batter); const bowl = call(d.bowler); const test = d.format === 'TEST'; const cards = [];
  const who = `${bat} v ${bowl}`; const sample = `${num(o.balls)} balls, ${d.since}–${String(d.until).slice(2)}`;
  const add = (c) => { if (c.svg || c.figs) cards.push({ sample, claim: c.title, ...c }); };

  const rated = o.impact != null && o.raa != null && o.wpa != null;
  const worth = [['Impact, runs', o.impact], ['RAA, runs', o.raa], ['Win chance, points', 100 * (o.wpa || 0)]];
  add({ id: 'matchup', title: 'What it adds up to', claim: `${num(o.runs)} runs, ${o.wickets ? `out ${o.wickets}` : 'never out'}`,
    figs: [[num(o.runs), `runs, ${num(o.balls)} balls`], test ? [o.average == null ? '–' : o.average.toFixed(1), 'average'] : [Math.round(o.strike_rate), 'strike rate'], [o.wickets, 'out']],
    svg: rated ? gaps(worth.map(([n, v]) => ({ n, v, text: sign(v) })), { mid: 'even', row: 36, max: 30, label: worth.map(([n, v]) => `${n} ${sign(v)}`).join(', ') }) : '',
    note: `${o.innings} innings, ${o.fours} fours, ${o.sixes} sixes`,
    about: rated ? { what: `From ${bat}’s side. RAA is runs above an average batter in the same state of the game; Impact also counts what the wickets were worth; 100 points of win chance is a match won.` } : null });

  if (d.batter_usual && d.bowler_usual) {
    add({ id: 'usual', title: 'Against what each is used to', claim: 'Against what each is used to', svg: usual(d, bat, bowl), keys: [`${bat} v ${d.batter_usual.against}`, `${bowl} v ${d.bowler_usual.against}`], note: 'bar: when they meet' });
  }

  const cells = {}; (d.cells || []).forEach((c) => { cells[`${LINES.indexOf(c.line)},${LENGTHS.indexOf(c.length)}`] = c; });
  const own = test ? o.average ?? o.runs : o.strike_rate;
  if (Object.values(cells).some((c) => c.balls >= 15)) {
    add({ id: 'pitch', title: `Where ${bowl} bowls to ${bat}`, claim: `Where ${bowl} bowls`, note: test ? `average; ${o.average == null ? 'never out' : `${Math.round(o.average)} overall`}` : `strike rate; ${Math.round(own)} overall`,
      about: { what: `Squares with 15 balls or more. Colour is ${bat}’s ${test ? 'average' : 'strike rate'} there against their overall figure off ${bowl}, stronger with more ${test ? 'wickets' : 'balls'}.` },
      svg: pitch((l, e) => {
        const c = cells[`${l},${e}`]; if (!c || c.balls < 15) return null;
        const v = test ? (c.wickets ? c.runs / c.wickets : null) : c.strike_rate; const outs = `${c.wickets} out`;
        if (v == null) return { v: `${c.runs}*`, sub: '0 out', tone: 0 };
        return { v: Math.round(v), sub: outs, tone: clamp((v - own) / (test ? 35 : 60), -1, 1) * Math.min(1, test ? c.wickets / 6 : c.balls / 60) };
      }, { hand: d.hand, scale: ['worse', 'better'], label: Object.values(cells).filter((c) => c.balls >= 15).map((c) => `${c.length} ${c.line}: ${c.runs} off ${c.balls}, ${c.wickets} out`).join('; ').toLowerCase().replace(/_/g, ' ') }) });
  }

  const zones = d.zones || [];
  if (zones.reduce((t, z) => t + z.balls, 0) >= 30 && zones.length > 3) {
    const wedges = Array.from({ length: 8 }, () => ({ size: 0, tone: 0 }));
    // Zones are numbered by their place on the plot; the wheel wants the batter's side, from third man.
    zones.forEach((z) => { const side = d.hand === 'LHB' ? getMirroredZone(z.zone) : z.zone; wedges[8 - side] = { size: z.runs, tone: clamp((z.strike_rate - o.strike_rate) / 50, -1, 1) }; });
    add({ id: 'scoring', title: `Where ${bat} scores`, claim: `Where ${bat} scores`, svg: wheel(wedges, 'Share of runs by area', { hand: d.hand, total: o.runs }), note: 'size: runs; blue: faster',
      about: { what: `Areas with six balls or more. Numbers are the share of ${bat}’s runs off ${bowl}.` } });
  }

  if ((d.years || []).length > 1) add({ id: 'years', title: 'Year by year', claim: 'Year by year', svg: byYear(d.years), note: 'runs, and a cross for each time out' });
  if (d.dismissals?.length) add({ id: 'outs', title: `How ${bat} got out`, claim: `Out ${o.wickets === 1 ? 'once' : `${o.wickets} times`}`, svg: bars(d.dismissals.map((q) => ({ n: q.how, v: q.count, c: 'b' })), { label: d.dismissals.map((q) => `${q.how} ${q.count}`).join(', ') }), note: d.dismissals.some((q) => q.how === 'Run out') ? `run-outs are not ${bowl}’s wickets` : 'times out' });
  return cards.map((c) => ({ ...c, who }));
};

