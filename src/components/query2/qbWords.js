// Plain words for the query builder (QUERY_BUILDER_PLAN.md): the chips that state a query, the labels in the filter
// sheet, and row labels in the answer. The query itself keeps the API's keys and values; only what the reader sees
// changes.

export const LINE_WORDS = {
  WIDE_OUTSIDE_OFFSTUMP: 'Wide off', OUTSIDE_OFFSTUMP: 'Off stump', ON_THE_STUMPS: 'Stumps', DOWN_LEG: 'Leg', WIDE_DOWN_LEG: 'Wide leg',
};
export const LENGTH_WORDS = {
  YORKER: 'Yorker', FULL: 'Full', GOOD_LENGTH: 'Good length', SHORT_OF_A_GOOD_LENGTH: 'Back of length', SHORT: 'Short', FULL_TOSS: 'Full toss',
};
export const KIND_WORDS = { 'pace bowler': 'pace', 'spin bowler': 'spin', 'mixture/unknown': 'unknown' };
export const PHASE_WORDS = { powerplay: 'Powerplay', middle: 'Middle overs', death: 'Death overs', new_ball: 'New ball', old_ball: 'Old ball', second_new_ball: 'Second new ball' };
export const ZONE_WORDS = { 1: 'Fine leg', 2: 'Square leg', 3: 'Midwicket', 4: 'Long on', 5: 'Long off', 6: 'Cover', 7: 'Point', 8: 'Third man' };
export const STYLE_WORDS = { RF: 'Right-arm fast', RFM: 'Right fast-medium', RMF: 'Right medium-fast', RM: 'Right-arm medium', LF: 'Left-arm fast', LFM: 'Left fast-medium', LMF: 'Left medium-fast', LM: 'Left-arm medium',
  OB: 'Off spin', LB: 'Leg spin', LBG: 'Leg spin, googly', SLA: 'Left-arm spin', LWS: 'Left wrist spin' };
const SHOT = (s) => (s || '').toLowerCase().replace(/_/g, ' ');

// Match conditions, and a Test's ball: dimension filters in the API ('home_away:eq:home'), one value each here.
export const CONDITIONS = {
  test_phase: { new_ball: 'with the new ball', old_ball: 'with the old ball', second_new_ball: 'with the second new ball' },
  home_away: { home: 'at home', away: 'away', neutral: 'at neutral grounds' },
  in_sena: { 'in SENA': 'in SENA', 'outside SENA': 'outside SENA' },
  against_sena: { 'v SENA': 'v SENA', 'v others': 'v non-SENA sides' },
  opponent_strength: { 'stronger side': 'v stronger sides', 'even side': 'v even sides', 'weaker side': 'v weaker sides' },
  series: { 'The Ashes': 'in the Ashes', 'Border-Gavaskar Trophy': 'in Border-Gavaskar Trophy Tests', 'World Cup': 'in World Cups', 'T20 World Cup': 'in T20 World Cups',
    'Champions Trophy': 'in Champions Trophies', 'Asia Cup': 'in Asia Cups' },
  test_day: { 1: 'on day 1', 2: 'on day 2', 3: 'on day 3', 4: 'on day 4', 5: 'on day 5' },
  test_session: { 1: 'in the first session', 2: 'in the second session', 3: 'in the last session' },
  ball_colour: { 'pink ball': 'with the pink ball', 'red ball': 'with the red ball' },
  lead: { 'behind by 100+': '100+ behind', 'behind by 1-99': 'up to 99 behind', 'level to 149 ahead': 'level to 149 ahead', '150-299 ahead': '150-299 ahead', '300+ ahead': '300+ ahead' },
  required_rate: { 'under 4': 'needing under 4 an over', '4-5.9': 'needing 4-6 an over', '6-7.9': 'needing 6-8 an over', '8-9.9': 'needing 8-10 an over', '10-11.9': 'needing 10-12 an over', '12+': 'needing 12+ an over' },
  wickets_down_bucket: { '0-1': '0-1 wickets down', '2-3': '2-3 wickets down', '4-5': '4-5 wickets down', '6-9': '6+ wickets down' },
  batting_order: { openers: 'opening', '3-4': 'batting at 3-4', '5-7': 'batting at 5-7', '8-11': 'batting at 8-11' },
};
// Conditions that mean something in some formats only.
export const CONDITION_FORMATS = { test_phase: ['TEST'], test_day: ['TEST'], test_session: ['TEST'], ball_colour: ['TEST'], lead: ['TEST'], required_rate: ['T20', 'ODI', 'ALL'] };
const SERIES_IN = { TEST: ['The Ashes', 'Border-Gavaskar Trophy'], ODI: ['World Cup', 'Champions Trophy', 'Asia Cup'], T20: ['T20 World Cup', 'Asia Cup'] };
export const seriesIn = (fmt) => SERIES_IN[fmt] || Object.keys(CONDITIONS.series);
/** The natural order of a split's values (a day, a rate), or null. */
export const conditionOrder = (name) => (CONDITIONS[name] && name !== 'series' ? Object.keys(CONDITIONS[name]) : null);
const conditionOf = (f) => { const [name, op, value] = String(f).split(':'); return op === 'eq' && CONDITIONS[name]?.[value] ? { name, value } : null; };

/** The value a condition is set to, or null. */
export const conditionValue = (filters, name) => (filters?.dimension_filters || []).map(conditionOf).find((c) => c?.name === name)?.value ?? null;

/** The filters with a condition set, or cleared by an empty value; other dimension filters stay. */
export const withCondition = (filters, name, value) => ({ ...filters,
  dimension_filters: [...(filters?.dimension_filters || []).filter((f) => conditionOf(f)?.name !== name), ...(value ? [`${name}:eq:${value}`] : [])] });

/** A Test's day or its new ball means nothing in another format, so a switch of format leaves it out. */
export const forFormat = (filters, fmt) => Object.keys(CONDITIONS).reduce((f, name) => {
  const v = conditionValue(f, name);
  const fits = v == null || ((CONDITION_FORMATS[name] || [fmt]).includes(fmt) && (name !== 'series' || seriesIn(fmt).includes(v)));
  return fits ? f : withCondition(f, name, null);
}, filters);

/** Who took the catch: a list, in one dimension filter ('fielder:in:Joe Root|Steven Smith'). */
export const fieldersOf = (filters) => {
  const f = (filters?.dimension_filters || []).find((x) => /^fielder:(in|eq):/.test(x));
  return f ? f.replace(/^fielder:(in|eq):/, '').split('|') : [];
};
export const withFielders = (filters, names) => ({ ...filters,
  dimension_filters: [...(filters?.dimension_filters || []).filter((f) => !f.startsWith('fielder:')), ...(names.length ? [`fielder:in:${names.join('|')}`] : [])] });

/** Where the matches were played ('country:eq:Australia', 'country:in:England|Australia'); 'country:ne:' leaves one out. */
const countriesWith = (filters, op) => (filters?.dimension_filters || []).filter((x) => op.test(x)).flatMap((x) => x.replace(op, '').split('|'));
export const countriesOf = (filters) => countriesWith(filters, /^country:(?:in|eq):/);
const countriesLeftOut = (filters) => countriesWith(filters, /^country:ne:/);
const IN_COUNTRY = /^country:(?:in|eq):/;
export const withCountries = (filters, names) => ({ ...filters,
  dimension_filters: [...(filters?.dimension_filters || []).filter((f) => !IN_COUNTRY.test(f)),
    ...(names.length ? [`country:${names.length > 1 ? 'in' : 'eq'}:${names.join('|')}`] : [])] });
const COUNTRY_SHORT = { 'United Arab Emirates': 'the UAE', 'United States of America': 'the USA', 'West Indies': 'the West Indies', Netherlands: 'the Netherlands' };
const inCountry = (c) => COUNTRY_SHORT[c] || c;
// Where most matches are; the rest are a search away in the same list.
export const COUNTRIES = ['Australia', 'Bangladesh', 'England', 'India', 'New Zealand', 'Pakistan', 'South Africa', 'Sri Lanka', 'United Arab Emirates',
  'West Indies', 'Zimbabwe', 'Afghanistan', 'Canada', 'Hong Kong', 'Ireland', 'Kenya', 'Malaysia', 'Namibia', 'Nepal', 'Netherlands', 'Oman',
  'Papua New Guinea', 'Qatar', 'Rwanda', 'Scotland', 'Singapore', 'Uganda', 'United States of America'];

/** Every catch as a spot on the ground: the grouping the map is drawn from. */
export const CATCH_MAP = ['wagon_x', 'wagon_y'];
export const isCatchMap = (groupBy) => (groupBy || []).join(',') === CATCH_MAP.join(',');
/** A query as it should run: the balls a fielder caught say nothing on their own, so with nothing to split by they're drawn. */
export const forFielding = (filters, groupBy) => {
  const caught = fieldersOf(filters).length > 0 || (groupBy || []).includes('fielder') || isCatchMap(groupBy);
  const g = fieldersOf(filters).length && !(groupBy || []).length ? CATCH_MAP : groupBy;
  return { filters: caught && (isCatchMap(g) || !(filters.dismissal || []).length) ? { ...filters, dismissal: ['caught'] } : filters, groupBy: g };
};

/** The group-bys offered as quick chips: label, the API's group_by. */
export const GROUP_CHIPS = [
  ['By year', ['year']],
  ['By phase', ['phase']],
  ['Pace v spin', ['bowl_kind']],
  ['Line & length', ['line', 'length']],
  ['Scoring zones', ['wagon_zone']],
  ['By venue', ['venue']],
  ['By batter', ['batter']],
  ['By bowler', ['bowler']],
  ['By fielder', ['fielder']],
];
/** SENA is about national sides, so its quick chip shows where every match is an international. */
export const groupChipsFor = (fmt) => [...GROUP_CHIPS.slice(0, 2), ['Home v away', ['home_away']],
  ...(['TEST', 'ODI'].includes(fmt) ? [['In SENA', ['in_sena']]] : []), ...(fmt === 'TEST' ? [['By day', ['test_day']]] : [['Required rate', ['required_rate']]]),
  ['Wickets down', ['wickets_down_bucket']], ...GROUP_CHIPS.slice(2)];

// A phase is a range of overs, counted from 0 as the API does. A Test's old ball isn't one range: see CONDITIONS.
export const PHASE_OVERS = { T20: { powerplay: [0, 5], middle: [6, 14], death: [15, 19] }, ODI: { powerplay: [0, 9], middle: [10, 39], death: [40, 49] } };
/** The phase the over filters are, '' with none set, null for other overs. */
export const phaseOf = (filters, fmt) => {
  const { over_min: a, over_max: b } = filters || {};
  if (a == null && b == null) return '';
  return Object.entries(PHASE_OVERS[fmt] || {}).find(([, [x, y]]) => x === Number(a ?? 0) && y === Number(b))?.[0] ?? null;
};
export const withPhase = (filters, fmt, phase) => { const [a, b] = PHASE_OVERS[fmt]?.[phase] || [null, null]; return { ...filters, over_min: a, over_max: b }; };

export const GROUP_WORDS = {
  year: 'year', season: 'season', phase: 'phase', bowl_kind: 'pace or spin', bowl_style: 'bowling type', line: 'line', length: 'length',
  wagon_zone: 'scoring zone', venue: 'venue', batter: 'batter', bowler: 'bowler', batting_team: 'batting team', bowling_team: 'bowling team',
  competition: 'competition', country: 'country', shot: 'shot', bat_hand: 'batting hand', innings: 'innings', match_id: 'match',
  format: 'format', dismissal: 'dismissal', partnership: 'partnership', non_striker: 'partner', match_outcome: 'result', batting_position: 'batting position',
  over: 'over', crease_combo: 'batting pair', toss_decision: 'toss', home_away: 'home or away', in_sena: 'in SENA or not', against_sena: 'v SENA or not',
  opponent_strength: 'opponent strength', series: 'series or tournament', test_day: 'day', test_session: 'session', ball_colour: 'ball colour', lead: 'lead or deficit',
  required_rate: 'required rate', wickets_down_bucket: 'wickets down', fielder: 'fielder',
};

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const dateWords = (s, e) => {
  const d = (x) => { const t = new Date(`${x}T00:00:00`); return `${MONTHS[t.getMonth()]} ${t.getFullYear()}`; };
  if (s && e) {
    if (s === e) { const t = new Date(`${s}T00:00:00`); return `${t.getDate()} ${MONTHS[t.getMonth()]} ${t.getFullYear()}`; }
    if (s.slice(5) === '01-01' && e.slice(5) === '12-31' && s.slice(0, 4) === e.slice(0, 4)) return s.slice(0, 4);
    return `${d(s)} to ${d(e)}`;
  }
  if (s) return s.slice(5) === '01-01' ? `since ${s.slice(0, 4)}` : `since ${d(s)}`;
  return `to ${d(e)}`;
};

/** A value in plain words, by its filter key. */
export const valueWords = (key, v) => {
  if (key === 'line') return LINE_WORDS[v] || v;
  if (key === 'length') return LENGTH_WORDS[v] || v;
  if (key === 'bowl_kind') return `v ${KIND_WORDS[v] || v}`;
  if (key === 'phase') return PHASE_WORDS[v] || v;
  if (key === 'bowl_style') return STYLE_WORDS[v] || v;
  if (key === 'home_away') return { home: 'Home', away: 'Away', neutral: 'Neutral' }[v] || v;
  if (key === 'test_day') return `Day ${v}`;
  if (key === 'test_session') return { 1: 'First session', 2: 'Second session', 3: 'Last session' }[v] || v;
  if (key === 'required_rate') return `${v} an over`;
  if (key === 'wickets_down_bucket') return `${v === '6-9' ? '6+' : v} down`;
  if (['opponent_strength', 'ball_colour', 'lead'].includes(key)) return v ? `${String(v)[0].toUpperCase()}${String(v).slice(1)}` : v;
  if (key === 'crease_combo') return { rhb_rhb: 'Two right-handers', lhb_lhb: 'Two left-handers', lhb_rhb: 'Left and right', rhb_lhb: 'Left and right' }[String(v).toLowerCase()] || v;
  if (key === 'in_sena') return { 'in SENA': 'In SENA', 'outside SENA': 'Outside SENA' }[v] || v;
  if (key === 'wagon_zone') return ZONE_WORDS[v] || `zone ${v}`;
  if (key === 'shot') return SHOT(v);
  if (key === 'format') return { T20: 'T20s', ODI: 'ODIs', TEST: 'Tests' }[v] || v;
  if (key === 'innings') return `${['1st', '2nd', '3rd', '4th'][Number(v) - 1] || v} innings`;
  if (key === 'bat_hand') return v === 'LHB' ? 'left-handers' : 'right-handers';
  return String(v);
};

const OP = { gte: 'at least', gt: 'over', lte: 'at most', lt: 'under', eq: '', ne: 'not', in: '' };
const OTHER = { venue: '', innings_count: 'innings', batter_ball_number: 'ball of the innings', bowler_over_number: 'over of the bowler', batting_position: 'batting at' };
/** A condition with no control of its own, in words: 'innings_count:gte:15' is "innings at least 15". It must still be seen. */
export const otherWords = (d) => { const [name, op, ...rest] = String(d).split(':'); const v = rest.join(':').split('|').join(' or '); return [name === 'venue' ? 'not at' : OTHER[name] || name.replace(/_/g, ' '), name === 'venue' ? '' : OP[op], name === 'venue' ? v.split(',')[0] : v].filter(Boolean).join(' '); };

/**
 * The chips that state a query, in reading order: who, against whom, where, when, the ball, the situation, how it's
 * shown. Each is {key, label, values?}: removing a chip clears its key (or one value of a list).
 */
export const queryChips = (filters, groupBy) => {
  const f = filters || {};
  const out = [];
  const list = (key, words = (v) => valueWords(key, v)) => (f[key] || []).forEach((v) => out.push({ key, value: v, label: words(v) }));
  list('batters'); list('players'); list('bowlers');
  list('batting_teams', (v) => `${v} batting`); list('bowling_teams', (v) => `${v} bowling`); list('teams');
  fieldersOf(f).forEach((v) => out.push({ key: 'fielder', value: v, label: `caught by ${v}` }));
  if (f.venue) out.push({ key: 'venue', label: f.venue });
  countriesOf(f).forEach((v) => out.push({ key: 'country', value: v, label: `in ${inCountry(v)}` }));
  countriesLeftOut(f).forEach((v) => out.push({ key: 'country_out', value: v, label: `outside ${inCountry(v)}` }));
  (f.leagues || []).forEach((v) => out.push({ key: 'leagues', value: v, label: v }));
  if (f.include_international) out.push({ key: 'include_international', label: f.top_teams ? `T20Is, top ${f.top_teams}` : 'internationals' });
  if (f.start_date || f.end_date) out.push({ key: 'dates', label: dateWords(f.start_date, f.end_date) });
  list('bowl_kind'); list('bowl_style', (v) => `v ${(STYLE_WORDS[v] || v).replace(/^[A-Z](?=[a-z])/, (c) => c.toLowerCase())}`); list('line'); list('length'); list('shot'); list('shot_family', (v) => SHOT(v));
  list('wagon_zone'); list('dismissal', (v) => `out ${String(v).toLowerCase()}`);
  if (f.bat_hand) out.push({ key: 'bat_hand', label: valueWords('bat_hand', f.bat_hand) });
  // A whole innings (overs 1-20 or 1-50) says nothing: no chip.
  const wholeInnings = (f.over_min == null || Number(f.over_min) === 0) && (f.over_max == null || [19, 49].includes(Number(f.over_max)));
  if ((f.over_min != null || f.over_max != null) && !wholeInnings) {
    const a = f.over_min != null ? Number(f.over_min) + 1 : 1; const b = f.over_max != null ? Number(f.over_max) + 1 : null;
    out.push({ key: 'overs', label: b ? `overs ${a}-${b}` : `from over ${a}` });
  }
  (f.dimension_filters || []).map(conditionOf).filter(Boolean).forEach((c) => out.push({ key: c.name, value: c.value, label: CONDITIONS[c.name][c.value] }));
  (f.dimension_filters || []).filter((d) => !conditionOf(d) && !/^(fielder|country):/.test(d)).forEach((d) => out.push({ key: 'other', value: d, label: otherWords(d) }));
  if (f.innings) out.push({ key: 'innings', label: valueWords('innings', f.innings) });
  if (f.is_chase != null && f.is_chase !== '') out.push({ key: 'is_chase', label: f.is_chase === true || f.is_chase === 'true' ? 'chasing' : 'setting a target' });
  list('match_outcome', (v) => (v === 'win' ? 'in wins' : v === 'loss' ? 'in defeats' : v === 'draw' ? 'in draws' : v));
  list('toss_decision', (v) => `chose to ${v}`);
  list('crease_combo', (v) => valueWords('crease_combo', v).toLowerCase());
  if (f.day_or_night) out.push({ key: 'day_or_night', label: f.day_or_night === 'night' ? 'in night games' : 'in day games' });
  if (f.control != null && f.control !== '') out.push({ key: 'control', label: Number(f.control) === 1 ? 'in control' : 'false shots' });
  if (isCatchMap(groupBy)) out.push({ key: 'group_by', label: 'where caught' });
  else (groupBy || []).length && out.push({ key: 'group_by', label: `by ${groupBy.map((g) => GROUP_WORDS[g] || g).join(' & ')}` });
  (f.having || []).forEach((h) => out.push({ key: 'having', value: h, label: otherWords(h) }));
  [['min_runs', '+ runs'], ['min_wickets', '+ wickets']].forEach(([k, w]) => f[k] && out.push({ key: k, label: `${f[k]}${w}` }));
  if (f.min_balls) out.push({ key: 'min_balls', label: `${f.min_balls}+ balls` });
  return out;
};

/** The query in one line of words: the follow-up box sends it as the context of a refinement. */
export const queryInWords = (filters, groupBy) => queryChips(filters, groupBy).map((c) => c.label).join(', ');

const PEOPLE_WORDS = { batter: 'Batters', bowler: 'Bowlers', venue: 'Grounds', batting_team: 'Sides', bowling_team: 'Sides', partnership: 'Partnerships', fielder: 'Fielders', competition: 'Competitions', country: 'Countries' };
const NARROWS = ['batters', 'bowlers', 'players', 'batting_teams', 'bowling_teams', 'teams', 'venue', 'leagues', 'country'];
/** What a shared picture is of: the query in words. Never the question as typed: the filters may have changed since, and it may be an opinion or name
 * a measure we didn't use (cricket review, 31 Dec 2026). format: "T20s"; by: the measure of a ranking, first: "lowest" where that isn't the usual end. */
export const definition = (filters, groupBy, { format, by, first } = {}) => {
  const ranked = by && (groupBy || []).find((g) => PEOPLE_WORDS[g]); const chips = queryChips(filters, ranked ? groupBy.filter((g) => g !== ranked) : groupBy); const words = chips.map((c) => c.label).join(', ');
  const any = ranked && /^T20/.test(format) && !filters.include_international && !chips.some((c) => NARROWS.includes(c.key)); // every side there is, not only the strong ones
  const what = [any && `all ${format}`, words, !any && !(/^T20/.test(format) && chips.some((c) => c.key === 'leagues')) && format].filter(Boolean).join(', '); // a T20 league needs no "T20s"
  const line = [ranked && `${PEOPLE_WORDS[ranked]} by ${by}${first ? `, ${first} first` : ''}`, what].filter(Boolean).join(': '); return line && line[0].toUpperCase() + line.slice(1);
};

/** Clear a chip from the query. */
export const removeChip = (filters, groupBy, chip) => {
  const f = { ...filters };
  let g = [...(groupBy || [])];
  if (chip.key === 'group_by') g = [];
  else if (chip.key === 'dates') { f.start_date = null; f.end_date = null; }
  else if (chip.key === 'overs') { f.over_min = null; f.over_max = null; }
  else if (chip.key === 'include_international') { f.include_international = false; f.top_teams = null; }
  else if (chip.key === 'fielder') f.dimension_filters = withFielders(f, fieldersOf(f).filter((v) => v !== chip.value)).dimension_filters;
  else if (chip.key === 'country') f.dimension_filters = withCountries(f, countriesOf(f).filter((v) => v !== chip.value)).dimension_filters;
  else if (chip.key === 'country_out') f.dimension_filters = (f.dimension_filters || []).filter((x) => x !== `country:ne:${chip.value}`);
  else if (chip.key === 'other') f.dimension_filters = (f.dimension_filters || []).filter((x) => x !== chip.value);
  else if (CONDITIONS[chip.key]) f.dimension_filters = withCondition(f, chip.key, null).dimension_filters;
  else if (Array.isArray(f[chip.key])) f[chip.key] = f[chip.key].filter((v) => v !== chip.value);
  else f[chip.key] = Array.isArray(filters[chip.key]) ? [] : null;
  return { filters: f, groupBy: g };
};

const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

/** The date presets in the filter sheet, newest first: [label, start_date]. Any time has no start. */
export const datePresets = (today = new Date()) => {
  const y = today.getFullYear();
  return [['Any time', null], ['This year', `${y}-01-01`], [`Since ${y - 1}`, `${y - 1}-01-01`],
    [`Since ${y - 2}`, `${y - 2}-01-01`], [`Since ${y - 3}`, `${y - 3}-01-01`]];
};

/** Which preset the dates are, or 'custom' when they're picked by hand. */
export const datePresetOf = (f, today = new Date()) => {
  if (!f.start_date && !f.end_date) return 'Any time';
  if (f.end_date) return 'custom';
  const hit = datePresets(today).find(([, s]) => s === f.start_date);
  return hit ? hit[0] : 'custom';
};

/** Dates as the query should get them. A phone's date picker fills in today when it's opened and closed, which made
 * "today to today" ranges with no matches (14 Nov 2026: Gurjapneet Singh, Rovman Powell), so a range that starts today
 * or later goes; a range picked backwards is turned round. */
export const cleanDates = (f, today = new Date()) => {
  const t = isoDay(today);
  let { start_date: s, end_date: e } = f;
  // A start of today or later holds nothing yet; its end goes with it. An end in the future ("IPL 2026" ends 31 Dec) stays.
  if (s && s >= t) { s = null; if (e && e >= t) e = null; }
  if (s && e && s > e) [s, e] = [e, s];
  return { ...f, start_date: s || null, end_date: e || null };
};

/** The filters with empty values left out, keys in order: two equal strings are the same filters. */
const filterKey = (f) => JSON.stringify(Object.keys(f || {}).sort()
  .filter((k) => { const v = f[k]; return v != null && v !== '' && !(Array.isArray(v) && !v.length); })
  .map((k) => [k, Array.isArray(f[k]) ? [...f[k]].map(String).sort() : String(f[k])]));

/** Filters changed by hand no longer match the question that made them (14 Nov 2026: a card titled "Sanju Samson …
 * pace heavy sides" went on to show Axar Patel and Dewald Brevis), so the question goes and the chips say what's asked.
 * A new grouping keeps it: "Kohli v spin since 2023" is still the question when it's split by phase. */
export const questionAfterEdit = (question, before, after) => (filterKey(before) === filterKey(after) ? question : null);

/** A follow-up's label is the first question and the latest follow-up, not every step ("A … B … C … D"). */
export const followLabel = (question, inWords, t) => `${(question || '').split(' … ')[0] || inWords} … ${t}`;
