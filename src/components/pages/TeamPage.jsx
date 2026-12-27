import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Box } from '@mui/material';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { rememberEntity } from '../../utils/recentEntities';
import { colors, fonts } from '../../theme/hindsightDark';
import { getTeamAbbr } from '../../utils/teamAbbreviations';
import ProfileCard from '../playerProfile/cards/ProfileCard';
import ProfileFilters from '../playerProfile/cards/ProfileFilters';
import TeamSquad from './TeamSquad';
import XICard from './XICard';
import TeamList from './TeamList';
import {
  Eyebrow, PageFooter, PageHeader, PageSkeleton, SummaryRows, ValueList, ordinal, readWindow, signed, usePageData, windowChip,
  windowQuery, writeSearch, FORMAT_WORDS, WITH_TESTS,
} from '../pageKit/pageKit';
import { RankRows, RatingCard } from './teamCards';
import { TestTeamCards, testSummary } from './TestTeamCards';
import AuctionBanner from '../auction/AuctionBanner';

const IPL_TEAMS = new Set(['Chennai Super Kings', 'Delhi Capitals', 'Gujarat Titans', 'Kolkata Knight Riders', 'Lucknow Super Giants',
  'Mumbai Indians', 'Punjab Kings', 'Royal Challengers Bengaluru', 'Rajasthan Royals', 'Sunrisers Hyderabad']);
// The sides with Pick your XI (services/intl_xi.py TEAMS): the top 10 T20I sides.
const PICK_XI = ['India', 'Australia', 'England', 'South Africa', 'New Zealand', 'Pakistan', 'West Indies', 'Sri Lanka', 'Afghanistan', 'Bangladesh'];

// The sides with Tests in our data: only they get the Test tab.
const TEST_SIDES = new Set([...PICK_XI, 'Zimbabwe', 'Ireland']);

// The team page (TEAM_VENUE_PLAN.md T3): a summary ranked against the sides of its competition (its league, or the
// top 12 for an international side), the last 8, then seven cards: rating, by phase, who bats where, who bowls when,
// top players, where they win, against each side. One cached call (GET /team-page) for the page's window.
// Tests have cards of their own (TestTeamCards.jsx).

const PHASES = [['powerplay', 'Powerplay'], ['middle', 'Middle'], ['death', 'Death']];

const summaryRows = (p) => {
  const rows = [];
  if (p.rating) rows.push({ rank: `${ordinal(p.rating.rank)} of ${p.rating.of}`, what: `Rating · ${p.rating.now}`, lead: true });
  const items = [];
  PHASES.forEach(([k, n]) => {
    const ph = p.phases?.[k];
    if (!ph) return;
    items.push({ rank: ph.bat.rank, of: ph.bat.of,
      what: ph.bat.measure === 'strike_rate' ? `${n} batting · SR ${ph.bat.strike_rate}` : `${n} batting · ${signed(ph.bat.raa_per_100)} v par` });
    items.push({ rank: ph.bowl.rank, of: ph.bowl.of, what: `${n} bowling · ${ph.bowl.economy.toFixed(2)}` });
  });
  if (items.length) {
    const sorted = [...items].sort((a, b) => a.rank / a.of - b.rank / b.of);
    const best = sorted[0]; const worst = sorted[sorted.length - 1];
    rows.push({ rank: `${ordinal(best.rank)} of ${best.of}`, what: best.what });
    if (worst !== best) rows.push({ rank: `${ordinal(worst.rank)} of ${worst.of}`, what: worst.what });
  }
  rows.push({ rank: `${p.won}–${p.lost}`, what: `Won–lost · ${p.played} matches` });
  return rows;
};

const LastGames = ({ games }) => (
  <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75 }}>
    <Eyebrow>{`Last ${games.length}`}</Eyebrow>
    <Box sx={{ display: 'grid', gridTemplateColumns: `repeat(${Math.max(games.length, 1)}, minmax(0, 1fr))`, gap: 0.5 }}>
      {games.map((g) => {
        const tone = g.result === 'won' ? colors.accent : g.result === 'lost' ? colors.red : colors.textLo;
        const letter = { won: 'W', lost: 'L', drew: 'D' }[g.result] || '–';
        return (
          <Box key={`${g.date}-${g.opp}`} title={`${g.date}: v ${g.opp}, ${g.result || 'no result'} · scorecard`}
            {...(g.match_id ? { component: Link, to: `/scorecard/${g.match_id}` } : {})}
            sx={{ border: `1px solid ${g.result ? tone : colors.borderStrong}`, borderRadius: '8px', textAlign: 'center', py: 0.5, minWidth: 0,
              textDecoration: 'none', color: 'inherit', '&:hover, &:focus-visible': { bgcolor: colors.surface2, outline: 'none' } }}>
            <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 16, color: tone }}>{letter}</Box>
            <Box sx={{ fontFamily: fonts.mono, fontSize: 11, color: colors.textLo, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{g.opp_short}</Box>
          </Box>
        );
      })}
    </Box>
  </Box>
);

const PhaseCard = ({ team, phases }) => {
  const rows = [];
  PHASES.forEach(([k, n]) => {
    const ph = phases[k];
    if (!ph) return;
    rows.push({ key: `${k}-bat`, label: `${n} batting`,
      value: ph.bat.measure === 'strike_rate' ? `${ph.bat.strike_rate}` : signed(ph.bat.raa_per_100, 1), ...ph.bat });
    rows.push({ key: `${k}-bowl`, label: `${n} bowling`, value: ph.bowl.economy.toFixed(2), ...ph.bowl });
  });
  if (!rows.length) return null;
  return (
    <ProfileCard id="phases" title="By phase" player={team}
      note={rows[0]?.measure === 'strike_rate' ? 'Batting: strike rate · bowling: runs an over' : 'Batting: runs v par per 100 balls · bowling: runs an over'}>
      <RankRows rows={rows} />
    </ProfileCard>
  );
};

const TopCard = ({ team, top, win }) => {
  const par = (top?.bat || []).some((r) => r.raa != null);
  const bat = (top?.bat || []).slice(0, 3).map((r) => (par
    ? { name: r.name, player: r.name, win, detail: `${r.runs} runs · SR ${r.strike_rate}`, value: signed(r.raa), tone: r.raa > 0 ? 'pos' : r.raa < 0 ? 'neg' : null }
    : { name: r.name, player: r.name, win, detail: `${r.balls} balls · SR ${r.strike_rate}`, value: `${r.runs}` }));
  const bowl = (top?.bowl || []).slice(0, 3).map((r) => ({
    name: r.name, player: r.name, win, detail: `${r.wickets} wkts · ${r.dot_percentage}% dots`, value: r.economy.toFixed(2),
  }));
  if (!bat.length && !bowl.length) return null;
  return (
    <ProfileCard id="top" title="Top players" player={team} note={`${top.min_balls.bat}+ balls faced, ${top.min_balls.bowl}+ bowled`}>
      {bat.length > 0 && <><Eyebrow>{par ? 'Batting · runs above par' : 'Batting · runs'}</Eyebrow><ValueList rows={bat} label="Batters" /></>}
      {bowl.length > 0 && <Box sx={{ mt: 1 }}><Eyebrow>Bowling · runs an over</Eyebrow><ValueList rows={bowl} label="Bowlers" /></Box>}
    </ProfileCard>
  );
};

const Bar = ({ label, won, of }) => {
  const pct = of ? (100 * won) / of : 0;
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: '120px minmax(0, 1fr) 44px', columnGap: 1, alignItems: 'center', my: 0.75 }}>
      <Box sx={{ fontSize: 13.5, lineHeight: 1.2, whiteSpace: 'nowrap' }}>{label}
        <Box component="small" sx={{ display: 'block', color: colors.textLo, fontSize: 11 }}>{`won ${won} of ${of}`}</Box>
      </Box>
      <Box sx={{ height: 12, bgcolor: 'rgba(255,255,255,.05)', borderRadius: '4px', overflow: 'hidden' }}>
        <Box sx={{ width: `${pct}%`, height: '100%', bgcolor: colors.accent, borderRadius: '4px' }} />
      </Box>
      <Box sx={{ fontFamily: fonts.mono, fontSize: 13, textAlign: 'right' }}>{`${Math.round(pct)}%`}</Box>
    </Box>
  );
};

const WhereCard = ({ team, res }) => (
  <ProfileCard id="where-they-win" title="Where they win" player={team}>
    <Bar label="Batting first" won={res.batting_first.won} of={res.batting_first.of} />
    <Bar label="Chasing" won={res.chasing.won} of={res.chasing.of} />
  </ProfileCard>
);

const AgainstCard = ({ team, against }) => {
  const rows = (against || []).slice(0, 7);
  if (!rows.length) return null;
  const most = Math.max(...rows.map((r) => r.won + r.lost));
  return (
    <ProfileCard id="against" title="Against each side" player={team} note="Most-played opponents · won–lost">
      {rows.map((r) => (
        <Box key={r.team} sx={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 96px 40px', columnGap: 1, alignItems: 'center', py: 0.6,
          borderBottom: `1px solid ${colors.border}`, whiteSpace: 'nowrap' }}>
          <Box sx={{ fontWeight: 600, fontSize: 14, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.team.length > 22 ? (getTeamAbbr(r.team) || r.team) : r.team}</Box>
          <Box sx={{ display: 'flex', gap: '2px' }}>
            <Box sx={{ height: 10, width: `${(96 * r.won) / most}px`, bgcolor: colors.accent, borderRadius: '3px' }} />
            <Box sx={{ height: 10, width: `${(96 * r.lost) / most}px`, bgcolor: colors.red, borderRadius: '3px' }} />
          </Box>
          <Box sx={{ fontFamily: fonts.mono, fontSize: 13, textAlign: 'right' }}>{`${r.won}–${r.lost}`}</Box>
        </Box>
      ))}
    </ProfileCard>
  );
};

// No team picked: the list of sides (TeamList.jsx). The old empty dropdown is its "Search any team" box.
export const TeamPicker = TeamList;

const TeamPage = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const team = new URLSearchParams(location.search).get('team');
  const win = useMemo(() => readWindow(location.search, WITH_TESTS), [location.search]);
  const isTest = win.fmt === 'TEST';
  const [filtersOpen, setFiltersOpen] = useState(false);

  const changeWindow = useCallback((patch) => {
    const next = { ...win, ...patch };
    if (patch.period && patch.period !== 'custom') { next.start = null; next.end = null; }
    navigate({ search: writeSearch({ team }, next), hash: '' }, { replace: true });
  }, [win, team, navigate]);

  useEffect(() => { if (team) document.title = `${team} · Hindsight`; }, [team]);
  // The page names the side as the data does ("CSK" in a link opens Chennai Super Kings).
  const { status: loaded, data } = usePageData(team ? '/team-page' : null, `team=${encodeURIComponent(team || '')}&${windowQuery(win)}`);
  // On the render after a tab change the last format's data is still here: don't draw this format's cards from it.
  const status = loaded === 'ready' && data.format !== win.fmt ? 'loading' : loaded;
  useEffect(() => { if (data?.team) rememberEntity('team', data.team); }, [data?.team]);

  useEffect(() => {
    if (status !== 'ready' || !location.hash) return;
    const el = document.getElementById(location.hash.slice(1));
    if (el) el.scrollIntoView({ block: 'start' });
  }, [status, location.hash]);

  if (!team) return <TeamPicker />;
  const meta = data?.scope ? (isTest ? 'Test cricket' : data.scope.kind === 'international' ? `${data.scope.competition} v the ${data.scope.label}` : data.scope.competition) : null;
  const chip = data ? windowChip(data.window, `${data.played} ${isTest ? 'Tests' : 'matches'}`) : null;
  const hasTests = isTest || TEST_SIDES.has(data?.team || team);
  const qb = `/query?batting_teams=${encodeURIComponent(data?.team || team)}${isTest ? '&fmt=mens-test' : ''}`;

  return (
    <Box sx={{ maxWidth: 560, mx: 'auto', pb: 3, color: colors.textHi }}>
      <Box sx={{ px: 2, pt: 1.5, display: 'flex', flexDirection: 'column', gap: 1.5 }}>
        <PageHeader name={data?.team || team} meta={meta} win={win} onWindow={changeWindow} onFilters={() => setFiltersOpen(true)} chip={chip}
          formats={hasTests ? WITH_TESTS : undefined} shareKind="team" shareTitle={`${team} on Hindsight`} />
        {IPL_TEAMS.has(data?.team || team) && <AuctionBanner />}
        {status === 'ready' && (
          <>
            <Eyebrow>{`Ranked among ${data.scope.label}`}</Eyebrow>
            <SummaryRows rows={isTest ? testSummary(data) : summaryRows(data)} label="How the side stands" />
            {data.results?.last?.length > 0 && <LastGames games={data.results.last} />}
          </>
        )}
      </Box>
      <Box sx={{ px: 2, pt: 1.75, display: 'flex', flexDirection: 'column', gap: 1.75 }}>
        {(status === 'loading' || status === 'building') && (
          <PageSkeleton note={status === 'building' ? 'Building this side’s page. It takes about half a minute the first time.' : null} />
        )}
        {status === 'empty' && (
          <Box sx={{ color: colors.textLo, fontSize: 14 }}>
            No {FORMAT_WORDS[win.fmt]} matches for {team} in this window.{win.period === 'recent' && <> Try <Box component="button" type="button" onClick={() => changeWindow({ period: 'career' })} sx={{ all: 'unset', cursor: 'pointer', color: colors.accent }}>Career</Box>.</>}
          </Box>
        )}
        {status === 'error' && <Box sx={{ color: colors.textLo, fontSize: 14 }}>This page couldn't load just now. Try again shortly.</Box>}
        {status === 'ready' && isTest && <TestTeamCards team={data.team} data={data} win={win} />}
        {status === 'ready' && !isTest && (
          <>
            {data.rating && <RatingCard team={team} rating={data.rating} />}
            {data.phases && <PhaseCard team={team} phases={data.phases} />}
            <XICard team={data.team || team} win={win} order={data.batting_order} bowlGrid={data.bowling_overs} batGrid={data.batting_overs}
              intl={PICK_XI.includes(data.team || team)} ipl={data.scope?.kind !== 'international' && /IPL|Indian Premier/.test(data.scope?.competition || '')} />
            <TopCard team={team} top={data.top} win={win} />
            {data.results && <WhereCard team={team} res={data.results} />}
            <AgainstCard team={team} against={data.results?.against} />
            <TeamSquad team={data.team || team} />
          </>
        )}
        <PageFooter queryLink={qb} primer={!isTest} />
      </Box>
      <ProfileFilters open={filtersOpen} onClose={() => setFiltersOpen(false)} value={{ ...win, scope: 'strong' }}
        onApply={({ fmt, period, start, end }) => changeWindow({ fmt, period, start, end })} showScope={false} tests={hasTests} />
    </Box>
  );
};

export default TeamPage;
