// A score taken apart, in words (FANTASY_PLAN.md F8). Numbers come from services/fantasy_captains.breakdown.
import { signed1 } from './fantasyTable';
import { distinctNames, shortName } from './fantasyPicker';

const overs = (balls) => (balls % 6 ? `${Math.floor(balls / 6)}.${balls % 6}` : `${balls / 6}`);
const several = (n, one, many = `${one}s`) => (n === 1 ? one : `${n} ${many}`);

/** What he did in a match: "103 (43), 1 for 20 in 4 overs, 2 catches". */
export const lineWords = (l) => {
  const out = [];
  if (l.runs !== undefined) out.push(`${l.runs}${l.out ? '' : '*'} (${l.balls})`);
  if (l.balls_bowled !== undefined) out.push(`${l.wickets} for ${l.conceded} in ${l.balls_bowled === 6 ? '1 over' : `${overs(l.balls_bowled)} overs`}`);
  if (l.catches) out.push(several(l.catches, 'a catch', 'catches'));
  if (l.stumpings) out.push(several(l.stumpings, 'a stumping', 'stumpings'));
  const runOuts = (l.run_outs_direct || 0) + (l.run_outs_shared || 0);
  if (runOuts) out.push(several(runOuts, 'a run-out', 'run-outs'));
  return out.length ? out.join(', ') : 'Played, didn’t bat or bowl';
};

const surname = (name) => shortName(name).replace(/^\S+\s(?=\S)/, '');
/** What to call each player in a sentence: his surname, or his full name when another of the 11 shares it. */
export const sentenceNames = (players) => distinctNames(players, surname);

/** What the captain was worth on a day, and who would have been worth more. `nameOf` gives sentence names. */
export const captainStory = (day, nameOf) => {
  const captain = day.players.find((p) => p.pid === day.captain);
  if (!captain) return '';
  const missed = day.chosen && day.chosen !== day.captain ? `${nameOf(day.chosen)} didn’t play, so ${nameOf(captain.pid)} was captain. ` : '';
  const worth = `${missed}Doubling ${nameOf(captain.pid)} was worth ${signed1(captain.impact)}.`;
  const best = day.players.reduce((a, p) => (p.impact > a.impact ? p : a), captain);
  if (day.players.length < 2) return worth;
  return best.pid === captain.pid ? `${worth} Nobody would have been better.` : `${worth} ${nameOf(best.pid)} would have been the best pick, at ${signed1(best.impact)}.`;
};

/** Under a player's name: "5 matches, captain twice". */
export const playerNote = (p) => {
  const parts = [p.matches ? several(p.matches, '1 match', 'matches') : 'Hasn’t played yet'];
  if (p.captained) parts.push(`captain ${p.captained === 1 ? 'once' : p.captained === 2 ? 'twice' : `${p.captained} times`}`);
  if (p.out) parts.push(`transferred out, last counted ${new Date(`${p.out}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })}`);
  return parts.join(', ');
};
