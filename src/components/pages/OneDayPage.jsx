import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import Card, { LookSwitch } from '../look/Card';
import FitSheet from '../look/FitSheet';
import ShareSheet from '../look/ShareSheet';
import Stack from '../look/Stack';
import { PARTS, length, matchCards, overCard, overTitle, plain, playerCards, score, side } from '../look/matchCards';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { playerHref } from '../common/PlayerLink';
import ShareButton from '../ui/ShareButton';

// A T20 or an ODI (/scorecard/:id), in the new look, from GET /matches/{id}/page: how it went, who won it, then the scorecard. An over or
// a player opens over the page (?over=2-17, ?player=…), so each has a link of its own.

const day = (iso) => { const d = new Date(`${iso}T00:00:00`); return `${d.getDate()} ${d.toLocaleString('en', { month: 'short' })} ${d.getFullYear()}`; };

const OneDayPage = ({ d }) => {
  const { matchId } = useParams(); const { search } = useLocation(); const navigate = useNavigate(); const [role, setRole] = useState(null);
  const [look, flip] = useLook(); const [sharing, setSharing] = useState(null); const [at, setAt] = useState('went');
  const q = useMemo(() => new URLSearchParams(search), [search]);
  const open = useCallback((k, v) => navigate({ search: v ? `?${new URLSearchParams({ [k]: v })}` : '' }), [navigate]);
  const close = useCallback(() => open(), [open]);
  const cards = useMemo(() => matchCards(d, { onOver: (o) => open('over', `${o.inns}-${o.o}`), onPlayer: (n) => open('player', n), innings: Number(q.get('innings')) || null }), [d, open, q]);
  const parts = PARTS.filter(([p]) => cards.some((c) => c.part === p));
  const screen = q.get('screen'); // links from before this page: ?screen=batting&innings=2
  useEffect(() => { if (['batting', 'bowling'].includes(screen)) document.getElementById(screen)?.scrollIntoView({ block: 'start' }); }, [screen]);
  useEffect(() => {
    const see = () => { let now = 'went'; cards.forEach((c) => { const box = document.getElementById(c.id)?.getBoundingClientRect(); if (box && box.top < 190) now = c.part; }); setAt(now); };
    window.addEventListener('scroll', see, { passive: true }); return () => window.removeEventListener('scroll', see);
  }, [cards]);
  const jump = (p) => document.getElementById(cards.find((c) => c.part === p).id)?.scrollIntoView({ block: 'start', behavior: window.matchMedia?.('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
  const spot = q.get('over') ? d.overs.findIndex((o) => `${o.inns}-${o.o}` === q.get('over')) : -1; const over = d.overs[spot];
  const sheet = over ? [overCard(d, over)] : q.get('player') ? playerCards(d, q.get('player'), { role, onRole: setRole }) : null;
  const near = (o) => o && { words: overTitle(d, o), go: () => open('over', `${o.inns}-${o.o}`) }; const [prev, next] = over ? [near(d.overs[spot - 1]), near(d.overs[spot + 1])] : [];
  const title = plain(`${d.team1} v ${d.team2}`); const fmt = d.format; const slug = fmt === 'ODI' ? '&fmt=mens-odi' : '';
  useEffect(() => { document.title = `${title} · Hindsight`; }, [title]);
  const small = [d.note && `Won ${d.note}`, d.target_words, d.toss && `${plain(d.toss[0])} won the toss and ${/bat/.test(d.toss[1]) ? 'batted' : 'bowled'}`].filter(Boolean).join('. ');
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>{plain(d.result)}</h1>
          <div><LookSwitch look={look} flip={flip} /><ShareButton variant="icon" kind="scorecard" title={`${title} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} /></div>
        </div>
        <div className="hs-scores">{d.innings.map((i) => <Link key={i.n} className={side(d, i.team)} to={`/team?team=${encodeURIComponent(i.team)}${fmt === 'ODI' ? '&format=ODI' : ''}`}><span>{plain(i.team)}</span><b>{score(i)}</b><small>{length(d, i)}</small></Link>)}</div>
        <div className="hs-ask">{d.competition || fmt}, <Link to={`/venue?venue=${encodeURIComponent(d.venue)}${slug}`}>{d.venue.split(',')[0]}</Link>, <span style={{ whiteSpace: 'nowrap' }}>{day(d.date)}</span><small>{small}{small && '.'}{d.best ? ` Player of the match: ${d.best}.` : ''}</small></div>
        {d.broken && <p className="hs-msg">The ball data for this match is muddled, so only the result is shown.</p>}
        {parts.length > 1 && <nav className="hs-comps hs-jump" aria-label="On this page">{parts.map(([p, n]) => <button key={p} type="button" aria-pressed={at === p} onClick={() => jump(p)}>{n}</button>)}</nav>}
        <Stack>{cards.map((c) => <Card key={`${matchId}${c.id}`} card={c} onShare={setSharing} />)}</Stack>
        <div className="hs-rows hs-more">
          <Link className="hs-row" to={`/scorecards?team=${encodeURIComponent(d.team1)}&opponent=${encodeURIComponent(d.team2)}`}><span>{title}: every scorecard</span><small>›</small></Link>
          <Link className="hs-row" to="/scorecards"><span>All scorecards</span><small>›</small></Link>
        </div>
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet{d.line && <><br />Metrics: Himanish Ganjoo’s T20 Primer</>}</div>
      </div>
      {sheet?.length > 0 && !sharing && <FitSheet key={search} cards={sheet} look={look} onShare={setSharing} onClose={close}>
        {(prev || next) && <div className="hs-acts hs-step">{prev ? <button type="button" className="hs-btn" onClick={prev.go}>‹ {prev.words}</button> : <span />}{next && <button type="button" className="hs-btn" onClick={next.go}>{next.words} ›</button>}</div>}
        {q.get('player') && <div className="hs-acts"><Link className="hs-btn" to={playerHref(q.get('player'), { fmt })}>{q.get('player')}’s {fmt === 'ODI' ? 'ODIs' : 'T20s'}</Link></div>}
      </FitSheet>}
      {sharing && <ShareSheet card={sharing} name={`${title}, ${d.venue.split(',')[0]}, ${day(d.date)}`} look={look} kind="match_card" link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

export default OneDayPage;
