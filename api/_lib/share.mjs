// Shared by api/og.mjs (preview images) and api/meta.mjs (per-page <head> for link unfurlers).
//
// A "share summary" is what a link to a Hindsight page should say about itself when pasted into
// WhatsApp / X / Slack / iMessage or read by a search engine: a title, a one-line description,
// and the data its preview image draws. Every fetch is time-boxed; on any failure the page falls
// back to the site-wide card rather than failing the unfurl.

import { readFileSync } from 'node:fs';

export const API_BASE = process.env.HINDSIGHT_API_BASE || 'https://cricket-data-thing-672dfbacf476.herokuapp.com';
export const SITE_URL = (process.env.SITE_URL || 'https://hindsightcricket.com').replace(/\/$/, '');
export const SITE_NAME = 'Hindsight';
// The brand's own channels: schema.org sameAs, so search engines tie them to the site.
export const SOCIAL_PROFILES = [
  'https://www.instagram.com/hindsightcricket',
  'https://www.youtube.com/@hindsightcricket',
];
export const ORGANIZATION = {
  '@context': 'https://schema.org', '@type': 'Organization', name: SITE_NAME, url: SITE_URL,
  logo: `${SITE_URL}/brand/instagram-avatar-bat-h.png`, sameAs: SOCIAL_PROFILES,
};
// One tagline everywhere (src/brand.js, public/index.html): keep the three in step.
export const DEFAULT_TITLE = 'Hindsight · Hindsight shows you why';
export const DEFAULT_DESCRIPTION =
  "Hindsight shows you why. Every ball of men's T20s and ODIs, answered in plain words: Impact, win probability, matchups and match previews.";

export async function getJSON(path, timeoutMs = 6000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${API_BASE}${path}`, { signal: controller.signal });
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

const signed = (value, digits = 1) => `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value).toFixed(digits)}`;

// "Kolkata Knight Riders" -> "KKR"; short names pass through.
export const shortTeam = (name) => {
  if (!name) return '';
  const words = name.split(/\s+/).filter(Boolean);
  return name.length > 12 && words.length > 1 ? words.map((w) => w[0]).join('').toUpperCase() : name;
};

async function scorecardSummary(id) {
  const [data, recap] = await Promise.all([
    getJSON(`/matches/${encodeURIComponent(id)}/scorecard`),
    getJSON(`/matches/${encodeURIComponent(id)}/recap`).catch(() => null),
  ]);
  if (!data?.match) return null;
  const story = recap?.available ? recap.headline : null;
  const { match, summary } = data;
  const scores = (summary?.innings_scores || []).map((s) => `${shortTeam(s.team)} ${s.runs}/${s.wickets} (${s.overs})`);
  const primer = summary?.primer;
  const impact = primer?.innings?.map((inn) => `${shortTeam(inn.team)} ${signed(inn.impact)}`).join(' · ');
  const top = (summary?.top_performers || []).slice(0, 2).map((p) => `${p.player} ${p.label || ''}`.trim());
  const description = [story, match.result_text, scores.join(' v '), impact ? `Impact ${impact}` : null, top.length ? `Top: ${top.join(', ')}` : null]
    .filter(Boolean).join(' · ');
  return {
    kind: 'scorecard',
    title: `${match.team1} v ${match.team2}: ${match.result_text} | ${SITE_NAME}`,
    description: description.slice(0, 280),
    card: {
      kicker: [match.competition || match.event_name, match.date].filter(Boolean).join(' · '),
      headline: match.result_text || `${match.team1} v ${match.team2}`,
      lines: (summary?.innings_scores || []).map((s) => ({ team: shortTeam(s.team), score: `${s.runs}/${s.wickets}`, overs: s.overs })),
      impact: primer?.innings?.map((inn) => ({ team: shortTeam(inn.team), value: inn.impact })) || null,
      wp: primer?.win_probability || null,
      story,
    },
  };
}

const ORD = (n) => `${n}${[11, 12, 13].includes(n % 100) ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th')}`;

// The verdict screen's numbers (GET /player/{name}/summary, VERDICT_SCREEN_PLAN.md V7): the verdict line, wins added
// by season for each role shown, and the player's three best ranks. Null when there's no summary (the old card).
async function verdictSummary(name, format = 'T20') {
  // Recent first; a player with nothing recent (retired) gets his career (since 2015).
  const s = (await getJSON(`/player/${encodeURIComponent(name)}/summary`, 8000))
    || (await getJSON(`/player/${encodeURIComponent(name)}/summary?period=career`, 8000));
  if (!s || !s.roles || !Object.keys(s.roles).length) return null;
  const main = s.primary_role;
  const shown = [main, main === 'bowl' ? 'bat' : 'bowl'].filter((r) => s.roles[r] && (r === main || s.allrounder));
  const ranks = shown.flatMap((r) => (s.roles[r].peers.qualified ? s.roles[r].peers.metrics : [])
    .map((m) => ({ ...m, role: r })))
    .sort((a, b) => a.rank / a.n - b.rank / b.n)
    .slice(0, 3);
  // The page's own answer (services/player_page.py), so a shared link says what the page does.
  const page = await getJSON(`/player-page?name=${encodeURIComponent(name)}&format=${format}`, 9000); const says = page?.headline;
  const RANKED = { bat: [['wpa', 'Wins added'], ['sr', 'Strike rate'], ['av', 'Average']], bowl: [['wpa', 'Wins added'], ['ec', 'Economy'], ['av', 'Average']] };
  const places = page?.ranked ? RANKED[page.role].filter(([k]) => page.me.rank[k]).map(([k, label]) => ({ label, rank: page.me.rank[k][0], n: page.me.rank[k][1], role: page.role })) : [];
  if (places.length > 1) ranks.splice(0, ranks.length, ...places);
  const id = s.identity || {};
  const kicker = [id.side, id.bowling_style && shown.includes('bowl') ? id.bowling_style : null,
    shown.includes('bat') && id.batting_position ? (id.batting_position <= 2 ? 'opener' : `bats #${id.batting_position}`) : null].filter(Boolean).join(' · ');
  const since = String(s.window.start_date).slice(0, 4);
  const scope = `${s.format} · since ${since} · ${s.scope === 'strong' ? 'v strong sides' : 'every match'}`;
  return {
    kind: 'player',
    // The title and the image take the headline (the standouts make the full line too long for either).
    title: `${/^[A-Z]/.test(says || '') ? `${s.player} ${says[0].toLowerCase()}${says.slice(1)}` : `${s.player}: ${says || s.verdict_headline || s.verdict || 'T20 verdict'}`} | ${SITE_NAME}`,
    description: `${says ? '' : s.verdict ? `${s.verdict} ` : ''}${ranks.map((m) => `${m.label}: ${ORD(m.rank)} of ${m.n}`).join('. ')}. ${scope}.`,
    card: {
      kicker: kicker || 'Player',
      headline: s.player,
      verdict: says || s.verdict_headline || s.verdict,
      scope,
      seasons: s.has_wins_added ? shown.map((r) => ({ role: r, rows: (s.roles[r].seasons || []).map((y) => ({ year: y.year, wpa: y.wpa })) })) : [],
      ranks: ranks.map((m) => ({ label: m.label, rank: `${ORD(m.rank)} of ${m.n}`, role: m.role, top: m.rank / m.n <= 0.25 })),
    },
  };
}

async function playerSummary(name) {
  const verdict = await verdictSummary(name).catch(() => null);
  if (verdict) return verdict;
  const base = `format=T20&gender=male&group_by=year&limit=100`;
  let payload = await getJSON(`/query/deliveries?batters=${encodeURIComponent(name)}&${base}`, 8000);
  let role = 'batting';
  let rows = (payload?.data || []).filter((r) => r.metric_balls > 0);
  if (!rows.length) {
    payload = await getJSON(`/query/deliveries?bowlers=${encodeURIComponent(name)}&${base}&group_by=bowler`, 8000);
    rows = (payload?.data || []).filter((r) => r.metric_balls > 0);
    role = 'bowling';
  }
  if (!rows.length) {
    return { kind: 'player', title: `${name}: T20 stats | ${SITE_NAME}`, description: DEFAULT_DESCRIPTION, card: { kicker: 'Player', headline: name, lines: [] } };
  }
  rows.sort((a, b) => Number(b.year) - Number(a.year));
  const latest = rows[0];
  const totalImpact = rows.reduce((sum, r) => sum + (r.impact || 0), 0);
  const totalWpa = rows.reduce((sum, r) => sum + (r.wpa || 0), 0);
  const description = `${name} (${role}), ${latest.year}: Impact ${signed(latest.impact)} (${signed(latest.impact_per_100)} per 100 balls), WPA ${signed(latest.wpa, 2)}. `
    + `Since ${rows[rows.length - 1].year}: Impact ${signed(totalImpact)}, WPA ${signed(totalWpa, 2)}.`;
  return {
    kind: 'player',
    title: `${name}: T20 Impact, WPA & stats | ${SITE_NAME}`,
    description,
    card: {
      kicker: `${role === 'bowling' ? 'Bowling' : 'Batting'} · men's T20`,
      headline: name,
      stats: [
        { label: `Impact ${latest.year}`, value: signed(latest.impact) },
        { label: 'Per 100 balls', value: signed(latest.impact_per_100) },
        { label: `WPA ${latest.year}`, value: signed(latest.wpa, 2) },
      ],
      bars: rows.slice(0, 8).reverse().map((r) => ({ label: String(r.year).slice(2), value: r.impact || 0 })),
    },
  };
}

// Team colours (src/utils/teamPalette.json, shared with the app), made readable on the dark card: the primary if it
// has 3:1 contrast on the background, else the secondary (GT's navy gives way to its gold), else none.
let palette = null;
function teamColour(team) {
  try {
    palette = palette || JSON.parse(readFileSync(new URL('../../src/utils/teamPalette.json', import.meta.url), 'utf8'));
  } catch {
    return null;
  }
  const t = palette.teams?.[team] || palette.teams?.[palette.aliases?.[team]];
  if (!t) return null;
  const lum = (hex) => {
    const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  };
  const contrast = (hex) => (lum(hex) + 0.05) / (lum('#0a0c11') + 0.05);
  return [t.primary, t.secondary].find((c) => /^#[0-9a-f]{6}$/i.test(c || '') && contrast(c) >= 3) || null;
}

// The team page (GET /team-page): record, rating rank among its competition's sides, phase ranks, best batter and bowler.
async function teamSummary(team) {
  const p = await getJSON(`/team-page?team=${encodeURIComponent(team)}`, 8000);
  if (!p || !p.played) {
    return { kind: 'text', title: `${team}: T20 team profile | ${SITE_NAME}`, description: DEFAULT_DESCRIPTION, card: { kicker: 'Team', headline: team } };
  }
  const comp = p.scope?.competition || 'T20';
  const since = String(p.window.start_date).slice(0, 4);
  const sides = p.scope?.label || 'sides';
  const rating = p.rating?.rank ? `rated ${ORD(p.rating.rank)} of ${p.rating.of} ${sides}` : null;
  const bat = [...(p.top?.bat || [])].sort((a, b) => (b.raa || 0) - (a.raa || 0))[0];
  // The team page ranks its bowlers by economy (services/team_page.py: wickets and runs above par don't repeat), so the
  // card shows its best: the most wickets among the five most economical named Boult for RR in Nov 2026, long gone.
  const bowl = (p.top?.bowl || [])[0];
  const PH = { powerplay: 'Powerplay', middle: 'Middle', death: 'Death' };
  const phases = Object.entries(PH).filter(([k]) => p.phases?.[k]).map(([k, label]) => ({
    label,
    bat: p.phases[k].bat ? { rank: p.phases[k].bat.rank, of: p.phases[k].bat.of } : null,
    bowl: p.phases[k].bowl ? { rank: p.phases[k].bowl.rank, of: p.phases[k].bowl.of } : null,
  }));
  const record = `Won ${p.won} of ${p.played}`;
  const best = [bat ? `${bat.name} ${signed(bat.raa, 0)} runs above par` : null,
    bowl ? `${bowl.name} the most economical at ${bowl.economy.toFixed(2)} an over` : null].filter(Boolean);
  return {
    kind: 'team',
    title: `${p.team}: ${comp} since ${since}, ${record.toLowerCase()} | ${SITE_NAME}`,
    description: `${p.team} in the ${comp} since ${since}: ${record.toLowerCase()}${rating ? `, ${rating}` : ''}. `
      + `${phases.map((x) => `${x.label}: batting ${ORD(x.bat?.rank)}, bowling ${ORD(x.bowl?.rank)} of ${x.bat?.of || x.bowl?.of}`).join('. ')}. ${best.join('. ')}.`,
    card: {
      kicker: `${comp} · since ${since}`, headline: p.team, colour: teamColour(p.team),
      sub: [record, rating].filter(Boolean).join(' · '), phases,
      best: [bat ? { role: 'Top batter', name: bat.name, value: `${signed(bat.raa, 0)} runs above par` } : null,
        bowl ? { role: 'Best economy', name: bowl.name, value: `${bowl.economy.toFixed(2)} an over · ${bowl.wickets} wkts` } : null].filter(Boolean),
    },
  };
}

// A matchup (/matchups?bat=&bowl=…): who against whom, and what it comes to when that is already worked out. The page's own rules for its
// address are in src/utils/matchupLinks.js; the names here are the address's.
const MATCHUP_KINDS = { pace: 'pace', spin: 'spin', rap: 'right-arm pace', lap: 'left-arm pace', off: 'off spin', leg: 'leg spin', sla: 'left-arm orthodox', lws: 'left-arm wrist spin' };
async function matchupSummary(params) {
  const get = (k) => params.get(k) || '';
  const hand = { LHB: 'left-handers', RHB: 'right-handers' }[get('bat_hand')];
  const bat = get('bat') || [get('bat_team'), hand].filter(Boolean).join(' ') || 'Everyone';
  const bowl = get('bowl') || [get('bowl_team'), MATCHUP_KINDS[get('bowl_type')]].filter(Boolean).join(' ') || 'all bowling';
  const fmt = ['ODI', 'TEST'].includes(get('format')) ? get('format') : 'T20';
  const where = [{ T20: get('league') || 'T20s', ODI: 'ODIs', TEST: 'Tests' }[fmt], get('country') && `in ${get('country')}`].filter(Boolean).join(' ');
  const headline = `${bat} v ${bowl}`;
  const out = { kind: 'text', title: `${headline}, ${where} | ${SITE_NAME}`, description: `Every ball: who comes out ahead, where they bowl it, where the runs go and how the wickets fall.`, card: { kicker: `Matchups, ${where}`, headline } };
  // Two players only: a side's page depends on its squads, and its first build can outlast a link preview.
  if (get('bat') && get('bowl') && !get('squads') && !get('bat_team') && !get('bowl_team')) {
    const q = new URLSearchParams(['bat', 'bowl', 'format', 'league', 'country', 'length'].filter((k) => get(k)).map((k) => [k, get(k)]));
    if (get('since')) q.set('since', get('since') === 'all' ? '1990' : get('since'));
    const d = await getJSON(`/matchup-page?${q}`, 8000);
    if (d?.o) out.description = `${d.o.r} off ${d.o.b}, ${d.o.w ? `out ${d.o.w === 1 ? 'once' : `${d.o.w} times`}` : 'never out'}, ${d.since}–${d.until}. Where it pitched, where the runs went, and what each is used to.`;
  }
  return out;
}

// Two players side by side (/compare?a=&b=…): the question, and each one's leading figure when that is already worked out.
async function compareSummary(params) {
  const get = (k) => params.get(k) || '';
  const fmt = ['ODI', 'TEST'].includes(get('format')) ? get('format') : 'T20'; const asked = ['bat', 'bowl'].includes(get('role')) ? get('role') : null;
  const q = new URLSearchParams({ a: get('a'), b: get('b'), format: fmt, scope: get('in') || 'strong' }); if (asked) q.set('role', asked);
  if (/^\d{4}$/.test(get('since'))) q.set('since', get('since'));
  const d = await getJSON(`/compare-page?${q}`, 8000); // names and, unless the link says, batting or bowling are the server's
  const [a, b] = d?.names || [get('a'), get('b')]; const role = asked || d?.role;
  const where = `${role ? `${role === 'bowl' ? 'bowling' : 'batting'} in ` : ''}${fmt === 'T20' && !['', 'strong', 'all'].includes(get('in')) ? (get('in') === 'T20I' ? 'T20Is' : `the ${get('in')}`) : { T20: 'T20s', ODI: 'ODIs', TEST: 'Tests' }[fmt]}`;
  const headline = `${a} or ${b}?`;
  const out = { kind: 'text', title: `${headline} ${where[0].toUpperCase()}${where.slice(1)} | ${SITE_NAME}`, description: 'Who is worth more, where each is the better one, and how they did against the same opponents.', card: { kicker: `Compare, ${where}`, headline } };
  if (d?.a && d?.b) {
    const say = (p) => { const v = p.all[d.main]; return v == null ? null : d.main === 'im' ? `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(1)}` : v.toFixed({ sr: 0, ec: 2, av: 1 }[d.main]); };
    const [x, y] = [say(d.a), say(d.b)];
    if (x && y) out.description = `${{ im: 'Impact per 100 balls', sr: 'Strike rate', ec: 'Economy', av: 'Average' }[d.main]} since ${d.since}: ${a} ${x}, ${b} ${y}. Where each is the better one, and how they did against the same opponents.`;
  }
  return out;
}

// A built squad (/team-builder?team=&add=&drop=&pin=, XI_BUILDER_PLAN.md X7): scored by the server the way the page
// scores it, so the preview and the page agree.
// The XI tab of Fix my team (?tab=xi&xi=&sub=&force=, on top of the squad's add/drop): scored by api/_lib/xiEngine.mjs, a
// checked copy of the app's scorer, from the same payload the page uses. With no XI in the link: the page's default.
async function xiTabSummary(params) {
  const team = params.get('team');
  const data = await getJSON(`/xi-builder?team=${encodeURIComponent(team)}`, 8000);
  if (!data || !data.squad) return null;
  const { scoreXI, defaultXI } = await import('./xiEngine.mjs');
  const dec = (s) => (s ? s.split('~').map(decodeURIComponent).filter(Boolean) : []);
  const added = dec(params.get('add')); const dropped = dec(params.get('drop'));
  const byName = Object.fromEntries([...data.squad, ...(data.pool || [])].map((p) => [p.name, p]));
  const squad = [...data.squad.filter((p) => !dropped.includes(p.name)), ...added.map((n) => byName[n]).filter(Boolean)];
  const players = Object.fromEntries(squad.map((p) => [p.name, p]));
  const fromUrl = dec(params.get('xi')).filter((n) => players[n]);
  const [forName, bats] = dec(params.get('sub'));
  const force = Object.fromEntries(dec(params.get('force')).map((x) => x.split(':')).filter(([n]) => players[n]));
  const xi = fromUrl.length === 12
    ? { twelve: fromUrl, sub: forName ? { name: fromUrl[11], for: forName, bats: bats === 'bat' } : null, force }
    : { ...defaultXI(squad, data.roles, data.bench), force };
  const s = scoreXI(xi, players, data.roles, data.bench);
  const name = data.team || team;
  const poss = name.endsWith('s') ? `${name}'` : `${name}'s`;  // Mumbai Indians' XI, CSK's XI
  const sub = xi.sub ? `Impact sub: ${xi.sub.name} for ${xi.sub.for}` : null;
  return {
    kind: 'xi_tab',
    title: `${poss} XI: ${s.at_level} of ${s.of} roles at playoff level | ${SITE_NAME}`,
    description: `${poss} XI as a reader picked it: ${s.order.slice(0, 4).join(', ')} and more. ${s.at_level} of ${s.of} roles at IPL playoff sides' level. Pick yours on Hindsight.`,
    card: { team: name, poss, colour: teamColour(name), at: s.at_level, of: s.of, sub,
      order: s.order.map((n) => ({ name: n, overseas: !!players[n]?.overseas })),
      roles: s.roles.map((r) => ({ label: r.label, status: r.status })) },
  };
}

// A Lineup Lab XII (/team-builder?team=&xi=&off=&ov=, LINEUP_LAB_PLAN.md L7): scored by api/_lib/lineupModel.mjs, a checked
// copy of the page's model, from the same cached payload, so the card and the page show the same number. With no lineup in
// the link (or one that no longer fits the squad): the side's default XII.
const NATIONS = { IND: 'India', AUS: 'Australia', ENG: 'England', SA: 'South Africa', NZ: 'New Zealand', PAK: 'Pakistan',
  SL: 'Sri Lanka', WI: 'West Indies', BAN: 'Bangladesh', AFG: 'Afghanistan', ZIM: 'Zimbabwe', IRE: 'Ireland' };
async function lineupSummary(params) {
  const want = (params.get('team') || 'CSK').toUpperCase();
  const intl = !!NATIONS[want] || Object.values(NATIONS).some((n) => n.toUpperCase() === want); // a T20I side: an XI, no sub
  const data = await getJSON(`/lineup-lab/data${intl ? '?comp=t20i' : ''}`, 8000);
  if (!data?.teams) return null;
  const code = data.teams[want] ? want : Object.keys(data.teams).find((c) => data.teams[c].name.toUpperCase() === want);
  if (!code) return null;
  const { makeModel, baseline, averageConceded, fromLink, toQuery, fmt, short } = await import('./lineupModel.mjs');
  const t = data.teams[code];
  const m = makeModel(data.base, t.squad);
  const dflt = () => m.fresh(t.xi, t.sub);
  const st = params.get('xi') ? fromLink(m, Object.fromEntries(params), dflt, intl ? 11 : 12) : dflt();
  const mine = toQuery(st) !== toQuery(dflt());
  const B = baseline(data);
  const r = m.raw(st);
  const bat = r.bat - B.bat; const bowl = r.bowl - B.bowl; const score = bat - bowl;
  const avg = averageConceded(data.base);
  const q = {};
  st.ov.forEach((n) => { if (n) q[n] = (q[n] || 0) + 1; });
  const attack = Object.entries(q).sort((a, b) => b[1] - a[1]).map(([n, k]) => `${short(n)} ${k}`).join(', ');
  const poss = t.name.endsWith('s') ? `${t.name}'` : `${t.name}'s`; // Mumbai Indians' XII, Punjab Kings' XII
  const xii = intl ? 'XI' : 'XII';
  const who = mine ? `${t.name} as a reader picked them` : `${poss} likely ${xii}`;
  const sub = st.off ? ` sub ${short(st.order[11])} for ${short(st.off)}.` : '';
  return {
    kind: 'lineup',
    title: `${t.name}: ${fmt(score)} runs a match v the average ${intl ? 'T20I' : 'IPL'} side | ${SITE_NAME}`,
    description: `${who}: ${fmt(score)} runs a match against the average ${intl ? 'full-member T20I side' : 'IPL 2027 side'}. `
      + `Order: ${st.order.slice(0, 11).map(short).join(', ')}.${sub} Overs: ${attack}. Pick yours on Hindsight.`,
    card: {
      team: t.name, colour: teamColour(t.name), mine, score: Math.round(score), fmt: fmt(score), intl, xii,
      bats: Math.round(avg + bat), concedes: Math.round(avg + bowl), avg: Math.round(avg),
      rows: st.order.map((n, k) => ({ no: k === 11 ? 'Sub' : String(k + 1), name: k === 11 ? `${short(n)} for ${short(st.off)}` : n,
        overseas: !!m.P(n)?.os, overs: q[n] || 0 })),
    },
  };
}

async function builderSummary(params) {
  const team = params.get('team');
  if (params.get('tab') === 'xi') return xiTabSummary(params);
  if (!team || !(params.get('add') || params.get('drop') || params.get('pin'))) return lineupSummary(params);
  const q = new URLSearchParams({ team, add: params.get('add') || '', drop: params.get('drop') || '', pin: params.get('pin') || '' });
  const s = await getJSON(`/xi-builder/score?${q.toString()}`, 8000);
  if (!s) return null;
  const surname = (n) => n.split(' ').slice(-1)[0];
  const moves = [s.added.length ? `In: ${s.added.map(surname).join(', ')}` : null,
    s.dropped.length ? `Out: ${s.dropped.map(surname).join(', ')}` : null].filter(Boolean).join(' · ');
  return {
    kind: 'xi',
    title: `${s.team}, rebuilt: ${s.at_level} of ${s.of} roles at playoff level | ${SITE_NAME}`,
    description: `${s.team} as a reader rebuilt them: ${s.at_level} of ${s.of} roles at IPL playoff sides' level (the real squad: ${s.was}).`
      + `${moves ? ` ${moves}.` : ''} Build your own on Hindsight.`,
    card: { team: s.team, colour: teamColour(s.team), at: s.at_level, was: s.was, of: s.of, moves,
      roles: s.roles.map((r) => ({ label: r.label, status: r.status })) },
  };
}

// A locked-in 19-0 draft (/games/19-0?d=&p=&r=1; formerly /games/season-draft): the same deal and score as the game
// (api/_lib/draftEngine.mjs, a checked copy of the app's), from the pinned data the API serves.
// The league comes from the path: /games/19-0 the IPL, /games/15-0 the BBL (/games/season-draft: the IPL, as before).
const DRAFT_LEAGUE = { '19-0': 'IPL', '15-0': 'BBL', 'season-draft': 'IPL' };
async function draftSummary(params, slug) {
  const league = DRAFT_LEAGUE[slug] || 'IPL';
  const dealId = params.get('d'); const picksStr = params.get('p') || '';
  const data = await getJSON(`/games/season-draft/data?league=${league}`, 8000);
  const n = data?.seasons?.length || 19; const name = `${n}-0`;
  const plain = { kind: 'draft', title: `${name}: can your ${league} XI make the playoffs in all ${n} seasons? | ${SITE_NAME}`,
    description: `Build an XI from ${n} years of ${league} player-seasons on a budget, then see how many seasons it makes the playoffs.`,
    card: { plain: true, name, league, n } };
  if (!data || !dealId || !/^[0-9]{11}$/.test(picksStr)) return plain;
  const { deal, profile, seasonResults, costTable, checkPicks, SLOTS, roleEdges, ROLE_NAMES } = await import('./draftEngine.mjs');
  const max = data.rules?.overseas_max || 4;
  const dealt = deal(data.cards, `season-draft-${dealId}`);
  const chosen = picksStr.split('').map(Number).map((k, i) => dealt[i]?.[k] || null);
  if (chosen.some((c) => !c) || !checkPicks(chosen, costTable(data.cards), max).complete) return plain;
  const res = seasonResults(profile(chosen), data.seasons, data.roles, dealId);
  const edges = roleEdges(profile(chosen), data.seasons, data.roles);
  const why = `Strongest: ${ROLE_NAMES[edges.strongest]} · Weakest: ${ROLE_NAMES[edges.weakest]}`;
  const made = res.filter((r) => r.made).length;
  const topped = res.filter((r) => r.topped).length;
  const line = made ? `Playoffs in ${made} of ${n}${topped ? ` · topped the table ${topped === 1 ? 'once' : topped === 2 ? 'twice' : `${topped} times`}` : ''}`
    : `Missed the playoffs in all ${n} seasons`;
  return {
    kind: 'draft',
    title: `${name}: my ${league} XI went ${made}-${n - made} | ${SITE_NAME}`,
    description: `${line}. ${why}. ${chosen.slice(0, 3).map((c) => `${c.name} ${c.season}`).join(', ')} and eight more. Same deal, can you beat it?`,
    card: { name, league, n, made, line, why, strip: res.map((r) => ({ s: r.season.slice(-2), made: r.made, topped: r.topped })),
      xi: chosen.map((c, i) => ({ slot: SLOTS[i].label, name: `${c.name} ${c.season}`, overseas: !!c.overseas, wk: !!c.wk })) },
  };
}

function venueSummary(params) {
  const venue = params.get('venue');
  if (!venue) return null;
  const t1 = params.get('team1');
  const t2 = params.get('team2');
  const fixture = t1 && t2 ? `${t1} v ${t2} at ` : '';
  const ground = venue.split(',')[0];
  return {
    kind: 'venue',
    title: `${fixture}${ground}: match preview | ${SITE_NAME}`,
    description: t1 && t2 ? `What to expect from ${t1} v ${t2}: the usual scores at ${ground}, who looks stronger, how the ground plays and who has the better of whom.`
      : `${venue}: par scores, what has been enough, pace or spin, and who does well there.`,
    card: { kicker: 'Match preview', headline: t1 && t2 ? `${t1} v ${t2}` : ground, sub: venue, lines: [] },
  };
}

function querySummary(params) {
  const who = [...params.getAll('batters'), ...params.getAll('bowlers'), ...params.getAll('players')].slice(0, 3);
  const groups = params.getAll('group_by');
  const leagues = params.getAll('leagues');
  const parts = [who.join(', '), groups.length ? `by ${groups.join(' & ').replace(/_/g, ' ')}` : null, leagues.join(', ')].filter(Boolean);
  const headline = parts.join(' · ') || 'Ask the ball-by-ball data anything';
  return {
    kind: 'query',
    title: `${headline} | ${SITE_NAME} query builder`,
    description: `Hindsight query builder: ${headline}. Runs, strike rate, Impact and win probability added from ball-by-ball data.`,
    card: { kicker: 'Query builder', headline, lines: [] },
  };
}

// Notes (/notes/:slug): an article. The preview image is the note's first chart as a 1200x630
// share card when it has one, else the branded text card. `note` rides along for api/meta.mjs,
// which renders the body into the page for crawlers.
const NOTE_KIND = { recap: 'Match recap', preview: 'Preview', analysis: 'Analysis', article: 'Article' };

const excerpt = (body, max = 200) => {
  const first = String(body || '').split(/^```hindsight[\s\S]*?^```/m)[0] || '';
  const plain = first.replace(/^#+.*$/gm, '').replace(/[*_`>]/g, '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/\s+/g, ' ').trim();
  return plain.length > max ? `${plain.slice(0, max - 1).trimEnd()}…` : plain;
};

async function noteSummary(slug) {
  const note = await getJSON(`/notes/${encodeURIComponent(slug)}`);
  if (!note?.title) return null;
  const description = (note.dek || excerpt(note.body_md) || note.title).slice(0, 280);
  const image = note.cover ? `${SITE_URL}/img/${note.cover}.png?size=card` : null;
  const author = note.author?.is_bot
    ? { '@type': 'Organization', name: note.author.name }
    : { '@type': 'Person', name: note.author?.name };
  return {
    kind: 'note',
    ogType: 'article',
    title: `${note.title} | ${SITE_NAME}`,
    description,
    image,
    published: note.published_at,
    modified: note.updated_at,
    author: note.author?.name,
    jsonLd: {
      '@context': 'https://schema.org',
      '@type': 'Article',
      headline: note.title.slice(0, 110),
      description,
      datePublished: note.published_at,
      dateModified: note.updated_at || note.published_at,
      author,
      publisher: { '@type': 'Organization', name: SITE_NAME, url: SITE_URL, sameAs: SOCIAL_PROFILES },
      mainEntityOfPage: `${SITE_URL}/notes/${note.slug}`,
      ...(image ? { image: [image] } : {}),
    },
    card: { kicker: `Notes · ${NOTE_KIND[note.kind] || 'Note'}`, headline: note.title, sub: note.dek || null },
    note,
  };
}

async function notesIndexSummary() {
  const data = await getJSON('/notes?limit=30');
  return {
    kind: 'notes',
    title: `Notes: recaps, previews and analysis | ${SITE_NAME}`,
    description: 'Match recaps, previews and analysis from ball-by-ball cricket data: Impact, win probability and records, with every chart frozen at the time of writing.',
    card: { kicker: 'Notes', headline: 'Recaps, previews and analysis', sub: 'From ball-by-ball data' },
    notes: data?.notes || [],
  };
}

// A shared graphic (/g/:id): its own title and the image itself as the preview card.
async function graphicSummary(id) {
  const snap = await getJSON(`/snapshots/${encodeURIComponent(id)}`);
  if (!snap) return null;
  return {
    kind: 'graphic',
    title: snap.title || 'A Hindsight graphic',
    description: 'Made on Hindsight from ball-by-ball cricket data. Make your own at hindsightcricket.com/query.',
    image: `${SITE_URL}/img/${encodeURIComponent(id)}.png?size=card`,
  };
}

// The home page (and /links, the bio link): what the site does, plus the latest finished match's
// biggest Impact as proof. A pinned tweet or a bio link shows this card, so it has to sell the click.
export const HOME_FEATURES = [
  ['Scorecards', 'Impact + win probability, every ball'],
  ['Query builder', 'Ask in plain English'],
  ['Match previews', 'Matchups, venue, form'],
  ['Players & venues', 'Line, length, phase, zones'],
];

async function latestImpact() {
  const recent = await getJSON('/recent-matches/discover?competition=all&flat=true&limit=4', 4000);
  for (const m of (recent?.matches || []).slice(0, 4)) {
    const data = await getJSON(`/matches/${encodeURIComponent(m.match_id)}/scorecard`, 4000);
    if (!data?.summary?.primer) continue;
    const rows = (data.innings || []).flatMap((inn) => [
      ...(inn.batting || []).map((r) => ({ ...r, figure: `${r.runs}${r.not_out ? '*' : ''} (${r.balls})` })),
      ...(inn.bowling || []).map((r) => ({ ...r, figure: r.figures })),
    ]).filter((r) => typeof r.impact === 'number');
    const top = rows.sort((a, b) => b.impact - a.impact)[0];
    if (!top) continue;
    return {
      match: `${shortTeam(data.match.team1)} v ${shortTeam(data.match.team2)}`,
      date: data.match.date,
      result: data.match.result_text,
      player: top.name,
      figure: top.figure,
      impact: signed(top.impact),
      path: `/scorecard/${m.match_id}`,
    };
  }
  return null;
}

async function homeSummary() {
  return {
    kind: 'home',
    title: DEFAULT_TITLE,
    description: DEFAULT_DESCRIPTION,
    card: { headline: 'Who really won the match?', sub: 'Impact and win probability for every ball of men\'s T20 cricket',
      features: HOME_FEATURES, latest: await latestImpact().catch(() => null) },
  };
}

/** Summary for a site path + query string, or null for the site-wide card. */
// The IPL 2027 auction list (/auction, AUCTION_PAGE_PLAN.md). The page's one call has everything: the list card shows the size of
// the list and this SMAT season's standouts in it; ?p=<list number> shows that player. Descriptive, like the page: no "value".
const lakh = (l) => (l >= 100 ? `₹${(l / 100).toFixed(2).replace(/\.?0+$/, '')} cr` : `₹${l} L`);
async function auctionSummary(params) {
  const data = await getJSON('/auction/data', 8000);
  const fallback = {
    kind: 'text', title: `IPL 2027 auction list, set by set | ${SITE_NAME}`,
    description: 'All 282 players in the IPL 2027 auction (16 December), in the order they come up, with each one\'s T20 numbers.',
    card: { kicker: 'IPL 2027 auction · 16 Dec', headline: 'All 282 players, set by set', sub: 'In auction order, with each one\'s numbers' },
  };
  if (!data?.players) return fallback;
  const sets = Object.fromEntries(data.sets.map((x) => [x.code, x.label]));
  const p = data.players.find((x) => String(x.sr) === params.get('p'));
  if (p) {
    const s = p.lead && p[p.lead];
    const bowlFirst = p.role === 'bowl' || (p.role === 'ar' && (s?.bowl?.balls || 0) > (s?.bat?.balls || 0));
    const stats = !s ? [] : bowlFirst && s.bowl
      ? [{ label: `Wickets · ${s.label}`, value: String(s.bowl.wkts) }, { label: 'Economy', value: s.bowl.econ != null ? s.bowl.econ.toFixed(2) : '–' },
        { label: 'Balls', value: String(s.bowl.balls) }]
      : s.bat ? [{ label: `Runs · ${s.label}`, value: String(s.bat.runs) }, { label: 'Strike rate', value: s.bat.sr != null ? String(s.bat.sr) : '–' },
        { label: 'Balls', value: String(s.bat.balls) }] : [];
    const where = p.overseas ? p.country : (p.state || p.country);
    return {
      kind: 'auction',
      title: `${p.name}: #${p.sr} in the IPL 2027 auction, ${lakh(p.base_lakh)} base | ${SITE_NAME}`,
      description: `${p.name} (${where}, ${p.age}) is #${p.sr} on the IPL 2027 auction list: ${sets[p.set] || p.set}, ${lakh(p.base_lakh)} base.`
        + (stats.length ? ` ${stats[0].label.split(' · ')[1]}: ${stats.map((x) => `${x.label.split(' · ')[0].toLowerCase()} ${x.value}`).join(', ')}.` : ''),
      card: { kicker: `IPL 2027 auction · #${p.sr} · ${lakh(p.base_lakh)} base`, headline: p.name,
        stats: stats.length ? stats : [{ label: 'Set', value: p.set }, { label: 'Base price', value: lakh(p.base_lakh) }],
        rows: [{ rank: '', name: sets[p.set] || p.set, sub: `${where} · ${p.age}`, value: '' }] },
    };
  }
  const bySr = Object.fromEntries(data.players.map((x) => [x.sr, x]));
  const top = data.rank.smat.slice(0, 3).map((sr, i) => bySr[sr]).filter(Boolean);
  const n = data.players.length;
  return {
    kind: 'auction',
    title: `IPL 2027 auction list: all ${n} players, set by set | ${SITE_NAME}`,
    description: `All ${n} players in the IPL 2027 auction (16 December), in the order they come up, with each one's T20 numbers. `
      + `This SMAT season's top three by Impact on the list: ${top.map((x) => x.name).join(', ')}.`,
    card: {
      kicker: 'IPL 2027 auction · 16 Dec', headline: `All ${n} players, set by set`,
      stats: [{ label: 'Players', value: String(n) }, { label: 'Sets', value: String(data.sets.length) },
        { label: 'At ₹2 cr base', value: String(data.players.filter((x) => x.base_lakh === 200).length) }],
      rowsTitle: 'SMAT 2026 Impact (runs), on the list',
      rows: top.map((x, i) => ({ rank: String(i + 1), name: x.name, sub: `${x.state || x.country} · ${lakh(x.base_lakh)}`, value: `+${Math.round(x.smat.impact)}` })),
    },
  };
}

export async function summarize(pathname, search) {
  if (pathname === '/' || /^\/links\/?$/.test(pathname)) return homeSummary();
  if (/^\/connect\/?$/.test(pathname)) {
    return {
      kind: 'text',
      title: `Use Hindsight in Claude or ChatGPT | ${SITE_NAME}`,
      description: 'Add the Hindsight connector to Claude or ChatGPT and ask ball-by-ball cricket questions in plain words: tables, charts and a link back. Free and read-only.',
      card: { kicker: 'Connector', headline: 'Ask Hindsight from Claude or ChatGPT', sub: 'Paste one URL, then ask about any player, phase or matchup' },
    };
  }
  if (/^\/fantasy(\/join\/[^/]+)?\/?$/.test(pathname)) {
    const invited = pathname.includes('/join/');
    return {
      kind: 'text',
      title: invited ? `You're invited to a fantasy league | ${SITE_NAME}` : `Fantasy 2027: pick 11 for the whole year | ${SITE_NAME}`,
      description: 'Pick 11 players once. They score for you all year in the big T20 leagues and internationals, on the runs they add or save.',
      card: { kicker: 'Fantasy 2027', headline: invited ? "You're invited to a fantasy league" : 'Pick 11 players for all of 2027', sub: 'One 11, every big T20 league, all year' },
    };
  }
  if (/^\/scorecards\/?$/.test(pathname)) {
    const asked = new URLSearchParams(search || '');
    if (asked.get('sort') === 'comebacks') {
      const comp = asked.get('competition') || ''; const [a, b] = [asked.get('team'), asked.get('opponent')];
      const where = { T20I: ' in T20Is', MLC: ' in MLC', "Men's Hundred": ' in the Hundred', '': '', all: '' }[comp] ?? ` in the ${comp}`;
      const headline = a ? `${a}${b ? ` v ${b}` : ''}: the biggest comebacks${where}` : `The biggest comebacks${where}`;
      return { kind: 'text', title: `${headline} | ${SITE_NAME}`, description: 'T20s won from the worst position since 2015, with the winner’s chance ball by ball.', card: { kicker: 'Scorecards', headline, sub: 'Won from the worst position' } };
    }
    return {
      kind: 'text',
      title: `Scorecards: every T20 and ODI, with Impact | ${SITE_NAME}`,
      description: 'Every T20 and ODI scorecard by competition, team, year or date, with Impact and win probability on every ball from 2015.',
      card: { kicker: 'Scorecards', headline: 'Every scorecard, ball by ball', sub: 'Filter by team, year or date: who added and saved the most runs' },
    };
  }
  const graphic = pathname.match(/^\/g\/([A-Za-z0-9]{6,16})\/?$/);
  if (graphic) return graphicSummary(graphic[1]);
  const params = new URLSearchParams(search || '');
  const scorecard = pathname.match(/^\/scorecard\/([^/]+)/);
  if (scorecard) return scorecardSummary(decodeURIComponent(scorecard[1]));
  if (pathname.startsWith('/player') && params.get('name')) return playerSummary(params.get('name'));
  if (/^\/matchups\/?$/.test(pathname) && ['bat', 'bat_team', 'bowl', 'bowl_team'].some((k) => params.get(k))) return matchupSummary(params);
  if (/^\/compare\/?$/.test(pathname) && params.get('a') && params.get('b')) return compareSummary(params);
  if (/^\/team\/?$/.test(pathname) && !params.get('team')) {
    const comp = params.get('in') || 'IPL'; const word = { T20I: 'T20Is', ODI: 'ODIs', TEST: 'Tests', MLC: 'MLC', "Men's Hundred": 'the Hundred' }[comp] || `the ${comp}`; const headline = `Who’s best in ${word}?`;
    return { kind: 'text', title: `${headline} | ${SITE_NAME}`, description: 'Every side by its rating, its last five, whether it wins with bat or ball, and who beats whom.', card: { kicker: 'Teams', headline } };
  }
  if (/^\/team\/?$/.test(pathname) && params.get('team')) return teamSummary(params.get('team'));
  if (/^\/team-builder\/?$/.test(pathname)) return builderSummary(params);
  { const m = pathname.match(/^\/games\/(19-0|15-0|season-draft)\/?$/); if (m) return draftSummary(params, m[1]); }
  if (/^\/auction\/?$/.test(pathname)) return auctionSummary(params);
  if (pathname.startsWith('/venue')) return venueSummary(params);
  if (pathname.startsWith('/query')) return querySummary(params);
  const note = pathname.match(/^\/notes\/([a-z0-9-]+)\/?$/);
  if (note) return noteSummary(note[1]);
  if (/^\/notes\/?$/.test(pathname)) return notesIndexSummary();
  return null;
}
