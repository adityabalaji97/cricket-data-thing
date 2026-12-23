// The draft and the weekly game after it, in words and lists (FANTASY_PLAN.md F10). The server decides everything
// (services/fantasy_draft.py, services/fantasy_weeks.py); this only explains it.
import { ROLES, SIZE } from './fantasyRules';
import { ROLE_ORDER } from './fantasyPicker';
import { placeOf } from './fantasyTable';

export const CLOCKS = [
  [60, '1 minute', 'live'], [120, '2 minutes', 'live'],
  [3600, '1 hour', 'slow'], [4 * 3600, '4 hours', 'slow'], [12 * 3600, '12 hours', 'slow'],
];
export const isLive = (clock) => clock < 3600;
export const clockWords = (clock) => (CLOCKS.find(([s]) => s === clock) || [0, `${Math.round(clock / 60)} minutes`])[1];

/** How long a live draft takes when people use about half their time: "about 26 minutes". */
export const liveLength = (clock, picks) => `about ${Math.max(5, Math.round((clock * picks) / 120))} minutes`;

export const onTurn = (seats, turn) => {
  const lap = Math.floor(turn / seats.length);
  const place = turn % seats.length;
  return seats[lap % 2 ? seats.length - 1 - place : place];
};

/** The next turn that is this member's, from `turn` on, or null. */
export const nextTurn = (d, member, from = d.turn) => {
  for (let n = from; n < d.total; n += 1) if (onTurn(d.seats, n) === member) return n;
  return null;
};

/** "0:43", "3 h 12 min", "18 min". */
export const timeLeft = (ms, live) => {
  const s = Math.max(0, Math.ceil(ms / 1000));
  if (live) return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  const minutes = Math.max(1, Math.ceil(s / 60));
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h${minutes % 60 ? ` ${minutes % 60} min` : ''}`;
};

export const teamOf = (d, member) => d.people.find((p) => p.member === member)?.team_name || 'Someone who left';

/** What the page says first, and the line under it. */
export const draftNews = (d) => {
  if (d.finished) return { title: 'The draft is over', hint: d.tournament.practice ? 'The matches have been played, so the scores are in.' : 'Everyone has a full squad. Set your lineup for the first week.' };
  const round = `Round ${Math.floor(d.turn / d.seats.length) + 1} of ${d.rounds}`;
  const mine = nextTurn(d, d.me, d.on === d.me ? d.turn + 1 : d.turn);
  if (d.on === d.me) {
    const again = mine === null ? 'It’s your last.' : mine === d.turn + 1 ? 'You pick again straight after.' : `You pick again ${placeOf(mine + 1)}.`;
    return { title: `Your pick, ${placeOf(d.turn + 1)} of ${d.total}`, hint: `${round}. ${again}` };
  }
  const away = mine === null ? '' : mine - d.turn === 1 ? 'You’re next.' : `You pick after ${mine - d.turn} more.`;
  return { title: `${teamOf(d, d.on)} to pick`, hint: `${round}. ${away || 'You have all your players.'}` };
};

/** This round's seats in order: {turn, member, pick: the player's id, or null}. */
export const thisRound = (d) => {
  const lap = Math.min(Math.floor(d.turn / d.seats.length), d.rounds - 1);
  return d.seats.map((_, i) => {
    const turn = lap * d.seats.length + i;
    return { turn, member: onTurn(d.seats, turn), pick: d.picks.find((p) => p.turn === turn)?.pid ?? null };
  });
};

export const whyNot = (d, player) => d.blocked.roles[player.role] || d.blocked.sides[player.team] || '';

// ---- lineups

export const legal11 = (players) => players.length === SIZE && ROLE_ORDER.every((r) => {
  const n = players.filter((p) => p.role === r).length;
  return n >= ROLES[r].min && n <= ROLES[r].max;
});

/** The lineup with two players changing places, or null when that wouldn't leave a legal 11. `week`: {xi, bench} of ids. */
export const changed = (week, a, b, byId) => {
  if (a === b) return null;
  const all = week.xi.concat(week.bench);
  const next = all.map((p) => (p === a ? b : p === b ? a : p));
  const xi = next.slice(0, week.xi.length);
  if (week.xi.includes(a) && week.xi.includes(b)) return null;
  return legal11(xi.map((p) => byId.get(p))) ? { xi, bench: next.slice(week.xi.length) } : null;
};

/** Whether a squad can still put out an 11 with one player gone and another in. */
export const canSwap = (squad, going, coming) => {
  const after = squad.filter((p) => p.id !== going.id).concat(coming);
  const n = (r) => after.filter((p) => p.role === r).length;
  return ROLE_ORDER.every((r) => n(r) >= ROLES[r].min) && ROLE_ORDER.reduce((sum, r) => sum + Math.min(n(r), ROLES[r].max), 0) >= SIZE;
};

const shortDay = (day) => new Date(`${day}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
export const weekDates = (w) => `${shortDay(w.first)} to ${shortDay(w.last)}`;
/** "Sun 17 Jan, 7:00 pm" where the viewer is. */
export const moment = (iso) => `${new Date(iso).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })}, ${new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`;
