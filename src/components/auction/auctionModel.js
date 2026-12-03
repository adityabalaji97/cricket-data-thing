// The /auction page's pure logic (AUCTION_PAGE_PLAN.md A2-A3b): URL state, search, filters, ranking and the words on a row.
// Kept free of React so it is easy to test.

export const ROLES = [['bat', 'Batters'], ['wk', 'Keepers'], ['ar', 'All-rounders'], ['bowl', 'Bowlers']];
export const BASES = [['30', '₹30 L', (l) => l === 30], ['40-75', '₹40–75 L', (l) => l >= 40 && l <= 75],
  ['100-150', '₹1–1.5 cr', (l) => l >= 100 && l <= 150], ['200', '₹2 cr', (l) => l === 200]];
export const IPL_SIDES = ['CSK', 'DC', 'GT', 'KKR', 'LSG', 'MI', 'PBKS', 'RCB', 'RR', 'SRH'];
const LISTS = ['role', 'base', 'ipl26', 'state'];
const ONE = { from: ['in', 'os'], cap: ['c', 'u'], smat: ['1'], view: ['order', 'impact'], scope: ['recent', 'smat'] };

// ---- URL state: ?q=&set=&state=&role=bat,bowl&base=30&from=in&cap=u&smat=1&ipl26=MI&view=impact&scope=smat&p=<sr>
export function parseUrl(search, data) {
  const sp = new URLSearchParams(search);
  const st = { q: (sp.get('q') || '').slice(0, 60) };
  const valid = {
    role: ROLES.map((r) => r[0]), base: BASES.map((b) => b[0]), ipl26: IPL_SIDES,
    state: data ? [...new Set(data.players.map((p) => p.state).filter(Boolean))] : null,
  };
  LISTS.forEach((k) => {
    const vals = (sp.get(k) || '').split(',').filter(Boolean);
    st[k] = valid[k] ? vals.filter((v) => valid[k].includes(v)) : vals;
  });
  Object.entries(ONE).forEach(([k, ok]) => { const v = sp.get(k); st[k] = ok.includes(v) ? v : null; });
  const set = sp.get('set');
  st.set = set && (!data || data.sets.some((s) => s.code === set)) ? set : null;
  const p = parseInt(sp.get('p'), 10);
  st.p = Number.isFinite(p) && (!data || data.players.some((x) => x.sr === p)) ? p : null;
  return st;
}

export function toUrl(st) {
  const sp = new URLSearchParams();
  if (st.q) sp.set('q', st.q);
  if (st.set) sp.set('set', st.set);
  LISTS.forEach((k) => { if (st[k] && st[k].length) sp.set(k, st[k].join(',')); });
  Object.keys(ONE).forEach((k) => { if (st[k]) sp.set(k, st[k]); });
  if (st.p) sp.set('p', String(st.p));
  const s = sp.toString();
  return s ? `?${s}` : '';
}

// ---- search: lowercase, no accents or dots; every typed word must prefix a word of the player (one slip allowed on 4+ letters)
export const norm = (s) => (s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase()
  .replace(/[.'’]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();

function oneEdit(a, b) {
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0; let j = 0; let edits = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i += 1; j += 1; } else {
      edits += 1;
      if (edits > 1) return false;
      if (a.length > b.length) i += 1; else if (b.length > a.length) j += 1; else { i += 1; j += 1; }
    }
  }
  return edits + (a.length - i) + (b.length - j) <= 1;
}

export function haystack(p) {
  const words = [p.name, p.state, p.assoc, p.country, p.state === 'Kerala' ? 'Keralam' : null].filter(Boolean).join(' ');
  return norm(words).split(' ');
}

/** 0 = no match; 3 exact word, 2 prefix, 1 one slip. The lowest-scoring typed word decides. */
export function matchScore(p, q) {
  const toks = norm(q).split(' ').filter(Boolean);
  if (!toks.length) return 3;
  const words = p._hay || haystack(p);
  let worst = 3;
  for (const t of toks) {
    let best = 0;
    for (const w of words) {
      if (w === t) { best = 3; break; }
      if (w.startsWith(t)) best = Math.max(best, 2);
      // one slip: against the whole word ("taid" ~ "taide") or the word's start ("jaywardena" ~ "jayawardena")
      else if (t.length >= 4 && (oneEdit(t, w) || oneEdit(t, w.slice(0, t.length)))) best = Math.max(best, 1);
    }
    if (!best) return 0;
    worst = Math.min(worst, best);
  }
  return worst;
}

// ---- filters: AND across groups, OR within one
export function applyFilters(players, st) {
  return players.filter((p) => {
    if (st.set && p.set !== st.set) return false;
    if (st.role.length && !st.role.includes(p.role)) return false;
    if (st.base.length && !BASES.some(([k, , f]) => st.base.includes(k) && f(p.base_lakh))) return false;
    if (st.from === 'in' && p.overseas) return false;
    if (st.from === 'os' && !p.overseas) return false;
    if (st.cap === 'c' && p.status === 'uncapped') return false;
    if (st.cap === 'u' && p.status !== 'uncapped') return false;
    if (st.smat && !p.smat) return false;
    if (st.ipl26.length && !st.ipl26.includes(p.ipl26)) return false;
    if (st.state.length && !st.state.includes(p.state)) return false;
    if (st.q && !matchScore(p, st.q)) return false;
    return true;
  });
}

export const activeCount = (st) => ['role', 'base', 'ipl26', 'state'].reduce((n, k) => n + (st[k].length ? 1 : 0), 0)
  + ['from', 'cap', 'smat', 'set'].reduce((n, k) => n + (st[k] ? 1 : 0), 0);

/** The active filters in words: "Andhra bowlers at ₹30 L playing SMAT 2026". */
export function describe(st, setLabel) {
  const role = st.role.length ? st.role.map((r) => ROLES.find((x) => x[0] === r)[1].toLowerCase()).join(' and ') : 'players';
  const who = [st.cap === 'u' ? 'uncapped' : st.cap === 'c' ? 'capped' : null,
    st.from === 'in' ? 'Indian' : st.from === 'os' ? 'overseas' : null, st.state.length ? st.state.join(' or ') : null]
    .filter(Boolean).join(' ');
  const parts = [`${who ? `${who} ` : ''}${role}`.replace(/^\w/, (c) => c.toUpperCase())];
  if (st.base.length) parts.push(`at ${st.base.map((b) => BASES.find((x) => x[0] === b)[1]).join(' or ')}`);
  if (st.smat) parts.push('playing SMAT 2026');
  if (st.ipl26.length) parts.push(`in an IPL 2026 squad (${st.ipl26.join(', ')})`);
  if (st.set) parts.push(`in ${setLabel(st.set)}`);
  if (st.q) parts.push(`matching "${st.q}"`);
  return parts.join(' ');
}

// ---- words and numbers
export const money = (lakh) => (lakh >= 100 ? `₹${(lakh / 100).toFixed(2).replace(/\.?0+$/, '')} cr` : `₹${lakh} L`);
export const where = (p) => (p.overseas ? p.country : p.state || p.country);
const CODE = { Australia: 'AUS', England: 'ENG', 'New Zealand': 'NZ', 'South Africa': 'SA', 'Sri Lanka': 'SL', 'West Indies': 'WI',
  Afghanistan: 'AFG', USA: 'USA', Zimbabwe: 'ZIM', Bangladesh: 'BAN', Ireland: 'IRE', Netherlands: 'NED', Scotland: 'SCO', Nepal: 'NEP' };
/** Where, short enough for a row: a country code for overseas players, the state for Indians. */
export const short = (p) => (p.overseas ? CODE[p.country] || p.country : p.state || p.country);
export const ROLE_WORD = { bat: 'Batter', wk: 'Keeper', ar: 'All-rounder', bowl: 'Bowler' };

const n0 = (x) => (x == null ? null : Number(x).toLocaleString('en-IN'));

/** The one line under a name: the scope first, then the numbers that matter for the role, balls always shown. In the ranked
 * view the line comes from the ranked scope, so the numbers match the ranking. */
export function statLine(p, scope) {
  const key = scope || p.lead;
  const s = key && p[key];
  if (!s) return null;
  const bat = s.bat; const bowl = s.bowl;
  const batBits = bat && [`${n0(bat.runs)} runs`, bat.sr != null ? `SR ${bat.sr}` : null, `${n0(bat.balls)}b`].filter(Boolean).join(' · ');
  const bowlBits = bowl && [`${bowl.wkts} wkts`, bowl.econ != null ? `econ ${bowl.econ.toFixed(1)}` : null, `${n0(bowl.balls)}b`]
    .filter(Boolean).join(' · ');
  const batFirst = p.role === 'bat' || p.role === 'wk' || (p.role === 'ar' && (bat?.balls || 0) >= (bowl?.balls || 0));
  const main = batFirst ? batBits || bowlBits : bowlBits || batBits;
  return { scope: s.label, text: main };
}

/** Impact view rows: rank, the number, and the scale for its bar. */
export function ranked(data, scope, visible) {
  const keep = new Set(visible.map((p) => p.sr));
  const bySr = new Map(data.players.map((p) => [p.sr, p]));
  const metric = (p) => (scope === 'smat' ? p.smat.impact : p.recent.impact_per_100);
  const all = data.rank[scope].map((sr, i) => ({ p: bySr.get(sr), rank: i + 1 }));
  const max = Math.max(...all.map((r) => Math.abs(metric(r.p))), 1);
  const rows = all.filter((r) => keep.has(r.p.sr)).map((r) => ({ ...r, value: metric(r.p), share: metric(r.p) / max }));
  const rankedSet = new Set(all.map((r) => r.p.sr));
  const rest = visible.filter((p) => !rankedSet.has(p.sr));
  return { rows, rest };
}
