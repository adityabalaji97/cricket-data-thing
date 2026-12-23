import React, { useCallback, useEffect, useState } from 'react';
import { Box, Button } from '@mui/material';
import { Link, useParams } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { useAccount } from '../../utils/account';
import { dayWords } from '../../utils/fantasyDays';
import { captainStory, lineWords, playerNote, sentenceNames } from '../../utils/fantasyScores';
import { signed1, standing } from '../../utils/fantasyTable';
import { FantasyPage, Heading, LeagueNav, SignIn, Text, fantasyApi, mainButton, quietButton } from './fantasyUi';

// Where a score came from (FANTASY_PLAN.md F8): the last match day as a story, the 11, then every day. Yours at
// /fantasy/scores; a friend's, once the game has started, at /fantasy/league/:id/team/:member.

const line = `1px solid ${colors.border}`;
const red = '#ef6a6e';
const COLUMNS = 'minmax(0,1fr) 70px 58px';
const DAYS = 10;
const whole = (n) => Math.round(n).toLocaleString('en-IN');

const Numbers = ({ impact, classic }) => (
  <>
    <Box component="span" sx={{ textAlign: 'right', fontFamily: fonts.display, fontWeight: 700, fontSize: 18, color: impact < 0 ? red : 'inherit' }}>{signed1(impact)}</Box>
    <Box component="span" sx={{ textAlign: 'right', fontSize: 15, color: colors.textMed }}>{whole(classic)}</Box>
  </>
);

const Day = ({ day, nameOf, open, onToggle }) => (
  <Box sx={{ borderTop: line }}>
    <Box component="button" type="button" aria-expanded={open} onClick={onToggle}
      sx={{ border: 0, p: 0, background: 'none', font: 'inherit', color: 'inherit', textAlign: 'left', cursor: 'pointer', width: '100%', display: 'grid', gridTemplateColumns: COLUMNS, columnGap: 1, alignItems: 'center', minHeight: 56, '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>
      <span style={{ minWidth: 0 }}>
        <Box component="span" sx={{ display: 'block', fontSize: 16, fontWeight: 600 }}>{new Date(`${day.day}T12:00:00Z`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'long', timeZone: 'UTC' })}</Box>
        <Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{day.captain ? `${nameOf(day.captain)} captain` : 'Nobody played'}{day.pending ? '. Some Impact still to come' : day.players.every((p) => p.complete) ? '' : '. Fielding still to come'}</Box>
      </span>
      <Numbers impact={day.impact} classic={day.classic} />
    </Box>
    {open && (
      <Box sx={{ pb: 1.5 }}>
        {day.players.map((p) => (
          <Box key={p.pid} sx={{ display: 'grid', gridTemplateColumns: COLUMNS, columnGap: 1, alignItems: 'center', minHeight: 44, py: 0.5 }}>
            <Box sx={{ minWidth: 0 }}>
              <Box sx={{ fontSize: 15, color: p.pid === day.captain ? colors.accent : colors.textMed }}>{nameOf(p.pid)}{p.pid === day.captain ? ', doubled' : ''}</Box>
              <Box sx={{ fontSize: 13, color: colors.textLo }}>{p.matches.map((m) => lineWords(m.line)).join('; ')}</Box>
            </Box>
            <Numbers impact={p.impact * (p.pid === day.captain ? 2 : 1)} classic={p.classic * (p.pid === day.captain ? 2 : 1)} />
          </Box>
        ))}
        {day.empty > 0 && (
          <Box sx={{ display: 'grid', gridTemplateColumns: COLUMNS, columnGap: 1, alignItems: 'center', minHeight: 44 }}>
            <Box sx={{ fontSize: 15, color: colors.textMed }}>{day.empty === 1 ? 'A spot' : `${day.empty} spots`} nobody could fill this week</Box>
            <Numbers impact={-5 * day.empty} classic={0} />
          </Box>
        )}
      </Box>
    )}
  </Box>
);

const ScoresPage = () => {
  const { id, member } = useParams();
  const { status, open, user } = useAccount();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(null);
  const [shown, setShown] = useState(DAYS);
  const [opened, setOpened] = useState(null);
  const [leagues, setLeagues] = useState([]);
  const signedIn = Boolean(user);
  const path = member ? `/leagues/${encodeURIComponent(id)}/members/${encodeURIComponent(member)}` : '/scores';
  const load = useCallback(() => fantasyApi(path).then((d) => { setData(d); setOpened(d.days[0]?.day || null); }).catch(setFailed), [path]);
  useEffect(() => { if (signedIn) load(); }, [signedIn, load]);
  useEffect(() => { if (signedIn && !member) fantasyApi('/leagues').then((l) => setLeagues(l.leagues || [])).catch(() => {}); }, [signedIn, member]);
  useEffect(() => { document.title = `${data?.team_name || 'Your scores'} · Hindsight`; }, [data]);

  const back = member ? { to: `/fantasy/league/${id}`, label: 'Back to the league' } : { to: '/fantasy', label: 'Your leagues' };
  const Back = <Button component={Link} to={back.to} sx={{ ...quietButton, color: colors.accent, mt: 1 }}>{back.label}</Button>;
  if (status === 'ready' && !signedIn) return <FantasyPage title="Sign in to see the scores">{open && <SignIn next={member ? `/fantasy/league/${id}/team/${member}` : '/fantasy/scores'} />}</FantasyPage>;
  if (failed?.status === 404 && !member) return <FantasyPage nav="scores" title="Pick your 11 first"><Button component={Link} to="/fantasy/pick" sx={{ ...mainButton, mt: 2 }}>Pick your 11</Button></FantasyPage>;
  if (failed && failed.status) return <FantasyPage title="Not yet"><Text>{failed.message}</Text>{Back}</FantasyPage>;
  if (status === 'error' || failed) return <FantasyPage title="The scores didn’t load"><Text>Check your connection and reload the page.</Text></FantasyPage>;
  if (!data) return <FantasyPage title="Scores"><Text>Loading</Text></FantasyPage>;

  const mine = !member || data.you;
  const names = new Map(data.players.map((p) => [p.pid, p.name]));
  const nameOf = (pid) => names.get(pid) || 'He';
  const inWords = sentenceNames(data.players);
  const places = leagues.map(standing).filter(Boolean);
  const last = data.days[0];
  const title = last ? `${mine ? '' : `${data.team_name}: `}${signed1(last.impact)} ${dayWords(last.day)}` : mine ? 'Nothing scored yet' : data.players.length ? `${data.team_name} hasn’t scored yet` : `${data.team_name} has no 11 yet`;
  return (
    <FantasyPage nav={data.game === 'draft' ? <LeagueNav id={id} here="table" /> : member ? 'leagues' : 'scores'} title={title}>
      <Text>{last?.captain ? captainStory(last, (pid) => inWords.get(pid) || 'He') : last ? 'Nobody in the 11 played that day.' : mine ? 'Scores arrive the morning after your players’ matches.' : ''}</Text>
      {places.map((p) => <Text key={p}>{p}.</Text>)}
      {data.players.length > 0 && (
        <>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', mt: 2.5, pb: 1.5 }}>
            <Box><Box sx={{ fontSize: 14, color: colors.textLo }}>Impact so far</Box><Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 34, lineHeight: 1.05, color: data.impact < 0 ? red : colors.accent }}>{signed1(data.impact)}</Box></Box>
            <Box sx={{ textAlign: 'right' }}><Box sx={{ fontSize: 14, color: colors.textLo }}>Classic</Box><Box sx={{ fontWeight: 600, fontSize: 20 }}>{whole(data.classic)}</Box></Box>
          </Box>
          {data.players.map((p) => (
            <Box key={p.pid} sx={{ display: 'grid', gridTemplateColumns: COLUMNS, columnGap: 1, alignItems: 'center', minHeight: 54, py: 0.5, borderTop: line, color: p.out ? colors.textLo : 'inherit' }}>
              <Box sx={{ minWidth: 0 }}>
                <Box sx={{ fontSize: 16, fontWeight: 600, overflowWrap: 'anywhere' }}>{p.name}</Box>
                <Box sx={{ fontSize: 13, color: colors.textLo }}>{data.game === 'draft' && !p.matches ? 'Hasn’t counted yet' : playerNote(p)}</Box>
              </Box>
              <Numbers impact={p.impact} classic={p.classic} />
            </Box>
          ))}
          {data.empty > 0 && (
            <Box sx={{ display: 'grid', gridTemplateColumns: COLUMNS, columnGap: 1, alignItems: 'center', minHeight: 54, borderTop: line }}>
              <Box sx={{ fontSize: 16, fontWeight: 600 }}>{data.empty === 1 ? 'A spot' : `${data.empty} spots`} nobody could fill</Box>
              <Numbers impact={-5 * data.empty} classic={0} />
            </Box>
          )}
        </>
      )}
      {data.days.length > 0 && (
        <Box sx={{ mt: 4 }}>
          <Box sx={{ mb: 1 }}><Heading>Day by day</Heading></Box>
          {data.days.slice(0, shown).map((d) => <Day key={d.day} day={d} nameOf={nameOf} open={opened === d.day} onToggle={() => setOpened(opened === d.day ? null : d.day)} />)}
          {data.days.length > shown && <Button onClick={() => setShown(shown + 30)} sx={quietButton}>Show earlier days</Button>}
        </Box>
      )}
      <Text sx={{ fontSize: 14, color: colors.textLo }}>Impact, then Classic. A captain’s numbers include his double. Each day runs from midnight to midnight in India.</Text>
      {member && Back}
    </FantasyPage>
  );
};

export default ScoresPage;
