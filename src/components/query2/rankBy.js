import { isCatchMap, fieldersOf } from './qbWords';

// What a ranking is ranked by: the measure the question names, which way round, and the usual one when it names none.
// The server does the ranking over every row (services/query_rank.py); this decides what to ask it for.

export const PEOPLE = ['batter', 'bowler', 'partnership', 'non_striker'];
const ENTITIES = [...PEOPLE, 'venue', 'batting_team', 'bowling_team'];
export const PRIMER = ['wpa_per_innings', 'impact', 'impact_per_100', 'impact_per_innings', 'raa', 'raa_per_100', 'waa', 'wpa'];
/** Totals: they add up, so they rank people and years but say little across categories. */
export const COUNTS = ['runs', 'wickets', 'sixes', 'fours', 'boundaries', 'dots', 'balls', 'innings_count', 'hundreds', 'fifties', 'fifty_plus', 'five_fors', 'highest'];
const INNINGS_COUNTS = ['hundreds', 'fifties', 'fifty_plus', 'five_fors'];

// Conditions aren't the thing being ranked: "min 1000 balls", "avg 40+", "strike rate above 140", "4+ wickets", "minimum 1500 runs".
const CONDITIONS = [
  /\b(?:min(?:imum)?|at\s*least|atleast|more than|over|under|above|below|with)\.?\s+(?:of\s+)?\d[\d,]*\+?\s*(?:balls?|deliveries|runs|innings|wickets?|wkts?|sixes|matches|games)?/gi,
  /\b(?:avg|average|strike\s*rate|sr|economy|control\s*%?)\s*(?:of|over|above|under|below|between|[<>]=?)?\s*\d[\d.,]*\s*[+%]?/gi,
  /\b\d[\d,]*\s*\+\s*(?:balls?|deliveries|runs|innings|wickets?|wkts?|average|avg|strike\s*rate|sr|matches)/gi,
  /\bimpact\s+(?:player|sub)\w*/gi,
];
// First match wins, so the longer names come first.
const WORDS = [
  // Speed first: "fastest century" is a rate, not a count of centuries.
  ['strike_rate', /\b(?:fastest|quickest|slowest)\s+(?:(?:to\s+)?scor|bat|inning|hundred|fift|centur|ton|player|half)\w*|\bscores?\s+(?:the\s+)?(?:fastest|quickest|slowest)\b/i],
  ['wpa_per_innings', /(?:\bwpa\b|\bwins?\s+added\b)\s*(?:per|\/|an?|every)\s*(?:inning|match|game)/i],
  ['runs_per_innings', /\b(average|avg|mean)\s+(\w+\s+)?(score|total)s?\b|\b(score|total|runs)s?\s+(per|an?|each)\s+innings\b/i],
  ['wpa', /\bwpa\b|win\s+prob\w*\s+added|\bwins?\s+added\b/i],
  ['raa_per_100', /\braa\s*(?:per|\/|an?)\s*(?:100|hundred)/i],
  ['raa', /\braa\w*\b|runs\s+(?:above|over)\s+average/i],
  ['waa', /\bwaa\b|wickets\s+(?:above|over)\s+average/i],
  ['impact_per_100', /\bimpact\s*(?:per|\/|an?|every)\s*(?:100|hundred|ball)/i],
  ['impact_per_innings', /\bimpact\s*(?:per|\/|an?|every)\s*(?:inning|match|game)/i],
  ['impact', /\b(?:impact|impactful|imact)\b/i],
  ['five_fors', /\b(?:five|5)[-\s]?(?:wicket|wkt|for|fer)s?(?:\s+hauls?)?\b|\bfifers?\b|\bfive-?fors?\b/i],
  ['hundreds', /\b(?:hundreds|centuries|tons|100s|century)\b/i],
  ['fifties', /\b(?:fifties|half[-\s]?centur(?:y|ies)|50s)\b/i],
  ['economy', /\beconom(?:y|ical)\b|\brunrate\b|\brun\s*rate\b|\bruns?\s+(?:per|an)\s+over\b|\b(?:cheapest|tightest|stingiest|expensive)\b/i],
  ['balls_per_dismissal', /\bballs\s+(?:per|a|an)\s+(?:wicket|dismissal|out)\b|\bbowling\s+strike\s*rate\b/i],
  ['strike_rate', /\bstrike[-\s]*rates?\b|\bs\/?r\b/i],
  ['dot_percentage', /\bdot(?:\s*balls?)?\s*(?:%|percent\w*|rate)/i],
  ['dots', /\bdots?\b(?:\s+balls?)?/i],
  ['boundary_percentage', /\bboundary\s*(?:%|percent\w*|rate)/i],
  ['control_percentage', /\bcontrol\b(?:\s*(?:%|percent\w*|rate))?|\bfalse\s+shots?\b/i],
  ['sixes', /\b(?:sixes|6s|maximums|six[-\s]?hitt\w+)\b/i],
  ['fours', /\b(?:fours|4s)\b/i],
  ['boundaries', /\bboundar(?:y|ies)\b/i],
  ['wickets', /\b(?:wickets?|wkts?)\b(?!\s*-?\s*(?:keep|taking\s+length))/i],
  ['average', /\b(?:average|avg|averages|averaging)\b/i],
  ['balls', /\bballs\s+(?:faced|bowled|played)\b/i],
  ['innings_count', /\b(?:most|fewest)\s+(?:innings|matches|games|appearances)\b/i],
  ['highest', /\b(?:highest|best|top)\s+(?:individual\s+)?scores?\b/i],
  ['runs', /\bruns?\b|\btotals?\b|\brun[-\s]?scorers?\b|\bscorers?\b|\bscores?\b/i],
];

const bare = (text) => CONDITIONS.reduce((t, r) => t.replace(r, ' '), text || '');

/** The measure a question names, or null: "Most sixes in the IPL" is sixes. */
export const namedMeasure = (text) => {
  if (/\b(?:50|fifty)\s*(?:\+|-?\s*plus)\s*(?:scores?|knocks?|innings)\b/i.test(text || '')) return 'fifty_plus';
  if (/\b(?:100|hundred)\s*(?:\+|-?\s*plus)\s*(?:scores?|knocks?|innings)\b/i.test(text || '')) return 'hundreds';
  const t = bare(text);
  const hit = WORDS.find(([, r]) => r.test(t));
  return hit ? hit[0] : null;
};

/** Is less of it better? Runs, sixes and averages are the other way round for a bowler. */
export const lowerIsBetter = (key, persp) => {
  if (key === 'economy') return true;
  if (['dot_percentage', 'dots'].includes(key)) return persp !== 'bowl';
  if (['average', 'balls_per_dismissal', 'runs_per_innings', 'boundary_percentage', 'strike_rate', 'control_percentage', 'runs', 'sixes', 'fours', 'boundaries', 'highest'].includes(key)) return persp === 'bowl';
  return false;
};

/** 'asc' or 'desc' when the question says which end it wants ("lowest", "most", "worst"); null for the best end. */
export const askedOrder = (text, key, persp) => {
  const t = bare(text).toLowerCase();
  if (!key) return null;
  const best = lowerIsBetter(key, persp) ? 'asc' : 'desc';
  const other = best === 'asc' ? 'desc' : 'asc';
  if (/\bworst\b|\bpoorest\b/.test(t)) return other;
  if (key === 'economy' && /\bexpensive\b/.test(t)) return /\bleast\s+expensive\b/.test(t) ? 'asc' : 'desc';
  if (key === 'economy' && /\beconomical|cheapest|tightest|stingiest\b/.test(t)) return /\bleast\s+economical\b/.test(t) ? 'desc' : 'asc';
  // "Highest strike rate" for bowlers means the best one, which is the fewest balls a wicket.
  if (key === 'balls_per_dismissal' && /strike/.test(t)) return /\blowest|slowest\b/.test(t) ? 'desc' : 'asc';
  if (/\b(?:lowest|fewest|least|smallest|slowest)\b/.test(t)) return 'asc';
  if (/\b(?:highest|most|biggest|largest|fastest|quickest)\b/.test(t)) return 'desc';
  return null;
};

/** A bowler's strike rate is balls a wicket, and in one innings the highest score is the runs. */
export const forSide = (key, persp, groups = []) => (persp === 'bowl' && key === 'strike_rate' ? 'balls_per_dismissal'
  : key === 'highest' && (groups || []).includes('match_id') ? 'runs' : key);

const named = (f) => [...(f?.batters || []), ...(f?.bowlers || []), ...(f?.players || [])].length;
const pinned = { batter: 'batters', bowler: 'bowlers', batting_team: 'batting_teams', bowling_team: 'bowling_teams' };
const open = (g, f) => (g === 'venue' ? !f?.venue : !pinned[g] || (f?.[pinned[g]] || []).length !== 1);

/** Is the answer a ranking? One thing on its own, or people, sides or matches split by something else. */
export const isRanking = (groups, filters, measure = null) => {
  const g = (groups || []).filter((k) => open(k, filters));
  if (!g.length || isCatchMap(groups) || g.includes('fielder') || fieldersOf(filters).length) return false;
  if (g.length === 1) return [...ENTITIES, 'competition', 'country', 'match_id'].includes(g[0]);
  if (g.length === 2 && g.includes('line') && g.includes('length')) return false;
  if (!g.some((k) => ENTITIES.includes(k) || k === 'match_id')) return false;
  return Boolean(measure) || !named(filters);
};

/** Has this query Impact? Men's T20s since 2015, not the Hundred. */
export const hasImpact = (filters, fmt) => fmt === 'T20' && !(filters?.end_date && filters.end_date < '2015-01-01')
  && !((filters?.leagues || []).length > 0 && filters.leagues.every((l) => /hundred/i.test(l)) && !filters.include_international);

/** The usual measure for a ranking whose question names none. */
export const usualMeasure = (groups, filters, persp, fmt) => {
  const g = groups || [];
  const person = g.some((k) => PEOPLE.includes(k) && open(k, filters));
  if (g.includes('match_id')) return persp === 'bowl' ? 'wickets' : 'runs';
  if (person && hasImpact(filters, fmt)) return named(filters) && named(filters) <= 3 ? 'impact_per_100' : 'impact';
  if (person && ['ODI', 'TEST'].includes(fmt)) return 'average';
  return null;
};

/** What to ask the server for: {by, order}, or null when the answer isn't a ranking. */
export const rankFor = (groups, filters, measure, order, persp, fallback) => {
  if (!isRanking(groups, filters, measure)) return null;
  const by = measure || fallback;
  return { by, order: order || (lowerIsBetter(by, persp) ? 'asc' : 'desc') };
};

/** "Most hundreds" counts innings, so the ranking is by player, not a list of the innings themselves. */
export const forMeasure = (filters, groupBy, measure) => {
  if (!INNINGS_COUNTS.includes(measure) || !(groupBy || []).includes('match_id')) return { filters, groupBy };
  const g = groupBy.filter((k) => !['match_id', 'innings', 'match_date'].includes(k));
  if (!g.length) return { filters, groupBy };
  return { filters: { ...filters, min_runs: null, min_wickets: null }, groupBy: g };
};

/** The parser adds a small minimum of its own (20 to 50 balls) to every ranking. The server works out a better one, so only
 * a minimum the question asks for counts. */
export const floorAsked = (text) => /\b\d[\d,]*\s*\+?\s*(?:balls?|deliveries)\b|\bmin(?:imum)?\.?\s+(?:of\s+)?\d|\bat\s*least\s+\d|\bqualif/i.test(text || '');
export const dropFloor = (filters, question, groups) => (filters?.min_balls && question && !floorAsked(question) && isRanking(groups, filters, 'runs')
  ? { ...filters, min_balls: null } : filters);

/** "Fastest century" is a list of innings: {groupBy, minRuns}, or null. */
export const speedMark = (text) => {
  const m = /\b(?:fastest|quickest|slowest)\b[^.]*?\b(centur\w*|hundreds?|tons?|half[-\s]?centur\w*|fift\w+)/i.exec(text || '');
  return m ? { groupBy: ['match_id', 'innings', 'batter'], minRuns: /^(half|fift)/i.test(m[1]) ? 50 : 100 } : null;
};

/** What a question asks for that nothing here counts, to be said rather than quietly answered with something else. */
export const cantRank = (text) => {
  const t = text || '';
  if (/\bducks?\b/i.test(t) && !/duckworth/i.test(t)) return 'Ducks aren’t counted here yet';
  if (/\bmaidens?\b/i.test(t)) return 'Maidens aren’t counted here yet';
  if (/\b(?:fastest|quickest)\s+(?:batters?\s+|bowlers?\s+)?to\s+(?:reach\s+)?\d|\bfewest\s+(?:balls|innings|matches)\s+to\b/i.test(t)) return 'Who was quickest to a career mark isn’t counted here yet';
  return null;
};

/** The line shown over an answer that isn't quite what was asked; from the question, so a shared link says it too. */
export const caveat = (text) => {
  if (speedMark(text)) return 'How many balls the mark itself took isn’t counted, so this is strike rate over the whole innings.';
  const cant = cantRank(text);
  return cant ? `${cant}, so this is ranked another way.` : null;
};

/** "Lowest totals" is about innings that ran their course: a side's innings, fewest runs first. */
export const wantsFinished = (rank, groups) => Boolean(rank) && rank.by === 'runs' && rank.order === 'asc' && (groups || []).includes('match_id')
  && (groups || []).includes('batting_team') && !(groups || []).some((g) => PEOPLE.includes(g));

export const FULL_MEMBERS = ['India', 'Australia', 'England', 'West Indies', 'New Zealand', 'South Africa', 'Pakistan', 'Sri Lanka', 'Bangladesh', 'Afghanistan', 'Ireland', 'Zimbabwe'];
/** ODIs and T20Is rank full members' players on rates (their own games in full, whoever they were against); totals take everyone.
 * Returns the filter to add, or null. */
export const fullMembers = (rank, groups, filters, persp, fmt) => {
  const rate = rank && !(COUNTS.includes(rank.by) || ['impact', 'raa', 'waa', 'wpa'].includes(rank.by));
  const internationals = fmt === 'ODI' || (fmt === 'T20' && (filters?.leagues || []).join() === 'T20I');
  const free = !named(filters) && !['teams', 'batting_teams', 'bowling_teams', 'match_ids'].some((k) => (filters?.[k] || []).length)
    && !(filters?.dimension_filters || []).some((d) => /country/.test(d));
  if (!rate || !internationals || !free || !(groups || []).some((g) => PEOPLE.includes(g))) return null;
  return persp === 'bowl' ? 'bowling_teams' : 'batting_teams';
};

/** What the "ranked by" menu offers. */
export const choices = (groups, filters, persp, fmt) => {
  const g = groups || [];
  const primer = hasImpact(filters, fmt) ? ['impact', 'impact_per_100', 'raa', 'wpa'] : [];
  const match = g.includes('match_id');
  if (persp === 'bowl') return [...primer, 'wickets', 'economy', 'average', 'balls_per_dismissal', 'dot_percentage', 'dots', ...(match || !g.includes('bowler') ? [] : ['five_fors'])];
  if (g.some((k) => ['batter', 'partnership'].includes(k)) || match) {
    return [...primer, 'runs', 'strike_rate', ...(match ? [] : ['average']), 'sixes', 'fours', ...(match || !g.includes('batter') ? [] : ['hundreds', 'fifties', 'highest']), 'boundary_percentage', 'dot_percentage', 'control_percentage'];
  }
  return ['runs_per_innings', 'runs', 'strike_rate', 'economy', 'average', 'sixes', 'fours', 'boundary_percentage', 'dot_percentage'];
};
