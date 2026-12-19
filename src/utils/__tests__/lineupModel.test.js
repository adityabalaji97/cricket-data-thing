import {
  K_BOWL, backToBack, baseline, fixBackToBack, fmt, fromLink, makeModel, overLimit, rate, toLink, toQuery, usual,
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

  test('a lineup survives a link, and a link that no longer fits falls back', () => {
    const st = m.settle({ ...m.fresh(xi, 'Spin'), order: ['B', 'A', 'C', 'D', 'E', 'F', 'P1', 'P2', 'P3', 'P4', 'Spin', 'P5'] });
    st.ov = [...st.ov].reverse();
    const back = fromLink(m, toLink(st), () => 'default');
    expect(back.order).toEqual(st.order);
    expect(back.off).toBe(st.off);
    expect(back.ov).toEqual(st.ov);
    // A player who has left the squad: the default.
    expect(fromLink(m, { ...toLink(st), xi: toLink(st).xi.replace('A', 'Gone') }, () => 'default')).toBe('default');
    // Overs that break the four-over rule: the XII stays, the overs are shared out again.
    const five = fromLink(m, { ...toLink(st), ov: '6'.repeat(5) + toLink(st).ov.slice(5) }, () => 'default');
    expect(five.order).toEqual(st.order);
    expect(overLimit(five.ov)).toBe('');
    // The sub's man can't be the sub himself: the default batter comes off.
    expect(fromLink(m, { ...toLink(st), off: '11' }, () => null).off).toBe(m.defaultOff(st));
  });

  test('a side with no impact sub: an XI, everyone can bowl, and its link has no off', () => {
    const st = m.fresh(xi, null);
    expect(st.order).toEqual(xi);
    expect(st.off).toBeNull();
    expect(st.ov.filter(Boolean)).toHaveLength(20);
    expect(overLimit(st.ov)).toBe('');
    expect(m.settle({ ...st, order: [...xi].reverse() }).off).toBeNull();
    const back = fromLink(m, Object.fromEntries(new URLSearchParams(toQuery(st))), () => 'default', 11);
    expect(toQuery(st)).not.toContain('off=');
    expect(back.order).toEqual(st.order);
    expect(back.ov).toEqual(st.ov);
    // An XII link on an XI side falls back.
    expect(fromLink(m, { xi: [...xi, 'Spin'].join('~') }, () => 'default', 11)).toBe('default');
  });

  test('labels', () => {
    expect(fmt(3.4)).toBe('+3');
    expect(fmt(-2.6)).toBe('−3');
    expect(fmt(0.2)).toBe('0');
    expect(usual({ pos: { 1: 10, 2: 5, 6: 3 } })).toBe('opens');
  });
});

// Two real-looking IPL spreads: five bowlers with four each, and six with a 4-4-4-3-3-2 split. No over is back to back.
const T5 = [0, 1, 0, 1, 2, 1, 3, 4, 3, 4, 3, 4, 2, 3, 4, 0, 2, 0, 1, 2];
const T6 = [0, 1, 0, 1, 2, 1, 5, 4, 3, 4, 3, 4, 2, 3, 5, 0, 2, 0, 1, 2];
const used = (k4, ph) => ({ k: [[0, 0, 0, 0, 0], [0, 0, 1, 3, k4]], ph: [[0, 0, 0], ph] });
const never = { k: [[0, 0, 0, 0, 0], [30, 0, 0, 0, 0]], ph: [[0, 0, 0], [0, 0, 0]] };
const base2 = {
  ...base,
  templates: [T5, T6],
  use_prior: [0.46, 0.05, 0.07, 0.1, 0.32],
  dis_rate: { pp: 0.04, mid: 0.045, death: 0.08 },
  wicket_runs: { pp: 17, mid: 8.3, death: 2.3 },
};
const squad2 = squad.map((p) => ({
  ...p,
  use: p.n.startsWith('P') ? used(20, [30, 20, 30]) : p.n === 'Spin' ? used(20, [2, 70, 2]) : never,
}));

describe('lineupModel: the tested method', () => {
  test('powerplay economy stays at par: it did not predict the next season', () => {
    expect(K_BOWL.pp).toBe(Infinity);
    expect(rate([600, 300, 0, 0, 900], 1.6, K_BOWL.pp).rpb).toBe(1.6);
  });

  test('a batter who gets out more often than par is worth less at the same strike rate', () => {
    const p = (outs) => ({ n: `X${outs}`, bat: bat(1.5), dis: Object.fromEntries(['pp', 'mid', 'death'].map((ph) => [ph, [outs, 27]])), bowl: {} });
    const m = makeModel(base2, [p(27), p(45)]);
    expect(m.batRuns(m.P('X45'), 0)).toBeLessThan(m.batRuns(m.P('X27'), 0));
  });

  test('the usage plan is a real spread: 20 overs, four at most, none back to back, only bowlers who bowl', () => {
    const m = makeModel(base2, squad2);
    const st = m.fresh(xi, 'Spin');
    expect(st.ov.every(Boolean)).toBe(true);
    expect(overLimit(st.ov)).toBe('');
    expect(backToBack(st.ov).size).toBe(0);
    ['A', 'B', 'C', 'D', 'E', 'F'].forEach((n) => expect(st.ov).not.toContain(n));
  });

  test('a pure bowler in the side gets overs, and the spinner bowls the middle', () => {
    const m = makeModel(base2, squad2);
    const st = m.fresh(xi, 'Spin');
    ['P1', 'P2', 'P3', 'P4', 'P5', 'Spin'].forEach((n) => expect(st.ov).toContain(n));
    expect(st.ov.slice(6, 15)).toContain('Spin');
    expect(st.ov.slice(15)).not.toContain('Spin');
  });

  test('a frontline bowler left with fewer than three overs is named', () => {
    const m = makeModel(base2, squad2);
    const st = m.fresh(xi, 'Spin');
    const s = m.shortOfOvers(st);
    const q = {};
    st.ov.forEach((n) => { q[n] = (q[n] || 0) + 1; });
    expect(s.short.map(([n]) => n).sort()).toEqual(Object.keys(q).filter((n) => q[n] < 3).sort());
  });
});
