// A copy of src/utils/lineupModel.js for the link previews (Vercel functions can't import the app's src as ESM).
// Keep in step: scripts/dev/check_engine_copies.mjs fails if the two differ.
// The Lineup Lab's model (services/lineup_lab.py has the data and the paragraph on the method). Everything here is pure:
// a squad, the IPL baselines and a lineup state in, runs out, so the page can score a swap before the reader makes it.
//
// A lineup state is { order, off, ov }:
//   order[0..10] bat in that order; order[11] is the XII, who doesn't bat and comes on when the side bowls,
//   off is the batter he replaces (he doesn't bowl), and ov[0..19] is who bowls each over (null = nobody yet).
//   A side with no impact sub (T20Is): order is the XI and off is null.

// Balls of par mixed into each rate, so small samples lean towards par. Chosen by how well a rating built on data before
// IPL 2025 (and 2026) predicted that season: bowling economy in the powerplay didn't predict it at all, so it stays at par.
export const K_BAT = { pp: 250, mid: 120, death: 1000 };
export const K_BOWL = { pp: Infinity, mid: 500, death: 250 };
export const K_OUT = 250; // a batter's dismissal rate (a bowler's wicket rate didn't repeat, so wickets don't count)
export const PHASES = ['pp', 'mid', 'death'];
export const PH = (o) => (o <= 5 ? 'pp' : o <= 14 ? 'mid' : 'death');
const PHASE_SHARE = { pp: 0.3, mid: 0.45, death: 0.25 }; // each phase's share of a side's overs
export const MAX_OVERSEAS = 4;
// The usage plan's weights, fitted on IPL 2025 (data before it) and checked on IPL 2026.
const USE = { prior: 0.3, phase: 2, runs: 0.1, rarity: 1 };

// The real spreads (base.templates: per innings, which bowler, numbered 0.., bowled each over), each with every bowler's
// powerplay/middle/death split and how unusual the spread is among IPL innings.
const TEMPLATE_CACHE = new WeakMap();
function templates(base) {
  if (TEMPLATE_CACHE.has(base)) return TEMPLATE_CACHE.get(base);
  const T = (base.templates || []).filter((t) => t.length === 20);
  const split = (t) => {
    const v = Array.from({ length: Math.max(...t) + 1 }, () => [0, 0, 0]);
    t.forEach((r, o) => { v[r][PH_I(o)] += 1; });
    return v;
  };
  const traits = (v) => [v.filter((x) => x[0] >= 3).length, Math.max(...v.map((x) => x[2])), v.filter((x) => x[1] === 4).length,
    Math.min(3, v.filter((x) => x.every(Boolean)).length)];
  const each = {};
  const whole = [{}, {}, {}, {}];
  let n = 0;
  const S = T.map(split);
  S.forEach((v) => {
    v.forEach((x) => { each[x] = (each[x] || 0) + 1; n += 1; });
    traits(v).forEach((k, i) => { whole[i][k] = (whole[i][k] || 0) + 1; });
  });
  const seen = new Set();
  const out = T.map((t, i) => ({ slots: t, split: S[i],
    rarity: (S[i].reduce((s, x) => s - Math.log(each[x] / n), 0) / S[i].length) * 6
      - traits(S[i]).reduce((s, k, j) => s + Math.log(whole[j][k] / T.length), 0) }))
    .filter((t) => { // the same shares in a different order of overs cost the same: keep the first
      const key = t.split.map((x) => x.join('')).sort().join('|');
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  TEMPLATE_CACHE.set(base, out);
  return out;
}
const PH_I = (o) => (o <= 5 ? 0 : o <= 14 ? 1 : 2);

// A player's rate in a phase on the IPL's scale: his runs against par in the leagues he played (e), times the IPL's par.
export function rate(x, ipl, k = 60) {
  if (!x || !x[0] || k === Infinity) return { b: x ? x[0] || 0 : 0, rpb: ipl };
  const b = x[0];
  const r = x[1];
  const e = x[x.length - 1] || b * ipl;
  const c = e / b;
  return { b, rpb: ((r + k * c) / (e + k * c)) * ipl };
}

export function makeModel(base, squad) {
  const byName = new Map(squad.map((p) => [p.n, p]));
  const P = (n) => byName.get(n);
  const bstat = (p, ph) => rate((p.bat || {})[ph], base.batrpb[ph], K_BAT[ph]);
  const wstat = (p, ph) => rate((p.bowl || {})[ph], base.bowl_rpb[ph], K_BOWL[ph]);
  // Dismissals per ball faced, on the IPL's scale (dis: [outs, outs expected at par in the leagues he played]).
  const ostat = (p, ph) => {
    const x = (p.dis || {})[ph];
    const b = ((p.bat || {})[ph] || [0])[0];
    if (!x || !b) return base.dis_rate[ph];
    const c = x[1] / b; // par outs per ball in his leagues
    return ((x[0] + K_OUT * c) / (x[1] + K_OUT * c)) * base.dis_rate[ph];
  };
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

  // Runs a batter adds in slot k: the IPL's balls at that slot in each over, times his scoring rate against the slot's par,
  // less what his dismissals above par cost (a wicket is worth base.wicket_runs[phase] to the batting side).
  function batRuns(p, k) {
    let d = 0;
    for (let o = 0; o < 20; o += 1) {
      const ph = PH(o);
      const out = base.dis_rate ? base.wicket_runs[ph] * (ostat(p, ph) - base.dis_rate[ph]) : 0;
      d += base.occ[k][o] * (bstat(p, ph).rpb - base.posrpb[`${k + 1}|${ph}`] - out);
    }
    return d;
  }
  // Runs a bowler gives away in over o above the IPL's par for its phase (negative = saved).
  const overRuns = (p, o) => 6 * (wstat(p, PH(o)).rpb - base.bowl_rpb[PH(o)]);

  // How a player is used: his overs per innings (0-4) and the phases he bowls, from every complete innings since 2024 in the
  // strong leagues (p.use: k = [elsewhere, IPL] counts, ph = [elsewhere, IPL] phase counts). Leans on the average XI
  // player's spread when the record is thin.
  function usage(p) {
    if (USE_CACHE.has(p)) return USE_CACHE.get(p);
    const v = p.use;
    const k = base.use_prior.map((g, i) => (v ? v.k[0][i] + v.k[1][i] : 0) + USE.prior * g);
    const ks = k.reduce((s, y) => s + y, 0);
    const ph = [0.3, 0.45, 0.25].map((g, i) => (v ? v.ph[0][i] + v.ph[1][i] : 0) + USE.phase * g);
    const phs = ph.reduce((s, y) => s + y, 0);
    const out = { lk: k.map((y) => -Math.log(y / ks)), lph: ph.map((y) => -Math.log(y / phs)),
      expect: k.reduce((s, y, i) => s + i * y, 0) / ks, n: v ? v.k[0].concat(v.k[1]).reduce((s, y) => s + y, 0) : 0 };
    USE_CACHE.set(p, out);
    return out;
  }
  const USE_CACHE = new Map();
  const pure = (p) => totBowl(p) >= 120 && totBatB(p) < 0.3 * totBowl(p); // in the XI to bowl

  // The default plan: what this side's captain would most likely do. Every complete IPL innings since 2024 is a template
  // (which bowler took which overs); the side's likeliest bowlers fill it by how well each one's own usage fits his
  // share, plus a little for the runs he'd give away and for how unusual the spread is. A pure bowler always gets overs.
  // Tested on IPL 2026 with data from before it: 2.7 of 20 overs went to a different bowler than the real one.
  function autoOvers(st) {
    const tp = templates(base);
    if (!tp.length || !base.use_prior) return searchOvers(st);
    const cand = bowlSide(st).map(P).filter(Boolean).map((p) => ({ p, u: usage(p) }))
      .sort((a, b) => b.u.expect - a.u.expect).slice(0, 8);
    if (!tp.length || cand.length < 4) return searchOvers(st);
    // The plan depends only on the candidates (in order), so a swap that leaves them alone (a batter for a batter) reuses it.
    const key = cand.map((c) => c.p.n).join('|');
    if (PLAN_CACHE.has(key)) return [...PLAN_CACHE.get(key)];
    const ov = planFor(cand, tp);
    if (!ov) return searchOvers(st);
    if (PLAN_CACHE.size > 500) PLAN_CACHE.clear();
    PLAN_CACHE.set(key, ov);
    return [...ov];
  }
  const PLAN_CACHE = new Map();

  function planFor(cand, tp) {
    const must = cand.reduce((m, c, i) => (pure(c.p) ? m | (1 << i) : m), 0);
    const run = cand.map((c) => [0, 8, 17].map((o) => overRuns(c.p, o)));
    // For each template, the cheapest way to give its bowlers' shares to distinct candidates: a pass per share over the
    // sets of candidates used so far (at most 2^8), in flat arrays so a swap sheet can re-plan a dozen options at once.
    const nc = cand.length;
    const size = 1 << nc;
    // Each spread's lower bound: every share given to its cheapest candidate, ignoring that they must differ (true whatever
    // the signs). Spreads are solved cheapest bound first and the search stops at the first that can't win, which made the
    // swap sheets of the T20I pools fast enough for a phone (19 Dec); ties still go to the earlier spread, as before.
    const rows = [];
    const lbs = [];
    tp.forEach((t, i) => {
      if (t.split.length > nc) return;
      const rc = t.split.map((v) => {
        const n = v[0] + v[1] + v[2];
        return cand.map((c, b) => (n > 4 ? Infinity
          : c.u.lk[n] - c.u.lk[0] + v[0] * (c.u.lph[0] + USE.runs * run[b][0]) + v[1] * (c.u.lph[1] + USE.runs * run[b][1])
            + v[2] * (c.u.lph[2] + USE.runs * run[b][2])));
      });
      rows[i] = rc;
      lbs.push([rc.reduce((lb, row) => lb + Math.min(...row), USE.rarity * t.rarity), i]);
    });
    lbs.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    let best = null;
    for (const [lb, i] of lbs) {
      if (best && lb > best.c) break;
      const t = tp[i];
      const rc = rows[i];
      const k = t.split.length;
      let cost = new Float64Array(size).fill(Infinity);
      cost[0] = USE.rarity * t.rarity;
      const from = [];
      for (let r = 0; r < k; r += 1) {
        const nx = new Float64Array(size).fill(Infinity);
        const pick = new Int8Array(size).fill(-1);
        for (let mask = 0; mask < size; mask += 1) {
          const c0 = cost[mask];
          if (c0 === Infinity) continue;
          for (let b = 0; b < nc; b += 1) {
            if (mask & (1 << b)) continue;
            const c = c0 + rc[r][b];
            const nm = mask | (1 << b);
            if (c < nx[nm]) { nx[nm] = c; pick[nm] = b; }
          }
        }
        from.push(pick);
        cost = nx;
      }
      for (let mask = 0; mask < size; mask += 1) {
        const c = cost[mask];
        if (c === Infinity || (mask & must) !== must) continue;
        if (best && (c > best.c || (c === best.c && i >= best.i))) continue;
        const who = [];
        for (let r = k - 1, m = mask; r >= 0; r -= 1) { const b = from[r][m]; who[r] = b; m &= ~(1 << b); }
        best = { c, i, ov: t.slots.map((r) => cand[who[r]].p.n) };
      }
    }
    return best ? best.ov : null;
  }

  // Bowlers whose record says three or four overs a game but who get fewer than three here: the side has more frontline
  // bowlers than overs, so the plan left someone short, and the reader may prefer someone else.
  function shortOfOvers(st) {
    const front = bowlSide(st).map(P).filter((p) => p && usage(p).n >= 3 && usage(p).expect >= 3);
    const q = {};
    st.ov.forEach((n) => { if (n) q[n] = (q[n] || 0) + 1; });
    return { count: front.length, short: front.filter((p) => (q[p.n] || 0) < 3).map((p) => [p.n, q[p.n] || 0]) };
  }

  // The fallback: the cheapest legal 20 overs by the ratings (a side with too few bowlers for the usage plan).
  function searchOvers(st) {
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
    if (s.order.length < 12) s.off = null;
    else if (!batters(s).includes(s.off)) s.off = defaultOff(s);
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
    if (order.length === 12) st.off = defaultOff(st);
    st.ov = autoOvers(st);
    return st;
  }

  return { P, bstat, wstat, ostat, totBowl, totBatB, totBatR, canBowl, share, batters, benchOut, bowlSide, batRuns, overRuns,
    autoOvers, shortOfOvers, usage, defaultOff, settle, raw, fresh };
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
    if (t.xi.length < 11) return;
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

// A lineup in a link (/team-builder?team=CSK&xi=&off=&ov=): xi is the XII by name, joined by ~ (the sub last); off is the
// batter the sub replaces, by his place in xi; ov is the 20 overs, each its bowler's place in xi in base 36 (- = nobody).
// A side with no sub (T20Is: ?team=IND&xi=&ov=) has an XI and no off.
// Names, not squad numbers, so a link survives the squad changing; whatever no longer fits falls back to the default.
export function toLink(st) {
  const at = (n) => st.order.indexOf(n);
  return {
    xi: st.order.join('~'),
    off: String(at(st.off)),
    ov: st.ov.map((n) => (n && at(n) >= 0 ? at(n).toString(36) : '-')).join(''),
  };
}

// The link's query: the names stay readable (Suryakumar+Yadav~Ryan+Rickelton~...).
export function toQuery(st) {
  const l = toLink(st);
  const enc = (x) => encodeURIComponent(x).replace(/%20/g, '+');
  return `xi=${l.xi.split('~').map(enc).join('~')}${st.off ? `&off=${l.off}` : ''}&ov=${l.ov}`;
}

export function fromLink(m, q, fallback, size = 12) {
  const xi = (q.xi || '').split('~').filter(Boolean);
  if (xi.length !== size || new Set(xi).size !== size || !xi.every((n) => m.P(n))) return fallback();
  const k = Number.parseInt(q.off, 10);
  const st = { order: xi, off: size === 12 && k >= 0 && k < 11 ? xi[k] : null, ov: null };
  if (size === 12 && !st.off) st.off = m.defaultOff(st);
  const side = m.bowlSide(st);
  const ov = (q.ov || '').length === 20
    ? [...q.ov].map((c) => (c === '-' ? null : xi[Number.parseInt(c, 36)])) : null;
  if (ov && ov.every((n) => n === null || side.includes(n)) && !overLimit(ov)) st.ov = ov;
  return m.settle(st);
}
