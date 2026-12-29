import React, { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import Card, { Icon, LookSwitch } from '../look/Card';
import ShareSheet from '../look/ShareSheet';
import Stack from '../look/Stack';
import WhoSheet from '../look/WhoSheet';
import { fieldingCards } from '../look/fieldingCards';
import { COMPS } from '../look/teamTableCards';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { usePageData } from '../pageKit/pageKit';
import ShareButton from '../ui/ShareButton';

// /fielding: who catches most in one competition, and where (GET /fielding/boards, /fielding/player). ?in= is the competition,
// ?player= whose catches are drawn; links from before said ?format= and ?league=.

const MAIN = ['IPL', 'T20I', 'ODI', 'TEST'];
export const compOf = (search) => {
  const p = new URLSearchParams(search); const known = (v) => COMPS.find((c) => c[0].toLowerCase() === (v || '').toLowerCase())?.[0];
  return known(p.get('in')) || known(p.get('league')) || (['ODI', 'TEST'].includes(p.get('format')) ? p.get('format') : 'IPL');
};

const FieldingPage = () => {
  const { search } = useLocation(); const navigate = useNavigate(); const [look, flip] = useLook(); const [sharing, setSharing] = useState(null); const [finding, setFinding] = useState(false);
  const comp = compOf(search); const word = COMPS.find((c) => c[0] === comp)[1]; const fmt = ['ODI', 'TEST'].includes(comp) ? comp : 'T20';
  const { status, data } = usePageData('/fielding/boards', `in=${encodeURIComponent(comp)}`); const ready = status === 'ready' && data.in === comp;
  const chosen = new URLSearchParams(search).get('player'); const open = chosen || (ready ? data.catches[0]?.player : null);
  const one = usePageData(open ? '/fielding/player' : null, `name=${encodeURIComponent(open || '')}&format=${fmt}&in=${encodeURIComponent(comp)}`);
  const where = usePageData('/fielding/where', '');
  const set = (change) => { const p = new URLSearchParams(search); ['format', 'league'].forEach((k) => p.delete(k)); p.set('in', comp); Object.entries(change).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k))); navigate({ search: `?${p}` }, { replace: true }); };
  const pick = (player) => { set({ player }); setTimeout(() => document.getElementById('where')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 60); };
  const cards = useMemo(() => (ready ? fieldingCards(data, { word, open, onPick: pick, fielder: one.data, formats: where.data?.formats }) : []), [ready, data, open, one.data, where.data]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { document.title = 'Fielding · Hindsight'; }, []);
  const none = chosen && (one.status === 'empty' || (one.status === 'ready' && !one.data.map));
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>Who are the best catchers in {word}?</h1>
          <div>
            <button type="button" className="hs-icon" aria-label="Find any fielder" onClick={() => setFinding(true)}><Icon d="M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16.2 16.2L21 21" /></button>
            <LookSwitch look={look} flip={flip} />
            <ShareButton variant="icon" kind="fielding" title={`The best catchers in ${word} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />
          </div>
        </div>
        <nav className="hs-comps" aria-label="Competition">
          {MAIN.map((v) => <button key={v} type="button" aria-pressed={v === comp} onClick={() => set({ in: v, player: null })}>{COMPS.find((c) => c[0] === v)[1].replace(/^the /, '')}</button>)}
          <select aria-label="More leagues" className={MAIN.includes(comp) ? '' : 'on'} value={MAIN.includes(comp) ? '' : comp} onChange={(e) => set({ in: e.target.value, player: null })}><option value="" disabled>More</option>{COMPS.filter((c) => !MAIN.includes(c[0])).map(([v, n]) => <option key={v} value={v}>{n.replace(/^the /, '')}</option>)}</select>
        </nav>
        {none && <p className="hs-msg" style={{ padding: '12px 0 0' }}>Too few of {chosen}’s catches in {word} have a recorded spot to draw.</p>}
        {!ready && !['error', 'empty'].includes(status) && <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>}
        {['error', 'empty'].includes(status) && <p className="hs-msg">{status === 'empty' ? `No fielding for ${word} yet.` : 'This couldn’t load just now. Try again shortly.'}</p>}
        {ready && <Stack>{cards.map((c) => <Card key={comp + c.id} card={c} onShare={setSharing} />)}</Stack>}
        <div className="hs-credit">Data: Cricsheet, Himanish Ganjoo &amp; TechRadar</div>
      </div>
      {finding && <WhoSheet title="Any fielder" look={look} now={open} near={ready ? data.catches.slice(0, 8).map((r) => [r.player, `${r.catches}`]) : []} nearTitle={`Most in ${word}`} onPick={(n) => { setFinding(false); pick(n); }} onClose={() => setFinding(false)} />}
      {sharing && <ShareSheet card={sharing} name={`Fielding in ${word}`} look={look} kind="fielding" link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

export default FieldingPage;
