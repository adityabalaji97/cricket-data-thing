import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { fetchTestDay, fetchUpcomingMatches, localStart, routePreview } from '../../data/iplSchedule';
import Card, { LookSwitch } from '../look/Card';
import { chanceLine } from '../look/matchRow';
import { MOVED, PARTS, dayOf, place, previewCards, sidesOf } from '../look/previewCards';
import ShareSheet from '../look/ShareSheet';
import Stack from '../look/Stack';
import When from '../look/When';
import WhoSheet from '../look/WhoSheet';
import { useLook } from '../look/useLook';
import { useSheet } from '../look/useSheet';
import '../look/look.css';
import { WITH_TESTS, usePageData, windowQuery } from '../pageKit/pageKit';
import ShareButton from '../ui/ShareButton';

// The match preview, /venue?venue=…&team1=…&team2=… (GET /preview-page): what to expect from two sides at a ground, the answer first
// and each picture its own to share. With no match in the address it asks which one. Links from the old preview keep working: their
// format (fmt=mens-odi), day or night, and the card they name.

const FMT = { 'mens-t20': 'T20', 'mens-odi': 'ODI', 'mens-test': 'TEST' };
/** What an address asks for. */
export const readAsk = (search) => {
  const q = new URLSearchParams(search); const start = q.get('start_date'); const light = q.get('light') || q.get('dayNight') || q.get('day_or_night');
  const asked = q.get('format'); const fmt = WITH_TESTS.includes(asked) ? asked : FMT[q.get('fmt')] || 'T20';
  return { venue: q.get('venue') || '', team1: q.get('team1') || '', team2: q.get('team2') || '', scope: q.get('in') === 'all' ? 'all' : 'comp', light: ['day', 'night'].includes(light) ? light : '', matchId: q.get('matchId') || '',
    win: { fmt, period: start ? 'custom' : q.get('period') === 'career' ? 'career' : 'recent', start: start || null, end: start ? q.get('end_date') || null : null } };
};
export const writeAsk = (a) => {
  const q = new URLSearchParams({ venue: a.venue, team1: a.team1, team2: a.team2 }); const w = a.win;
  if (w.fmt !== 'T20') q.set('fmt', { ODI: 'mens-odi', TEST: 'mens-test' }[w.fmt]);
  if (w.period === 'career') q.set('period', 'career');
  if (w.period === 'custom') { q.set('start_date', w.start); if (w.end) q.set('end_date', w.end); }
  if (a.scope === 'all') q.set('in', 'all');
  if (a.light) q.set('light', a.light);
  if (a.matchId) q.set('matchId', a.matchId);
  return `?${q}`;
};

/** Which match: the next fixtures, or any two sides at any ground. */
const Choose = ({ look, now, onGo }) => {
  const [list, setList] = useState(null); const [any, setAny] = useState({ team1: '', team2: '', venue: '' }); const [asking, setAsking] = useState(null);
  useEffect(() => { let gone = false; fetchUpcomingMatches(20).then((m) => { if (!gone) setList(m); }).catch(() => { if (!gone) setList([]); }); return () => { gone = true; }; }, []);
  const stop = useCallback(() => setAsking(null), []);
  const ASK = [['team1', 'First side'], ['team2', 'Second side'], ['venue', 'Ground']]; const ready = any.team1 && any.team2 && any.venue && any.team1 !== any.team2;
  return (
    <>
      <h3>Coming up</h3>
      {list === null && <p>Loading…</p>}
      {list?.length === 0 && <p>No matches in the next few days.</p>}
      {(list || []).map((m) => (
        <Link key={`${m.matchId}${m.date}${m.team1}`} className="hs-row" to={routePreview(m)} onClick={onGo} aria-current={now && now === m.matchId ? 'true' : undefined}>
          <span>{m.team1} v {m.team2}<small>{{ ODI: 'ODI', TEST: 'Test' }[m.format] || 'T20'} at {place(m.venue)}</small></span><small>{m.isLive ? 'on now' : localStart(m).label}</small>
        </Link>
      ))}
      <h3>Any match</h3>
      {ASK.map(([k, l]) => <button key={k} type="button" className="hs-row" onClick={() => setAsking(k)}><span>{any[k] || l}</span><small>{any[k] ? 'change' : 'choose'}</small></button>)}
      <div className="hs-acts"><Link className={`hs-btn on${ready ? '' : ' off'}`} aria-disabled={!ready} tabIndex={ready ? undefined : -1} onClick={(e) => { if (!ready) e.preventDefault(); else onGo?.(); }}
        to={writeAsk({ ...any, scope: 'comp', light: '', win: { fmt: 'T20', period: 'recent' } })}>Preview</Link></div>
      {asking && <WhoSheet title={ASK.find((a) => a[0] === asking)[1]} kind={asking === 'venue' ? 'venue' : 'team'} look={look} now={any[asking]} onPick={(n) => { setAny({ ...any, [asking]: n }); setAsking(null); }} onClose={stop} />}
    </>
  );
};
const ChooseSheet = ({ look, now, onClose }) => {
  const { sheet, close } = useSheet(onClose);
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label="Which match?">
      <div className="hs-sheet hs-slot" ref={sheet}>
        <div className="hs-head"><h2>Which match?</h2><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <Choose look={look} now={now} onGo={onClose} />
      </div>
    </div>, document.body);
};

const day = (iso) => { const d = new Date(`${iso}T00:00:00`); return `${d.getDate()} ${d.toLocaleString('en', { month: 'short' })} ${d.getFullYear()}`; };
const Games = ({ games }) => games.map((g) => {
  const pic = g.chance ? chanceLine(g.chance).replace(/--good/g, '--r2') : g.runs; // teal: blue is a side's here
  return (
    <Link key={g.id} className="hs-met" to={`/scorecard/${g.id}`}>
      <div className={pic ? 'hs-game-in' : ''}>
        <div>{g.sides.map((s) => <p key={s.name} className={s.won ? 'won' : ''}><span>{s.name}</span><b>{s.score}</b></p>)}</div>
        {pic && <div className="hs-pic" dangerouslySetInnerHTML={{ __html: pic }} />}
      </div>
      <small>{g.say}, {day(g.date)}</small>
    </Link>
  );
});
const Men = ({ men, fmt }) => (
  <div className="hs-men">{men.map((side, i) => <div key={i === 0 ? 'a' : 'b'}>{side.map((p) => <Link key={p.name} to={`/player?name=${encodeURIComponent(p.name)}${fmt === 'ODI' ? '&fmt=mens-odi' : ''}`}><span>{p.name}{p.or && <small> or {p.or.split(' ').pop()}</small>}</span></Link>)}</div>)}</div>
);

const Preview = ({ ask }) => {
  const { hash } = useLocation(); const navigate = useNavigate(); const [look, flip] = useLook();
  const [picking, setPicking] = useState(false); const [sharing, setSharing] = useState(null); const [at, setAt] = useState('expect'); const [fixture, setFixture] = useState(undefined); const [stand, setStand] = useState(null); // undefined: still asking
  const query = `${new URLSearchParams({ venue: ask.venue, team1: ask.team1, team2: ask.team2, ...(ask.scope === 'all' ? { scope: 'all' } : {}), ...(ask.light ? { light: ask.light } : {}) })}&${windowQuery(ask.win)}`;
  const page = usePageData('/preview-page', query); const test = ask.win.fmt === 'TEST';
  const waiting = test && fixture === undefined && page.status === 'ready'; const status = waiting ? 'loading' : page.status; const data = waiting ? null : page.data; // a Test opens on its day, so its cards wait for the fixture
  const last = useRef(null); if (data) last.current = data; const known = data || last.current; // the heading keeps its words while a filter loads
  const cards = useMemo(() => (data ? previewCards(data, test ? { today: dayOf(fixture), stand } : undefined) : []), [data, test, fixture, stand]); const parts = PARTS.filter(([p]) => cards.some((c) => c.part === p)).sort((a, b) => cards.findIndex((c) => c.part === a[0]) - cards.findIndex((c) => c.part === b[0]));
  const names = known && known.team1 && known.venue === ask.venue ? [known.team1, known.team2] : [ask.team1, ask.team2]; const ground = place(ask.venue); const league = known?.league;
  const change = (patch) => navigate({ search: writeAsk({ ...ask, ...patch }), hash: '' }, { replace: true });
  const changeWindow = (patch) => { const next = { ...ask.win, ...patch }; if (patch.period && patch.period !== 'custom') { next.start = null; next.end = null; } change({ win: next, ...(patch.fmt ? { light: '', matchId: '' } : {}) }); };

  useEffect(() => { document.title = `${names[0]} v ${names[1]} at ${ground} · Hindsight`; }, [names[0], names[1], ground]); // eslint-disable-line react-hooks/exhaustive-deps
  // This match among the next fixtures: its date for shared pictures, and a Test's day. After stumps, how matches from there have ended.
  useEffect(() => {
    let gone = false; const { matchId, venue, team1, team2 } = ask; const fmt = ask.win.fmt;
    const same = (m) => (matchId ? String(m.matchId) === matchId : m.format === fmt && place(m.venue) === place(venue) && [m.team1, m.team2].every((t) => t === team1 || t === team2));
    fetchUpcomingMatches(20).then(async (l) => {
      const m = l.find(same) || null; const now = m?.format === 'TEST' && m.isLive && m.stumps ? await fetchTestDay(m.matchId) : null;
      if (!gone) { setStand(now?.expect?.cards.find((c) => c.id === 'test-position') || null); setFixture(m); }
    }).catch(() => { if (!gone) setFixture(null); });
    return () => { gone = true; };
  }, [ask.matchId, ask.venue, ask.team1, ask.team2, ask.win.fmt]); // eslint-disable-line react-hooks/exhaustive-deps
  // A link to one picture, or to a card of the old preview, goes to the picture that answers it.
  useEffect(() => {
    const id = hash.slice(1); if (!cards.length || !id) return;
    (document.getElementById(cards.some((c) => c.id === id) ? id : MOVED[id] || '') || document.getElementById(id === 'test-position' ? 'day' : ''))?.scrollIntoView({ block: 'start' });
  }, [cards, hash]);
  useEffect(() => {
    if (!cards.length) return undefined;
    const see = () => { let now = 'expect'; cards.forEach((c) => { const box = document.getElementById(c.id)?.getBoundingClientRect(); if (c.part && box && box.top < 190) now = c.part; }); setAt(now); };
    window.addEventListener('scroll', see, { passive: true }); return () => window.removeEventListener('scroll', see);
  }, [cards]);
  const closePick = useCallback(() => setPicking(false), []); const stopSharing = useCallback(() => setSharing(null), []);
  const jump = (p) => document.getElementById(cards.find((c) => c.part === p).id)?.scrollIntoView({ block: 'start', behavior: window.matchMedia?.('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });

  const name = (n, c) => <button type="button" className={c} onClick={() => setPicking(true)}>{n}</button>;
  const kind = ask.win.fmt === 'TEST' ? 'Test' : ask.win.fmt === 'ODI' ? 'ODI' : league || 'T20I'; const when = test && fixture?.isLive && fixture.day ? `, day ${dayOf(fixture)?.day || 5}` : fixture?.date && `, ${day(fixture.date).replace(/ \d{4}$/, '')}`;
  const filled = (c) => (c.games ? { ...c, extra: <Games games={c.games} /> } : c.men ? { ...c, extra: <Men men={c.men} fmt={ask.win.fmt} /> } : c);
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1 className="hs-q">{name(names[0], 'p1')} v {name(names[1], 'p2')} at {name(ground)}</h1>
          <div>
            <LookSwitch look={look} flip={flip} />
            <ShareButton variant="icon" kind="preview" title={`${names[0]} v ${names[1]} at ${ground} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />
          </div>
        </div>
        <When win={ask.win} formats={league ? [ask.win.fmt] : WITH_TESTS} from={known?.window?.start_date} onChange={changeWindow}>
          {ask.win.fmt === 'T20' && known && <><select className="hs-word" aria-label="Competition" value={ask.scope} onChange={(e) => change({ scope: e.target.value === 'all' ? 'all' : 'comp' })}>
            <option value="comp">{league || 'International'}</option><option value="all">All</option></select>{' '}</>}
          {(ask.light || known?.ground?.by_light) && <><select className="hs-word" aria-label="Day or night" value={ask.light} onChange={(e) => change({ light: e.target.value })}>
            <option value="">day and night</option><option value="day">day</option><option value="night">night</option></select>{' '}</>}
        </When>
        {status === 'ready' && parts.length > 1 && <nav className="hs-comps hs-jump" aria-label="On this page">{parts.map(([p, n]) => <button key={p} type="button" aria-pressed={at === p} onClick={() => jump(p)}>{n}</button>)}</nav>}
        {(status === 'loading' || status === 'building') && <>
          {status === 'building' && <p className="hs-msg" style={{ paddingBottom: 0 }}>Building this preview. The first look at a match takes a little longer.</p>}
          <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>
        </>}
        {(status === 'error' || status === 'empty') && <p className="hs-msg">This preview couldn’t load just now. Try again shortly.</p>}
        {status === 'ready' && cards.length === 0 && <p className="hs-msg">Nothing to go on for this match yet. <button type="button" className="hs-btn" onClick={() => setPicking(true)}>Another match</button></p>}
        {status === 'ready' && <Stack>{cards.map((c) => <Card key={`${query}${c.id}${c.start ?? ''}`} card={filled(c)} onShare={setSharing} />)}</Stack>}
        {status === 'ready' && <div className="hs-rows hs-more">
          {data.ground.here > 0 && <Link className="hs-row" to={`/venue?venue=${encodeURIComponent(ask.venue)}${ask.win.fmt === 'T20' ? '' : `&format=${ask.win.fmt}`}`}><span>More on {ground}</span><small>›</small></Link>}
          {ask.win.fmt === 'T20' && <Link className="hs-row" to="/fantasy"><span>Fantasy cricket</span><small>›</small></Link>}
        </div>}
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet{ask.win.fmt === 'T20' && <><br />Metrics: Himanish Ganjoo’s T20 Primer</>}</div>
      </div>
      {picking && <ChooseSheet look={look} now={ask.matchId} onClose={closePick} />}
      {sharing && <ShareSheet card={sharing} name={`${kind}${(sharing.id !== 'day' && when) || ''}: ${known ? sidesOf(known).join(' v ') : names.join(' v ')}, ${ground}`} look={look} kind="preview_card" link={`${window.location.href.split('#')[0]}`} onClose={stopSharing} />}
    </div>
  );
};

const Which = () => {
  const [look, flip] = useLook(); useEffect(() => { document.title = 'Match previews · Hindsight'; }, []);
  return (
    <div className="hs" data-look={look}><div className="hs-page">
      <div className="hs-top"><h1>Which match?</h1><div><LookSwitch look={look} flip={flip} /></div></div>
      <div className="hs-rows"><Choose look={look} /></div>
    </div></div>
  );
};

const PreviewPage = () => {
  const { search } = useLocation(); const ask = useMemo(() => readAsk(search), [search]); const match = `${ask.venue}|${ask.team1}|${ask.team2}`;
  useEffect(() => { if (!window.location.hash) window.scrollTo(0, 0); }, [match]);
  return ask.venue && ask.team1 && ask.team2 ? <Preview key={match} ask={ask} /> : <Which />;
};

export default PreviewPage;
