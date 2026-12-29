import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import Card, { LookSwitch } from '../look/Card';
import FitSheet from '../look/FitSheet';
import ShareSheet from '../look/ShareSheet';
import Stack from '../look/Stack';
import { playerCard, sessionCard, testMatchCards, when } from '../look/testMatchCards';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { usePageData } from '../pageKit/pageKit';
import ShareButton from '../ui/ShareButton';

// A Test (/scorecard/:id), in the new look, from GET /matches/{id}/test-page: the match as one line of lead, session by session, who made
// the difference, then the innings. A session or a player opens over the page (?session=5-3, ?player=…), so each has a link of its own.

const day = (iso) => { const d = new Date(`${iso}T00:00:00`); return `${d.getDate()} ${d.toLocaleString('en', { month: 'short' })} ${d.getFullYear()}`; };

const TestMatchPage = () => {
  const { matchId } = useParams(); const { search } = useLocation(); const navigate = useNavigate();
  const [look, flip] = useLook(); const [sharing, setSharing] = useState(null);
  const { status, data: d } = usePageData(`/matches/${encodeURIComponent(matchId)}/test-page`, '');
  const q = useMemo(() => new URLSearchParams(search), [search]);
  const open = useCallback((k, v) => { const n = new URLSearchParams(); if (v) n.set(k, v); navigate({ search: v ? `?${n}` : '' }); }, [navigate]);
  const close = useCallback(() => open(), [open]);
  const cards = useMemo(() => (status === 'ready' ? testMatchCards(d, { onSession: (s) => open('session', `${s.day}-${s.s}`), onPlayer: (n) => open('player', n) }) : []), [status, d, open]);
  const over = useMemo(() => {
    if (status !== 'ready') return null; const [x, y] = (q.get('session') || '').split('-').map(Number); const s = d.sessions.find((z) => z.day === x && z.s === y);
    return s ? sessionCard(d, s) : q.get('player') ? playerCard(d, q.get('player')) : null;
  }, [status, d, q]);
  const step = (by) => { const [x, y] = q.get('session').split('-').map(Number); const i = d.sessions.findIndex((z) => z.day === x && z.s === y) + by; const s = d.sessions[i]; return s ? { s, go: () => open('session', `${s.day}-${s.s}`) } : null; };
  const title = d ? `${d.team1} v ${d.team2}` : 'Test match';
  useEffect(() => { document.title = `${title} · Hindsight`; }, [title]);
  const [prev, next] = over && q.get('session') ? [step(-1), step(1)] : [null, null];
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>{d?.result || title}</h1>
          <div><LookSwitch look={look} flip={flip} /><ShareButton variant="icon" kind="scorecard" title={`${title} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} /></div>
        </div>
        {d && <div className="hs-ask"><Link to={`/team?team=${encodeURIComponent(d.team1)}&format=TEST`}>{d.team1}</Link> v <Link to={`/team?team=${encodeURIComponent(d.team2)}&format=TEST`}>{d.team2}</Link>, <Link to={`/venue?venue=${encodeURIComponent(d.venue)}&fmt=mens-test`}>{d.venue.split(',')[0]}</Link>, {day(d.date)}</div>}
        {(status === 'loading' || status === 'building') && <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>}
        {status === 'empty' && <p className="hs-msg">We don’t have this Test yet.</p>}
        {status === 'error' && <p className="hs-msg">This couldn’t load just now. Try again shortly.</p>}
        {status === 'ready' && <Stack>{cards.map((c) => <Card key={`${matchId}${c.id}`} card={c} onShare={setSharing} />)}</Stack>}
        {d && <div className="hs-acts"><Link className="hs-btn" to={`/matchups?format=TEST&bat_team=${encodeURIComponent(d.team1)}&bowl_team=${encodeURIComponent(d.team2)}`}>{d.team1} v {d.team2} matchups</Link><Link className="hs-btn" to="/scorecards">All scorecards</Link></div>}
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet</div>
      </div>
      {over && !sharing && <FitSheet key={search} card={over} look={look} onShare={setSharing} onClose={close}>
        {(prev || next) && <div className="hs-acts hs-step">{prev ? <button type="button" className="hs-btn" onClick={prev.go}>‹ {when(prev.s)}</button> : <span />}{next && <button type="button" className="hs-btn" onClick={next.go}>{when(next.s)} ›</button>}</div>}
        {over.href && <div className="hs-acts"><Link className="hs-btn" to={over.href}>{over.title}’s Tests</Link></div>}
      </FitSheet>}
      {sharing && <ShareSheet card={sharing} name={d ? `${title}, ${d.venue.split(',')[0]}, ${day(d.date)}` : title} look={look} kind="test_card" link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

export default TestMatchPage;
