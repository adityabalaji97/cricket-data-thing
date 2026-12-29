import React, { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import Card, { Icon, LookSwitch } from '../look/Card';
import ShareSheet from '../look/ShareSheet';
import Stack from '../look/Stack';
import WhoSheet from '../look/WhoSheet';
import { COMPS, teamTableCards } from '../look/teamTableCards';
import { teamHref } from '../look/teamHref';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { usePageData } from '../pageKit/pageKit';
import ShareButton from '../ui/ShareButton';

// /team with no side picked: the sides of one competition, best first (GET /team-table), each a way into its page; ?in= is the
// competition. Any other side is behind the search.

const MAIN = ['IPL', 'T20I', 'ODI', 'TEST'];
/** The competition an address asks for; links from before this page said ?scope=t20i or ?league=…. */
export const compOf = (search) => {
  const p = new URLSearchParams(search); const asked = p.get('in'); if (COMPS.some((c) => c[0] === asked)) return asked;
  const scope = (p.get('scope') || '').toLowerCase(); const league = (p.get('league') || '').toLowerCase();
  if (['t20i', 'intl', 'international'].includes(scope)) return 'T20I';
  return COMPS.find((c) => c[0].toLowerCase() === league)?.[0] || 'IPL';
};

const TeamList = () => {
  const { search } = useLocation(); const navigate = useNavigate(); const [look, flip] = useLook(); const [sharing, setSharing] = useState(null); const [finding, setFinding] = useState(false);
  const comp = compOf(search); const { status, data } = usePageData('/team-table', `in=${encodeURIComponent(comp)}`); const ready = status === 'ready' && data.in === comp;
  const cards = useMemo(() => (ready ? teamTableCards(data) : []), [ready, data]); const word = COMPS.find((c) => c[0] === comp)[1];
  const to = (v) => navigate({ search: `?in=${encodeURIComponent(v)}` }, { replace: true });
  useEffect(() => { document.title = 'Teams · Hindsight'; }, []);
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>Who’s best in {word}?</h1>
          <div>
            <button type="button" className="hs-icon" aria-label="Find any side" onClick={() => setFinding(true)}><Icon d="M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16.2 16.2L21 21" /></button>
            <LookSwitch look={look} flip={flip} />
            <ShareButton variant="icon" kind="teams" title={`The sides in ${word} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />
          </div>
        </div>
        <nav className="hs-comps" aria-label="Competition">
          {MAIN.map((v) => <button key={v} type="button" aria-pressed={v === comp} onClick={() => to(v)}>{COMPS.find((c) => c[0] === v)[1].replace(/^the /, '')}</button>)}
          <select aria-label="More leagues" className={MAIN.includes(comp) ? '' : 'on'} value={MAIN.includes(comp) ? '' : comp} onChange={(e) => to(e.target.value)}><option value="" disabled>More</option>{COMPS.filter((c) => !MAIN.includes(c[0])).map(([v, n]) => <option key={v} value={v}>{n.replace(/^the /, '')}</option>)}</select>
        </nav>
        {!ready && status !== 'error' && status !== 'empty' && <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>}
        {(status === 'error' || status === 'empty') && <p className="hs-msg">This couldn’t load just now. Try again shortly.</p>}
        {ready && <Stack>{cards.map((c) => <Card key={comp + c.id} card={c} onShare={setSharing} />)}</Stack>}
        <div className="hs-credit">Data: Cricsheet, Himanish Ganjoo &amp; TechRadar</div>
      </div>
      {finding && <WhoSheet title="Any side" kind="team" look={look} near={ready ? data.sides.map((s) => [s.name, `${s.now}`]) : []} nearTitle={`In ${word}`}
        onPick={(n) => { const here = ready && data.sides.find((s) => s.name === n); setFinding(false); navigate(here ? teamHref(here.team, data.format) : teamHref(n)); window.scrollTo(0, 0); }} onClose={() => setFinding(false)} />}
      {sharing && <ShareSheet card={sharing} name={`Teams in ${word}`} look={look} kind="team_table" link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

export default TeamList;
