import React from 'react';
import { Box } from '@mui/material';
import { colors, fonts } from '../../theme/hindsightDark';
import ProfileCard from '../playerProfile/cards/ProfileCard';
import { Eyebrow, ValueList, ordinal } from '../pageKit/pageKit';
import { RankRows, RatingCard } from './teamCards';

// The Test team page's cards (services/test_team_page.py): rating, runs a wicket against pace and spin, home and away,
// who bats where, top players, and the record against each side.

const KINDS = [['pace', 'pace'], ['spin', 'spin']];
const place = (r) => `${ordinal(r.rank)} of ${r.of}`;
const wld = (r) => `${r.won}–${r.lost}–${r.drew}`;

/** rank | what, as the T20 page: the rating, the side's best and worst of four, the record. */
export const testSummary = (p) => {
  const rows = [];
  if (p.rating) rows.push({ rank: place(p.rating), what: `Rating · ${p.rating.now}`, lead: true });
  const items = KINDS.flatMap(([k, n]) => [
    p.wicket?.bat?.[k] && { ...p.wicket.bat[k], what: `Batting v ${n} · ${p.wicket.bat[k].value.toFixed(1)} runs a wicket` },
    p.wicket?.bowl?.[k] && { ...p.wicket.bowl[k], what: `${n === 'pace' ? 'Pace' : 'Spin'} bowling · ${p.wicket.bowl[k].value.toFixed(1)} runs a wicket` },
  ]).filter(Boolean).sort((a, b) => a.rank / a.of - b.rank / b.of);
  if (items.length) rows.push({ rank: place(items[0]), what: items[0].what });
  if (items.length > 1) rows.push({ rank: place(items[items.length - 1]), what: items[items.length - 1].what });
  rows.push({ rank: `${p.won}–${p.lost}–${p.drawn}`, what: `Won–lost–drew · ${p.played} Tests` });
  return rows;
};

const WicketCard = ({ team, wicket }) => {
  const row = (key, label, r) => r && { key, label, value: r.value.toFixed(1), rank: r.rank, of: r.of };
  const rows = [
    row('bat', 'Batting', wicket?.bat?.all), row('bat-pace', 'Batting v pace', wicket?.bat?.pace), row('bat-spin', 'Batting v spin', wicket?.bat?.spin),
    row('bowl', 'Bowling', wicket?.bowl?.all), row('bowl-pace', 'Pace bowling', wicket?.bowl?.pace), row('bowl-spin', 'Spin bowling', wicket?.bowl?.spin),
  ].filter(Boolean);
  if (!rows.length) return null;
  return (
    <ProfileCard id="runs-a-wicket" title="Runs a wicket" player={team} note="Batting: more is better · bowling: fewer is better">
      <RankRows rows={rows} />
    </ProfileCard>
  );
};

// Won, drawn, lost as one bar whose length is the number of Tests.
const ResultRow = ({ label, r, most }) => (
  <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 120px 64px', columnGap: 1, alignItems: 'center', py: 0.6,
    borderBottom: `1px solid ${colors.border}`, whiteSpace: 'nowrap' }}>
    <Box sx={{ fontWeight: 600, fontSize: 14, overflow: 'hidden', textOverflow: 'ellipsis' }}>{label}</Box>
    <Box sx={{ display: 'flex', gap: '2px' }} aria-hidden>
      {[['won', colors.accent], ['drew', colors.textLo], ['lost', colors.red]].map(([k, c]) => (
        r[k] > 0 && <Box key={k} sx={{ height: 10, width: `${(114 * r[k]) / most}px`, bgcolor: c, borderRadius: '3px' }} />
      ))}
    </Box>
    <Box sx={{ fontFamily: fonts.mono, fontSize: 13, textAlign: 'right' }}>{wld(r)}</Box>
  </Box>
);
const longest = (rows) => Math.max(1, ...rows.map((r) => r.of));

const WhereCard = ({ team, res }) => {
  const halves = [['Home', res.home], ['Away', res.away], ['Batting first', res.batting_first], ['Batting second', res.batting_second]].filter(([, r]) => r.of);
  const abroad = (res.abroad || []).slice(0, 7);
  return (
    <ProfileCard id="where-they-win" title="Where they win" player={team} note="Won–lost–drew">
      {halves.map(([label, r]) => <ResultRow key={label} label={label} r={r} most={longest(halves.map(([, x]) => x))} />)}
      {abroad.length > 0 && (
        <Box sx={{ mt: 1.25 }}>
          <Eyebrow>Away, by country</Eyebrow>
          {abroad.map((r) => <ResultRow key={r.name} label={r.name} r={r} most={longest(abroad)} />)}
        </Box>
      )}
    </ProfileCard>
  );
};

const AgainstCard = ({ team, against }) => {
  const rows = (against || []).slice(0, 8);
  if (!rows.length) return null;
  return (
    <ProfileCard id="against" title="Against each side" player={team} note="Most-played opponents · won–lost–drew">
      {rows.map((r) => <ResultRow key={r.name} label={r.name} r={r} most={longest(rows)} />)}
    </ProfileCard>
  );
};

const avg = (v) => (v == null ? '–' : v.toFixed(1));

const OrderCard = ({ team, order, win }) => {
  const rows = (order?.rows || []).map((r) => ({
    key: r.position, lead: `${r.position}`, name: r.batter, player: r.batter, win,
    detail: `${r.innings} innings there`, value: avg(r.average),
  }));
  if (!rows.length) return null;
  return (
    <ProfileCard id="order" title="Who bats where" player={team} note={`Each spot's most regular batter, last ${order.tests} Tests · average there`}>
      <ValueList rows={rows} label="Batting order" />
    </ProfileCard>
  );
};

const TopCard = ({ team, top, win }) => {
  const bat = (top?.bat || []).map((r) => ({ name: r.name, player: r.name, win, detail: `average ${avg(r.average)}`, value: r.runs.toLocaleString('en-US') }));
  const bowl = (top?.bowl || []).map((r) => ({ name: r.name, player: r.name, win, detail: `average ${avg(r.average)}`, value: `${r.wickets}` }));
  if (!bat.length && !bowl.length) return null;
  return (
    <ProfileCard id="top" title="Top players" player={team} note={`${top.min_balls.bat}+ balls faced, ${top.min_balls.bowl}+ bowled`}>
      {bat.length > 0 && <><Eyebrow>Batting · runs</Eyebrow><ValueList rows={bat} label="Batters" /></>}
      {bowl.length > 0 && <Box sx={{ mt: 1 }}><Eyebrow>Bowling · wickets</Eyebrow><ValueList rows={bowl} label="Bowlers" /></Box>}
    </ProfileCard>
  );
};

export const TestTeamCards = ({ team, data, win }) => (
  <>
    {data.rating && <RatingCard team={team} rating={data.rating} />}
    <WicketCard team={team} wicket={data.wicket} />
    <WhereCard team={team} res={data.results} />
    <OrderCard team={team} order={data.order} win={win} />
    <TopCard team={team} top={data.top} win={win} />
    <AgainstCard team={team} against={data.results.against} />
  </>
);
