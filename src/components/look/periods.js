/**
 * One batter's years, for the year-by-year card and the year the change was biggest. page.years: {2024: {cells: [[kind, '', his, the field's]]}}, a side being
 * [balls, runs, outs, 0, 0, 0, 0, squares] and the field's what it did with the same balls (services/sides_page.py).
 */
const B = 0; const R = 1; const W = 2; const SS = 7;
const OUTS = 25; const BALLS = 400; const FOUND = 3.2; const WIDE = { TEST: 1.15, ODI: 1.2, T20: 1.2 };

/** The fewest and most outs luck gives when mu are due. */
export const due = (mu, wide) => {
  if (mu > 20) { const s = 1.96 * wide * Math.sqrt(mu); return [mu - s, mu + s]; }
  let p = Math.exp(-mu); let sum = p; let k = 0; while (sum < 0.025) { k += 1; p *= mu / k; sum += p; } const lo = k; while (sum < 0.975) { k += 1; p *= mu / k; sum += p; } return [lo, k];
};
/** The batter's balls in some years and what the field does with the same ones. pick(kind): pace, spin or both. */
export const total = (years, [from, to], pick = () => true) => {
  const t = { b: 0, r: 0, w: 0, ss: 0, er: 0, ew: 0 };
  Object.entries(years).forEach(([y, page]) => { if (y < from || y > to) return; page.cells.forEach(([kind, , me, all]) => { if (!pick(kind)) return; t.b += me[B]; t.r += me[R]; t.w += me[W]; t.ss += me[SS]; t.er += all[R]; t.ew += all[W]; }); });
  return t;
};

/** How far apart two spells are, in times of luck: by average in Tests, by strike rate elsewhere. null without 25 outs, or 400 balls, in both. */
const apartBy = (a, b, format) => {
  const test = format === 'TEST'; if (test ? Math.min(a.w, b.w) < OUTS : Math.min(a.b, b.b) < BALLS) return null;
  const gap = (t) => (test ? Math.log((t.r / t.w) / (t.er / t.ew)) : (t.r - t.er) / t.b); const luck = (t) => (test ? Math.sqrt(1 / t.w + t.ss / (t.r * t.r)) : Math.sqrt(Math.max(t.ss / t.b - (t.r / t.b) ** 2, 0) / t.b));
  return (gap(b) - gap(a)) / (WIDE[format] * Math.hypot(luck(a), luck(b)));
};

/** The year the batter changed most, over every ball and then pace and spin apart: {year, kind}, or null. Looking in many places finds something by luck, so the bar
    is higher than for one look (cricket review, 1 Jan 2027). */
export const turn = (page) => {
  const Y = Object.keys(page.years); let best = null;
  [['', undefined], ['pace', (k) => k === 'pace'], ['spin', (k) => k === 'spin']].forEach(([kind, pick]) => Y.slice(1).forEach((y) => { const z = apartBy(total(page.years, [Y[0], String(y - 1)], pick), total(page.years, [y, Y[Y.length - 1]], pick), page.format); if (z != null && (!best || Math.abs(z) > Math.abs(best.z))) best = { year: y, z, kind }; }));
  return best && Math.abs(best.z) >= FOUND ? best : null;
};
