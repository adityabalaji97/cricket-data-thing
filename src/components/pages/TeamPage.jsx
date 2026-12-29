import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { rememberEntity } from '../../utils/recentEntities';
import Card, { LookSwitch } from '../look/Card';
import FitSheet from '../look/FitSheet';
import ShareSheet from '../look/ShareSheet';
import SlotSheet from '../look/SlotSheet';
import Stack from '../look/Stack';
import When from '../look/When';
import { squadCards, teamCards } from '../look/teamCards';
import { useLook } from '../look/useLook';
import '../look/look.css';
import ShareButton from '../ui/ShareButton';
import TeamList from './TeamList';
import { FORMAT_WORDS, WITH_TESTS, readWindow, usePageData, windowQuery, writeSearch } from '../pageKit/pageKit';

// The team page (/team?team=…&format=…), in the new look: where the side stands among its competition's, its last eight, who is in
// the game when, who does well and where it wins (GET /team-page), the last XI against who else fits (GET /intl-xi, the top T20I sides)
// and the IPL squad (GET /team-squad). No team picked: the list of sides.

const IPL_TEAMS = new Set(['Chennai Super Kings', 'Delhi Capitals', 'Gujarat Titans', 'Kolkata Knight Riders', 'Lucknow Super Giants',
  'Mumbai Indians', 'Punjab Kings', 'Royal Challengers Bengaluru', 'Rajasthan Royals', 'Sunrisers Hyderabad']);
// The sides with a last XI (services/intl_xi.py TEAMS): the top 10 T20I sides.
const PICK_XI = new Set(['India', 'Australia', 'England', 'South Africa', 'New Zealand', 'Pakistan', 'West Indies', 'Sri Lanka', 'Afghanistan', 'Bangladesh']);
// The sides with Tests in our data: only they get the Test choice.
const TEST_SIDES = new Set([...PICK_XI, 'Zimbabwe', 'Ireland']);
const OLD_IDS = { 'squad-board': 'squad', 'squad-cases': 'squad-value', fits: 'squad-template', 'where-they-win': 'against' }; // cards renamed since links to them were shared

export const TeamPicker = TeamList;

const TeamPage = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [look, flip] = useLook();
  const q = useMemo(() => new URLSearchParams(location.search), [location.search]);
  const team = q.get('team');
  const win = useMemo(() => readWindow(location.search, WITH_TESTS), [location.search]);
  const [sharing, setSharing] = useState(null);
  const stopSharing = useCallback(() => setSharing(null), []);

  const changeWindow = useCallback((patch) => {
    const next = { ...win, ...patch };
    if (patch.period && patch.period !== 'custom') { next.start = null; next.end = null; }
    navigate({ search: writeSearch({ team }, next), hash: '' }, { replace: true });
  }, [win, team, navigate]);
  const setQ = useCallback((patch) => {
    const p = new URLSearchParams(location.search);
    Object.entries(patch).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k)));
    navigate({ search: `?${p.toString()}` }, { replace: true });
  }, [location.search, navigate]);

  // The page names the side as the data does ("CSK" in a link opens Chennai Super Kings).
  const { status: loaded, data } = usePageData(team ? '/team-page' : null, `team=${encodeURIComponent(team || '')}&${windowQuery(win)}`);
  // On the render after a change of format the last one's data is still here: don't draw this format's cards from it.
  const status = loaded === 'ready' && data.format !== win.fmt ? 'loading' : loaded;
  const name = data?.team || team || '';
  useEffect(() => { if (name) document.title = `${name} · Hindsight`; }, [name]);
  useEffect(() => { if (data?.team) rememberEntity('team', data.team); }, [data?.team]);

  const t20 = win.fmt === 'T20';
  const last = usePageData(t20 && PICK_XI.has(name) ? '/intl-xi' : null, `team=${encodeURIComponent(name)}`).data;
  const xi = t20 && last?.team === name ? last : null; // the hook keeps the last side's data when it isn't asked for another
  const [squad, setSquad] = useState(null);
  useEffect(() => {
    setSquad(null);
    if (!t20 || !IPL_TEAMS.has(name)) return undefined;
    let cancelled = false;
    fetch(`${config.API_URL}/team-squad?team=${encodeURIComponent(name)}`).then((r) => (r.ok ? r.json() : null)).then((d) => { if (!cancelled) setSquad(d); }).catch(() => {});
    return () => { cancelled = true; };
  }, [name, t20]);

  const view = q.get('xi');
  const cards = useMemo(() => (status === 'ready' ? teamCards(data, { win, xi, view, onSlot: (n) => setQ({ slot: String(n), xi: 'last' }), onView: (i) => setQ({ xi: i ? 'last' : null, slot: null }) }) : []), [status, data, win, xi, view, setQ]);
  const own = useMemo(() => (status === 'ready' && squad ? squadCards(squad, { onGap: (gap) => setQ({ gap }) }) : { cards: [], gaps: [] }), [status, squad, setQ]);
  const fill = own.gaps.find((g) => g.key === q.get('gap')) || null;
  const closeGap = useCallback(() => setQ({ gap: null }), [setQ]);
  const slot = xi?.slots?.find((s) => s.n === Number(q.get('slot')) && s.contenders?.length) || null;
  const closeSlot = useCallback(() => setQ({ slot: null }), [setQ]);

  // A shared card link (#rating, #squad…) scrolls to its card once it is drawn; the squad comes after the rest.
  const ready = status === 'ready'; const hasSquad = own.cards.length > 0;
  useEffect(() => {
    const id = location.hash.slice(1);
    if (ready && id) document.getElementById(OLD_IDS[id] || id)?.scrollIntoView({ block: 'start' });
  }, [ready, hasSquad, location.hash]);

  if (!team) return <TeamPicker />;
  const hasTests = win.fmt === 'TEST' || TEST_SIDES.has(name);
  // A franchise plays only T20s; the choice stays while a link asks for anything else.
  const formats = win.fmt === 'T20' && (IPL_TEAMS.has(name) || data?.scope?.kind === 'league') ? ['T20'] : hasTests ? WITH_TESTS : ['T20', 'ODI'];
  const word = `${FORMAT_WORDS[win.fmt]}s`;
  const draw = (list) => <Stack>{list.map((c) => <Card key={`${name}-${win.fmt}-${c.id}`} card={c} onShare={setSharing} />)}</Stack>;

  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>{name}</h1>
          <div>
            <LookSwitch look={look} flip={flip} />
            <ShareButton variant="icon" kind="team" title={`${name} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />
          </div>
        </div>
        <When win={win} formats={formats} from={data?.window?.start_date} onChange={changeWindow} />

        {(status === 'loading' || status === 'building') && (
          <>
            {status === 'building' && <p className="hs-msg" style={{ paddingBottom: 0 }}>Building this page. It takes about half a minute the first time.</p>}
            <div className="hs-grid" aria-hidden="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>
          </>
        )}
        {status === 'empty' && (
          <div className="hs-msg">
            <p>No {word} for {name} in that time.</p>
            {win.period !== 'career' && <button type="button" className="hs-btn" onClick={() => changeWindow({ period: 'career' })}>All years</button>}
          </div>
        )}
        {status === 'error' && <p className="hs-msg">This page couldn’t load just now. Try again shortly.</p>}
        {ready && draw(cards)}
        {ready && hasSquad && <><h2 className="hs-part">IPL 2027 squad</h2>{draw(own.cards)}</>}

        <div className="hs-acts">
          {ready && IPL_TEAMS.has(name) && <Link className="hs-btn" to={`/team-builder?team=${encodeURIComponent(name)}`}>Lineup Lab</Link>}
          <Link className="hs-btn" to={`/query?batting_teams=${encodeURIComponent(name)}${{ TEST: '&fmt=mens-test', ODI: '&fmt=mens-odi' }[win.fmt] || ''}`}>Ask more about them</Link>
          <Link className="hs-btn" to="/team">All sides</Link>
        </div>
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet{t20 && <><br />Metrics: Himanish Ganjoo’s T20 Primer</>}</div>
      </div>
      {sharing && <ShareSheet card={sharing} name={`${name}, ${word}`} look={look} kind="team_card" link={window.location.href.split('#')[0]} onClose={stopSharing} />}
      {fill && !sharing && <FitSheet key={fill.key} card={fill} look={look} onShare={setSharing} onClose={closeGap} />}
      {slot && <SlotSheet key={slot.n} data={xi} slot={slot} look={look} onClose={closeSlot} />}
    </div>
  );
};

export default TeamPage;
