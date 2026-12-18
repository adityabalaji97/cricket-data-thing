import {
  backToBack, baseline, fixBackToBack, fmt, makeModel, overLimit, rate, usual,
} from '../lineupModel';

// A flat IPL: every slot and phase at par, so a player's runs come only from how far he is off par.
const base = {
  occ: Array.from({ length: 11 }, (_, k) => Array(20).fill(k < 6 ? 1 : 0.2)),
  posrpb: Object.fromEntries([...Array(11)].flatMap((_, k) => ['pp', 'mid', 'death'].map((ph) => [`${k + 1}|${ph}`, 1.4]))),
  batrpb: { pp: 1.4, mid: 1.4, death: 1.4 },
  bowl_rpb: { pp: 1.5, mid: 1.5, death: 1.5 },
  conc_over: Object.fromEntries([...Array(20)].map((_, o) => [String(o), 9.5])),
};
const bat = (rpb) => Object.fromEntries(['pp', 'mid', 'death'].map((ph) => [ph, [600, 600 * rpb, 20, 600 * 1.4]]));
const bowl = (rpb, mix = [0.3, 0.45, 0.25]) => Object.fromEntries(['pp', 'mid', 'death']
  .map((ph, i) => [ph, [Math.round(800 * mix[i]), 800 * mix[i] * rpb, 0, 0, 800 * mix[i] * 1.5]]));
const squad = [
  ...['A', 'B', 'C', 'D', 'E', 'F'].map((n, i) => ({ n, os: i < 2, bat: bat(1.4 + i * 0.02), bowl: {}, pos: { [i + 1]: 30 } })),
  ...['P1', 'P2', 'P3', 'P4', 'P5'].map((n, i) => ({ n, os: i === 0, bat: {}, bowl: bowl(1.3 + i * 0.05), pos: { 10: 5 } })),
  { n: 'Spin', os: false, bat: {}, bowl: bowl(1.35, [0.05, 0.9, 0.05]), pos: {} },
  { n: 'Bench', os: true, bat: bat(1.6), bowl: {}, pos: { 3: 40 } },
];
const xi = ['A', 'B', 'C', 'D', 'E', 'F', 'P1', 'P2', 'P3', 'P4', 'P5'];

describe('lineupModel', () => {
  const m = makeModel(base, squad);

  test('a rate leans towards par on a small sample and is par with no balls', () => {
    expect(rate(null, 1.4).rpb).toBe(1.4);
    const small = rate([6, 12, 0, 6 * 1.4], 1.4).rpb;
    const big = rate([600, 1200, 0, 600 * 1.4], 1.4).rpb;
    expect(small).toBeGreaterThan(1.4);
    expect(small).toBeLessThan(big);
  });

  test('the default XII is legal: 20 overs, four at most, none back to back, the sub replaces a non-bowler', () => {
    const st = m.fresh(xi, 'Spin');
    expect(st.order).toHaveLength(12);
    expect(st.order[11]).toBe('Spin');
    expect(m.canBowl(m.P(st.off))).toBe(false);
    expect(st.ov.every(Boolean)).toBe(true);
    expect(overLimit(st.ov)).toBe('');
    expect(backToBack(st.ov).size).toBe(0);
    expect(st.ov).not.toContain(st.off);
  });

  test('a spinner who bowls the middle overs is kept out of the death by default', () => {
    const st = m.fresh(xi, 'Spin');
    const death = st.ov.slice(15);
    expect(death).not.toContain('Spin');
  });

  test('a batting sub bats at 7 and the last bowler in the order sits out the batting', () => {
    const st = m.fresh(xi, 'Bench');
    expect(st.order[6]).toBe('Bench');
    expect(st.order[11]).toBe('P5');
  });

  test('moving the man who comes off into the bowling slot re-settles the plan', () => {
    const st = m.fresh(xi, 'Spin');
    const s = m.settle({ ...st, off: 'P1' });
    expect(s.ov).not.toContain('P1');
    expect(overLimit(s.ov)).toBe('');
  });

  test('back to back is flagged and fixed without breaking the four-over limit', () => {
    const st = m.fresh(xi, 'Spin');
    const ov = [...st.ov];
    ov[7] = ov[6];
    if (overLimit(ov)) return; // that bowler already had four: nothing to test
    expect(backToBack(ov).size).toBeGreaterThan(0);
    const fixed = fixBackToBack(ov, m.overRuns, m.P);
    expect(backToBack(fixed).size).toBe(0);
    expect(overLimit(fixed)).toBe('');
  });

  test('the baseline makes the average side zero', () => {
    const data = { base, teams: { X: { squad, xi, sub: 'Spin' }, Y: { squad, xi, sub: 'Bench' } } };
    const b = baseline(data);
    const rx = makeModel(base, squad).raw(makeModel(base, squad).fresh(xi, 'Spin'));
    const ry = makeModel(base, squad).raw(makeModel(base, squad).fresh(xi, 'Bench'));
    expect((rx.bat - b.bat) - (rx.bowl - b.bowl) + (ry.bat - b.bat) - (ry.bowl - b.bowl)).toBeCloseTo(0, 6);
  });

  test('labels', () => {
    expect(fmt(3.4)).toBe('+3');
    expect(fmt(-2.6)).toBe('−3');
    expect(fmt(0.2)).toBe('0');
    expect(usual({ pos: { 1: 10, 2: 5, 6: 3 } })).toBe('opens');
  });
});
