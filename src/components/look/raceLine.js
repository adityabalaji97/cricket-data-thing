import { INK, svg, text } from './kit';

const f1 = (v) => v.toFixed(1);
const signed = (v) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(0)}`;
const cut = (s, n) => (s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s);

/** Whose names are written at the end of their lines: you, the leader, whoever is next to you, and the one tapped. */
export const named = (rows, shown) => {
  const placed = rows.filter((r) => r.line?.length); const at = placed.findIndex((r) => r.you);
  return placed.filter((r, i) => i === 0 || r.you || r.member === shown || (at >= 0 && i === (at === 0 ? 1 : at - 1)));
};

/** A league's race: each team's Impact added up, match day by match day. rows are the table's, best first; line: [[day, total]]. */
export const raceLine = (rows, shown) => {
  const days = [...new Set(rows.flatMap((r) => (r.line || []).map((p) => p[0])))].sort(); if (days.length < 2) return null;
  const runs = rows.filter((r) => r.line?.length).map((r) => { let total = 0; const by = new Map(r.line); return { ...r, at: [0, ...days.map((d) => { total = by.has(d) ? by.get(d) : total; return total; })] }; });
  const all = runs.flatMap((r) => r.at); const lo = Math.min(...all); const hi = Math.max(...all, lo + 1);
  const X = (i) => 4 + (i / days.length) * 232; const Y = (v) => 196 - ((v - lo) / (hi - lo)) * 180; const tell = named(runs, shown);
  const colour = (r) => (r.you ? 'accent' : r.member === shown ? 'p1' : 'ring'); const front = (r) => (r.you ? 2 : tell.includes(r) ? 1 : 0);
  const ends = tell.map((r) => ({ r, y: Y(r.at[r.at.length - 1]) })).sort((a, b) => a.y - b.y); ends.forEach((e, i) => { if (i) e.y = Math.max(e.y, ends[i - 1].y + 34); });
  const over = ends.length ? Math.max(0, ends[ends.length - 1].y - 186) : 0; for (let i = ends.length - 1, room = 186; over && i >= 0; i -= 1) { ends[i].y = Math.min(ends[i].y, room); room = ends[i].y - 34; }
  const date = (d) => new Date(`${d}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
  return svg('0 0 380 226', `<line x1="4" x2="236" y1="${f1(Y(0))}" y2="${f1(Y(0))}" stroke="var(--line)"/>`
    + [...runs].sort((a, b) => front(a) - front(b)).map((r) => `<path d="M${r.at.map((v, i) => `${f1(X(i))} ${f1(Y(v))}`).join('L')}" fill="none" stroke="var(--${tell.includes(r) && colour(r) === 'ring' ? 'med' : colour(r)})" stroke-width="${r.you ? 3 : 2}" stroke-linejoin="round" stroke-linecap="round"/><circle cx="${f1(X(days.length))}" cy="${f1(Y(r.at[r.at.length - 1]))}" r="${r.you ? 4.5 : 3}" fill="var(--${tell.includes(r) && colour(r) === 'ring' ? 'med' : colour(r)})"/>`).join('')
    + ends.map(({ r, y }) => `${text(248, f1(y), cut(r.you ? 'You' : r.team_name, 16), r.you ? INK : '', 14)}${text(248, f1(y + 16), signed(r.at[r.at.length - 1]), INK, 14)}`).join('')
    + text(4, 222, date(days[0]), '', 12.5) + text(236, 222, date(days[days.length - 1]), 'text-anchor="end"', 12.5), runs.map((r) => `${r.team_name} ${signed(r.at[r.at.length - 1])}`).join(', '));
};
