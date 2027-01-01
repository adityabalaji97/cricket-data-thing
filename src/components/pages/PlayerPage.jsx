import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { matchupHref } from '../../utils/matchupLinks';
import { readRecentEntities, rememberEntity } from '../../utils/recentEntities';
import Card, { Icon } from '../look/Card';
import { MOVED, PARTS, playerCards } from '../look/playerCards';
import ShareSheet from '../look/ShareSheet';
import Stack from '../look/Stack';
import When from '../look/When';
import WhoSheet from '../look/WhoSheet';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { FORMAT_WORDS, WITH_TESTS, usePageData } from '../pageKit/pageKit';
import ShareButton from '../ui/ShareButton';
import { compareHref } from './ComparePage';

// The player page, /player?name=… (GET /player-page): how good a player is and what makes them good or beatable, the answer first and each
// picture its own to share. Every state has its own address: format, role, scope=all, period or dates. Older links keep working:
// fmt=mens-odi, tab=bowling, and the card they name (#pitch).

const FMT = { 'mens-odi': 'ODI', 'mens-test': 'TEST' };
/** What an address asks for. */
export const readAsk = (search) => {
  const q = new URLSearchParams(search); const start = q.get('start_date'); const role = q.get('role') || { bowling: 'bowl', batting: 'bat' }[q.get('tab')];
  return { name: q.get('name') || '', role: ['bat', 'bowl'].includes(role) ? role : '', scope: q.get('scope') === 'all' ? 'all' : 'strong',
    win: { fmt: WITH_TESTS.includes(q.get('format')) ? q.get('format') : FMT[q.get('fmt')] || 'T20', period: start ? 'custom' : q.get('period') === 'career' ? 'career' : 'recent', start: start || null, end: start ? q.get('end_date') || null : null } };
};
export const playerHref = (a) => {
  const q = new URLSearchParams({ name: a.name }); const w = a.win;
  if (w.fmt !== 'T20') q.set('format', w.fmt);
  if (a.role) q.set('role', a.role);
  if (a.scope === 'all' && w.fmt !== 'TEST') q.set('scope', 'all');
  if (w.period === 'career') q.set('period', 'career');
  if (w.period === 'custom') { q.set('start_date', w.start); if (w.end) q.set('end_date', w.end); }
  return `/player?${q}`;
};
const apiQuery = (a) => { const q = new URLSearchParams({ name: a.name, format: a.win.fmt, scope: a.scope }); if (a.role) q.set('role', a.role); if (a.win.period === 'custom') { q.set('start_date', a.win.start); if (a.win.end) q.set('end_date', a.win.end); } else q.set('period', a.win.period); return `${q}`; };

const WHAT = { sold: 'bought', retained: 'retained', rtm: 'right to match', traded: 'traded', drafted: 'drafted', replacement: 'replacement', unsold: 'unsold' };
const money = (lakh) => (lakh >= 100 ? `₹${+(lakh / 100).toFixed(2)} cr` : `₹${Math.round(lakh)} L`);
/** The IPL auctions, a year to a row, behind one line. */
const Auctions = ({ player }) => {
  const [lots, setLots] = useState([]); const [open, setOpen] = useState(false);
  useEffect(() => { let gone = false; setLots([]); fetch(`${config.API_URL}/player/${encodeURIComponent(player)}/auctions`).then((r) => (r.ok ? r.json() : null)).then((d) => { if (!gone) setLots(d?.lots || []); }).catch(() => {}); return () => { gone = true; }; }, [player]);
  if (!lots.length) return null;
  return (
    <>
      <button type="button" className="hs-row" aria-expanded={open} onClick={() => setOpen(!open)}><span>IPL auctions</span><small>{open ? 'close' : `${lots.length} ${lots.length === 1 ? 'year' : 'years'}`}</small></button>
      {open && lots.map((l) => <div key={l.year} className="hs-row in"><span>{l.year} <small style={{ display: 'inline' }}>{WHAT[l.status] || l.status}{l.team && l.status !== 'unsold' ? `, ${l.team}` : ''}</small></span><small>{l.status !== 'unsold' && l.price_lakh != null ? money(l.price_lakh) : '–'}</small></div>)}
    </>
  );
};

const Player = ({ ask }) => {
  const { hash } = useLocation(); const navigate = useNavigate(); const [look] = useLook(); const [finding, setFinding] = useState(null); const [sharing, setSharing] = useState(null); const [at, setAt] = useState('worth');
  const { fmt } = ask.win; const query = apiQuery(ask); const { status, data } = usePageData('/player-page', query); const last = useRef(null); if (data) last.current = data;
  const known = data || (last.current?.format === fmt ? last.current : null); const name = data?.name || last.current?.name || ask.name; // the heading keeps its words while a filter loads
  const cards = useMemo(() => (data ? playerCards(data) : []), [data]); const parts = PARTS.filter(([p]) => cards.some((c) => c.part === p));
  const to = (patch, replace = true) => navigate(playerHref({ ...ask, ...patch }), { replace });
  const changeWindow = (patch) => { const next = { ...ask.win, ...patch }; if (patch.period && patch.period !== 'custom') { next.start = null; next.end = null; } to({ win: next, ...(patch.fmt ? { role: '' } : {}) }); };
  const other = (n) => playerHref({ ...ask, name: n, role: known?.roles?.length > 1 ? '' : ask.role }); const versus = (n) => compareHref({ a: name, b: n, format: fmt, role: data?.role, in: ask.scope === 'all' && fmt !== 'TEST' ? 'all' : '', since: data ? `${data.since}`.slice(0, 4) : '' });

  useEffect(() => { document.title = `${name} · Hindsight`; rememberEntity('player', name); }, [name]);
  useEffect(() => { // a link to one picture, or to a card of the old page
    const id = hash.slice(1); if (!cards.length || !id) return; document.getElementById(id === 'like' || cards.some((c) => c.id === id) ? id : MOVED[id] || '')?.scrollIntoView({ block: 'start' });
  }, [cards, hash]);
  useEffect(() => {
    if (!cards.length) return undefined;
    const see = () => { let now = 'worth'; cards.forEach((c) => { const box = document.getElementById(c.id)?.getBoundingClientRect(); if (box && box.top < 190) now = c.part; }); setAt(now); };
    window.addEventListener('scroll', see, { passive: true }); return () => window.removeEventListener('scroll', see);
  }, [cards]);
  const stopFinding = useCallback(() => setFinding(null), []); const stopSharing = useCallback(() => setSharing(null), []);
  const jump = (p) => document.getElementById(cards.find((c) => c.part === p).id)?.scrollIntoView({ block: 'start', behavior: window.matchMedia?.('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });

  const like = data?.like || []; const words = { bat: 'Batting', bowl: 'Bowling' }; const role = known?.role || ask.role; const shownSince = data && !data.end ? `${data.since}`.slice(0, 4) : '';
  const wider = data?.me && (data.scope !== data.asked.scope || data.since !== data.asked.since); const why = wider && `Too few balls ${data.asked.scope === 'strong' && data.scope === 'all' ? 'against strong sides' : `since ${`${data.asked.since}`.slice(0, 4)}`}, ${data.scope === data.asked.scope ? `so this goes back to ${shownSince}` : `so this is every game since ${shownSince}`}.`;
  const filled = (c) => (c.id === 'years' && data.role === 'bat' ? { ...c, extra: <Link className="hs-row" to={compareHref({ a: name, b: name, format: fmt, in: ask.scope === 'all' && fmt !== 'TEST' ? 'all' : '' })}><span>Then and now: what’s changed</span><small>›</small></Link> } : c.id !== 'worth' ? c : { ...c, extra: <>
    {c.says.map((s) => <p key={s.w} className={`hs-say ${s.c}`}><b>{s.w}</b> {s.text}</p>)}
    {like.length > 0 && <div className="hs-chips"><span>{data.twins ? 'Plays like' : 'Closest'}</span>{like.map((l) => <Link key={l.name} className="hs-btn" to={other(l.name)}>{l.name}</Link>)}</div>}
    {c.second && <button type="button" className="hs-row" onClick={() => to({ role: c.second.role })}><span>{c.second.text}</span><small>›</small></button>}
  </> });
  const slug = { ODI: '&fmt=mens-odi', TEST: '&fmt=mens-test' }[fmt] || ''; const N = encodeURIComponent(name);
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>{name}</h1>
          <div>
            <button type="button" className="hs-icon" aria-label="Another player" onClick={() => setFinding('go')}><Icon d="M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16.2 16.2L21 21" /></button>
            <ShareButton variant="icon" kind="player" title={`${name} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />
          </div>
        </div>
        {known?.who && <p className="hs-why hs-who">{known.who}</p>}
        <When win={ask.win} formats={WITH_TESTS} from={known?.asked && !`${known.asked.since}`.includes('-') && ask.win.period === 'recent' ? `${known.asked.since}-01-01` : undefined} career={fmt === 'TEST' ? 'since 1999' : 'since 2015'} onChange={changeWindow}>
          {known?.roles?.length > 1 ? <select className="hs-word" aria-label="Skill" value={role} onChange={(e) => to({ role: e.target.value })}>{known.roles.map((r) => <option key={r} value={r}>{words[r]}</option>)}</select> : words[role] || 'Playing'}{' '}
          {fmt !== 'TEST' && <>against <select className="hs-word" aria-label="Against" value={data?.scope || ask.scope} onChange={(e) => to({ scope: e.target.value })}><option value="strong">strong sides</option><option value="all">anyone</option></select>{' '}</>}in{' '}
        </When>
        {why && <p className="hs-why">{why}</p>}
        {status === 'ready' && parts.length > 1 && <nav className="hs-comps hs-jump" aria-label="On this page">{parts.map(([p, n]) => <button key={p} type="button" aria-pressed={at === p} onClick={() => jump(p)}>{n}</button>)}</nav>}
        {(status === 'loading' || status === 'building') && <>
          {status === 'building' && <p className="hs-msg" style={{ paddingBottom: 0 }}>Building this page. The first look at a player takes a little longer.</p>}
          <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>
        </>}
        {(status === 'error' || status === 'empty') && <p className="hs-msg">This page couldn’t load just now. Try again shortly.</p>}
        {status === 'ready' && !data.me && <div className="hs-msg"><p>{data.recent?.length ? `Too few balls in ${FORMAT_WORDS[fmt]}s to say anything about ${name}.` : `No ${FORMAT_WORDS[fmt]}s for ${name}.`}</p><button type="button" className="hs-btn" onClick={() => setFinding('go')}>Another player</button></div>}
        {status === 'ready' && data.me && <Stack>
          {cards.map((c) => <Card key={`${query}${c.id}`} card={filled(c)} onShare={setSharing} />)}
          {like.length > 0 && <section className="hs-card" id="like"><div className="hs-head"><h2>{data.twins ? 'Plays most like' : 'Closest by numbers'}</h2></div>
            {like.map((l) => <div key={l.name} className="hs-like"><Link className="hs-row" to={other(l.name)}><span>{l.name}</span></Link><Link className="hs-btn" to={versus(l.name)}>Compare</Link></div>)}
            <button type="button" className="hs-row" onClick={() => setFinding('compare')}><span>Compare with someone else</span><small>›</small></button></section>}
        </Stack>}
        {status === 'ready' && data.me && <div className="hs-rows hs-more">
          <Link className="hs-row" to={matchupHref({ format: fmt, [data.role]: name })}><span>{name} v any {data.role === 'bat' ? 'bowler or type of bowling' : 'batter or side'}</span><small>›</small></Link>
          <Auctions player={name} />
          <Link className="hs-row" to={`/query?${data.role === 'bowl' ? 'bowlers' : 'batters'}=${N}${slug}`}><span>Ask more about {name}</span><small>›</small></Link>
        </div>}
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet{fmt === 'T20' && <><br />Metrics: Himanish Ganjoo’s T20 Primer</>}</div>
      </div>
      {finding && <WhoSheet title={finding === 'go' ? 'Another player' : `${name} or…`} look={look} near={like.map((l) => [l.name])} nearTitle={data?.twins ? `Plays most like ${name}` : `Closest to ${name}`}
        onPick={(n) => { const act = finding; setFinding(null); navigate(act === 'go' ? other(n) : versus(n)); }} onClose={stopFinding} />}
      {sharing && <ShareSheet card={sharing} name={`${name}, ${FORMAT_WORDS[fmt]}s${data.scope === 'strong' ? ' v strong sides' : ''}, ${data.end ? `${data.since} to ${data.end}` : `since ${data.since}`}`} look={look} kind="player-card" link={window.location.href.split('#')[0]} onClose={stopSharing} />}
    </div>
  );
};

const Which = () => {
  const navigate = useNavigate(); const [look] = useLook(); const [finding, setFinding] = useState(false); const stop = useCallback(() => setFinding(false), []);
  const lately = readRecentEntities().filter((e) => e.type === 'player').map((e) => e.name); const some = lately.length ? lately : ['Virat Kohli', 'Jasprit Bumrah', 'Travis Head', 'Rashid Khan', 'Joe Root'];
  useEffect(() => { document.title = 'Players · Hindsight'; }, []);
  return (
    <div className="hs" data-look={look}><div className="hs-page">
      <div className="hs-top"><h1>Which player?</h1></div>
      <div className="hs-rows">
        <button type="button" className="hs-row" onClick={() => setFinding(true)}><span>Find a player</span><small>search</small></button>
        <h3>{lately.length ? 'Your last few' : 'Try'}</h3>{some.map((n) => <Link key={n} className="hs-row" to={`/player?name=${encodeURIComponent(n)}`}><span>{n}</span></Link>)}
      </div>
    </div>{finding && <WhoSheet title="Find a player" look={look} near={some.map((n) => [n])} nearTitle={lately.length ? 'Your last few' : 'Try'} onPick={(n) => navigate(`/player?name=${encodeURIComponent(n)}`)} onClose={stop} />}</div>
  );
};

const PlayerPage = () => {
  const { search } = useLocation(); const ask = useMemo(() => readAsk(search), [search]);
  useEffect(() => { if (!window.location.hash) window.scrollTo(0, 0); }, [ask.name]);
  return ask.name ? <Player key={ask.name} ask={ask} /> : <Which />;
};

export default PlayerPage;
