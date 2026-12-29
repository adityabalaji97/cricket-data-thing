import { INK, clamp, svg, text } from './kit';

/** The Fielding page's cards, from GET /fielding/boards and /fielding/player. Three parts of the field, a colour each: behind the bat, infield, deep. */
const f1 = (v) => v.toFixed(1);
export const PARTS = [['behind', 'behind the bat', 'ink'], ['infield', 'infield', 'p1'], ['deep', 'deep', 'p2']];
const BAT = [180, 164];
export const partOf = (x, y) => { const r = Math.hypot(x - BAT[0], y - BAT[1]); return y <= BAT[1] && r <= 75 ? 'behind' : r < 110 ? 'infield' : 'deep'; }; // services/fielding.py's rule
const ROW = 40;

/** Best first: a bar each, with a band behind the one whose catches are drawn below. rows: [{player, v, text, sub}]. */
export const ladder = (rows, open, colour = 'ring') => {
  const most = Math.max(...rows.map((r) => r.v), 1e-9);
  return svg(`0 0 380 ${rows.length * ROW}`, rows.map((r, i) => {
    const y = i * ROW; const on = r.player === open;
    return `${on ? `<rect x="0" y="${y + 1}" width="380" height="${ROW - 2}" rx="6" fill="var(--ink)" opacity=".09"/>` : ''}${text(18, y + 18, i + 1, 'text-anchor="end"', 13)}${text(28, y + 18, r.player, INK, 15.5)}${text(316, y + 18, r.sub, 'text-anchor="end"', 13)}${text(358, y + 19, r.text, `text-anchor="end" ${INK}`, 17)}<path class="hs-go" d="M368 ${y + 9}l5 5l-5 5" fill="none" stroke="var(--med)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`
      + `<rect x="28" y="${y + 26}" width="${f1(Math.max(3, (r.v / most) * 330))}" height="6" rx="3" fill="var(--${colour})"/>`;
  }).join(''), rows.map((r, i) => `${i + 1} ${r.player} ${r.text}`).join(', '));
};

/** Where one fielder's catches were taken: the ground from above, the batter facing down the page. */
export const catchMap = (points, bands) => {
  const n = points.length; const o = n > 400 ? 0.4 : n > 150 ? 0.65 : 0.9; const X = (v) => 190 + (v - 181) * 0.94; const Y = (v) => 178 + (v - 181) * 0.94;
  return svg('0 0 380 404', `<circle cx="190" cy="178" r="174" fill="var(--mid)" stroke="var(--ring)" stroke-width="1.5"/><circle cx="${f1(X(180))}" cy="${f1(Y(182))}" r="80" fill="none" stroke="var(--ring)" stroke-dasharray="3 5"/><rect x="${f1(X(176))}" y="${f1(Y(160))}" width="8.5" height="40" rx="2" fill="var(--ring)"/>`
    + points.map((p) => { const dx = p.x - 181; const dy = p.y - 181; const k = Math.min(1, 178 / Math.max(1, Math.hypot(dx, dy))); return `<circle cx="${f1(X(181 + dx * k))}" cy="${f1(Y(181 + dy * k))}" r="${f1(4.2 + clamp((p.n - 1) * 0.8, 0, 3))}" fill="var(--${PARTS.find((q) => q[0] === partOf(p.x, p.y))[2]})" fill-opacity="${o}" stroke="var(--card)" stroke-width="${n > 400 ? 0 : 1}"/>`; }).join('')
    + PARTS.map(([k, name, c], i) => { const x = [12, 170, 290][i]; return `<circle cx="${x + 5}" cy="386" r="5.5" fill="var(--${c})"/>${text(x + 16, 391, `${bands[k]}% ${name}`, INK, 14.5)}`; }).join(''), PARTS.map(([k, name]) => `${bands[k]}% ${name}`).join(', '));
};

/** Whose catches go where, a format to a line. */
const shares = (rows) => svg(`0 0 380 ${rows.length * 56}`, rows.map(([name, s, mine], i) => {
  let x = 0; const y = i * 56; return text(0, y + 14, name, mine ? INK : '', 14.5) + PARTS.map(([k, , c]) => { const w = s[k] * 3.8; const bar = `<rect x="${f1(x)}" y="${y + 21}" width="${f1(Math.max(1, w - 2))}" height="24" rx="4" fill="var(--${c})"/>${w > 34 ? text(f1(x + w / 2), y + 38, `${s[k]}%`, `text-anchor="middle" font-weight="600" style="fill:var(--${c === 'ink' ? 'card' : 'on2'},#fff)"`, 14) : ''}`; x += w; return bar; }).join('');
}).join(''), rows.map(([name, s]) => `${name}: ${PARTS.map(([k, n]) => `${s[k]}% ${n}`).join(', ')}`).join('. '));

const FORMATS = { TEST: 'Tests', ODI: 'ODIs', T20: 'All T20s' };

/** cards(boards, {word, open, onPick, fielder, formats}) */
export const fieldingCards = (d, { word, open, onPick, fielder, formats = [] }) => {
  const source = `Counted from ${d.since}, where our record of fielders becomes steady: they are named in ${d.coverage}% of matches since. Catches before that, or in the rest, aren’t in these totals, nor are any taken as a substitute.${['T20I', 'ODI'].includes(d.in) ? ' Full members’ players only, against anyone.' : ''}`;
  const plural = (n, one) => `${n.toLocaleString('en-GB')} ${one}${n === 1 ? '' : 'es'}`;
  const view = (name, list, v, show, sub, note, colour) => ({ name, note, svg: ladder(list.map((r) => ({ player: r.player, v: v(r), text: show(r), sub: sub(r) })), open, colour),
    hits: { from: 0, to: 1, items: list.map((r) => ({ label: `Where ${r.player} takes catches`, onClick: () => onPick(r.player) })) } });
  const a = (r) => `${r.per_match.toFixed(2)} a match`; const m = (r) => plural(r.matches, 'match');
  const out = [{
    id: 'most', title: `Who catches most since ${d.since}?`, sample: d.coverage < 100 ? `fielders named in ${d.coverage}% of matches` : 'every match', about: { what: source, method: 'Keepers, part-time ones too, are listed apart: by their stumpings and by how many of their catches were behind the bat.' },
    views: [
      view('Catches', d.catches, (r) => r.catches, (r) => r.catches, a, `most catches in ${word}`),
      ...(d.rate.length > 2 ? [view('A match', d.rate, (r) => r.per_match, (r) => r.per_match.toFixed(2), m, `${d.least}+ matches`)] : []),
      ...(d.run_outs[0]?.run_outs ? [view('Run-outs', d.run_outs, (r) => r.run_outs, (r) => r.run_outs, (r) => `${r.direct} direct`, 'direct hits and assists')] : []),
      ...(d.keepers.length > 2 ? [view('Keepers', d.keepers, (r) => r.catches + r.stumpings, (r) => r.catches + r.stumpings, (r) => `${r.catches} ct, ${r.stumpings} st`, 'catches and stumpings')] : []),
    ],
  }];
  if (fielder?.map) out.push({ id: 'where', title: `Where does ${fielder.player} catch?`, svg: catchMap(fielder.map.points, fielder.map.bands), note: 'from above, batter facing down', sample: `${fielder.map.plotted} of ${fielder.catches} with a recorded spot`, small: fielder.map.plotted < 20,
    about: { what: 'A dot is a catch, bigger where there were more. The dashed ring is about where the infield ends.', method: 'Only catches with a recorded spot: T20s from 2015, ODIs and Tests from 2005.' } });
  const best = PARTS.filter(([k]) => d.where[k]?.length > 2);
  if (best.length) out.push({ id: 'parts', start: d.format === 'TEST' ? 1 : best.length - 1, /* in Tests, behind the bat is the list above again */ title: 'Who’s best where?', sample: 'catches with a recorded spot', about: { what: source, method: 'Behind the bat is slips, gully and the finer catches; the infield is within the ring; the rest is deep. Keepers are left out.' },
    views: best.map(([k, name, c]) => view(k === 'behind' ? 'Behind the bat' : k === 'infield' ? 'Infield' : 'Deep', d.where[k], (r) => r.n, (r) => r.n, (r) => `${(r.n / r.matches).toFixed(2)} a match`, k === 'behind' ? 'slips and gully included' : `most catches in the ${name}`, c)) });
  if (d.share) out.push({ id: 'share', title: 'Where do catches go?', keys: PARTS.map(([, name, c]) => ({ name, mark: `part-${c}` })), note: 'every catch, keepers’ too', sample: `${d.spots.toLocaleString('en-GB')} in ${word}`,
    svg: shares([[word.replace(/^the /, 'The '), d.share, true], ...formats.filter((f) => !(f.format === d.in)).map((f) => [FORMATS[f.format], f])]) });
  return out;
};
