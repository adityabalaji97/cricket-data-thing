// The Lineup Lab's model (services/lineup_lab.py has the data and the paragraph on the method). Everything here is pure:
// a squad, the IPL baselines and a lineup state in, runs out, so the page can score a swap before the reader makes it.
//
// A lineup state is { order, off, ov }:
//   order[0..10] bat in that order; order[11] is the XII, who doesn't bat and comes on when the side bowls,
//   off is the batter he replaces (he doesn't bowl), and ov[0..19] is who bowls each over (null = nobody yet).

export const K = 60; // balls of par mixed into every rate: small samples lean towards par
export const PHASES = ['pp', 'mid', 'death'];
export const PH = (o) => (o <= 5 ? 'pp' : o <= 14 ? 'mid' : 'death');
const PHASE_SHARE = { pp: 0.3, mid: 0.45, death: 0.25 }; // each phase's share of a side's overs
export const MAX_OVERSEAS = 4;

// A player's rate in a phase on the IPL's scale: his runs against par in the leagues he played (e), times the IPL's par.
export function rate(x, ipl) {
  if (!x || !x[0]) return { b: 0, rpb: ipl };
  const b = x[0];
  const r = x[1];
  const e = x[x.length - 1] || b * ipl;
  const c = e / b;
  return { b, rpb: ((r + K * c) / (e + K * c)) * ipl };
}

export function makeModel(base, squad) {
  const byName = new Map(squad.map((p) => [p.n, p]));
  const P = (n) => byName.get(n);
  const bstat = (p, ph) => rate((p.bat || {})[ph], base.batrpb[ph]);
  const wstat = (p, ph) => rate((p.bowl || {})[ph], base.bowl_rpb[ph]);
  const sum = (p, side, i) => PHASES.reduce((a, ph) => a + (((p[side] || {})[ph] || [0, 0])[i]), 0);
  const totBowl = (p) => sum(p, 'bowl', 0);
  const totBatB = (p) => sum(p, 'bat', 0);
  const totBatR = (p) => sum(p, 'bat', 1);
  const canBowl = (p) => totBowl(p) >= 120;
  const share = (p, ph) => {
    const t = totBowl(p);
    return t ? (((p.bowl || {})[ph] || [0])[0]) / t : 0;
  };

  const batters = (st) => st.order.slice(0, 11);
  const benchOut = (st) => st.order[11];
  const bowlSide = (st) => st.order.filter((n) => n !== st.off);

  // Runs a batter adds in slot k: the IPL's balls at that slot in each over, times his rate against the slot's par.
  function batRuns(p, k) {
    let d = 0;
    for (let o = 0; o < 20; o += 1) {
      const ph = PH(o);
      d += base.occ[k][o] * (bstat(p, ph).rpb - base.posrpb[`${k + 1}|${ph}`]);
    }
    return d;
  }
  // Runs a bowler gives away in over o above the IPL's par for its phase (negative = saved).
  const overRuns = (p, o) => 6 * (wstat(p, PH(o)).rpb - base.bowl_rpb[PH(o)]);

  // The default plan: the cheapest legal 20 overs (four each, none back to back) that keeps bowlers in the phases they
  // usually bowl. Death first, then the powerplay, then the middle; a depth-first search so no over is left empty.
  function autoOvers(st) {
    const bw = bowlSide(st).map(P).filter((p) => p && canBowl(p)).sort((a, b) => totBowl(b) - totBowl(a));
    const cap = {};
    bw.forEach((p, i) => { cap[p.n] = (i < 5 || totBowl(p) >= totBatB(p)) ? 4 : 2; });
    const order = [15, 16, 17, 18, 19, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14];
    const used = {};
    const cost = (p, o) => {
      const ph = PH(o);
      const sh = share(p, ph);
      const u = (used[p.n + ph] || 0) + 1;
      return overRuns(p, o) + 8 * Math.max(0, 0.9 - sh / PHASE_SHARE[ph]) + 3 * Math.max(0, u - cap[p.n] * sh - 0.5)
        + (cap[p.n] < 4 ? 3 : 0);
    };
    const ov = Array(20).fill(null);
    const q = {};
    bw.forEach((p) => { q[p.n] = 0; });
    let steps = 0;
    function go(i) {
      if (i === order.length) return true;
      steps += 1;
      if (steps > 20000) return false;
      const o = order[i];
      const c = bw.filter((p) => q[p.n] < cap[p.n] && ov[o - 1] !== p.n && ov[o + 1] !== p.n)
        .sort((x, y) => cost(x, o) - cost(y, o));
      for (const p of c) {
        const k = p.n + PH(o);
        ov[o] = p.n; q[p.n] += 1; used[k] = (used[k] || 0) + 1;
        if (go(i + 1)) return true;
        ov[o] = null; q[p.n] -= 1; used[k] -= 1;
      }
      return false;
    }
    if (!go(0)) {
      for (const o of order) {
        if (ov[o]) continue;
        const p = bw.find((x) => q[x.n] < 4 && ov[o - 1] !== x.n && ov[o + 1] !== x.n);
        if (p) { ov[o] = p.n; q[p.n] += 1; }
      }
    }
    return ov;
  }

  // Who the XII replaces by default: the lowest non-bowler in the order (or the No. 11).
  function defaultOff(st) {
    const bs = batters(st).map(P).filter(Boolean);
    const nb = bs.filter((p) => !canBowl(p));
    return (nb.length ? nb[nb.length - 1] : bs[bs.length - 1]).n;
  }

  // After any change to the XII, keep the rules: the sub replaces a batter, and nobody off the field bowls.
  function settle(st) {
    const s = { ...st };
    if (!batters(s).includes(s.off)) s.off = defaultOff(s);
    const side = bowlSide(s);
    if (!s.ov || s.ov.some((n) => n && !side.includes(n))) s.ov = autoOvers(s);
    return s;
  }

  function raw(st) {
    let bat = 0;
    batters(st).forEach((n, k) => { const p = P(n); if (p) bat += batRuns(p, k); });
    let bowl = 0;
    st.ov.forEach((n, o) => { bowl += n ? overRuns(P(n), o) : 6; }); // an over nobody bowls costs a run a ball
    return { bat, bowl };
  }

  // A team's default XII as a state: a batting sub bats at 7 and the last bowler in the order sits out the batting.
  function fresh(xi, sub) {
    let order = [...xi, sub].filter(Boolean);
    const s = P(sub);
    if (s && totBatB(s) > totBowl(s)) {
      const bs = xi.map(P);
      const tail = [...bs].reverse().find((p) => p && canBowl(p)) || bs[10];
      order = xi.filter((n) => n !== tail.n);
      order.splice(6, 0, sub);
      order.push(tail.n);
    }
    const st = { order, off: null, ov: null };
    st.off = defaultOff(st);
    st.ov = autoOvers(st);
    return st;
  }

  return { P, bstat, wstat, totBowl, totBatB, totBatR, canBowl, share, batters, benchOut, bowlSide, batRuns, overRuns,
    autoOvers, defaultOff, settle, raw, fresh };
}

// Each over's rule: nobody past four. (Back to back is allowed while editing and flagged, with a fix.)
export function overLimit(ov) {
  const q = {};
  for (const n of ov) {
    if (!n) continue;
    q[n] = (q[n] || 0) + 1;
    if (q[n] > 4) return `${n} has bowled his four`;
  }
  return '';
}

export function backToBack(ov) {
  const s = new Set();
  for (let o = 0; o < 19; o += 1) if (ov[o] && ov[o] === ov[o + 1]) { s.add(o); s.add(o + 1); }
  return s;
}

// The fewest swaps that clear every back-to-back pair, preferring the plan that gives away the fewest runs.
export function fixBackToBack(ov, overRuns, P) {
  const total = (x) => x.reduce((a, n, o) => a + (n ? overRuns(P(n), o) : 0), 0);
  let cur = [...ov];
  for (let guard = 0; guard < 20; guard += 1) {
    const now = cur;
    const bad = [...backToBack(now)];
    if (!bad.length) break;
    let best = null;
    bad.forEach((o) => {
      for (let j = 0; j < 20; j += 1) {
        if (j === o) continue;
        const t = [...now];
        [t[o], t[j]] = [t[j], t[o]];
        const k = backToBack(t).size;
        if (k >= bad.length) continue;
        const c = k * 100 + total(t);
        if (!best || c < best.c) best = { c, t };
      }
    });
    if (!best) break;
    cur = best.t;
  }
  return cur;
}

// The baseline: the mean of every side's default XII, so 0 is "the average IPL 2027 side".
export function baseline(data) {
  const codes = Object.keys(data.teams);
  let bat = 0;
  let bowl = 0;
  let n = 0;
  codes.forEach((c) => {
    const t = data.teams[c];
    if (!t.sub || t.xi.length < 11) return;
    const m = makeModel(data.base, t.squad);
    const r = m.raw(m.fresh(t.xi, t.sub));
    bat += r.bat; bowl += r.bowl; n += 1;
  });
  return { bat: n ? bat / n : 0, bowl: n ? bowl / n : 0 };
}

export const averageConceded = (base) => Object.values(base.conc_over).reduce((a, b) => a + b, 0);

// How a player usually bats, from his innings by position.
export function usual(p) {
  const e = Object.entries(p.pos || {}).map(([k, v]) => [+k, v]);
  if (!e.length) return '';
  const n = e.reduce((a, x) => a + x[1], 0);
  const band = [[1, 2, 'opens'], [3, 4, 'bats 3-4'], [5, 7, 'bats 5-7'], [8, 11, 'bats 8+']]
    .map(([a, b, l]) => [l, e.filter((x) => x[0] >= a && x[0] <= b).reduce((s, x) => s + x[1], 0) / n]);
  band.sort((a, b) => b[1] - a[1]);
  return band[0][0];
}

export const short = (n) => {
  const w = n.split(' ');
  return w.length > 1 ? `${w[0][0]} ${w.slice(1).join(' ')}` : n;
};
export const fmt = (r) => {
  const m = Math.round(r);
  return m > 0 ? `+${m}` : m < 0 ? `−${-m}` : '0';
};
export const tone = (r) => (r > 0.5 ? 'pos' : r < -0.5 ? 'neg' : 'zero');
