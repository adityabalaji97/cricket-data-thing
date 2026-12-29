import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, Link } from 'react-router-dom';
import config from '../../config';
import { fetchUpcomingMatches, localStart } from '../../data/iplSchedule';
import { ASK_KEYS, IPL_SIDES, apiQuery, bySquads, canSquads, matchupHref, readAsk } from '../../utils/matchupLinks';
import { TEAM_ABBREVIATIONS } from '../../utils/teamAbbreviations';
import { playerHref } from '../common/PlayerLink';
import Card, { Icon, LookSwitch } from '../look/Card';
import ShareSheet from '../look/ShareSheet';
import SideSheet from '../look/SideSheet';
import Stack from '../look/Stack';
import { BALL, batName, bowlName, comp, matchupCards } from '../look/matchupCards';
import { num } from '../look/kit';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { usePageData } from '../pageKit/pageKit';
import ShareButton from '../ui/ShareButton';

// Matchups (/matchups?bat=…&bowl=…): any batting side against any bowling side, from GET /matchup-page. The heading is the
// question and its underlined words are the controls; a row of a card opens the smaller matchup it is about. Every state has its own
// address (utils/matchupLinks.js), so the back button goes back a step. No sides: the opening page.

const FORMATS = { T20: 'T20s', ODI: 'ODIs', TEST: 'Tests' };
const LEAGUES = ['IPL', 'T20I', 'BBL', 'PSL', 'CPL', 'SA20', 'T20 Blast', 'ILT20', 'MLC'];
const NATIONS = new Set(['India', 'Australia', 'England', 'Pakistan', 'South Africa', 'New Zealand', 'West Indies', 'Sri Lanka', 'Bangladesh', 'Afghanistan', 'Ireland', 'Zimbabwe', 'Scotland', 'Netherlands', 'Namibia', 'Nepal', 'Oman', 'Canada', 'Kenya', 'Uganda', 'Singapore', 'Hong Kong', 'Papua New Guinea', 'United Arab Emirates', 'United States of America']);
/** A side in a heading: a country by its name, an IPL side by its letters, any other franchise by its letters only when its name is long. */
const short = (team) => (!team || NATIONS.has(team) || (!IPL_SIDES.includes(team) && team.length < 19) ? team : TEAM_ABBREVIATIONS[team] || team);
const named = (a) => ({ ...a, bat_short: short(a.bat_team), bowl_short: short(a.bowl_team) });
const YEARS = ['2015', '2020', '2023', '2025'];

const EXAMPLES = [
  ['A batter and a kind of bowling', [['ODIs', { format: 'ODI', bat: 'Rohit Sharma', bowl_type: 'pace', length: 'SHORT' }, 'Rohit v short pace'], ['IPL', { bat: 'Virat Kohli', bowl_type: 'sla', league: 'IPL' }]]],
  ['A batter and a bowler, or a side', [['T20s', { bat: 'Virat Kohli', bowl: 'Jasprit Bumrah' }], ['Tests in New Zealand', { format: 'TEST', bat: 'Steven Smith', bat_team: 'Australia', bowl_team: 'New Zealand', country: 'New Zealand' }]]],
  ['Two sides, or a side and a kind of bowling', [['Today’s squads', { bat_team: 'Chennai Super Kings', bowl_team: 'Mumbai Indians' }], ['Tests in India', { format: 'TEST', bat_team: 'India', bowl_type: 'spin', country: 'India' }]]],
];

/** One word of the question, changed in place. options: [[value, words]] or [{group, options}]. */
const Word = ({ label, value, options, onChange }) => (
  <select className="hs-word" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
    {options.map((o) => (o.group ? <optgroup key={o.group} label={o.group}>{o.options.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</optgroup> : <option key={o[0]} value={o[0]}>{o[1]}</option>))}
  </select>
);

const Opening = () => {
  const [next, setNext] = useState([]);
  useEffect(() => {
    let gone = false;
    fetchUpcomingMatches(6).then((m) => { if (!gone) setNext(m.filter((x) => x.team1 && x.team2 && !/tbc|tba/i.test(x.team1 + x.team2)).slice(0, 3)); }).catch(() => {});
    return () => { gone = true; };
  }, []);
  const row = (ask, sub, title) => <Link key={sub + matchupHref(ask)} className="hs-row" to={matchupHref(ask)} onClick={() => window.scrollTo(0, 0)}><span>{title || `${batName(named(ask))} v ${bowlName(named(ask))}`}<small>{sub}</small></span></Link>;
  return (
    <div className="hs-rows">
      {next.length > 0 && <h3>Coming up</h3>}
      {next.map((m) => row({ format: ['ODI', 'TEST'].includes(m.format) ? m.format : 'T20', bat_team: m.team1, bowl_team: m.team2 }, `${m.isLive ? 'Now' : localStart(m).label || ''}, ${{ ODI: 'ODI', TEST: 'Test' }[m.format] || 'T20'}`))}
      {EXAMPLES.map(([h, list]) => <React.Fragment key={h}><h3>{h}</h3>{list.map(([sub, ask, title]) => row(ask, sub, title))}</React.Fragment>)}
    </div>
  );
};

const MatchupsPage = () => {
  const { search } = useLocation(); const navigate = useNavigate();
  const [look, flip] = useLook();
  const [sharing, setSharing] = useState(null); const [side, setSide] = useState(null); const [choices, setChoices] = useState(null);
  const ask = useMemo(() => readAsk(search), [search]);
  const asked = Boolean(ask.bat || ask.bat_team || ask.bowl || ask.bowl_team); // a hand or a kind of bowling needs somebody opposite
  const partly = !asked && Boolean(ask.bat_hand || ask.bowl_type);
  const { status, data } = usePageData(asked ? '/matchup-page' : null, asked ? apiQuery(ask) : '');
  const d = useMemo(() => named(data || ask), [data, ask]);
  const squads = bySquads(ask); const pair = Boolean(ask.bat && ask.bowl);

  const to = useCallback((patch, replace = false) => {
    const next = { ...ask, ...patch }; ASK_KEYS.forEach((k) => { if (!next[k]) delete next[k]; });
    setSide(null); navigate(matchupHref(next), { replace }); if (!replace) window.scrollTo(0, 0);
  }, [ask, navigate]);
  // A row of a card: a player or a kind of bowling in place of the side he is part of.
  const go = useCallback((p) => to({ ...(p.bat ? { bat: p.bat, bat_hand: null } : {}), ...(p.bowl ? { bowl: p.bowl, bowl_type: null } : {}), ...(p.bowl_type ? { bowl_type: p.bowl_type, bowl: null } : {}) }), [to]);
  const cards = useMemo(() => (status === 'ready' ? matchupCards({ ...d, squads }, go) : []), [status, d, squads, go]);
  const title = asked ? `${batName(d)} v ${bowlName(d)}` : 'Matchups';
  useEffect(() => { document.title = `${title} · Hindsight`; }, [title]);
  useEffect(() => { setChoices(null); }, [search]);
  // The narrower choices, once the page itself is drawn.
  useEffect(() => {
    if (status !== 'ready') return undefined;
    let gone = false;
    fetch(`${config.API_URL}/matchup-options?side=more&${apiQuery(ask)}`).then((r) => (r.ok ? r.json() : null)).then((x) => { if (!gone) setChoices(x); }).catch(() => {});
    return () => { gone = true; };
  }, [status, ask]);

  const balls = (n) => ` (${num(n)})`;
  const leagues = [...new Set([...(ask.league ? [ask.league] : []), ...(choices?.leagues || []).map((x) => x[0]).slice(0, 12), ...(choices ? [] : LEAGUES)])];
  const others = [ask.bat_team, ask.bowl_team].some((t) => t && !NATIONS.has(t)) && ask.format === 'T20' ? [] : [['ODI', 'ODIs'], ['TEST', 'Tests']]; // a franchise plays only T20s
  const formats = [['T20', 'T20s'], ...(squads ? [] : leagues.map((l) => [`T20|${l}`, comp(l)])), ...others];
  const since = ask.since || (pair ? 'all' : '2015'); const all = ask.format !== 'T20' || pair;
  const years = [...(all ? [['all', 'in all years']] : []), ...[...new Set([...YEARS, ...(since === 'all' ? [] : [since])])].sort().map((y) => [y, `since ${y}`])];
  const narrow = [{ group: 'Kind of ball', options: (choices?.lengths || []).filter(([k]) => BALL[k]).map(([k, n]) => [`length|${k}`, cap(BALL[k]) + balls(n)]) }, { group: 'Played in', options: (choices?.countries || []).map(([k, n]) => [`country|${k}`, k + balls(n)]) }]
    .filter((g) => g.options.length > 1 && !(g.group === 'Kind of ball' ? ask.length : ask.country));
  // The way back out: the widest first.
  const batIn = ask.bat || ask.bat_hand; const bowlIn = ask.bowl || ask.bowl_type; const wide = { bat: null, bat_hand: null }; const open = { bowl: null, bowl_type: null };
  const ups = [batIn && bowlIn && ask.bat_team && ask.bowl_team && { ...wide, ...open }, bowlIn && (ask.bat || ask.bat_team) && open, batIn && !bowlIn && ask.bat_team && ask.bowl_team && wide].filter(Boolean);
  const words = [ask.length ? BALL[ask.length] : '', ask.format === 'T20' && (ask.league || squads) ? comp(ask.league || 'IPL').replace(/^the /, '') : FORMATS[ask.format], ask.country ? `in ${ask.country}` : '', squads ? 'today’s squads, for any side' : ''].filter(Boolean).join(', ');

  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1 className="hs-q">
            <button type="button" aria-label={`Batting: ${batName(d)}. Change`} onClick={() => setSide('bat')}>{asked || partly ? cap(batName(d)) : 'Any batter'}</button> v <button type="button" aria-label={`Bowling: ${bowlName(d)}. Change`} onClick={() => setSide('bowl')}>{asked || partly ? bowlName(d) : 'any bowler'}</button>
          </h1>
          <div>
            {ask.bat_team && ask.bowl_team && <button type="button" className="hs-icon" aria-label={`Swap: ${d.bowl_short} bat, ${d.bat_short} bowl`} onClick={() => to({ bat_team: ask.bowl_team, bowl_team: ask.bat_team, bat: ask.bowl || null, bowl: ask.bat || null, bat_hand: null, bowl_type: null })}><Icon d="M7 4v15m0 0l-4-4m4 4l4-4M17 20V5m0 0l-4 4m4-4l4 4" /></button>}
            <LookSwitch look={look} flip={flip} />
            {asked && <ShareButton variant="icon" kind="matchup" title={`${title} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />}
          </div>
        </div>
        {asked && (
          <div className="hs-ask">
            {ask.length ? <Word label="Kind of ball" value={ask.length} options={[['', 'every ball'], ...Object.entries(BALL)]} onChange={(v) => to({ length: v })} /> : 'every ball'}{' in '}
            <Word label="Format" value={ask.format === 'T20' && (ask.league || (canSquads(ask) && !squads)) ? `T20|${ask.league || 'IPL'}` : ask.format} options={squads ? [['T20', 'the IPL']] : formats} onChange={(v) => { const [f, l] = v.split('|'); to({ format: f, league: l || null, since: ask.since === 'all' && f === 'T20' && !pair ? null : ask.since }); }} />{' '}
            {ask.country && <><Word label="Where" value={ask.country} options={[['', 'anywhere'], [ask.country, `in ${ask.country}`], ...(choices?.countries || []).filter(([k]) => k !== ask.country).map(([k]) => [k, `in ${k}`])]} onChange={(v) => to({ country: v })} />{' '}</>}
            <Word label="Years" value={since} options={years} onChange={(v) => to({ since: v === (pair ? 'all' : '2015') ? null : v })} />
            {canSquads(ask) && !pair && <>{' '}<Word label="Whose balls" value={squads ? '' : '0'} options={[['', 'between today’s squads, for any side'], ['0', `in ${d.bat_short} v ${d.bowl_short} games`]]} onChange={(v) => to({ squads: v })} /></>}
            {narrow.length > 0 && <>{' '}<Word label="Narrow it" value="" options={[['', '+ narrow it'], ...narrow]} onChange={(v) => { const [k, x] = v.split('|'); if (x) to({ [k]: x }); }} /></>}
          </div>
        )}
        {asked && ups.length > 0 && <div className="hs-up">{ups.map((u) => { const w = named({ ...ask, ...u }); return <button key={matchupHref(w)} type="button" onClick={() => to(u)}>‹ {cap(batName(w))} v {bowlName(w).replace(/^everyone$/, 'all bowling')}</button>; })}</div>}

        {!asked && !partly && <Opening />}
        {partly && <p className="hs-msg">Now pick {ask.bat_hand ? 'who bowls' : 'who bats'}: touch the other underlined name.</p>}
        {asked && (status === 'loading' || status === 'building') && <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>}
        {asked && status === 'empty' && (
          <div className="hs-msg">
            <p>They haven’t met in this.</p>
            <div className="hs-acts">
              {(ask.length || ask.country || ask.since || ask.league) && <button type="button" className="hs-btn" onClick={() => to({ length: null, country: null, since: null, league: null })}>Every {FORMATS[ask.format].replace(/s$/, '')} ball</button>}
              {Object.keys(FORMATS).filter((f) => f !== ask.format).map((f) => <button key={f} type="button" className="hs-btn" onClick={() => to({ format: f, league: null, length: null, country: null, since: null })}>{FORMATS[f]}</button>)}
            </div>
          </div>
        )}
        {asked && status === 'error' && <p className="hs-msg">This couldn’t load just now. Try again shortly.</p>}
        {status === 'ready' && asked && <Stack>{cards.map((c) => <Card key={`${search}${c.id}`} card={c} onShare={setSharing} />)}</Stack>}

        <div className="hs-acts">
          {status === 'ready' && asked && <Link className="hs-btn" to={queryHref(ask, squads)}>Ask more about them</Link>}
          {[ask.bat, ask.bowl].filter(Boolean).map((n) => <Link key={n} className="hs-btn" to={playerHref(n, { fmt: ask.format })}>{n}</Link>)}
          <Link className="hs-btn" to="/compare">Compare two players</Link>
        </div>
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet{ask.format === 'T20' && <><br />Metrics: Himanish Ganjoo’s T20 Primer</>}</div>
      </div>
      {side && <SideSheet side={side} ask={ask} look={look} short={short} onPick={(p) => to(p)} onClose={() => setSide(null)} />}
      {sharing && <ShareSheet card={sharing.pic ? { ...sharing, svg: sharing.pic } : sharing} name={`${cap(batName(d))} v ${bowlName(d)}: ${words}`} look={look} kind="matchup_card" link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

const cap = (s) => s[0].toUpperCase() + s.slice(1);
const STYLE = { rap: ['RF', 'RFM', 'RMF', 'RM'], lap: ['LF', 'LFM', 'LMF', 'LM'], off: ['OB'], leg: ['LB', 'LBG'], sla: ['SLA'], lws: ['LWS'] };
/** The same balls in the query builder (squads can't be asked for there: their games are). */
export const queryHref = (a, squads) => {
  const q = new URLSearchParams(); const put = (k, v) => { if (v) q.append(k, v); };
  put('batters', a.bat); if (!a.bat) put('batting_teams', a.bat_team); put('bat_hand', a.bat_hand); put('bowlers', a.bowl); if (!a.bowl) put('bowling_teams', a.bowl_team);
  if (a.bowl_type) (STYLE[a.bowl_type] || []).forEach((s) => put('bowl_style', s)); if (['pace', 'spin'].includes(a.bowl_type)) put('bowl_kind', `${a.bowl_type} bowler`);
  put('length', a.length); put('leagues', a.format === 'T20' ? a.league || (squads ? 'IPL' : null) : null); if (a.country) put('dimension_filters', `country:eq:${a.country}`);
  if (a.since && a.since !== 'all') put('start_date', `${a.since}-01-01`); if (a.format !== 'T20') put('fmt', { ODI: 'mens-odi', TEST: 'mens-test' }[a.format]);
  (a.bat && a.bowl ? ['line', 'length'] : a.bat ? ['bowler'] : ['batter']).forEach((g) => put('group_by', g));
  return `/query?${q.toString()}`;
};

export default MatchupsPage;
