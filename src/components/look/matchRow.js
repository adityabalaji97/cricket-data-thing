import { clamp, svg } from './kit';

/** One match of the scorecards list: its picture. A T20 since 2015 has the winner's chance ball by ball; any other match its runs, innings by innings. */
const f1 = (v) => v.toFixed(1);
export const percent = (p) => (p < 0.01 ? 'under 1%' : `${Math.round(p * 100)}%`); // the model can't tell 0.1% from 0.5%

/** The winner's chance: over the middle line they were ahead. A win from under 25% has its lowest point marked. */
export const chanceLine = (c) => {
  const X = (t) => 4 + t * 132; const Y = (p) => 50 - clamp(p, 0, 1) * 44; const mid = Y(0.5); const pts = c.points.map(([t, p]) => `${f1(X(t))} ${f1(Y(p))}`);
  const area = `M${X(c.points[0][0])} ${mid}L${pts.join('L')}L${X(1)} ${mid}Z`; const id = `w${Math.abs(c.points.reduce((h, [t, p]) => Math.round(h * 31 + t * 997 + p * 991) % 1e9, 7))}`;
  return svg('0 0 144 56', `<clipPath id="${id}u"><rect width="144" height="${mid}"/></clipPath><clipPath id="${id}d"><rect y="${mid}" width="144" height="${56 - mid}"/></clipPath>`
    + `<path d="${area}" fill="var(--good)" opacity=".28" clip-path="url(#${id}u)"/><path d="${area}" fill="var(--bad)" opacity=".28" clip-path="url(#${id}d)"/><line x1="4" x2="136" y1="${mid}" y2="${mid}" stroke="var(--ring)" stroke-dasharray="2 3"/>`
    + `<path d="M${pts.join('L')}" fill="none" stroke="var(--good)" stroke-width="2" stroke-linejoin="round" clip-path="url(#${id}u)"/><path d="M${pts.join('L')}" fill="none" stroke="var(--bad)" stroke-width="2" stroke-linejoin="round" clip-path="url(#${id}d)"/>`
    + `${comeback(c) ? `<circle cx="${f1(X(c.low_at))}" cy="${f1(Y(c.low))}" r="3.6" fill="var(--bad)" stroke="var(--card)" stroke-width="1.5"/>` : ''}`,
  `The winner’s chance of winning, lowest at ${percent(c.low)}`);
};
export const comeback = (c) => Boolean(c) && c.low < 0.25;

/** "384 & 329/8d" is two innings. */
export const inningsRuns = (score) => (score?.line ? score.line.split('&') : [String(score?.runs ?? '')]).map((s) => parseInt(s, 10)).filter((n) => n >= 0);
/** Runs as bars, a side to a line, its second innings lighter; `won` says whose are inked. */
export const runBars = (sides, won) => {
  const all = sides.map(inningsRuns); const most = Math.max(...all.map((r) => r.reduce((a, b) => a + b, 0)), 1);
  return svg('0 0 144 56', all.map((runs, i) => { let x = 4; return runs.map((r, k) => { const w = (r / most) * 134; const bar = `<rect x="${f1(x)}" y="${i * 24 + 9}" width="${f1(Math.max(1.5, w - 2))}" height="14" rx="3" fill="var(--${won === i ? 'ink' : 'ring'})" opacity="${k ? 0.6 : 1}"/>`; x += w; return bar; }).join(''); }).join(''), all.map((r) => r.join(' and ')).join(' against '));
};
