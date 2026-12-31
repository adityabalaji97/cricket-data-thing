import { routePreview } from '../../data/iplSchedule';
import { INK, svg, text } from '../look/kit';
import { did, matchCards, plain } from '../look/matchCards';
import { percent } from '../look/matchRow';
import { place, previewCards, sideWord, sidesOf } from '../look/previewCards';

/** The home page's words and small pictures, from GET /home-page (services/home_page.py): what is said here is what its rules allow. */
export const compOf = (m) => m.league || { ODI: 'ODI', TEST: 'Test' }[m.format] || 'T20I';
export const previewHref = (f) => routePreview({ venue: f.venue, team1: f.team1, team2: f.team2, team1Abbr: f.team1_abbr, team2Abbr: f.team2_abbr, format: f.format, matchId: f.match_id });

/** "Today 1:45 pm", in the reader's own time. */
export const whenOf = (iso, now = new Date()) => {
  const t = new Date(iso); const day = (d) => d.toLocaleDateString('en-CA'); const next = new Date(now); next.setDate(next.getDate() + 1);
  const word = day(t) === day(now) ? 'Today' : day(t) === day(next) ? 'Tomorrow' : t.toLocaleDateString('en-GB', { weekday: 'short' });
  return `${word} ${t.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }).toLowerCase()}`;
};
export const dayOf = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
const lowerFirst = (s) => (s ? s[0].toLowerCase() + s.slice(1) : s);

/** The day's picture: {over, title, svg, keys, note, sample, to, go}; svg is missing while a preview is being built. */
export const leadOf = (lead, now = new Date()) => {
  if (!lead) return null;
  if (lead.kind === 'match') {
    const f = lead.fixture; const p = lead.page; const names = (p ? sidesOf(p) : [f.team1, f.team2]).join(' v '); const e = p && previewCards(p).find((c) => c.id === 'expect');
    const said = !e || e.title === 'What to expect' ? '' : f.format === 'TEST' ? e.title.split(';')[0].replace(/^(Pace|Spin) /, lowerFirst) : /^\d/.test(e.title) ? `usually ${p.ground.totals.lo} to ${p.ground.totals.hi} batting first` : e.title;
    return { over: `${compOf(f)}, ${lowerFirst(whenOf(f.start_utc, now)).replace(/^(mon|tue|wed|thu|fri|sat|sun)/, (w) => w[0].toUpperCase() + w.slice(1))} at ${place(f.venue)}`, title: said ? `${names}: ${said}` : names, svg: e?.svg, keys: e?.keys, note: f.format === 'TEST' ? '' : e?.note, sample: e?.sample, waiting: !p, to: previewHref(f), go: 'Open the preview' };
  }
  const d = lead.page; const c = matchCards(d).find((q) => q.id === 'went'); const league = !['T20I', 'ODI', 'Test'].includes(lead.competition); const won = d.winner && sideWord(plain(d.winner), league); const best = d.ranked.find((r) => r.team === d.winner);
  const title = lead.kind === 'story' && lead.low <= 0.25 ? `${won} won from ${percent(lead.low)}` : `${plain(d.result).replace(plain(d.winner || ''), won || '')}${lead.kind === 'story' && best ? `: ${best.n} ${did(best)}` : ''}`;
  return { over: `${lead.competition}, ${dayOf(d.date)}`, title, svg: c?.svg, keys: c?.keys, note: c?.note, sample: d.venue.split(',')[0], to: `/scorecard/${lead.match_id}`, go: 'Open the scorecard' };
};

/** The middle half of first innings, every row of a format on one scale. */
export const rangeBar = (r, odi) => {
  const [a, b] = odi ? [150, 400] : [100, 260]; const X = (v) => 4 + (Math.min(b, Math.max(a, v)) - a) / (b - a) * 120; const mid = Math.min(98, Math.max(30, (X(r.lo) + X(r.hi)) / 2));
  return svg('0 0 128 40', `${text(mid.toFixed(1), 14, `${r.lo}–${r.hi}`, `text-anchor="middle" ${INK}`, 14.5)}<line x1="4" x2="124" y1="27" y2="27" stroke="var(--ring)" stroke-width="2" stroke-linecap="round"/><rect x="${X(r.lo).toFixed(1)}" y="21" width="${(X(r.hi) - X(r.lo)).toFixed(1)}" height="12" rx="3" fill="var(--r2)"/><rect x="${(X(r.mid) - 1.5).toFixed(1)}" y="18" width="3" height="18" rx="1.5" fill="var(--ink)"/>`, `First innings are usually ${r.lo} to ${r.hi}`);
};

/** What a match's row says under its sides. */
export const rowSays = (f) => {
  if (f.is_live) return !f.stumps ? [] : [[f.team1_score && `${f.team1} ${f.team1_score}`, f.team2_score && `${f.team2} ${f.team2_score}`].filter(Boolean).join(', ')].filter(Boolean);
  return [f.ahead && `${f.ahead} are well ahead: such sides win about 3 in 4`,
    f.range && f.where !== 'here' && `Few games here: the range is ${f.where === 'country' ? `${{ ODI: 'ODIs' }[f.format] || 'T20Is'} in ${f.country}` : f.where === 'sides' ? 'these sides’ games' : f.league ? `the whole ${f.league}` : `all ${f.format === 'ODI' ? 'ODIs' : 'T20Is'}`}`,
    f.tests && `${f.tests[0]} ${f.tests[0] === 1 ? 'Test' : 'Tests'} here since ${f.tests[2]}, ${f.tests[1]} drawn`].filter(Boolean);
};

/** "Won by 4 wickets": the winner is in bold beside it. After rain, the target too. */
export const resultOf = (m) => {
  const t = plain(m.result_text).replace(/ \(DLS\)| \(D\/L method\)/, ''); const at = t.indexOf(' won by'); const said = at > 0 ? `W${t.slice(at + 2)}` : t;
  return m.target ? `${said}, target ${m.target.runs} from ${m.target.balls % 6 ? `${m.target.balls} balls` : `${m.target.balls / 6} overs`}` : said;
};
/** "India beat Sri Lanka by 17 runs", for a result with no scorecard yet. */
export const beat = (m) => { const by = (m.result_text || '').split(' won by ')[1]; const lost = m.winner === m.team1 ? m.team2 : m.team1; return by ? `${plain(m.winner)} beat ${plain(lost)} by ${by}` : `${plain(m.team1)} v ${plain(m.team2)}: ${m.result_text}`; };
