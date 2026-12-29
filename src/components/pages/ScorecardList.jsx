import React, { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { Icon, LookSwitch } from '../look/Card';
import { ordinal } from '../look/kit';
import WhoSheet from '../look/WhoSheet';
import { chanceLine, comeback, percent, runBars } from '../look/matchRow';
import { useLook } from '../look/useLook';
import '../look/look.css';
import ShareButton from '../ui/ShareButton';

// /scorecards: every match, newest first (GET /recent-matches/browse), or the wins from the worst position. The address holds
// everything: ?competition= &team= &opponent= &year= &on=MM-DD (this day in every year) &sort=comebacks.

const PAGE = 24;
const MAIN = [['IPL', 'IPL'], ['T20I', 'T20Is'], ['ODI', 'ODIs'], ['Test', 'Tests']];
const WORDS = { '': '', all: '', IPL: 'in the IPL', T20I: 'in T20Is', ODI: 'in ODIs', Test: 'in Tests' };
const THE = ['BBL', 'PSL', 'SA20', 'CPL', 'T20 Blast', 'ILT20', 'BPL', 'LPL', 'SMAT'];
const SHORT = { India: 'IND', Australia: 'AUS', England: 'ENG', 'West Indies': 'WI', 'New Zealand': 'NZ', 'South Africa': 'SA', Pakistan: 'PAK', 'Sri Lanka': 'SL', Bangladesh: 'BAN', Afghanistan: 'AFG', Ireland: 'IRE', Zimbabwe: 'ZIM' };
const KEYS = ['competition', 'team', 'opponent', 'year', 'on', 'sort'];
const dayOf = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const today = () => { const d = new Date(); return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const monthDay = (md) => { const [m, d] = md.split('-').map(Number); return new Date(2000, m - 1, d).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }); };

/** The page's heading, from its filters. */
export const headingOf = (f) => {
  const where = f.competition in WORDS ? WORDS[f.competition] : `in ${THE.includes(f.competition) ? 'the ' : ''}${f.competition.replace("Men's Hundred", 'the Hundred')}`;
  const who = f.team ? `${f.team}${f.opponent ? ` v ${f.opponent}` : ''}` : '';
  const what = f.sort === 'comebacks' ? `${who ? `${who}: the b` : 'B'}iggest comebacks` : who || (f.on ? 'Matches' : 'Latest matches');
  return [what, where, f.on ? `on ${monthDay(f.on)}` : '', ].filter(Boolean).join(' ') + (f.year ? `, ${f.year}` : '');
};

export const Match = ({ m, showComp }) => {
  const s = m.innings_scores || []; const nameOf = (i) => (s[i]?.team === m.team1_full ? m.team1 : s[i]?.team === m.team2_full ? m.team2 : s[i]?.team || [m.team1, m.team2][i]);
  const short = (n) => (m.format === 'TEST' ? SHORT[n] || n : n); // two innings leave a name little room
  const score = (i) => (s[i] ? s[i].line || (s[i].wickets >= 10 ? `${s[i].runs}` : `${s[i].runs}/${s[i].wickets}`) : ''); const won = [0, 1].findIndex((i) => m.winner && nameOf(i) === m.winner);
  const c = m.chance;
  return (
    <Link className="hs-card hs-game" to={`/scorecard/${m.match_id}`}>
      <div className="hs-foot"><span>{showComp ? m.competition_display : m.venue}</span><span>{dayOf(m.date)}</span></div>
      <div className="hs-game-in">
        <div>{[0, 1].map((i) => <p key={i} className={won === i ? 'won' : ''}><span>{short(nameOf(i))}</span><b>{score(i)}</b></p>)}</div>
        <div className="hs-pic" dangerouslySetInnerHTML={{ __html: c ? chanceLine(c) : s.length ? runBars(s.slice(0, 2), won) : '' }} />
      </div>
      <div className="hs-game-say">
        <span className={comeback(c) ? 'own' : ''}>{(m.result_text || '').replace(/by 1 (run|wicket)s/, 'by 1 $1')}</span>
        {comeback(c) && <em>{`from ${percent(c.low)} in the ${ordinal(c.over)} over`}</em>}
        {m.top && <span className="who">{m.top.name} <b>{m.top.impact > 0 ? '+' : '−'}{Math.abs(m.top.impact).toFixed(0)}</b></span>}
      </div>
    </Link>
  );
};

const ScorecardList = () => {
  const { search } = useLocation(); const navigate = useNavigate(); const [look, flip] = useLook();
  const f = useMemo(() => { const p = new URLSearchParams(search); const o = Object.fromEntries(KEYS.map((k) => [k, p.get(k) || ''])); return o; }, [search]);
  const [leagues, setLeagues] = useState([]); const [list, setList] = useState(null); const [state, setState] = useState('loading'); const [finding, setFinding] = useState(null);
  const heading = headingOf(f); const winModel = !['ODI', 'Test'].includes(f.competition); const sort = winModel ? f.sort : '';
  useEffect(() => { document.title = 'Scorecards · Hindsight'; }, []);
  useEffect(() => {
    fetch(`${config.API_URL}/recent-matches/discover?competition=all&per_group=1&limit=1`).then((r) => r.json())
      .then((d) => setLeagues((d.filter_options?.competitions || []).map((c) => [c.key, c.label]).filter(([k]) => k !== 'all' && !MAIN.some((m) => m[0] === k)))).catch(() => {});
  }, []);
  const load = (offset) => {
    const p = new URLSearchParams({ competition: f.competition || (f.team ? 'all' : 'main'), limit: PAGE, offset });
    if (f.team) p.set('team', f.team); if (f.team && f.opponent) p.set('opponent', f.opponent); if (f.year) p.set('year', f.year); if (f.on) p.set('month_day', f.on); if (sort) p.set('sort', sort);
    setState('loading');
    return fetch(`${config.API_URL}/recent-matches/browse?${p}`).then((r) => (r.ok ? r.json() : Promise.reject(r.status)));
  };
  useEffect(() => {
    let gone = false; setList(null);
    load(0).then((d) => { if (!gone) { setList(d); setState('ready'); } }).catch(() => { if (!gone) setState('error'); });
    return () => { gone = true; };
  }, [f.competition, f.team, f.opponent, f.year, f.on, sort]); // eslint-disable-line react-hooks/exhaustive-deps
  const more = () => load(list.next_offset).then((d) => { setList((was) => ({ ...d, matches: [...was.matches, ...d.matches] })); setState('ready'); }).catch(() => setState('error'));
  const set = (change) => { const p = new URLSearchParams(search); Object.entries(change).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k))); navigate({ search: `?${p}` }, { replace: true }); };
  const years = Array.from({ length: new Date().getFullYear() - 1999 }, (_, i) => String(new Date().getFullYear() - i)); const main = MAIN.some((m) => m[0] === f.competition); const known = ['', 'all'].includes(f.competition) || leagues.some((l) => l[0] === f.competition);
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>{heading}</h1>
          <div>
            <button type="button" className="hs-icon" aria-label="Find a side" onClick={() => setFinding('team')}><Icon d="M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16.2 16.2L21 21" /></button>
            <LookSwitch look={look} flip={flip} />
            <ShareButton variant="icon" kind="scorecards" title={`${heading} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />
          </div>
        </div>
        <nav className="hs-comps" aria-label="Competition">
          {MAIN.map(([v, n]) => <button key={n} type="button" aria-pressed={v === f.competition} onClick={() => set({ competition: v })}>{n}</button>)}
          <select aria-label="All or another league" className={main ? '' : 'on'} value={main ? 'more' : f.competition} onChange={(e) => set({ competition: e.target.value })}>
            {main && <option value="more" disabled>More</option>}<option value="">Main</option><option value="all">All</option>{!main && !known && <option value={f.competition}>{f.competition}</option>}{leagues.map(([k, n]) => <option key={k} value={k}>{n}</option>)}
          </select>
        </nav>
        <div className="hs-acts hs-game-acts">
          <button type="button" className="hs-btn" aria-pressed={Boolean(f.team)} onClick={() => setFinding('team')}>{f.team || 'Any side'}</button>
          {f.team && <button type="button" className="hs-btn" aria-pressed={Boolean(f.opponent)} onClick={() => setFinding('opponent')}>v {f.opponent || 'anyone'}</button>}
          <select className={`hs-btn${f.year ? ' set' : ''}`} aria-label="Year" value={f.year} onChange={(e) => set({ year: e.target.value })}><option value="">Any year</option>{years.map((y) => <option key={y}>{y}</option>)}</select>
          <button type="button" className="hs-btn" aria-pressed={Boolean(f.on)} onClick={() => set({ on: f.on ? '' : today() })}>{f.on && f.on !== today() ? monthDay(f.on) : 'On this day'}</button>
          {winModel && <button type="button" className="hs-btn" aria-pressed={sort === 'comebacks'} onClick={() => set({ sort: sort ? '' : 'comebacks' })}>Comebacks</button>}
          {KEYS.filter((k) => k !== 'competition' && f[k]).length > 1 && <button type="button" className="hs-btn plain" onClick={() => set({ team: '', opponent: '', year: '', on: '', sort: '' })}>Clear</button>}
        </div>
        {list && list.matches.length > 0 && <p className="hs-keys hs-game-key">{list.matches.some((m) => m.chance) && <><span className="good">winner ahead</span><span className="bad">behind</span></>}<em>{sort ? 'T20s since 2015' : `${list.total.toLocaleString('en-US')} ${list.total === 1 ? 'match' : 'matches'}`}</em></p>}
        {!list && state === 'loading' && <div className="hs-grid" aria-busy="true">{[0, 1, 2, 3].map((i) => <div key={i} className="hs-wait" style={{ height: 150 }} />)}</div>}
        {list && <div className="hs-grid hs-games">{list.matches.map((m) => <Match key={m.match_id} m={m} showComp={['', 'all'].includes(f.competition)} />)}</div>}
        {state === 'error' && <p className="hs-msg">This couldn’t load just now. Try again shortly.</p>}
        {list && !list.matches.length && <p className="hs-msg">{sort ? 'No win from under 25% here.' : 'No matches here.'}</p>}
        {list?.has_more && <div className="hs-acts" style={{ justifyContent: 'center' }}><button type="button" className="hs-btn" disabled={state === 'loading'} onClick={more}>{state === 'loading' ? 'Loading…' : 'More'}</button></div>}
        <div className="hs-credit">Data: Cricsheet, Himanish Ganjoo &amp; TechRadar</div>
      </div>
      {finding && <WhoSheet title={finding === 'team' ? 'Whose matches?' : 'Against whom?'} kind="team" look={look} now={f[finding]} nearTitle={f[finding] ? 'Or' : ''} near={f[finding] ? [[finding === 'team' ? 'Any side' : 'Anyone']] : []}
        onPick={(n) => { setFinding(null); const none = ['Any side', 'Anyone'].includes(n); set(finding === 'team' ? { team: none ? '' : n, opponent: none ? '' : f.opponent } : { opponent: none ? '' : n }); }} onClose={() => setFinding(null)} />}
    </div>
  );
};

export default ScorecardList;
