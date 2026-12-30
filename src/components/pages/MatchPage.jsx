import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import Card, { LookSwitch } from '../look/Card';
import FitSheet from '../look/FitSheet';
import ShareSheet from '../look/ShareSheet';
import Stack from '../look/Stack';
import { playerHref } from '../common/PlayerLink';
import { playerCards, sessionCard, testMatchCards, when } from '../look/testMatchCards';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { usePageData } from '../pageKit/pageKit';
import ShareButton from '../ui/ShareButton';
import lazyWithRetry from '../../utils/lazyWithRetry';

// A Test (/scorecard/:id), in the new look, from GET /matches/{id}/page: the match as one line of lead, session by session, who made
// the difference, then the innings. A session or a player opens over the page (?session=5-3, ?player=…), so each has a link of its own.

const day = (iso) => { const d = new Date(`${iso}T00:00:00`); return `${d.getDate()} ${d.toLocaleString('en', { month: 'short' })} ${d.getFullYear()}`; };

/** Where a match still being played has got to: the heading until there is a result. */
const standing = ({ state: s }) => {
  const score = `${s.team} ${s.runs}${s.wickets >= 10 ? '' : `/${s.wickets}`}`; if (s.need != null) return `${s.team} need ${s.need} more, ${10 - s.wickets} wickets left`;
  return s.first ? score : `${score}, ${s.lead > 0 ? `${s.lead} ahead` : s.lead < 0 ? `${-s.lead} behind` : 'level'}`;
};

const OneDayPage = lazyWithRetry(() => import('./OneDayPage'));

const TestPage = ({ d }) => {
  const [role, setRole] = useState(null); // batting or bowling, in a player's sheet
  const { matchId } = useParams(); const { search } = useLocation(); const navigate = useNavigate();
  const [look, flip] = useLook(); const [sharing, setSharing] = useState(null);
  const q = useMemo(() => new URLSearchParams(search), [search]);
  const open = useCallback((k, v) => { const n = new URLSearchParams(); if (v) n.set(k, v); navigate({ search: v ? `?${n}` : '' }); }, [navigate]);
  const close = useCallback(() => open(), [open]);
  const cards = useMemo(() => testMatchCards(d, { onSession: (s) => open('session', `${s.day}-${s.s}`), onPlayer: (n) => open('player', n), innings: Number(q.get('innings')) || null }), [d, open, q]);
  // Links from before this page: ?screen=batting&innings=3 opens that innings' card.
  const screen = q.get('screen');
  useEffect(() => { if (['batting', 'bowling'].includes(screen)) document.getElementById(screen)?.scrollIntoView({ block: 'start' }); }, [screen]);
  const over = useMemo(() => {
    const [x, y] = (q.get('session') || '').split('-').map(Number); const s = d.sessions.find((z) => z.day === x && z.s === y);
    const cards2 = s ? [sessionCard(d, s)] : q.get('player') ? playerCards(d, q.get('player'), { role, onRole: setRole }) : null; return cards2?.length ? cards2 : null;
  }, [d, q, role]);
  const step = (by) => { const [x, y] = q.get('session').split('-').map(Number); const i = d.sessions.findIndex((z) => z.day === x && z.s === y) + by; const s = d.sessions[i]; return s ? { s, go: () => open('session', `${s.day}-${s.s}`) } : null; };
  const title = `${d.team1} v ${d.team2}`;
  useEffect(() => { document.title = `${title} · Hindsight`; }, [title]);
  const [prev, next] = over && q.get('session') ? [step(-1), step(1)] : [null, null];
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>{d.result || standing(d)}</h1>
          <div><LookSwitch look={look} flip={flip} /><ShareButton variant="icon" kind="scorecard" title={`${title} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} /></div>
        </div>
        <div className="hs-ask"><Link to={`/team?team=${encodeURIComponent(d.team1)}&format=TEST`}>{d.team1}</Link> v <Link to={`/team?team=${encodeURIComponent(d.team2)}&format=TEST`}>{d.team2}</Link>, <Link to={`/venue?venue=${encodeURIComponent(d.venue)}&fmt=mens-test`}>{d.venue.split(',')[0]}</Link>, <span style={{ whiteSpace: 'nowrap' }}>{day(d.date)}</span>{d.event && <small>{[/world test championship/i.test(d.event) ? 'World Test Championship' : d.event === 'Test' ? null : d.event, d.state?.day && `day ${d.state.day}`, d.target && `target ${d.target}`, d.toss && `${d.toss[0]} won the toss and ${d.toss[1] === 'bat' ? 'batted' : 'bowled'}`].filter(Boolean).join('; ')}</small>}</div>
        <Stack>{cards.map((c) => <Card key={`${matchId}${c.id}`} card={c} onShare={setSharing} />)}</Stack>
        <div className="hs-acts"><Link className="hs-btn" to={`/matchups?format=TEST&bat_team=${encodeURIComponent(d.team1)}&bowl_team=${encodeURIComponent(d.team2)}`}>{d.team1} v {d.team2} matchups</Link><Link className="hs-btn" to="/scorecards">All scorecards</Link></div>
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet</div>
      </div>
      {over && !sharing && <FitSheet key={search} cards={over} look={look} onShare={setSharing} onClose={close}>
        {(prev || next) && <div className="hs-acts hs-step">{prev ? <button type="button" className="hs-btn" onClick={prev.go}>‹ {when(prev.s, d.night)}</button> : <span />}{next && <button type="button" className="hs-btn" onClick={next.go}>{when(next.s, d.night)} ›</button>}</div>}
        {q.get('player') && <div className="hs-acts"><Link className="hs-btn" to={playerHref(q.get('player'), { fmt: 'TEST' })}>{q.get('player')}’s Tests</Link></div>}
      </FitSheet>}
      {sharing && <ShareSheet card={sharing} name={`${title}, ${d.venue.split(',')[0]}, ${day(d.date)}`} look={look} kind="test_card" link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

const Missing = ({ gone }) => {
  const [look] = useLook();
  return <div className="hs" data-look={look}><div className="hs-page"><p className="hs-msg">{gone ? 'We don’t have this match yet.' : 'This scorecard couldn’t load just now. Try again shortly.'}</p><Link className="hs-btn" to="/scorecards">All scorecards</Link></div></div>;
};

/** A match's page: a Test's here, a T20's or an ODI's in OneDayPage. */
const MatchPage = () => {
  const { matchId } = useParams(); const { status, data } = usePageData(`/matches/${encodeURIComponent(matchId)}/page`, '');
  if (status === 'loading' || status === 'building') return <div style={{ minHeight: '70vh' }} aria-busy="true" />;
  if (status !== 'ready') return <Missing gone={status === 'empty'} />;
  return data.kind === 'test' ? <TestPage key={matchId} d={data} /> : <React.Suspense fallback={<div style={{ minHeight: '70vh' }} />}><OneDayPage key={matchId} d={data} /></React.Suspense>;
};

export default MatchPage;
