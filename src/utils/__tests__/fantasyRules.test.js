import { canAdd, finishCost, preparePool, rulesFor, validate } from '../fantasyRules';
import shared from './fantasy_rule_cases.json';

// The browser's squad rules against the server's (services/fantasy_rules.py) on the same squads
// (scripts/fantasy_rule_cases.py).
describe('fantasyRules matches the server', () => {
  shared.cases.forEach((c, i) => {
    test(`${i}: ${c.label}`, () => {
      const rules = rulesFor(c.game, c.overseas_max);
      const pool = shared.pools[c.pool];
      const byId = new Map(pool.map((p) => [p.id, p]));
      const picked = c.picked.map((id) => byId.get(id));
      if (c.validate) {
        expect(validate(picked, rules).map((v) => [v.code, v.message])).toEqual(c.validate);
        return;
      }
      const ready = preparePool(pool, rules);
      expect(finishCost(picked, pool, rules)).toBe(c.finish);
      expect(finishCost(picked, ready, rules)).toBe(c.finish);
      const got = Object.fromEntries(pool.map((p) => { const a = canAdd(p, picked, ready, rules); return [p.id, [a.code, a.message]]; }));
      expect(got).toEqual(c.add);
    });
  });
});
