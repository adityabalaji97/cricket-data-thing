// A Matchups page's address (/matchups): the two sides and what the balls are narrowed to, defaults left out.
export const SIDE_KEYS = ['bat', 'bat_team', 'bat_hand', 'bowl', 'bowl_team', 'bowl_type'];
export const ASK_KEYS = ['format', 'league', ...SIDE_KEYS, 'length', 'country', 'since', 'squads'];
export const IPL_SIDES = ['Chennai Super Kings', 'Delhi Capitals', 'Gujarat Titans', 'Kolkata Knight Riders', 'Lucknow Super Giants', 'Mumbai Indians', 'Punjab Kings', 'Royal Challengers Bengaluru', 'Rajasthan Royals', 'Sunrisers Hyderabad'];

export const matchupHref = (ask = {}) => {
  const q = new URLSearchParams();
  ASK_KEYS.forEach((k) => { if (ask[k] && !(k === 'format' && ask[k] === 'T20')) q.set(k, ask[k]); });
  const s = q.toString();
  return `/matchups${s ? `?${s}` : ''}`;
};

export const readAsk = (search) => {
  const q = new URLSearchParams(search); const ask = {};
  ASK_KEYS.forEach((k) => { const v = q.get(k); if (v) ask[k] = v; });
  ask.format = ['ODI', 'TEST'].includes(ask.format) ? ask.format : 'T20';
  return ask;
};

/** Two IPL sides open on today's squads, for any side they have played for, unless the address says otherwise. */
export const canSquads = (ask) => ask.format === 'T20' && IPL_SIDES.includes(ask.bat_team) && IPL_SIDES.includes(ask.bowl_team) && ask.bat_team !== ask.bowl_team;
export const bySquads = (ask) => canSquads(ask) && ask.squads !== '0' && !(ask.bat && ask.bowl);

/** What the server is asked: the address with its defaults settled. */
export const apiQuery = (ask) => {
  const q = new URLSearchParams({ format: ask.format });
  // Two players reached through today's squads: every ball between them, whoever they were playing for.
  const alone = ask.bat && ask.bowl && canSquads(ask) && ask.squads !== '0';
  [...SIDE_KEYS, 'league', 'length', 'country'].forEach((k) => { if (ask[k] && !(alone && /_team$/.test(k))) q.set(k, ask[k]); });
  if (ask.since) q.set('since', ask.since === 'all' ? '1990' : ask.since);
  if (bySquads(ask)) q.set('squads', 'true'); else if (canSquads(ask) && !ask.league) q.set('league', 'IPL');
  return q.toString();
};

const STYLES = { RF: 'rap', RFM: 'rap', RMF: 'rap', RM: 'rap', LF: 'lap', LFM: 'lap', LMF: 'lap', LM: 'lap', OB: 'off', LB: 'leg', LBG: 'leg', SLA: 'sla', LWS: 'lws' };
const one = (v) => { const a = Array.isArray(v) ? v : v ? [v] : []; return a.length === 1 ? a[0] : null; };
const many = (v) => (Array.isArray(v) ? v.length : v ? 1 : 0);
/** Filters a matchup can't carry: with one of these on, the page would answer a different question. */
const OTHER = ['players', 'venue', 'teams', 'line', 'shot', 'shot_family', 'control', 'wagon_zone', 'dismissal', 'innings', 'over_min', 'over_max', 'match_outcome', 'is_chase', 'chase_outcome', 'toss_decision', 'day_or_night', 'crease_combo', 'match_ids', 'exclude_batters', 'exclude_bowlers', 'partnership_players', 'having'];

/** The matchup a query-builder question asks about, or null when it names one side only or asks something a matchup can't. */
export const matchupOfQuery = (f = {}, format = 'T20') => {
  if (!['T20', 'ODI', 'TEST'].includes(format) || (f.query_mode && f.query_mode !== 'delivery')) return null;
  if (OTHER.some((k) => { const v = f[k]; return Array.isArray(v) ? v.length : v !== null && v !== undefined && v !== '' && v !== false; })) return null;
  if (['batters', 'bowlers', 'batting_teams', 'bowling_teams', 'length', 'leagues'].some((k) => many(f[k]) > 1)) return null;
  const dims = f.dimension_filters || []; const country = dims.map((d) => /^country:eq:(.+)$/.exec(d)?.[1]).find(Boolean); if (dims.length > (country ? 1 : 0)) return null;
  const styles = [...new Set((Array.isArray(f.bowl_style) ? f.bowl_style : []).map((s) => STYLES[s]))]; if (styles.length > 1 || (styles.length && !styles[0])) return null;
  const kind = one(f.bowl_kind); if (many(f.bowl_kind) > 1) return null;
  const y = /^(\d{4})-01-01$/.exec(f.start_date || ''); if ((f.start_date && !y) || f.end_date) return null;
  const ask = { format, bat: one(f.batters), bat_team: one(f.batting_teams), bat_hand: f.bat_hand || null, bowl: one(f.bowlers), bowl_team: one(f.bowling_teams), bowl_type: styles[0] || { 'pace bowler': 'pace', 'spin bowler': 'spin' }[kind] || null,
    length: one(f.length), country, league: format === 'T20' ? one(f.leagues) : null, since: y ? y[1] : null };
  const batting = ask.bat || ask.bat_team; const bowling = ask.bowl || ask.bowl_team || ask.bowl_type || ask.length;
  if (!((batting && bowling) || (ask.bowl && ask.bat_hand))) return null;
  if (canSquads(ask)) ask.squads = '0'; // the question was about their games
  return ask;
};
