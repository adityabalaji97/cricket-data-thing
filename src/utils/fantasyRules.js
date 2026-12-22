// The fantasy squad rules in the browser (FANTASY_PLAN.md F1): services/fantasy_rules.py, line for line, so a tap is
// answered without a server call. The limits are in fantasyRules.json, read by both; both are tested on
// __tests__/fantasy_rule_cases.json. Change a rule in both files and re-run scripts/fantasy_rule_cases.py. The server
// decides on save; this explains.
//
// A player is { id, name, role, price, side, overseas }: side is his team, or his country in the year game.
import file from './fantasyRules.json';

export const ROLES = file.roles;
export const SIZE = file.size;
const KEYS = Object.keys(ROLES);

export const rulesFor = (game, overseasMax = null) => ({
  size: SIZE, ...file.games[game], ...(overseasMax === null ? {} : { overseas_max: overseasMax }),
});

const tenths = (price) => Math.floor(Number(price || 0) * 10 + 0.5);
const credits = (t) => `${Math.floor(t / 10)}.${t % 10}`;

const known = (p, rules) => Boolean(ROLES[p.role]) && !(rules.side_max && !p.side)
  && !(rules.credits !== null && (p.price === null || p.price === undefined));
const missing = (p, rules) => (!ROLES[p.role] ? 'role' : rules.side_max && !p.side ? rules.side : 'price');

const tally = (players) => {
  const t = { roles: Object.fromEntries(KEYS.map((r) => [r, 0])), sides: new Map(), overseas: 0, spent: 0 };
  players.forEach((p) => {
    if (ROLES[p.role]) t.roles[p.role] += 1;
    t.sides.set(p.side, (t.sides.get(p.side) || 0) + 1);
    t.overseas += p.overseas ? 1 : 0;
    t.spent += tenths(p.price);
  });
  return t;
};

/** Players the rules can't tell apart except by price: role, side (if capped), overseas (if capped). */
const groupOf = (p, rules) => {
  const side = rules.side_max ? p.side : null;
  const overseas = rules.overseas_max !== null && Boolean(p.overseas);
  return { key: JSON.stringify([p.role, side, overseas]), role: p.role, side, overseas };
};

/** The cheapest way to fill the open spots on role limits and `caps` (most from a group) alone. */
const cheapest = (open, roles, rest, caps) => {
  const n = { ...roles };
  const used = new Map();
  const taken = new Set();
  let cost = 0;
  let left = open;
  const take = (i, g) => {
    const k = used.get(g.key)?.k || 0;
    if (k >= (caps.has(g.key) ? caps.get(g.key) : SIZE)) return false;
    used.set(g.key, { g, k: k + 1 });
    n[g.role] += 1;
    taken.add(i);
    return true;
  };
  let need = KEYS.reduce((a, r) => a + Math.max(0, ROLES[r].min - n[r]), 0);
  if (need > open) return null;
  for (let i = 0; i < rest.length && need > 0; i += 1) { // the roles still short, cheapest first
    const { price, g } = rest[i];
    if (n[g.role] < ROLES[g.role].min && take(i, g)) { need -= 1; left -= 1; cost += price; }
  }
  if (need) return null;
  for (let i = 0; i < rest.length && left > 0; i += 1) { // then the cheapest of anyone allowed
    const { price, g } = rest[i];
    if (!taken.has(i) && n[g.role] < ROLES[g.role].max && take(i, g)) { left -= 1; cost += price; }
  }
  return left ? null : { cost, used };
};

/** The pool sorted once, for a screen that asks about every row: pass the result as `pool`. */
export const preparePool = (pool, rules) => {
  const rows = pool.filter((p) => known(p, rules)).map((p) => ({ id: p.id, price: tenths(p.price), g: groupOf(p, rules) }));
  rows.sort((a, b) => a.price - b.price);
  return { prepared: rows };
};

const finish = (picked, pool, rules) => {
  const { roles, sides, overseas } = tally(picked);
  const open = SIZE - picked.length;
  if (open < 0) return null;
  const have = new Set(picked.map((p) => p.id));
  const rest = (pool.prepared || preparePool(pool, rules).prepared).filter((r) => !have.has(r.id));
  const first = cheapest(open, roles, rest, new Map());
  if (!first) return null;
  // Cheapest first. A fill that breaks a side or overseas cap must lose somebody from one of the groups in the broken
  // cap, so try each. The first fill to come out unbroken is the cheapest legal one.
  const queue = [{ ...first, caps: new Map() }];
  const seen = new Set();
  while (queue.length) {
    let at = 0;
    for (let i = 1; i < queue.length; i += 1) if (queue[i].cost < queue[at].cost) at = i;
    const { cost, used, caps } = queue.splice(at, 1)[0];
    const groups = [...used.values()];
    let broken = null;
    if (rules.side_max) {
      const totals = new Map();
      groups.forEach(({ g, k }) => totals.set(g.side, (totals.get(g.side) || 0) + k));
      const over = [...totals].find(([s, k]) => k + (sides.get(s) || 0) > rules.side_max);
      if (over) broken = groups.filter(({ g }) => g.side === over[0]);
    }
    if (!broken && rules.overseas_max !== null
      && overseas + groups.reduce((a, { g, k }) => a + (g.overseas ? k : 0), 0) > rules.overseas_max) {
      broken = groups.filter(({ g }) => g.overseas);
    }
    if (!broken) return cost;
    broken.forEach(({ g, k }) => {
      const tighter = new Map(caps).set(g.key, k - 1);
      const key = JSON.stringify([...tighter].sort((a, b) => (a[0] < b[0] ? -1 : 1)));
      if (seen.has(key)) return;
      seen.add(key);
      const next = cheapest(open, roles, rest, tighter);
      if (next) queue.push({ ...next, caps: tighter });
    });
  }
  return null;
};

/** The least the open spots can cost and still make a legal 11; null when nobody left can. */
export const finishCost = (picked, pool, rules) => {
  const cost = finish(picked, pool, rules);
  return cost === null ? null : cost / 10;
};

const list = (words) => (words.length === 1 ? words[0] : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`);

/** Whether `player` can join `picked`. A refusal says why, and what would fix it, in one sentence. */
export const canAdd = (player, picked, pool, rules) => {
  const no = (code, message) => ({ ok: false, code, message });
  const { name } = player;
  if (picked.some((p) => p.id === player.id)) return no('already', `${name} is already in your 11.`);
  if (!known(player, rules)) return no('unknown', `${name} has no ${missing(player, rules)} recorded yet, so pick someone else for now.`);
  const { roles, sides, overseas, spent } = tally(picked);
  const open = SIZE - picked.length;
  if (open <= 0) return no('full', `Your 11 is full, so drop a player before adding ${name}.`);
  const role = ROLES[player.role];
  if (roles[player.role] >= role.max) return no('role_max', `You can have ${role.max} ${role.many} at most, so drop one before adding ${name}.`);
  const short = KEYS.filter((r) => roles[r] < ROLES[r].min).map((r) => ({ r, k: ROLES[r].min - roles[r] }));
  if (!short.some(({ r }) => r === player.role) && short.reduce((a, { k }) => a + k, 0) >= open) {
    const words = short.map(({ r, k }) => (k === 1 ? ROLES[r].one : `${k} ${ROLES[r].many}`));
    return no('role_min', `Your last ${open === 1 ? 'spot has' : `${open} spots have`} to go to ${list(words)}.`);
  }
  if (rules.side_max && (sides.get(player.side) || 0) >= rules.side_max) {
    return no('side_max', `You can have ${rules.side_max} players from ${player.side} at most, so drop one before adding ${name}.`);
  }
  if (rules.overseas_max !== null && player.overseas && overseas >= rules.overseas_max) {
    return no('overseas_max', `You can have ${rules.overseas_max} overseas players at most, so drop one before adding ${name}.`);
  }
  const left = rules.credits === null ? null : rules.credits * 10 - spent - tenths(player.price);
  if (left !== null && left < 0) {
    return no('price', `${name} costs ${credits(-left)} more than you have left, so drop someone or pick a cheaper player.`);
  }
  if (open > 1) {
    const least = finish(picked.concat(player), pool, rules);
    if (least === null) return no('no_finish', `Nobody left could complete a legal 11 with ${name} in it, so pick someone else.`);
    if (left !== null && least > left) {
      return no('credits', `${name} would leave ${credits(left)} credits and finishing your 11 takes at least ${credits(least)}, so pick someone cheaper.`);
    }
  }
  return { ok: true, code: null, message: '' };
};

/** Every rule a finished 11 breaks, in the order of the rules table ([] = legal). */
export const validate = (picked, rules) => {
  const out = [];
  const bad = (code, message) => out.push({ code, message });
  if (new Set(picked.map((p) => p.id)).size !== picked.length) bad('duplicate', 'The same player is in your 11 twice.');
  picked.filter((p) => !known(p, rules)).forEach((p) => {
    bad('unknown', `${p.name} has no ${missing(p, rules)} recorded yet, so pick someone else for now.`);
  });
  if (picked.length !== SIZE) bad('size', `Your team has ${picked.length} players and needs ${SIZE}.`);
  const { roles, sides, overseas, spent } = tally(picked);
  KEYS.forEach((r) => {
    const rule = ROLES[r];
    if (roles[r] < rule.min) bad('role_min', `You have ${roles[r]} ${rule.many} and need at least ${rule.min}.`);
    else if (roles[r] > rule.max) bad('role_max', `You have ${roles[r]} ${rule.many} and can have ${rule.max} at most.`);
  });
  if (rules.side_max) {
    sides.forEach((k, s) => { if (s && k > rules.side_max) bad('side_max', `You have ${k} players from ${s} and can have ${rules.side_max} at most.`); });
  }
  if (rules.overseas_max !== null && overseas > rules.overseas_max) {
    bad('overseas_max', `You have ${overseas} overseas players and can have ${rules.overseas_max} at most.`);
  }
  if (rules.credits !== null && spent > rules.credits * 10) bad('credits', `Your team costs ${credits(spent)} credits and you have ${rules.credits}.`);
  return out;
};
