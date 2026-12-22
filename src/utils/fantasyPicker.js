// The squad picker's logic apart from the screen (FANTASY_PLAN.md F5). The rules themselves are fantasyRules.js.
import { ROLES, SIZE, canAdd } from './fantasyRules';
import { condenseName } from './playerNameUtils';

export const ROLE_ORDER = ['WK', 'BAT', 'AR', 'BOWL'];
export const ROLE_NAMES = { WK: ['Keeper', 'Keepers'], BAT: ['Batter', 'Batters'], AR: ['All-rounder', 'All-rounders'], BOWL: ['Bowler', 'Bowlers'] };

/** From the API's row to what the rules read: in the year game a player's side is his country. */
export const toPlayer = (row) => ({ ...row, side: row.country, overseas: false });

export const shortName = (name) => condenseName(name.replace(/\s*\([^)]*\)$/, ''));
const bare = (name) => name.replace(/\s*\([^)]*\)$/, '');
const surnames = (name) => shortName(name).split(' ').slice(1);

/** Short names for a group, except where two share a surname: "Mahedi Hasan" and "Nurul Hasan", never "M Hasan" and "N Hasan".
 * `short` says how to shorten the rest. */
export const distinctNames = (players, short = shortName) => new Map(players.map((p) => {
  const mine = surnames(p.name);
  const shared = players.some((o) => o !== p && surnames(o.name).some((w) => mine.includes(w)));
  return [p.id ?? p.pid, shared ? bare(p.name) : short(p.name)];
}));

export const signed = (n) => `${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(Math.round(n))}`;
export const creditsLeft = (picked, rules) => (rules.credits * 10 - picked.reduce((a, p) => a + Math.round(p.price * 10), 0)) / 10;

/** The 11 spots: who is in each role, what each role still needs, then open spots for anyone. */
export const slotsFor = (picked) => {
  const out = [];
  ROLE_ORDER.forEach((role) => {
    const have = picked.filter((p) => p.role === role);
    have.forEach((player) => out.push({ player, role }));
    for (let i = have.length; i < ROLES[role].min; i += 1) out.push({ role });
  });
  while (out.length < SIZE) out.push({});
  return out.slice(0, SIZE);
};

const list = (words) => (words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`);

/** What to do next, in a headline and a line under it. */
export const guide = (picked, rules) => {
  const open = SIZE - picked.length;
  if (!open) return { headline: 'Your 11 is ready', hint: 'Every role is covered. You can still swap anyone.' };
  const need = ROLE_ORDER.map((r) => [r, ROLES[r].min - picked.filter((p) => p.role === r).length]).filter(([, k]) => k > 0)
    .map(([r, k]) => (k === 1 ? ROLES[r].one : `${k} ${ROLES[r].many}`));
  const each = `About ${(creditsLeft(picked, rules) / open).toFixed(1)} credits a player.`;
  return { headline: open === SIZE ? 'Pick your 11 for 2027' : `Pick ${open} more`, hint: need.length ? `You still need ${list(need)}. ${each}` : each };
};

/** Finish the 11 with players who did well last year for the credits left, not the same ones for everybody: each spot goes to
 * one of the best few at about the price left for it. canAdd never allows a dead end, so this always finishes. */
export const fillRest = (picked, players, ready, rules, random = Math.random) => {
  let mine = picked;
  while (mine.length < SIZE) {
    const have = mine;
    const each = creditsLeft(have, rules) / (SIZE - have.length);
    const near = players.filter((p) => p.price <= each + 1.5 && p.price >= Math.min(each - 1.5, 8)).sort((a, b) => b.impact - a.impact);
    const top = [];
    for (let i = 0; i < near.length && top.length < 6; i += 1) if (canAdd(near[i], have, ready, rules).ok) top.push(near[i]);
    const choice = top.length ? top[Math.floor(random() * top.length)] : players.find((p) => canAdd(p, have, ready, rules).ok);
    if (!choice) return null;
    mine = have.concat(choice);
  }
  return mine;
};

const count = (n, one, many = `${one}s`) => `${n.toLocaleString('en-IN')} ${n === 1 ? one : many}`;
/** Last year in a few words, by what he is picked for: "1,378 runs at 140", "25 wickets, 7.9 an over". */
export const lastYear = (p) => {
  const bat = p.balls ? `${count(p.runs, 'run')} at ${Math.round((100 * p.runs) / p.balls)}` : '';
  const bowl = p.balls_bowled ? `${count(p.wickets, 'wicket')}, ${((6 * p.conceded) / p.balls_bowled).toFixed(1)} an over` : '';
  if (p.role === 'BOWL') return bowl || bat;
  if (p.role === 'AR' && bat && bowl) return `${count(p.runs, 'run')}, ${count(p.wickets, 'wicket')}`;
  return bat || bowl;
};

/** Until the season has scores, players are judged on last year; after that on this one, with last year a sort away. */
export const SORTS = {
  price: ['Price', (a, b) => b.price - a.price || b.impact - a.impact],
  impact: ['Impact', (a, b) => b.impact - a.impact],
  matches: ['Matches', (a, b) => b.matches - a.matches || b.price - a.price],
};
export const SEASON_SORTS = {
  price: SORTS.price,
  impact: ['Impact', (a, b) => b.season_impact - a.season_impact || b.price - a.price],
  matches: ['Matches', (a, b) => b.season_matches - a.season_matches || b.price - a.price],
  last: ['2026 Impact', (a, b) => b.impact - a.impact],
};

// The unsaved 11 stays in this browser through signing in. Storage can be blocked: then it lasts as long as the page.
const DRAFT = 'hindsight.fantasy.year2027';
const SAVE_AFTER = 'hindsight.fantasy.saveAfterSignIn';
const quietly = (fn) => { try { return fn(); } catch { return null; } };
export const readDraft = () => quietly(() => JSON.parse(localStorage.getItem(DRAFT)));
export const writeDraft = (ids) => quietly(() => (ids ? localStorage.setItem(DRAFT, JSON.stringify(ids)) : localStorage.removeItem(DRAFT)));
export const saveAfterSignIn = () => quietly(() => sessionStorage.setItem(SAVE_AFTER, '1'));
export const takeSaveAfterSignIn = () => quietly(() => { const v = sessionStorage.getItem(SAVE_AFTER); sessionStorage.removeItem(SAVE_AFTER); return v === '1'; });
// The invite somebody is picking for: {code, name: their team's name, go: join as soon as the 11 is saved}. Kept with the 11.
const INVITE = 'hindsight.fantasy.invite';
export const readInvite = () => quietly(() => { const v = JSON.parse(localStorage.getItem(INVITE)); return v?.code ? { code: v.code, name: v.name || '', go: Boolean(v.go) } : null; });
export const writeInvite = (v) => quietly(() => (v ? localStorage.setItem(INVITE, JSON.stringify({ code: v.code, name: v.name || '', go: Boolean(v.go) })) : localStorage.removeItem(INVITE)));
export const sameTeam = (a, b) => a.length === b.length && a.every((id) => b.includes(id));
