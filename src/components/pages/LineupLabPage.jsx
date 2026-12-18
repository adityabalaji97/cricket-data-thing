import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { getTeamColor } from '../../utils/teamColors';
import {
  MAX_OVERSEAS, PH, averageConceded, backToBack, baseline, fixBackToBack, fmt, makeModel, overLimit, short, tone, usual,
} from '../../utils/lineupModel';
import './lineupLab.css';

// The Lineup Lab (replaces Fix my team, 18 Dec 2026): pick an IPL side's XII, drag the batting order and the overs around,
// and see what the lineup is worth in runs a match against the average IPL 2027 side. The data is one cached call
// (/lineup-lab/data, services/lineup_lab.py); the scoring runs here (src/utils/lineupModel.js), so every drag and swap
// answers at once. Descriptive: it rates the side on paper, it doesn't predict a season.

const CODES = ['CSK', 'MI', 'RCB', 'KKR', 'DC', 'LSG', 'SRH', 'RR', 'PBKS', 'GT'];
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
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const want = (new URLSearchParams(location.search).get('team') || 'CSK').toUpperCase();

  useEffect(() => {
    let cancelled = false;
    let tries = 0;
    const go = () => fetch(`${config.API_URL}/lineup-lab/data`)
      .then((r) => {
        if (r.status === 503 && tries < 10) { tries += 1; setTimeout(go, 4000); return null; }
        return r.ok ? r.json() : Promise.reject(r.status);
      })
      .then((d) => { if (d && !cancelled) setData(d); })
      .catch(() => { if (!cancelled) setError(true); });
    go();
    return () => { cancelled = true; };
  }, []);

  if (error) return <div className="ll"><p className="ll-msg">The lineups didn't load. Try again in a minute.</p></div>;
  if (!data) return <div className="ll"><p className="ll-msg">Loading the squads…</p></div>;
  const codes = CODES.filter((c) => data.teams[c]);
  const code = codes.includes(want) ? want : resolve(data, want) || codes[0];
  return <Lab data={data} code={code} codes={codes} pick={(c) => navigate(`/team-builder?team=${c}`, { replace: true })} />;
}

// ?team= takes a code or a full name ("Chennai Super Kings"): the team page's links use the name.
function resolve(data, want) {
  return Object.keys(data.teams).find((c) => data.teams[c].name.toUpperCase() === want);
}

function Lab({ data, code, codes, pick }) {
  const team = data.teams[code];
  const B = data.base;
  const m = useMemo(() => makeModel(B, team.squad), [B, team]);
  const BASE = useMemo(() => baseline(data), [data]);
  const AVG = useMemo(() => averageConceded(B), [B]);
  const [st, setSt] = useState(() => m.fresh(team.xi, team.sub));
  const [hl, setHl] = useState(null);
  const [sheet, setSheet] = useState(null); // { kind: 'swap' | 'off' | 'over', k | o }
  const [toastMsg, setToastMsg] = useState('');
  const [tick, setTick] = useState(null);
  const lastScore = useRef(null);
  const flipFrom = useRef(null);
  const flashOvers = useRef([]);
  const batRef = useRef(null);
  const oversRef = useRef(null);

  useEffect(() => {
    setSt(m.fresh(team.xi, team.sub)); setHl(null); setSheet(null); lastScore.current = null; window.scrollTo({ top: 0 });
  }, [m, team]);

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
    const onGrip = e.target.classList.contains('ll-grip');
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
    if (!d.started) { if (!d.moved) setSheet({ kind: 'swap', k: d.k }); return; }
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

  // ---- what's on screen
  const { P } = m;
  const tc = getTeamColor(team.name) || '#888';
  const os = st.order.filter((n) => P(n) && P(n).os).length;
  const q = {};
  st.ov.forEach((n) => { if (n) q[n] = (q[n] || 0) + 1; });
  const given = st.ov.filter(Boolean).length;
  const bb = [...backToBack(st.ov)].sort((a, b) => a - b);
  const bowlers = m.bowlSide(st).map(P).filter((p) => p && (m.canBowl(p) || q[p.n]));
  const bench = st.order[11];

  const meta = (p, long) => {
    const bbn = m.totBatB(p);
    const bw = m.totBowl(p);
    const bits = [];
    if (usual(p)) bits.push(usual(p));
    if (bbn >= 60) bits.push(`SR ${Math.round((100 * m.totBatR(p)) / bbn)}${long ? ` in ${bbn.toLocaleString()} balls` : ''}`);
    if (bw >= 120 && kind(p) && (long || bbn < 60)) bits.push(kind(p));
    return bits.join(' · ') || (bbn || bw ? `few T20 balls since ${data.since.slice(0, 4)}` : `no T20 data since ${data.since.slice(0, 4)}`);
  };

  return (
    <div className="ll" style={{ '--tc': tc }}>
      <nav className="ll-teams" aria-label="Teams">
        {codes.map((c) => (
          <button key={c} type="button" className={c === code ? 'on' : ''} style={{ '--c': getTeamColor(data.teams[c].name) || '#888' }}
            onClick={() => pick(c)} aria-pressed={c === code}>{c}</button>
        ))}
      </nav>
      <h1>{team.name}</h1>
      <p className="ll-sub">Your XII against the average IPL 2027 side</p>
      <div className="ll-hero">
        <span className={`ll-big ${rounded > 0 ? 'pos' : rounded < 0 ? 'neg' : ''}`}>{fmt(sc.m)}</span>
        <span className="ll-unit">runs a match</span>
        <span className={`ll-tick ${tick !== null ? `show ${tick > 0 ? 'pos' : 'neg'}` : ''}`} aria-live="polite">
          {tick !== null ? `${tick > 0 ? '▲' : '▼'} ${Math.abs(tick)}` : ''}
        </span>
      </div>
      <p className="ll-split">
        Bats <b>{Math.round(AVG + sc.bat)}</b> · concedes <b>{Math.round(AVG + sc.bowl)}</b> · average side {Math.round(AVG)}
      </p>

      <h2>Batting <small>✈ {os} of {MAX_OVERSEAS} overseas</small></h2>
      <p className="ll-hint">Hold and drag to reorder. Tap a player to swap him out.</p>
      <div className="ll-axis" aria-hidden="true"><span /><div className="ov"><span>Powerplay</span><span>Overs 7-15</span><span>Death</span></div><span /></div>
      <div ref={batRef}>
        {st.order.map((n, k) => {
          const p = P(n);
          if (!p) return null;
          const out = k === 11;
          const r = out ? 0 : m.batRuns(p, k);
          return (
            <React.Fragment key={n}>
              {out && <div className="ll-divider">Doesn't bat · comes on when you bowl</div>}
              <div className={`ll-row${out ? ' out' : ''}`} data-n={n} onPointerDown={(e) => onRowDown(e, k)}
                onContextMenu={(e) => e.preventDefault()} role="button" tabIndex={0}
                onKeyDown={(e) => { if (e.key === 'Enter') setSheet({ kind: 'swap', k }); }}>
                <span className="no">{out ? 'XII' : k + 1}</span>
                <span className="nm"><b>{n}</b>{p.os && <span className="ll-os">✈</span>}<i>{meta(p)}</i></span>
                <span className={`d ${tone(r)}`}>{out ? '' : fmt(r)}</span>
                <span className="ll-grip" aria-hidden="true">⋮⋮</span>
                <div className="cells">
                  {Array.from({ length: 20 }, (_, o) => {
                    const g = o === 6 || o === 15 ? 'gap6' : '';
                    if (out) return <i key={o} className={g} />;
                    const ph = PH(o);
                    const w = B.occ[k][o];
                    const dd = m.bstat(p, ph).rpb - B.posrpb[`${k + 1}|${ph}`];
                    return <i key={o} className={g} style={{ background: w < 0.05 ? 'rgba(255,255,255,.04)' : cellColour(dd, 0.45, w) }} />;
                  })}
                </div>
              </div>
            </React.Fragment>
          );
        })}
      </div>
      <div className="ll-key"><span style={{ '--k': 'var(--lime)' }}>Faster than par for the slot</span><span style={{ '--k': 'var(--coral)' }}>Slower</span></div>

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
      <button type="button" className="ll-sublink" onClick={() => setSheet({ kind: 'off' })}>
        <b>{short(bench)}</b> comes on for <b>{short(st.off)}</b> when you bowl
      </button>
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
      <p className="ll-foot">
        Runs against the average of the ten likely IPL 2027 sides. Batting: each batter's strike rate in the overs his slot
        usually bats. Bowling: each bowler's economy in the overs he bowls. Every men's T20 ball since {data.since.slice(0, 4)} in
        the major leagues and full-member T20Is counts, rated against par in its own league and put on the IPL's scale; small
        samples lean towards par. It describes the side; it doesn't predict a season.
      </p>

      <Sheet open={!!sheet} onClose={() => setSheet(null)}>
        {sheet && sheet.kind === 'swap' && <SwapSheet k={sheet.k} st={st} m={m} team={team} os={os} meta={meta} trial={trial} onPick={swapIn} />}
        {sheet && sheet.kind === 'off' && <OffSheet st={st} m={m} trial={trial} onPick={setOff} />}
        {sheet && sheet.kind === 'over' && <OverSheet o={sheet.o} st={st} m={m} q={q} onPick={setOver} />}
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

function SwapSheet({ k, st, m, team, os, meta, trial, onPick }) {
  const out = m.P(st.order[k]);
  const osWithout = os - (out.os ? 1 : 0);
  const rows = team.squad.filter((p) => !st.order.includes(p.n))
    .map((p) => {
      const order = [...st.order];
      order[k] = p.n;
      return { p, ok: !(p.os && osWithout >= MAX_OVERSEAS), r: trial({ order, off: st.off === out.n ? null : st.off }) };
    })
    .sort((a, b) => b.r - a.r);
  return (
    <>
      <h3>Instead of {out.n}</h3>
      <p>{k === 11 ? 'The player who comes on when you bowl.' : `At No. ${k + 1}.`} Runs for the whole match.</p>
      {rows.map(({ p, ok, r }) => (
        <button key={p.n} type="button" className="ll-opt" disabled={!ok} onClick={() => onPick(k, p.n)}>
          <span><b>{p.n}</b>{p.os && <span className="ll-os">✈</span>}<i>{ok ? meta(p, true) : 'Four overseas in the XII already'}</i></span>
          <em className={tone(r)}>{fmt(r)}</em>
        </button>
      ))}
    </>
  );
}

function OffSheet({ st, m, trial, onPick }) {
  const sub = m.benchOut(st);
  return (
    <>
      <h3>{sub} comes on for</h3>
      <p>He bats, then {sub} takes his place.</p>
      {m.batters(st).map((n) => {
        const p = m.P(n);
        const cur = n === st.off;
        const r = cur ? 0 : trial({ off: n });
        return (
          <button key={n} type="button" className={`ll-opt${cur ? ' cur' : ''}`} onClick={() => onPick(n)}>
            <span><b>{n}</b><i>{m.canBowl(p) ? `${kind(p)} · his overs go to others` : 'doesn’t bowl'}</i></span>
            <em className={cur ? 'zero' : tone(r)}>{cur ? 'now' : fmt(r)}</em>
          </button>
        );
      })}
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
