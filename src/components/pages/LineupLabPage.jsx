import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { getTeamColor, readableOnDark } from '../../utils/teamColors';
import {
  MAX_OVERSEAS, PH, averageConceded, backToBack, baseline, fixBackToBack, fmt, fromLink, makeModel, overLimit, short, toQuery, tone,
  usual,
} from '../../utils/lineupModel';
import './lineupLab.css';

// The Lineup Lab (replaces Fix my team, 18 Dec 2026): pick an IPL side's XII, drag the batting order and the overs around,
// and see what the lineup is worth in runs a match against the average IPL 2027 side. The data is one cached call
// (/lineup-lab/data, services/lineup_lab.py); the scoring runs here (src/utils/lineupModel.js), so every drag and swap
// answers at once. Descriptive: it rates the side on paper, it doesn't predict a season.

const CODES = ['CSK', 'MI', 'RCB', 'KKR', 'DC', 'LSG', 'SRH', 'RR', 'PBKS', 'GT'];
// The T20I sides (LINEUP_LAB_PLAN.md L8): the twelve full members, an XI each and no impact sub.
const NATIONS = { IND: 'India', AUS: 'Australia', ENG: 'England', SA: 'South Africa', NZ: 'New Zealand', PAK: 'Pakistan',
  SL: 'Sri Lanka', WI: 'West Indies', BAN: 'Bangladesh', AFG: 'Afghanistan', ZIM: 'Zimbabwe', IRE: 'Ireland' };
const COMP = {
  ipl: { label: 'IPL 2027', codes: CODES, size: 12 },
  t20i: { label: 'T20Is', codes: Object.keys(NATIONS), size: 11 },
};
// ?team= takes a code or a full name ("Chennai Super Kings", "India"): the team pages' links use the name.
const compOf = (want) => (NATIONS[want] || Object.values(NATIONS).some((n) => n.toUpperCase() === want) ? 't20i' : 'ipl');
const colourOf = (name) => readableOnDark(getTeamColor(name) || '#888888', 0.1); // navy and maroon lifted off the dark page
const HOLD_MS = 240;
const buzz = (ms) => { try { if (navigator.vibrate) navigator.vibrate(ms); } catch (_) { /* not on this device */ } };

function cellColour(d, scale, w) {
  const a = Math.min(1, Math.abs(d) / scale);
  const wf = w === undefined ? 1 : Math.min(1, 0.15 + w / 2.2);
  if (Math.abs(d) < scale * 0.08) return `rgba(154,161,172,${0.35 * wf})`;
  return `rgba(${d > 0 ? '182,242,74' : '255,123,114'},${(0.25 + 0.75 * a) * wf})`;
}

const kind = (p) => (p.style ? `${p.style} ${p.spin ? 'spin' : 'pace'}` : '');

export default function LineupLabPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const [all, setAll] = useState({}); // { ipl, t20i }: each competition's data once it has loaded
  const [error, setError] = useState(false);
  const want = (new URLSearchParams(location.search).get('team') || 'CSK').toUpperCase();
  const comp = compOf(want);

  const loading = useRef({});
  const load = useCallback((c) => {
    if (loading.current[c]) return;
    loading.current[c] = true;
    let tries = 0;
    const go = () => fetch(`${config.API_URL}/lineup-lab/data${c === 't20i' ? '?comp=t20i' : ''}`)
      .then((r) => {
        if (r.status === 503 && tries < 10) { tries += 1; setTimeout(go, 4000); return null; }
        return r.ok ? r.json() : Promise.reject(r.status);
      })
      .then((d) => { if (d) setAll((a) => ({ ...a, [c]: d })); })
      .catch(() => { loading.current[c] = false; setError(true); });
    go();
  }, []);
  useEffect(() => { load(comp); }, [comp, load]);

  const data = all[comp];
  if (error && !data) return <div className="ll"><p className="ll-msg">The lineups didn't load. Try again in a minute.</p></div>;
  if (!data) return <div className="ll"><p className="ll-msg">Loading the squads…</p></div>;
  const codes = COMP[comp].codes.filter((c) => data.teams[c]);
  const code = codes.includes(want) ? want : resolve(data, want) || codes[0];
  // A new side starts afresh (key): its lineup state never meets the last side's players.
  return (
    <Lab key={code} data={data} all={all} load={load} comp={comp} code={code} codes={codes} search={location.search}
      pick={(c) => navigate(`/team-builder?team=${c}`, { replace: true })}
      keep={(q) => { if (q !== location.search) navigate(`/team-builder${q}`, { replace: true }); }} />
  );
}

function resolve(data, want) {
  return Object.keys(data.teams).find((c) => data.teams[c].name.toUpperCase() === want);
}

function Lab({ data, all, load, comp, code, codes, search, pick, keep }) {
  const team = data.teams[code];
  const B = data.base;
  const m = useMemo(() => makeModel(B, team.squad), [B, team]);
  const BASE = useMemo(() => baseline(data), [data]);
  const AVG = useMemo(() => averageConceded(B), [B]);
  // A shared link (?xi=&off=&ov=) opens on the reader's lineup; anything that no longer fits falls back to the default.
  const [st, setSt] = useState(() => {
    const q = Object.fromEntries(new URLSearchParams(search));
    return q.xi ? fromLink(m, q, () => m.fresh(team.xi, team.sub), COMP[comp].size) : m.fresh(team.xi, team.sub);
  });
  const [hl, setHl] = useState(null);
  const [sheet, setSheet] = useState(null); // { kind: 'player' | 'over' | 'teams', k | o }
  const closeSheet = useCallback(() => setSheet(null), []);
  const [toastMsg, setToastMsg] = useState('');
  const [tick, setTick] = useState(null);
  const lastScore = useRef(null);
  const flipFrom = useRef(null);
  const flashOvers = useRef([]);
  const batRef = useRef(null);
  const oversRef = useRef(null);

  useEffect(() => { window.scrollTo({ top: 0 }); }, []);

  // The link always holds the lineup on screen, so it can be shared or bookmarked; the default is just ?team=.
  const dflt = useMemo(() => toQuery(m.fresh(team.xi, team.sub)), [m, team]);
  const link = toQuery(st);
  const query = `?team=${code}${link === dflt ? '' : `&${link}`}`;
  useEffect(() => { keep(query); }, [query]); // eslint-disable-line react-hooks/exhaustive-deps

  const margin = useCallback((s) => {
    const r = m.raw(s);
    const bat = r.bat - BASE.bat;
    const bowl = r.bowl - BASE.bowl;
    return { bat, bowl, m: bat - bowl };
  }, [m, BASE]);
  const sc = margin(st);
  const rounded = Math.round(sc.m);

  // The ▲/▼ beside the number: how far the last change moved it.
  useEffect(() => {
    const prev = lastScore.current;
    lastScore.current = rounded;
    if (prev === null || prev === rounded) return undefined;
    setTick(rounded - prev);
    const t = setTimeout(() => setTick(null), 1400);
    return () => clearTimeout(t);
  }, [rounded]);

  const toastTimer = useRef(null);
  const toast = (msg) => {
    setToastMsg(msg);
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToastMsg(''), 1800);
  };

  // FLIP: rows that changed place glide from where they were.
  const snapRows = () => {
    const out = {};
    if (batRef.current) batRef.current.querySelectorAll('.ll-row').forEach((el) => { out[el.dataset.n] = el.getBoundingClientRect().top; });
    return out;
  };
  useLayoutEffect(() => {
    const prev = flipFrom.current;
    flipFrom.current = null;
    if (prev && batRef.current) {
      batRef.current.querySelectorAll('.ll-row').forEach((el) => {
        const y0 = prev[el.dataset.n];
        if (y0 === undefined) return;
        const dy = y0 - el.getBoundingClientRect().top;
        if (!dy) return;
        el.style.transition = 'none';
        el.style.transform = `translateY(${dy}px)`;
        requestAnimationFrame(() => requestAnimationFrame(() => {
          el.style.transition = 'transform .28s cubic-bezier(.2,.8,.2,1)';
          el.style.transform = '';
        }));
      });
    }
    const fl = flashOvers.current;
    flashOvers.current = [];
    fl.forEach((o) => {
      const el = oversRef.current && oversRef.current.querySelector(`[data-o="${o}"]`);
      if (el) { el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); }
    });
  });

  // What a change would do to the whole match, with the overs shared out again.
  // A change to the XII keeps the reader's overs unless it has to share them out again: someone in the plan has left
  // the field, or a bowler has joined it.
  const next = (change) => {
    const s = m.settle({ ...st, ...change, ov: st.ov });
    const before = new Set(m.bowlSide(st));
    if (s.ov === st.ov && m.bowlSide(s).some((n) => !before.has(n) && m.P(n) && m.canBowl(m.P(n)))) s.ov = m.autoOvers(s);
    return s;
  };
  // In whole runs, as the headline will show them, so the sheet's +2 is exactly what the big number moves by.
  const trial = (change) => Math.round(margin(next(change)).m) - Math.round(sc.m);

  // ---- batting: hold a row (or grab its handle) and drag; the others make room. A tap opens the swap sheet.
  const drag = useRef(null);
  const onRowDown = (e, k) => {
    if (e.button) return;
    const onGrip = !!e.target.closest('.ll-no'); // the row's number is a handle: a drag starts at once
    const el = e.currentTarget;
    const d = { k, el, x0: e.clientX, y0: e.clientY, y: e.clientY, started: false, moved: false };
    drag.current = d;
    d.timer = setTimeout(() => startRow(d), onGrip ? 0 : HOLD_MS);
    if (onGrip) e.preventDefault();
  };
  const startRow = (d) => {
    if (drag.current !== d) return;
    d.started = true;
    document.body.classList.add('ll-dragging');
    buzz(8);
    d.rows = [...batRef.current.querySelectorAll('.ll-row')];
    d.tops = d.rows.map((r) => r.getBoundingClientRect().top + window.scrollY);
    d.h = d.rows.map((r) => r.getBoundingClientRect().height);
    d.to = d.k;
    d.el.classList.add('lift');
    d.yStart = d.y + window.scrollY;
    d.rows.forEach((r) => { if (r !== d.el) r.classList.add('moving'); });
    moveRow(d);
  };
  const moveRow = (d) => {
    const dy = d.y + window.scrollY - d.yStart;
    d.el.style.transform = `translateY(${dy}px) scale(1.02)`;
    const mid = d.tops[d.k] + d.h[d.k] / 2 + dy;
    const to = d.tops.reduce((best, t, i) => (Math.abs(t + d.h[i] / 2 - mid) < Math.abs(d.tops[best] + d.h[best] / 2 - mid) ? i : best), 0);
    if (to !== d.to) { d.to = to; buzz(4); }
    d.rows.forEach((r, i) => {
      if (i === d.k) return;
      let j = i;
      if (d.k < i && i <= to) j = i - 1;
      else if (to <= i && i < d.k) j = i + 1;
      r.style.transform = `translateY(${d.tops[j] - d.tops[i]}px)`;
    });
  };
  const endRow = () => {
    const d = drag.current;
    if (!d) return;
    clearTimeout(d.timer);
    drag.current = null;
    document.body.classList.remove('ll-dragging');
    if (!d.started) { if (!d.moved) setSheet({ kind: 'player', k: d.k }); return; }
    const before = snapRows();
    d.rows.forEach((r) => { r.style.transform = ''; r.classList.remove('moving', 'lift'); });
    if (d.to !== d.k) {
      const order = [...st.order];
      const [n] = order.splice(d.k, 1);
      order.splice(d.to, 0, n);
      flipFrom.current = before;
      setSt(next({ order }));
    }
  };

  // ---- bowling: an over onto an over trades the bowlers; a bowler's name onto an over gives it to him.
  const bd = useRef(null);
  const onBowlDown = (e, kindOf, id) => {
    if (e.button) return;
    const onGrip = e.target.classList.contains('ll-grip');
    const d = { kind: kindOf, el: e.currentTarget, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY, started: false,
      moved: false, o: kindOf === 'over' ? id : null, b: kindOf === 'bowler' ? id : null, t: null };
    bd.current = d;
    d.timer = setTimeout(() => startBowl(d), onGrip ? 0 : HOLD_MS);
    if (onGrip) e.preventDefault();
  };
  const overAt = (x, y, d) => {
    const el = document.elementsFromPoint(x, y).find((n) => n.classList && n.classList.contains('ll-over') && n !== d.el);
    return el ? +el.dataset.o : null;
  };
  const proposal = (d, t) => {
    if (t === null) return null;
    const ov = [...st.ov];
    if (d.kind === 'over') { if (t === d.o) return null; [ov[d.o], ov[t]] = [ov[t], ov[d.o]]; } else {
      if (ov[t] === d.b) return null;
      ov[t] = d.b;
    }
    return ov;
  };
  const clearTargets = () => oversRef.current && oversRef.current.querySelectorAll('.ll-over.target')
    .forEach((el) => el.classList.remove('target', 'bad'));
  const startBowl = (d) => {
    if (bd.current !== d) return;
    d.started = true;
    document.body.classList.add('ll-dragging');
    buzz(8);
    if (d.kind === 'over') { d.el.classList.add('lift'); d.yStart = d.y; } else {
      d.ghost = document.createElement('div');
      d.ghost.className = 'll-ghost';
      d.ghost.textContent = d.b;
      document.body.appendChild(d.ghost);
    }
    moveBowl(d);
  };
  const moveBowl = (d) => {
    if (d.kind === 'over') d.el.style.transform = `translateY(${d.y - d.yStart}px) scale(1.02)`;
    else { d.ghost.style.left = `${d.x}px`; d.ghost.style.top = `${d.y}px`; }
    const t = overAt(d.x, d.y, d);
    clearTargets();
    if (t !== null) {
      const el = oversRef.current.querySelector(`[data-o="${t}"]`);
      const pr = proposal(d, t);
      if (pr && el) { el.classList.add('target'); if (overLimit(pr)) el.classList.add('bad'); }
      if (t !== d.t) buzz(4);
    }
    d.t = t;
  };
  const endBowl = () => {
    const d = bd.current;
    if (!d) return;
    clearTimeout(d.timer);
    bd.current = null;
    document.body.classList.remove('ll-dragging');
    if (!d.started) {
      if (!d.moved) { if (d.kind === 'over') setSheet({ kind: 'over', o: d.o }); else setHl((h) => (h === d.b ? null : d.b)); }
      return;
    }
    if (d.ghost) d.ghost.remove();
    clearTargets();
    const pr = proposal(d, d.t);
    const why = pr ? overLimit(pr) : '';
    if (pr && !why) {
      if (d.kind === 'over') { d.el.classList.remove('lift'); d.el.style.transform = ''; }
      flashOvers.current = [d.t, d.kind === 'over' ? d.o : null].filter((o) => o !== null);
      setSt({ ...st, ov: pr });
      return;
    }
    if (why) toast(why);
    if (d.kind === 'over') {
      d.el.classList.remove('lift');
      d.el.classList.add('back');
      d.el.style.transform = '';
      setTimeout(() => d.el.classList.remove('back'), 260);
    }
  };

  // One set of window listeners for both lists; they read the latest handlers through a ref.
  const handlers = useRef({});
  handlers.current = { moveRow, endRow, moveBowl, endBowl };
  useEffect(() => {
    const onMove = (e) => {
      const h = handlers.current;
      const r = drag.current;
      const b = bd.current;
      const d = r || b;
      if (!d) return;
      d.x = e.clientX;
      d.y = e.clientY;
      if (!d.started) {
        if (Math.hypot(e.clientX - d.x0, e.clientY - d.y0) > 8) {
          clearTimeout(d.timer); d.moved = true;
          if (r) drag.current = null; else bd.current = null;
        }
        return;
      }
      e.preventDefault();
      if (r) h.moveRow(r); else h.moveBowl(b);
      const edge = 60;
      if (e.clientY < edge) window.scrollBy(0, -8);
      else if (e.clientY > window.innerHeight - edge) window.scrollBy(0, 8);
    };
    const onUp = () => { if (drag.current) handlers.current.endRow(); else if (bd.current) handlers.current.endBowl(); };
    const onCancel = () => {
      const d = drag.current || bd.current;
      if (!d) return;
      if (d.started) onUp(); else { clearTimeout(d.timer); drag.current = null; bd.current = null; }
    };
    const onTouch = (e) => { const d = drag.current || bd.current; if (d && d.started) e.preventDefault(); };
    window.addEventListener('pointermove', onMove, { passive: false });
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onCancel);
    window.addEventListener('touchmove', onTouch, { passive: false });
    return () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onCancel);
      window.removeEventListener('touchmove', onTouch);
      document.body.classList.remove('ll-dragging');
    };
  }, []);

  // ---- the sheets' actions
  const swapIn = (k, n) => {
    const before = snapRows();
    const order = [...st.order];
    const was = order[k];
    order[k] = n;
    flipFrom.current = before;
    setSt(next({ order, off: st.off === was ? null : st.off })); setSheet(null);
  };
  const setOff = (n) => { setSt(next({ off: n })); setSheet(null); };
  const setOver = (o, n) => { const ov = [...st.ov]; ov[o] = n; flashOvers.current = [o]; setSt({ ...st, ov }); setSheet(null); };
  const fixOvers = () => setSt({ ...st, ov: fixBackToBack(st.ov, m.overRuns, m.P) });
  const shareOut = () => setSt({ ...st, ov: m.autoOvers(st) });
  const shareLink = async () => {
    const url = `${window.location.origin}/team-builder${query}`;
    const title = `${team.name}: ${fmt(sc.m)} runs a match v the average side`;
    try {
      if (navigator.share && window.matchMedia('(pointer: coarse)').matches) { await navigator.share({ title, url }); return; }
      await navigator.clipboard.writeText(url);
      toast('Link copied: it opens this XII and these overs');
    } catch (e) {
      if (e && e.name !== 'AbortError') toast('Copy the link from the address bar');
    }
  };

  // ---- what's on screen
  const { P } = m;
  const tc = colourOf(team.name);
  const intl = comp === 't20i';
  const os = st.order.filter((n) => P(n) && P(n).os).length;
  const q = {};
  const saved = {};
  st.ov.forEach((n, o) => { if (n) { q[n] = (q[n] || 0) + 1; saved[n] = (saved[n] || 0) - m.overRuns(P(n), o); } });
  const given = st.ov.filter(Boolean).length;
  const bb = [...backToBack(st.ov)].sort((a, b) => a - b);
  const bowlers = m.bowlSide(st).map(P).filter((p) => p && (m.canBowl(p) || q[p.n]));
  const shortOf = m.shortOfOvers(st);

  const meta = (p, long) => {
    const bbn = m.totBatB(p);
    const bw = m.totBowl(p);
    const bits = [];
    if (p.caps) {
      const [y, mo] = p.last.split('-');
      const when = `${new Date(+y, +mo - 1, 1).toLocaleString('en-GB', { month: 'short' })} ${long ? y : `’${y.slice(2)}`}`;
      bits.push(long ? `${p.caps} T20I${p.caps === 1 ? '' : 's'}, last ${when}` : `last ${when}`);
    }
    if (usual(p)) bits.push(usual(p));
    if (bbn >= 60) bits.push(`SR ${Math.round((100 * m.totBatR(p)) / bbn)}${long && !p.caps ? ` in ${bbn.toLocaleString()} balls` : ''}`);
    if (bw >= 120 && kind(p) && (long || bbn < 60)) bits.push(kind(p));
    return bits.join(' · ') || (bbn || bw ? `few T20 balls since ${data.since.slice(0, 4)}` : `no T20 data since ${data.since.slice(0, 4)}`);
  };
  const dot = <span className="v dot">·</span>;
  const num = (r) => <span className={`v ${tone(r)}`}>{fmt(r)}</span>;

  return (
    <div className="ll" style={{ '--tc': tc }}>
      <div className="ll-top">
        <button type="button" className={`ll-team${team.name.length > 22 ? ' long' : ''}`} onClick={() => setSheet({ kind: 'teams' })}
          aria-haspopup="dialog">
          <span>{team.name}</span>
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
        <button type="button" className="ll-share" onClick={shareLink} aria-label="Share this lineup" title="Share this lineup">
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V3m0 0L7.5 7.5M12 3l4.5 4.5M7 11H5.5A1.5 1.5 0 0 0 4 12.5v7A1.5 1.5 0 0 0 5.5 21h13a1.5 1.5 0 0 0 1.5-1.5v-7a1.5 1.5 0 0 0-1.5-1.5H17" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
      </div>
      <div className="ll-hero">
        <span className={`ll-big ${rounded > 0 ? 'pos' : rounded < 0 ? 'neg' : ''}`}>{fmt(sc.m)}</span>
        <span className="ll-hx">
          <b>runs a match</b> v the average side
          <span className={`ll-tick ${tick !== null ? `show ${tick > 0 ? 'pos' : 'neg'}` : ''}`} aria-live="polite">
            {tick !== null ? `${tick > 0 ? '▲' : '▼'} ${Math.abs(tick)}` : ''}
          </span>
          <br />
          Bats <em>{Math.round(AVG + sc.bat)}</em> · concedes <em>{Math.round(AVG + sc.bowl)}</em> · average {Math.round(AVG)}
        </span>
      </div>

      <div className="ll-head" aria-hidden="true"><span>#</span><span>Batting order</span><span>Bat</span><span>Overs</span><span>Bowl</span></div>
      <div ref={batRef}>
        {st.order.map((n, k) => {
          const p = P(n);
          if (!p) return null;
          const sub = k === 11;
          const off = n === st.off;
          return (
            <div key={n} className={`ll-row${sub ? ' sub' : ''}${off ? ' off' : ''}`} data-n={n} onPointerDown={(e) => onRowDown(e, k)}
              onContextMenu={(e) => e.preventDefault()} role="button" tabIndex={0}
              aria-label={`${n}, ${sub ? 'impact sub' : `No. ${k + 1}`}. Hold to move, or open his numbers.`}
              onKeyDown={(e) => { if (e.key === 'Enter') setSheet({ kind: 'player', k }); }}>
              <span className="ll-no">{sub ? 'Sub' : k + 1}</span>
              <span className="nm">{sub ? short(n) : n}{p.os && <span className="ll-os">✈</span>}{sub && <i>for {short(st.off)}</i>}</span>
              {sub ? dot : num(m.batRuns(p, k))}
              <span className="ov">{q[n] || <span className="dot">·</span>}</span>
              {off ? <span className="v dot">off</span> : q[n] ? num(saved[n]) : dot}
            </div>
          );
        })}
      </div>
      <p className="ll-note">Hold a row or drag its number to move{intl ? '' : ` · ✈ ${os} of ${MAX_OVERSEAS}`}</p>

      <h2>
        Bowling
        <small>
          {given < 20 && <span className="neg">{20 - given} overs need a bowler</span>}
          {given === 20 && bb.length > 0 && (
            <><span className="neg">{short(st.ov[bb[0]])} bowls {bb[0] + 1} and {bb[1] + 1} back to back</span>
              <button type="button" className="ll-fix" onClick={fixOvers}>Fix</button></>
          )}
          {given === 20 && !bb.length && '20 of 20 overs'}
        </small>
      </h2>
      {shortOf && shortOf.short.length > 0 && (
        <p className="ll-note">
          {shortOf.short.slice(0, 2).map(([n, k]) => `${short(n)} gets ${k || 'no'} over${k === 1 ? '' : 's'}, usually ${Math.round(m.usage(P(n)).expect)}`).join(' · ')}
        </p>
      )}
      <p className="ll-hint">Tap an over to pick, or drag names and overs around.</p>
      <div className="ll-quota">
        {bowlers.map((p) => {
          const n = q[p.n] || 0;
          return (
            <div key={p.n} className={`ll-q${hl === p.n ? ' hl' : ''}`} onPointerDown={(e) => onBowlDown(e, 'bowler', p.n)}
              onContextMenu={(e) => e.preventDefault()}>
              <span>{short(p.n)}</span>
              <u aria-label={`${n} of 4 overs`}>{[0, 1, 2, 3].map((i) => <i key={i} className={i < n ? 'f' : ''} />)}</u>
            </div>
          );
        })}
      </div>
      <div ref={oversRef}>
        {st.ov.map((n, o) => {
          const label = o === 0 ? 'Powerplay' : o === 6 ? 'Overs 7-15' : o === 15 ? 'Death' : '';
          const p = n && P(n);
          const d = p ? -m.overRuns(p, o) : 0;
          return (
            <React.Fragment key={o}>
              {label && <div className="ll-phase">{label}</div>}
              <div className={`ll-over${hl && hl === n ? ' hl' : ''}${bb.includes(o) ? ' b2b' : ''}`} data-o={o}
                onPointerDown={(e) => onBowlDown(e, 'over', o)} onContextMenu={(e) => e.preventDefault()} role="button" tabIndex={0}
                onKeyDown={(e) => { if (e.key === 'Enter') setSheet({ kind: 'over', o }); }}>
                <span className="n">{o + 1}</span>
                <span className={`b${p ? '' : ' none'}`}>{p ? p.n : 'Needs a bowler'}</span>
                <span className={`c ${p ? tone(d) : ''}`}>{p ? fmt(d) : ''}</span>
                <span className="ll-grip" aria-hidden="true">⋮⋮</span>
              </div>
            </React.Fragment>
          );
        })}
      </div>
      <button type="button" className="ll-reset" onClick={shareOut}>Share the overs out again</button>
      {intl ? (
        <p className="ll-foot">
          Runs a match against the average of the twelve full members' likely XIs, on T20I par (T20Is between full
          members). Each side's pool is everyone who has played a T20I for it since the 2024 World Cup; the likely XI is
          its most-picked players, recent matches counting more. Batting counts runs and dismissals, bowling counts runs
          conceded, and the overs follow how each bowler is usually used. Every men's T20 ball
          since {data.since.slice(0, 4)} in the major leagues counts.
        </p>
      ) : (
        <p className="ll-foot">
          Runs a match against the average of the ten likely IPL 2027 sides. Batting counts runs and dismissals, bowling
          counts runs conceded, and the overs follow how each bowler is usually used. Every men's T20 ball
          since {data.since.slice(0, 4)} in the major leagues counts.
        </p>
      )}

      <Sheet open={!!sheet} onClose={closeSheet}>
        {sheet && sheet.kind === 'player' && (
          <PlayerSheet k={sheet.k} st={st} m={m} B={B} team={team} os={os} meta={meta} trial={trial} q={q} saved={saved}
            onSwap={swapIn} onOff={setOff} />
        )}
        {sheet && sheet.kind === 'over' && <OverSheet o={sheet.o} st={st} m={m} q={q} onPick={setOver} />}
        {sheet && sheet.kind === 'teams' && <TeamSheet all={all} load={load} comp={comp} code={code} onPick={(c) => { setSheet(null); pick(c); }} />}
      </Sheet>
      <div className={`ll-toast${toastMsg ? ' show' : ''}`} role="status">{toastMsg}</div>
    </div>
  );
}

function Sheet({ open, onClose, children }) {
  // While it slides away the sheet keeps showing what it last showed.
  const shown = useRef(null);
  if (open) shown.current = children;
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  return (
    <div className={`ll-sheet${open ? ' open' : ''}`} onClick={(e) => { if (e.target === e.currentTarget) onClose(); }} aria-hidden={!open}>
      <div className="ll-panel" role="dialog" aria-modal="true"><div className="ll-grab" />{shown.current}</div>
    </div>
  );
}

// A player: how he bats in his slot (by phase, and over by over), how he bowls in the plan, and who could replace him.
function PlayerSheet({ k, st, m, B, team, os, meta, trial, q, saved, onSwap, onOff }) {
  const n = st.order[k];
  const p = m.P(n);
  const sub = k === 11;
  const osWithout = os - (p.os ? 1 : 0);
  const phase = (ph) => {
    let d = 0;
    let w = 0;
    for (let o = 0; o < 20; o += 1) {
      if (PH(o) !== ph) continue;
      w += B.occ[k][o];
      d += B.occ[k][o] * (m.bstat(p, ph).rpb - B.posrpb[`${k + 1}|${ph}`]
        - B.wicket_runs[ph] * (m.ostat(p, ph) - B.dis_rate[ph]));
    }
    return w < 0.3 ? null : d;
  };
  const one = (v) => (v === null ? '·' : `${v > 0.05 ? '+' : v < -0.05 ? '−' : ''}${Math.abs(v).toFixed(1)}`);
  // Each swap re-plans the overs, which takes a moment on a phone for a 40-man T20I pool, so the sheet opens at once and the
  // list follows, worked out a few at a time between frames.
  const [swaps, setSwaps] = useState(null);
  useEffect(() => {
    let alive = true;
    const xs = team.squad.filter((x) => !st.order.includes(x.n));
    const out = [];
    let i = 0;
    const step = () => {
      if (!alive) return;
      const t0 = performance.now();
      while (i < xs.length && performance.now() - t0 < 12) {
        const x = xs[i];
        const order = [...st.order];
        order[k] = x.n;
        out.push({ x, ok: !(x.os && osWithout >= MAX_OVERSEAS), r: trial({ order, off: st.off === n ? null : st.off }) });
        i += 1;
      }
      if (i < xs.length) setTimeout(step, 0);
      else setSwaps(out.sort((a, b) => (b.ok - a.ok) || (b.r - a.r)));
    };
    const id = setTimeout(step, 30); // after the sheet has started to slide up
    return () => { alive = false; clearTimeout(id); };
  }, [k, st]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <>
      <h3>{n}</h3>
      <p>{meta(p, true)}</p>
      {!sub && (
        <>
          <h4>Batting at No. {k + 1}: {fmt(m.batRuns(p, k))} runs</h4>
          <div className="ll-ph3">
            {[['pp', 'Powerplay'], ['mid', 'Overs 7-15'], ['death', 'Death']].map(([ph, label]) => {
              const v = phase(ph);
              return <div key={ph}>{label}<b className={v === null ? 'zero' : tone(v * 2)}>{one(v)}</b></div>;
            })}
          </div>
          <div className="cells">
            {Array.from({ length: 20 }, (_, o) => {
              const w = B.occ[k][o];
              const ph = PH(o);
              const dd = m.bstat(p, ph).rpb - B.posrpb[`${k + 1}|${ph}`];
              return <i key={o} className={o === 6 || o === 15 ? 'gap6' : ''} style={{ background: w < 0.05 ? 'rgba(255,255,255,.04)' : cellColour(dd, 0.45, w) }} />;
            })}
          </div>
        </>
      )}
      {n === st.off && <><h4>Bowling</h4><p>Off the field when you bowl: {st.order[11]} comes on for him.</p></>}
      {n !== st.off && q[n] > 0 && (
        <>
          <h4>Bowling: {fmt(saved[n])} runs</h4>
          <p>Overs {st.ov.map((x, o) => (x === n ? o + 1 : null)).filter(Boolean).join(', ')}. Change them in the overs below.</p>
        </>
      )}
      {sub && (
        <>
          <h4>Comes on for</h4>
          {m.batters(st).map((b) => {
            const x = m.P(b);
            const cur = b === st.off;
            const r = cur ? 0 : trial({ off: b });
            return (
              <button key={b} type="button" className={`ll-opt${cur ? ' cur' : ''}`} onClick={() => onOff(b)}>
                <span><b>{b}</b><i>{m.canBowl(x) ? `${kind(x)} · his overs go to others` : 'doesn’t bowl'}</i></span>
                <em className={cur ? 'zero' : tone(r)}>{cur ? 'now' : fmt(r)}</em>
              </button>
            );
          })}
        </>
      )}
      <h4>Swap {short(n)} for</h4>
      {!swaps && <p>Working out each swap…</p>}
      {swaps && swaps.map(({ x, ok, r }) => (
        <button key={x.n} type="button" className="ll-opt" disabled={!ok} onClick={() => onSwap(k, x.n)}>
          <span><b>{x.n}</b>{x.os && <span className="ll-os">✈</span>}<i>{ok ? meta(x, true) : 'Four overseas in the XII already'}</i></span>
          <em className={tone(r)}>{fmt(r)}</em>
        </button>
      ))}
    </>
  );
}

// Every side, with its likely XII's score, IPL 2027 and T20Is in two tabs (the other's data loads when its tab opens).
function TeamSheet({ all, load, comp, code, onPick }) {
  const [tab, setTab] = useState(comp);
  useEffect(() => { load(tab); }, [tab, load]);
  const data = all[tab];
  const rows = useMemo(() => {
    if (!data) return null;
    const B0 = baseline(data);
    return COMP[tab].codes.filter((c) => data.teams[c]).map((c) => {
      const t = data.teams[c];
      const mm = makeModel(data.base, t.squad);
      const r = mm.raw(mm.fresh(t.xi, t.sub));
      return { c, t, v: (r.bat - B0.bat) - (r.bowl - B0.bowl) };
    });
  }, [data, tab]);
  return (
    <>
      <div className="ll-tabs" role="tablist">
        {Object.entries(COMP).map(([k, v]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>
            {v.label}
          </button>
        ))}
      </div>
      <p>{tab === 't20i' ? 'Each with its likely XI, against the average of the twelve.' : 'Each with its likely XII, against the average of the ten.'}</p>
      {!rows && <p>Loading the sides…</p>}
      {rows && rows.map(({ c, t, v }) => (
        <button key={c} type="button" className={`ll-opt${c === code ? ' cur' : ''}`} onClick={() => onPick(c)}>
          <span><span className="ll-bar" style={{ background: colourOf(t.name) }} /><b>{t.name}</b></span>
          <em className={tone(v)}>{fmt(v)}</em>
        </button>
      ))}
    </>
  );
}

function OverSheet({ o, st, m, q, onPick }) {
  const cur = st.ov[o];
  const opts = m.bowlSide(st).map(m.P).filter((p) => p && (m.canBowl(p) || q[p.n] || m.totBowl(p) > 0))
    .map((p) => {
      const why = p.n !== cur && (q[p.n] || 0) >= 4 ? 'Has bowled his four' : '';
      const adj = p.n !== cur && (st.ov[o - 1] === p.n || st.ov[o + 1] === p.n);
      return { p, why, adj, d: -m.overRuns(p, o) };
    })
    .sort((a, b) => (!!a.why - !!b.why) || (b.d - a.d));
  const phase = PH(o) === 'pp' ? 'Powerplay' : PH(o) === 'mid' ? 'Middle overs' : 'Death';
  return (
    <>
      <h3>Over {o + 1}</h3>
      <p>{phase}. Runs saved against par in this over.</p>
      {opts.map(({ p, why, adj, d }) => (
        <button key={p.n} type="button" className={`ll-opt${p.n === cur ? ' cur' : ''}`} disabled={!!why} onClick={() => onPick(o, p.n)}>
          <span><b>{p.n}</b><i>{why || (adj ? `Back to back with over ${st.ov[o - 1] === p.n ? o : o + 2}`
            : `${q[p.n] || 0} of 4 overs · ${kind(p) || 'part-time'}`)}</i></span>
          <em className={tone(d)}>{fmt(d)}</em>
        </button>
      ))}
    </>
  );
}
