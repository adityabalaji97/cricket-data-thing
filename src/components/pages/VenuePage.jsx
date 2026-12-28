import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { rememberEntity } from '../../utils/recentEntities';
import ShareButton from '../ui/ShareButton';
import { groundCards } from '../look/groundCards';
import ShareSheet from '../look/ShareSheet';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { readWindow, usePageData, windowQuery, writeSearch, FORMAT_WORDS, WITH_TESTS } from '../pageKit/pageKit';

// The ground page (GET /venue-page), and the first page in the new look: a short question and a picture a card, each
// card its own picture to share, in Scorebook (light) or Floodlit (dark). Picking two teams opens the match preview
// (/venue?venue=…&team1=…&team2=…).

const norm = (s) => (s || '').toLowerCase().split(',')[0].replace(/[^a-z0-9 ]/g, '').trim();
const Icon = ({ d }) => <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
const SUN = 'M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4';
const MOON = 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z';
const UP = 'M12 15V4m0 0L8 8m4-4l4 4M5 13v6h14v-6';
const INFO = 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M12 11v5M12 8v.01';
const day = (iso) => { const d = new Date(`${iso}T00:00:00`); return `${d.getDate()} ${d.toLocaleString('en', { month: 'short' })} ${d.getFullYear()}`; };

const TeamsPicker = ({ venue, fmt }) => {
  const navigate = useNavigate();
  const [teams, setTeams] = useState([]);
  const [t1, setT1] = useState('');
  const [t2, setT2] = useState('');
  useEffect(() => {
    fetch(`${config.API_URL}/teams/`).then((r) => r.json())
      .then((d) => setTeams((Array.isArray(d) ? d : []).sort((a, b) => a.full_name.localeCompare(b.full_name))))
      .catch(() => setTeams([]));
  }, []);
  const pick = (label, value, set, other) => (
    <select aria-label={label} value={value} onChange={(e) => set(e.target.value)}>
      <option value="">{label}</option>
      {teams.filter((t) => t.abbreviated_name !== other || !other).map((t) => <option key={t.full_name} value={t.abbreviated_name}>{t.full_name}</option>)}
    </select>
  );
  return (
    <div className="hs-pick">
      {pick('First team', t1, setT1, t2)}{pick('Second team', t2, setT2, t1)}
      <button type="button" className="hs-btn on" style={{ justifyContent: 'center' }} disabled={!t1 || !t2}
        onClick={() => navigate(`/venue?venue=${encodeURIComponent(venue)}&team1=${encodeURIComponent(t1)}&team2=${encodeURIComponent(t2)}&autoload=true${{ TEST: '&fmt=mens-test', ODI: '&fmt=mens-odi' }[fmt] || ''}`)}>
        Preview
      </button>
    </div>
  );
};

/** The next fixture at this ground, when there is one. */
const NextHere = ({ venue, test }) => {
  const [next, setNext] = useState(undefined);
  useEffect(() => {
    let cancelled = false;
    fetch(`${config.API_URL}/fixtures/upcoming?count=20${test ? '&tests=true' : ''}`).then((r) => r.json())
      .then((list) => {
        if (cancelled) return;
        const v = norm(venue);
        setNext((Array.isArray(list) ? list : []).find((f) => {
          const fv = norm(f.venue);
          return (!test || f.format === 'TEST') && fv && v && (fv === v || fv.includes(v) || v.includes(fv));
        }) || null);
      })
      .catch(() => { if (!cancelled) setNext(null); });
    return () => { cancelled = true; };
  }, [venue, test]);
  if (next === undefined) return null;
  if (!next) return null;
  const d = new Date(`${next.date}T00:00:00`);
  const to = `/venue?venue=${encodeURIComponent(venue)}&team1=${encodeURIComponent(next.team1_abbr || next.team1)}`
    + `&team2=${encodeURIComponent(next.team2_abbr || next.team2)}&autoload=true${{ TEST: '&fmt=mens-test', ODI: '&fmt=mens-odi' }[next.format] || ''}${next.match_id ? `&matchId=${next.match_id}` : ''}`;
  return (
    <Link className="hs-btn" to={to}>
      {next.team1_abbr || next.team1} v {next.team2_abbr || next.team2}, {d.getDate()} {d.toLocaleString('en', { month: 'short' })}
    </Link>
  );
};

const Match = ({ m }) => {
  const inside = (
    <>
      {m.sides.map((s) => <React.Fragment key={s.team}>{s.won ? <b>{s.team}</b> : <span>{s.team}</span>}{s.won ? <b>{s.score}</b> : <span>{s.score}</span>}</React.Fragment>)}
      <small>{m.result}, {day(m.date)}</small>
    </>
  );
  return m.id ? <Link className="hs-match" to={`/scorecard/${m.id}`}>{inside}</Link> : <div className="hs-match">{inside}</div>;
};

const Card = ({ card, onShare }) => {
  const [open, setOpen] = useState(false);
  const [dot, setDot] = useState(null);
  const html = useMemo(() => ({ __html: card.svg }), [card.svg]);
  const touch = (e) => {
    const c = card.points && e.target.closest?.('[data-dot]');
    if (c) setDot((was) => (was === card.points[c.dataset.dot] ? null : card.points[c.dataset.dot]));
  };
  const about = card.about?.what || card.query;
  return (
    <section className="hs-card" id={card.id}>
      <div className="hs-head">
        <h2>{card.title}</h2>
        <div>
          {about && <button type="button" className="hs-icon" aria-label={`About: ${card.title}`} aria-expanded={open} onClick={() => setOpen(!open)}><Icon d={INFO} /></button>}
          {card.svg && <button type="button" className="hs-icon" aria-label={`Share: ${card.title}`} onClick={() => onShare(card)}><Icon d={UP} /></button>}
        </div>
      </div>
      {card.figure && <div className="hs-fig">{card.figure}</div>}
      {card.keys && <div className="hs-keys">{card.keys.map((k) => <span key={k}>{k}</span>)}</div>}
      {/* The picture is our own markup, with everything from the data escaped (kit.js). */}
      {card.svg && <div className="hs-pic" onClick={touch} dangerouslySetInnerHTML={html} />}
      {dot && <div className="hs-dot" role="status"><span>{dot.total} in {dot.year}, {dot.won ? 'defended' : 'chased down'}</span>{dot.match_id && <Link to={`/scorecard/${dot.match_id}`}>Scorecard</Link>}</div>}
      {card.extra && <div className="hs-extra">{card.extra}</div>}
      {card.rows?.map((m) => <Match key={m.id || m.date + m.sides[0].team} m={m} />)}
      {open && (
        <div className="hs-about">
          {card.about?.what && <p>{card.about.what}</p>}
          {card.about?.method && <p>{card.about.method}</p>}
          {(card.about?.definitions || []).map((d) => <p key={d.term}>{d.term}: {d.meaning}</p>)}
          {card.query && <Link to={card.query.replace(/^https?:\/\/[^/]+/, '')}>Open in the query builder</Link>}
        </div>
      )}
      <div className="hs-foot"><span>{card.note}</span><span>{card.sample}{card.small ? ', small sample' : ''}</span></div>
    </section>
  );
};

const VenuePage = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [look, flip] = useLook();
  const venue = new URLSearchParams(location.search).get('venue');
  const win = useMemo(() => readWindow(location.search, WITH_TESTS), [location.search]);
  const [picking, setPicking] = useState(false);
  const [dates, setDates] = useState(null); // {start, end} while they are being chosen
  const [sharing, setSharing] = useState(null);
  const stopSharing = useCallback(() => setSharing(null), []);

  const changeWindow = useCallback((patch) => {
    const next = { ...win, ...patch };
    if (patch.period && patch.period !== 'custom') { next.start = null; next.end = null; }
    navigate({ search: writeSearch({ venue }, next), hash: '' }, { replace: true });
  }, [win, venue, navigate]);
  const setPeriod = (period) => {
    if (period === 'dates') { setDates({ start: win.start || data?.window?.start_date || '', end: win.end || '' }); return; }
    setDates(null);
    if (period !== 'custom') changeWindow({ period });
  };

  useEffect(() => { if (venue) { document.title = `${venue} · Hindsight`; rememberEntity('venue', venue); } }, [venue]);
  const { status, data } = usePageData(venue ? '/venue-page' : null, `venue=${encodeURIComponent(venue || '')}&${windowQuery(win)}`);
  const cards = useMemo(() => (data ? groundCards(data) : []), [data]);

  // A shared card link (#totals, #leaders…) scrolls to its card once the page is drawn.
  useEffect(() => {
    if (status !== 'ready' || !location.hash) return;
    document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: 'start' });
  }, [status, location.hash]);

  const recent = win.period === 'recent' && data?.window?.start_date ? `since ${data.window.start_date.slice(0, 4)}` : 'recent years';
  const [name, ...where] = (venue || '').split(', ');
  const ok = dates && dates.start && (!dates.end || dates.end >= dates.start);
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>{name}</h1>
          <div>
            <button type="button" className="hs-icon" role="switch" aria-checked={look === 'night'} aria-label="Dark" onClick={flip}><Icon d={look === 'night' ? SUN : MOON} /></button>
            <ShareButton variant="icon" kind="venue" title={`${venue} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />
          </div>
        </div>
        <div className="hs-ask">
          {where.length > 0 && `${where.join(', ')}, `}
          <select className="hs-word" aria-label="Format" value={win.fmt} onChange={(e) => changeWindow({ fmt: e.target.value })}>
            {WITH_TESTS.map((f) => <option key={f} value={f}>{FORMAT_WORDS[f]}s</option>)}
          </select>{' '}
          <select className="hs-word" aria-label="Period" value={dates ? 'dates' : win.period} onChange={(e) => setPeriod(e.target.value)}>
            <option value="recent">{recent}</option>
            <option value="career">all years</option>
            {win.period === 'custom' && <option value="custom">{`${win.start}${win.end ? ` to ${win.end}` : ' on'}`}</option>}
            <option value="dates">choose dates</option>
          </select>
        </div>
        {dates && (
          <div className="hs-pick" style={{ marginTop: 8 }}>
            {[['start', 'From'], ['end', 'To']].map(([k, l]) => <input key={k} type="date" aria-label={l} value={dates[k]} onChange={(e) => setDates({ ...dates, [k]: e.target.value })} />)}
            <button type="button" className="hs-btn on" style={{ justifyContent: 'center' }} disabled={!ok}
              onClick={() => { changeWindow({ period: 'custom', start: dates.start, end: dates.end || null }); setDates(null); }}>Show</button>
          </div>
        )}
        <div className="hs-acts">
          <NextHere venue={venue} test={win.fmt === 'TEST'} />
          <button type="button" className="hs-btn" aria-pressed={picking} aria-expanded={picking} onClick={() => setPicking(!picking)}>Preview a match here</button>
          {picking && <TeamsPicker venue={venue} fmt={win.fmt} />}
        </div>

        {(status === 'loading' || status === 'building') && (
          <>
            {status === 'building' && <p className="hs-msg" style={{ paddingBottom: 0 }}>Building this page. It takes about half a minute the first time.</p>}
            <div className="hs-grid" aria-hidden="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>
          </>
        )}
        {status === 'empty' && (
          <div className="hs-msg">
            <p>No {FORMAT_WORDS[win.fmt]}s here in that time.</p>
            {win.period !== 'career' && <button type="button" className="hs-btn" onClick={() => setPeriod('career')}>All years</button>}
          </div>
        )}
        {status === 'error' && <p className="hs-msg">This page couldn’t load just now. Try again shortly.</p>}
        {status === 'ready' && <div className="hs-grid">{cards.map((c) => <Card key={`${win.fmt}-${c.id}`} card={c} onShare={setSharing} />)}</div>}

        <div className="hs-acts">
          <Link className="hs-btn" to={`/query?venue=${encodeURIComponent(venue || '')}${{ TEST: '&fmt=mens-test', ODI: '&fmt=mens-odi' }[win.fmt] || ''}`}>Ask more about this ground</Link>
        </div>
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet{win.fmt === 'T20' && <><br />Metrics: Himanish Ganjoo’s T20 Primer</>}</div>
      </div>
      {sharing && <ShareSheet card={sharing} name={`${name}, ${FORMAT_WORDS[win.fmt]}s`} look={look} link={window.location.href.split('#')[0]} onClose={stopSharing} />}
    </div>
  );
};

export default VenuePage;
