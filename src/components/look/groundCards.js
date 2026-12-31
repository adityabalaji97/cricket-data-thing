import { INK, bars, clamp, columns, duel, gaps, num, ranks, sign, svg, swing, text, wheel } from './kit';

/**
 * The ground page's pictures, from GET /venue-page: one short question and one picture a card. Each is
 * {id, title, svg, note, keys?, rows?, sample, claim, about, query, small}. `claim` heads the shared picture only.
 */
const PHASE = { powerplay: 'Powerplay', middle: 'Middle', death: 'Death' };
const phase = (p) => PHASE[p] || `${p[0].toUpperCase()}${p.slice(1).replace(/_/g, ' ')}`;
// The API numbers the areas from fine leg round to third man; the wheel starts at third man.
const WEDGE = { 1: 7, 2: 6, 3: 5, 4: 4, 5: 3, 6: 2, 7: 1, 8: 0 };
const TEST_TITLES = { 'test-pace-spin': 'Pace or spin?', 'test-results': 'Who wins here?', 'test-innings': 'Does it get harder?', 'test-chases': 'Fourth-innings chases' };
const compName = (label) => (/^All ODIs$/.test(label) ? 'the ODI' : label.replace(/^All /, 'the '));

// Runs off a ball vary by about 1.75, so an economy's 95% range is 6 x 1.96 x 1.75 / sqrt(balls).
const range = (balls) => 20.6 / Math.sqrt(balls);
const WHEN = { powerplay: 'in the powerplay', middle: 'in the middle overs', death: 'at the death' };
/** The picture is runs an over, so its headline is too: the clearest gap, and only one bigger than luck. */
const paceSpinClaim = (rows) => {
  const size = (r) => Math.abs(r.pace_econ - r.spin_econ) / Math.hypot(range(r.pace_balls), range(r.spin_balls));
  const r = [...rows].sort((a, b) => size(b) - size(a))[0];
  return r && size(r) > 1 ? `Spin goes at ${r.spin_econ.toFixed(1)} ${WHEN[r.phase] || ''}, pace at ${r.pace_econ.toFixed(1)}` : 'No clear gap between pace and spin';
};

const DRAW = {
  par: (p) => ({
    title: 'Par', what: `Par batting first: about ${p.value}`, figure: p.value,
    svg: p.series?.length > 1 ? columns(p.series.map((s) => ({ n: s.year, v: s.value, sure: s.n >= 5 })), { base: Math.min(...p.series.map((s) => s.value)) - 30, label: `Par by season: ${p.series.map((s) => `${s.year} ${s.value}`).join(', ')}` }) : '',
    pic: p.series?.length > 1 ? columns(p.series.map((s) => ({ n: s.year, v: s.value, sure: s.n >= 5 })), { base: Math.min(...p.series.map((s) => s.value)) - 30, tall: 320 }) : '',
    note: 'full first innings, by season',
  }),
  boundary_zones: (p) => {
    const w = Array.from({ length: 8 }, () => ({ size: 0, tone: 0 }));
    p.zones.forEach((z) => { w[WEDGE[z.zone]] = { size: z.boundaries, tone: clamp((z.pct / z.usual_pct - 1) * 1.6, -1, 1) }; });
    return { title: 'Where the boundaries go', svg: wheel(w, p.zones.map((z) => `${z.name} ${z.pct}%, usually ${z.usual_pct}%`).join('; ')), note: 'blue: more than usual' };
  },
  pace_spin: (p) => ({
    title: 'Pace or spin?', claim: paceSpinClaim(p.rows), keys: ['Pace', 'Spin'], note: 'runs an over',
    svg: duel(p.rows.map((r) => ({ n: phase(r.phase), sub: `${Math.round(r.spin_pct)}% spin`,
      a: { v: r.pace_econ, m: range(r.pace_balls) }, b: { v: r.spin_econ, m: range(r.spin_balls) } })),
    { label: p.rows.map((r) => `${phase(r.phase)}: pace ${r.pace_econ}, spin ${r.spin_econ} an over`).join('; ') }),
  }),
  chase_band: (p) => {
    const X = (x) => 10 + x * 3.6; const c = 100 * p.chase_wins / p.decided; const words = `${p.chase_wins} of ${p.decided} chases won`;
    const tx = clamp(X(c), 80, 300);
    return { title: 'Bat first or chase?', note: 'band: 95% range', extra: p.toss?.known ? `${p.toss.chose_chase} of ${p.toss.known} toss winners chased` : null,
      svg: svg('0 0 380 96', `<line x1="10" x2="370" y1="42" y2="42" stroke="var(--ring)" stroke-width="2"/><rect x="${X(p.lo)}" width="${(p.hi - p.lo) * 3.6}" y="33" height="18" rx="9" fill="var(--a)" opacity=".25"/><line x1="190" x2="190" y1="26" y2="58" stroke="var(--ink)"/><circle cx="${X(c)}" cy="42" r="9" fill="var(--a)"/>`
        + text(tx, 20, words, `text-anchor="middle" ${INK}`, 15) + text(10, 82, 'bat first') + text(190, 82, 'even', 'text-anchor="middle"') + text(370, 82, 'chase', 'text-anchor="end"'), words) };
  },
  totals_scatter: (p) => {
    const P = p.points; const lo = Math.min(...P.map((x) => x.total)) - 8; const hi = Math.max(...P.map((x) => x.total)) + 8;
    const col = (t) => Math.round((10 + (t - lo) / (hi - lo) * 360) / 11);
    const tall = { true: {}, false: {} };
    const dots = P.map((x, i) => ({ x, i })).sort((a, b) => a.x.total - b.x.total).map(({ x, i }) => {
      const s = tall[Boolean(x.won)]; const g = col(x.total); s[g] = (s[g] || 0) + 1;
      return { x, i, g, k: s[g] - 1 };
    });
    const step = Math.min(11, 74 / Math.max(1, ...dots.map((d) => d.k)));
    const circles = dots.map(({ x, i, g, k }) => `<circle data-dot="${i}" cx="${g * 11}" cy="${(x.won ? 84 - k * step : 122 + k * step).toFixed(1)}" r="5" fill="var(--${x.won ? 'good' : 'bad'})" opacity="${x.recent ? 1 : 0.42}"/>`).join('');
    const ticks = [50, 100, 150, 200, 250, 300, 350].filter((t) => t > lo && t < hi).map((t) => text(10 + (t - lo) / (hi - lo) * 360, 108, t, 'text-anchor="middle" style="paint-order:stroke;stroke:var(--card);stroke-width:8px"')).join('');
    return { title: 'What has been enough?', points: P, note: P.some((x) => !x.recent) ? 'solid: the latest seasons' : 'a dot a match',
      svg: svg('0 0 380 206', `${circles}<line x1="4" x2="376" y1="103" y2="103" stroke="var(--ring)"/>${ticks}${text(4, 12, 'defended', INK)}${text(4, 203, 'chased down', INK)}`, `${P.filter((x) => x.won).length} of ${P.length} first-innings totals defended`) };
  },
  benchmarks: (p) => {
    const R = [['Average first innings', p.average_first_innings], ['Average winning first innings', p.average_winning_score, 'good'], ['Lowest defended', p.lowest_total_defended, 'good'], ['Highest chased', p.highest_total_chased, 'bad'], ['Average second innings', p.average_second_innings]]
      .filter(([, v]) => v).map(([n, v, c]) => ({ n, v, c }));
    return { title: 'What has been enough?', note: 'runs', svg: bars(R, { label: R.map((r) => `${r.n} ${r.v}`).join(', ') }) };
  },
  phase_diverging: (p) => ({
    title: 'Faster or slower here?', note: 'runs an over',
    svg: gaps(p.rows.map((r) => ({ n: phase(r.phase), v: r.diff, text: r.here.toFixed(1), sure: Math.abs(r.diff) >= 0.3 })), { mid: `${p.comparison} average`, max: 1.5, label: p.rows.map((r) => `${phase(r.phase)} ${r.here}, usually ${r.all}`).join('; ') }),
  }),
  // Only sent for a ground where batters clearly get out another way than usual.
  dismissals: (p) => ({
    title: 'How batters get out', note: 'share of wickets',
    svg: gaps(p.rows.map((r) => ({ n: r.label, v: r.pct - r.usual_pct, text: `${r.pct}%`, sure: r.kind === p.top })), { mid: 'usual', max: 6, colour: 'a', label: p.rows.map((r) => `${r.label} ${r.pct}%, usually ${r.usual_pct}%`).join('; ') }),
  }),
  phase_bars: (p) => {
    const O = [['batting_first', 'Batting first'], ['chasing', 'Chasing']].filter(([k]) => p.phases[k]);
    const max = Math.max(...O.map(([k]) => p.phases[k].total)); const strength = [35, 60, 90, 100];
    return { title: 'How winners pace it', note: 'powerplay, middle, death',
      svg: svg(`0 0 380 ${O.length * 66 - 10}`, O.map(([k, name], i) => {
        const z = p.phases[k]; let x = 0; const y = i * 66;
        return text(0, y + 15, name, INK, 15) + text(380, y + 15, z.total, `text-anchor="end" ${INK}`, 15) + Object.keys(z).filter((n) => n !== 'total').map((n, j) => {
          const w = z[n] / max * 380;
          const o = `<rect x="${x.toFixed(1)}" width="${Math.max(0, w - 2).toFixed(1)}" y="${y + 22}" height="30" rx="3" fill="color-mix(in oklab,var(--a) ${strength[j]}%,var(--mid))"/>`
            + (w > 24 ? text((x + w / 2).toFixed(1), y + 43, z[n], `text-anchor="middle" font-weight="600" style="fill:${j > 1 ? '#fff' : 'var(--ink)'}"`, 14.5) : '');
          x += w; return o;
        }).join('');
      }).join(''), O.map(([k, name]) => `${name} ${p.phases[k].total}`).join('; ')) };
  },
  worm: (p) => {
    const pts = p.overs.map((o, i) => ({ x: o, y: p.here[i] - p.all[i] })); const end = pts[pts.length - 1];
    return { title: 'Over by over', note: 'average innings here',
      svg: swing(pts, { note: `runs ahead of ${compName(p.all_label)} average`, value: sign(end.y), from: 'over 1', to: `over ${end.x}`, label: `${sign(end.y)} runs by over ${end.x}` }) };
  },
  recent_results: (p) => ({ title: 'Last here',
    rows: p.matches.map((m) => ({ id: m.match_id, date: m.date, sides: [[m.team1, m.score1], [m.team2, m.score2]].map(([team, score]) => ({ team, score, won: m.winner === team })), result: m.winner ? `won ${m.won_batting_first ? 'batting first' : 'chasing'}` : 'no result' })) }),
  result_list: (p) => ({ title: 'Last here', rows: p.matches }),
  metric_bars: (p, card) => {
    const f = p.metric.format; const show = (v) => (f === 'pct0' ? `${Math.round(v)}%` : f === 'dec1' ? v.toFixed(1) : num(v));
    const R = p.rows.slice(0, 8).map((r) => ({ n: r.name, v: r.value, c: 'a', sub: r.detail && (r.name + r.detail).length < 46 ? r.detail : '' }));
    return { title: TEST_TITLES[card.id] || card.title, note: p.metric.label.toLowerCase(), svg: bars(R, { format: show, label: R.map((r) => `${r.n} ${show(r.v)}`).join(', ') }) };
  },
};

/** "2024–26", as the server's own samples put it. */
const years = (w) => { const [a, b] = [w?.start_date, w?.end_date].map((d) => (d || '').slice(0, 4)); return !a ? '' : a === b || !b ? `, ${a}` : `, ${a}–${b.slice(2)}`; };
const plain = (s) => (s || '').replace(/ · /g, ', ');

const rankCard = (d) => {
  const k = d.ranks; if (!k) return null;
  const rows = [['Runs an over', k.rate, (v) => v.toFixed(2)], ['Runs a wicket', k.average, (v) => v.toFixed(1)], ['Won chasing', k.chase, (v) => `${Math.round(v)}%`],
    [d.format === 'TEST' ? 'Wickets to spin' : 'Balls of spin', k.spin, (v) => `${Math.round(v)}%`]]
    .filter(([, q]) => q && q.value != null && q.of > 1).map(([n, q, f]) => [n, f(q.value), q.rank, q.of]);
  if (!rows.length) return null;
  return { id: 'ranks', title: `Among ${k.label}`, svg: ranks(rows, rows.map((r) => `${r[0]} ${r[1]}, ${r[2]} of ${r[3]}`).join('; ')), note: 'first on the right', sample: `${d.matches} matches${years(d.window)}`, claim: `Among ${k.label}` };
};

const leaderCards = (d) => {
  const L = d.leaders; if (!L) return []; const test = d.format === 'TEST'; const out = [];
  const raa = d.format === 'T20' && (L.bat || []).some((r) => r.raa != null);
  if (L.bat?.length) {
    out.push({ id: 'leaders', title: 'Best with the bat', claim: 'Best with the bat', note: raa ? 'runs above average' : 'runs', sample: `${L.min_balls.bat}+ balls faced here${years(d.window)}`, players: L.bat.map((r) => r.name),
      svg: bars(L.bat.filter((r) => !raa || r.raa != null).map((r) => ({ n: r.name, v: raa ? r.raa : r.runs, c: raa && r.raa < 0 ? 'bad' : 'a',
        sub: raa ? `${num(r.runs)} at ${Math.round(r.strike_rate)}` : test ? (r.average == null ? 'never out' : `average ${r.average.toFixed(1)}`) : `at ${Math.round(r.strike_rate)}` })), { format: raa ? (v) => sign(v) : num, label: L.bat.map((r) => r.name).join(', ') }) });
  }
  if (L.bowl?.length) {
    out.push({ id: 'leaders-bowl', title: 'Best with the ball', claim: 'Best with the ball', note: 'wickets', sample: `${L.min_balls.bowl}+ balls bowled here${years(d.window)}`, players: L.bowl.map((r) => r.name),
      svg: bars(L.bowl.map((r) => ({ n: r.name, v: r.wickets, c: 'a', sub: test ? `average ${r.average.toFixed(1)}` : `${r.economy.toFixed(1)} an over` })), { label: L.bowl.map((r) => r.name).join(', ') }) });
  }
  return out;
};

/** Every card for a page, in order: par, the ranks, the ground as the server ranked it, who does well, the last results. */
export const groundCards = (d) => {
  // The page and the shared picture both carry the ground's name already.
  const here = ` at ${(d.venue || '').split(',')[0]}`;
  const drawn = (d.cards || []).flatMap((c) => {
    const draw = DRAW[c.visual]; if (!draw) return [];
    return [{ claim: plain(c.title), ...draw(c.payload, c), id: c.id, sample: plain(c.sample).replace(here, ''), about: c.info, query: c.query_url, small: c.small_sample }];
  });
  const rank = rankCard(d); const par = drawn.filter((c) => c.id === 'par'); const last = drawn.filter((c) => c.rows);
  return [...par, ...(rank ? [rank] : []), ...drawn.filter((c) => c.id !== 'par' && !c.rows), ...leaderCards(d), ...last];
};

export const DRAWN_VISUALS = Object.keys(DRAW);
/** The drawings on their own, for the match preview. */
export const DRAWN = DRAW;
