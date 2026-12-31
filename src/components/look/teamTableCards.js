import { INK, clamp, sign, svg, text, tint } from './kit';
import { teamHref } from './teamHref';

/** The sides of one competition (GET /team-table → cards). Blue and red are a match won and lost, or a side ahead and behind another. */
const f1 = (v) => v.toFixed(1); const go = (y) => `<path class="hs-go" d="M370 ${y - 5}l5 5l-5 5" fill="none" stroke="var(--med)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;
export const COMPS = [['T20I', 'T20Is'], ['IPL', 'the IPL'], ['ODI', 'ODIs'], ['TEST', 'Tests'], ['BBL', 'the BBL'], ['PSL', 'the PSL'], ['SA20', 'the SA20'], ['CPL', 'the CPL'], ['T20 Blast', 'the T20 Blast'], ["Men's Hundred", 'the Hundred'], ['ILT20', 'the ILT20'], ['MLC', 'MLC'], ['Super Smash', 'the Super Smash']];
const NATIONAL = ['T20I', 'ODI', 'TEST'];
const say = (s, d) => (NATIONAL.includes(d.in) || s.name.length < 22 ? s.name : s.short);

/** Best first: a line of its rating since the window began, its last five under its name, where it stands now and how far it has moved in a year. */
const ladder = (d, tight) => { // tight: closer rows and larger small print, for a shared picture
  const H = tight ? 45 : 56; const s4 = tight ? 5 : 0; const small = tight ? 13 : 11.5; const R = tight ? 380 : 360;
  const all = d.sides.flatMap((s) => s.line.map((p) => p[1])); const lo = Math.min(...all); const hi = Math.max(...all); const day = (iso) => new Date(iso).getTime(); const t0 = Math.min(...d.sides.filter((s) => s.line.length).map((s) => day(s.line[0][0]))); const t1 = day(d.latest);
  const X = (iso) => 204 + (day(iso) - t0) / ((t1 - t0) || 1) * 82;
  return svg(`0 0 380 ${d.sides.length * H}`, d.sides.map((s, i) => {
    const top = i * H; const y = top - s4; const Y = (v) => y + 46 - (v - lo) / ((hi - lo) || 1) * 36; const moved = s.was == null ? null : s.now - s.was; const L = s.line; const end = L[L.length - 1];
    return `${i ? `<line x2="380" y1="${top}" y2="${top}" stroke="var(--line)" opacity=".6"/>` : ''}${text(20, y + 24, i + 1, 'text-anchor="end"', 13.5)}${text(28, y + 24, say(s, d), INK, 15)}${s.five.map((g, k) => `<rect x="${28 + k * 17}" y="${y + 33}" width="13" height="13" rx="3" fill="var(--${{ W: 'good', L: 'bad' }[g[1]] || 'lo'})" opacity="${k === s.five.length - 1 ? 1 : 0.7}"/>${text(34.5 + k * 17, y + 43, g[1] === 'N' ? '–' : g[1], 'text-anchor="middle" font-weight="600" style="fill:#fff"', 9.5)}`).join('')}`
      + `<path d="${L.map((p, k) => (k ? `H${f1(X(p[0]))}V${f1(Y(p[1]))}` : `M${f1(X(p[0]))} ${f1(Y(p[1]))}`)).join('')}" fill="none" stroke="var(--ink)" stroke-width="1.8" stroke-linejoin="round" opacity=".75"/>${end ? `<circle cx="${f1(X(end[0]))}" cy="${f1(Y(end[1]))}" r="3.5" fill="var(--ink)"/>` : ''}`
      + `${text(R, y + 25, s.now, `text-anchor="end" ${INK}`, 18)}${text(R, y + 42, moved == null ? `since ${new Date(L[0][0]).toLocaleString('en-GB', { month: 'short', year: 'numeric' })}` : moved ? `${sign(moved)} in a year` : 'no change', 'text-anchor="end"', small)}${tight ? '' : go(y + 27)}`;
  }).join(''), d.sides.map((s, i) => `${i + 1} ${s.name} ${s.now}`).join(', '));
};

/** Every side at once: its batting across, its bowling up, against the others here. The best at both are top right. */
const strengths = (sides, t20) => {
  const bx = (s) => s.bat; const by = (s) => (t20 ? s.bowl : -s.bowl); const xs = sides.map(bx); const ys = sides.map(by); const mid = (v) => (t20 ? 0 : v.reduce((t, q) => t + q, 0) / v.length); const [mx, my] = [mid(xs), mid(ys)];
  const rx = Math.max(...xs.map((v) => Math.abs(v - mx)), 1); const ry = Math.max(...ys.map((v) => Math.abs(v - my)), 1); const X = (v) => 190 + (v - mx) / rx * 150; const Y = (v) => 150 - (v - my) / ry * 116; /* two in one place are set side by side */ const near = new Map(); sides.forEach((s, i) => { const t = sides.slice(0, i).find((o) => Math.hypot(X(bx(s)) - X(bx(o)), Y(by(s)) - Y(by(o))) < 9); if (t) { near.set(t, -7); near.set(s, 7); } }); const PX = (s) => X(bx(s)) + (near.get(s) || 0);
  const boxes = sides.map((s) => [PX(s) - 8, Y(by(s)) - 7, PX(s) + 8, Y(by(s)) + 7]);
  const tag = (s) => { const [px, py] = [PX(s), Y(by(s))]; const w = s.short.length * 9.4 + 2; const own = boxes[sides.indexOf(s)]; const spots = [[px + 10, py + 5], [px - 10 - w, py + 5], [px - w / 2, py - 11], [px - w / 2, py + 21]]; const ok = ([x, y]) => x >= 0 && x + w <= 380 && !boxes.some((b) => b !== own && b[0] < x + w && b[2] > x && b[1] < y + 3 && b[3] > y - 11); const [x, y] = spots.find(ok) || [[px + 10, py - 8], [px + 10, py + 17], [px - 10 - w, py - 8], [px - 10 - w, py + 17]].find(ok) || spots[0]; boxes.push([x, y - 11, x + w, y + 3]); return text(f1(x), f1(y), s.short, `${INK.replace('style="', 'style="paint-order:stroke;stroke:var(--card);stroke-width:4px;')}`, 14); };
  return svg('0 0 380 302', `<line x1="190" x2="190" y1="22" y2="278" stroke="var(--ring)" stroke-dasharray="3 4"/><line x1="4" x2="376" y1="150" y2="150" stroke="var(--ring)" stroke-dasharray="3 4"/>${text(376, 14, 'good at both', 'text-anchor="end"', 13)}${text(4, 14, 'better with the ball', '', 13)}${text(376, 296, 'better with the bat', 'text-anchor="end"', 13)}${text(4, 296, 'below average at both', '', 13)}${sides.map((s) => `<circle cx="${f1(PX(s))}" cy="${f1(Y(by(s)))}" r="6.5" fill="var(--ink)" stroke="var(--card)" stroke-width="2"/>`).join('')}${sides.map(tag).join('')}`, sides.map((s) => `${s.name}: batting ${s.bat}, bowling ${s.bowl}`).join('; '));
};

/** Who has beaten whom: a row's wins and losses against each column; blue where it is ahead, red where it is behind. */
const grid = (d) => {
  const S = d.sides; const L = 44; const c = (380 - L) / S.length; const h = Math.min(34, Math.max(26, c)); const T = 22;
  return svg(`0 0 380 ${T + S.length * h}`, S.map((s, i) => text(f1(L + i * c + c / 2), 13, s.short, 'text-anchor="middle"', c < 30 ? 10.5 : 12)).join('') + S.map((a, r) => {
    const y = T + r * h; return text(0, f1(y + h / 2 + 5), a.short, INK, 13) + S.map((b, k) => { const x = L + k * c; if (a === b) return `<rect x="${f1(x + 1)}" y="${f1(y + 1)}" width="${f1(c - 2)}" height="${f1(h - 2)}" rx="4" fill="var(--line)" opacity=".5"/>`; const q = d.beat[a.key]?.[b.key]; if (!q) return `<rect x="${f1(x + 1)}" y="${f1(y + 1)}" width="${f1(c - 2)}" height="${f1(h - 2)}" rx="4" fill="none" stroke="var(--line)" stroke-dasharray="2 3"/>`;
      const n = q[0] + q[1]; const tone = n ? clamp((q[0] - q[1]) / n, -1, 1) * n / (n + 2) : 0; return `<rect x="${f1(x + 1)}" y="${f1(y + 1)}" width="${f1(c - 2)}" height="${f1(h - 2)}" rx="4" fill="${tint(tone)}"/>${text(f1(x + c / 2), f1(y + h / 2 + 5), `${q[0]}–${q[1]}`, `text-anchor="middle" ${INK}`, c < 30 ? 11.5 : 13)}`; }).join('');
  }).join(''), S.map((a) => `${a.name}: ${S.filter((b) => d.beat[a.key]?.[b.key]).map((b) => `${d.beat[a.key][b.key][0]}–${d.beat[a.key][b.key][1]} v ${b.name}`).join(', ')}`).join('; '));
};

export const teamTableCards = (d) => {
  const cards = []; if (!d?.sides?.length) return cards; const S = d.sides; const t20 = d.format === 'T20'; const word = (COMPS.find((c) => c[0] === d.in) || [0, d.in])[1]; const top = S[0]; const sample = `since ${d.since}`; const add = (c) => { if (c.svg) cards.push({ sample, claim: c.title, ...c }); };
  const up = [...S].filter((s) => s.was != null).sort((a, b) => (b.now - b.was) - (a.now - a.was))[0];
  add({ id: 'top', what: 'By rating', title: 'Who’s on top?', claim: `${top.name} are top in ${word}`, svg: ladder(d), pic: ladder(d, true), hits: { from: 0, to: 1, items: S.map((s) => ({ label: `${s.name}: rated ${s.now}`, to: teamHref(s.team, d.format) })) }, note: 'rating (Elo); last five, latest on the right', sample: `to ${new Date(d.latest).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}`,
    about: { what: `A rating goes up with a win and down with a loss, by more when the result is a surprise. ${up && up.now - up.was > 0 ? `${up.name} have climbed the most in a year, ${up.now - up.was} points. ` : ''}Every match counts, those against smaller sides too; the margin and home advantage don’t.${S.some((s) => s.five.some((g) => g[1] === 'N')) ? ' A dash is a match without a result, which counts as half a win each.' : ''}` } });
  const both = S.filter((s) => s.bat != null && s.bowl != null);
  if (both.length > 4) add({ id: 'strengths', title: 'Bat or ball?', claim: `Bat or ball? The sides in ${word}`, svg: strengths(both, t20), note: t20 ? 'Impact a match, against each other' : d.format === 'ODI' ? 'runs per 50 overs, made and given up' : 'runs per wicket, made and given up', about: { what: t20 ? 'Across: what a side’s batting adds a match, in runs, against an average side in the same state of the game. Up: what its bowling saves.' : `Across: ${d.format === 'ODI' ? 'runs made per 50 overs; a side bowled out counts as using them all' : 'runs made for each wicket lost'}. Up: fewer given away. The dashed lines are the average of these sides, against each other since ${d.since}.${both.length < S.length ? ' Sides with few innings are left out.' : ''}` } });
  if (S.length <= 12 && S.length > 3) add({ id: 'beat', title: 'Who beats whom?', claim: `Who beats whom in ${word}`, svg: grid(d), keys: [{ name: 'won more', mark: 'good' }, { name: 'lost more', mark: 'bad' }], note: `won–lost by the side on the left${d.format === 'TEST' ? '; draws not shown' : ''}` });
  return cards;
};
