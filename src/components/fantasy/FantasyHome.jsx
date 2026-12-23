import React, { useCallback, useEffect, useState } from 'react';
import { Box, Button } from '@mui/material';
import { Link, useNavigate } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { useAccount } from '../../utils/account';
import { beforeStart, todaysNews, until } from '../../utils/fantasyDays';
import { placeOf, signed1 } from '../../utils/fantasyTable';
import { FantasyPage, Field, Heading, Problem, SignIn, Tap, Text, fantasyApi, mainButton, quietButton } from './fantasyUi';

// The year game's front page (FANTASY_PLAN.md F6): the next thing to do, the leagues you're in, and starting one.

const StartLeague = ({ drafts, onCancel }) => {
  const [kind, setKind] = useState(''); // a tournament to draft for, or the year game
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [team, setTeam] = useState('');
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);
  const start = async (e) => {
    e.preventDefault();
    setBusy(true);
    setProblem('');
    try {
      const { id } = await fantasyApi('/leagues', { name, team_name: team, ...(kind ? { tournament: kind } : {}) });
      navigate(`/fantasy/league/${id}`);
    } catch (err) {
      setProblem(err.message);
      setBusy(false);
    }
  };
  return (
    <form onSubmit={start}>
      {drafts.length > 0 && (
        <Box role="radiogroup" aria-label="Which game" sx={{ mt: 1.5 }}>
          {[{ key: '', name: 'The year game', about: 'Everyone’s 11 for 2027. Two people can have the same player.' },
            ...drafts.map((d) => ({ ...d, about: d.practice ? 'Try a draft. The matches are over, so you see who won straight away.' : `Take turns picking, so nobody shares a player. Up to ${d.most} people.` }))].map((g) => (
              <Tap key={g.key} role="radio" aria-checked={kind === g.key} onClick={() => setKind(g.key)} sx={{ width: '100%', minHeight: 60, py: 1, borderTop: `1px solid ${colors.border}`, display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 24px', gap: 1.5, alignItems: 'center' }}>
                <span><Box component="span" sx={{ display: 'block', fontSize: 16, fontWeight: 600, color: kind === g.key ? colors.accent : colors.textHi }}>{g.practice || !g.key ? g.name : `${g.name} draft`}</Box><Box component="span" sx={{ display: 'block', fontSize: 14, color: colors.textLo }}>{g.about}</Box></span>
                <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="9" fill="none" stroke={kind === g.key ? colors.accent : colors.textFaint} strokeWidth="1.6" />{kind === g.key && <circle cx="11" cy="11" r="5" fill={colors.accent} />}</svg>
              </Tap>
          ))}
        </Box>
      )}
      <Field label="Name the league" value={name} onChange={setName} autoFocus={Boolean(onCancel)} placeholder="Sunday Sloggers, say" />
      <Field label="Name your team" value={team} onChange={setTeam} placeholder="What your friends will see" />
      <Problem>{problem}</Problem>
      <Box sx={{ display: 'flex', gap: 3, mt: 2.5 }}>
        <Button type="submit" disabled={busy || !name.trim() || !team.trim()} sx={mainButton}>Start the league</Button>
        {onCancel && <Button onClick={onCancel} sx={quietButton}>Cancel</Button>}
      </Box>
    </form>
  );
};

const FantasyHome = () => {
  const { status, open, user } = useAccount();
  const [team, setTeam] = useState(undefined);
  const [leagues, setLeagues] = useState(null);
  const [drafts, setDrafts] = useState([]); // tournaments a draft league can be started for
  const [ahead, setAhead] = useState(null); // the match days coming up; the page works without them
  const [failed, setFailed] = useState(false);
  const [starting, setStarting] = useState(false);
  useEffect(() => { document.title = 'Fantasy · Hindsight'; }, []);
  const signedIn = Boolean(user);
  const load = useCallback(() => {
    setFailed(false);
    Promise.all([fantasyApi('/team'), fantasyApi('/leagues')]).then(async ([t, l]) => {
      setAhead(t.team ? await fantasyApi('/captain').catch(() => null) : null);
      setTeam(t.team);
      setLeagues(l.leagues);
      setDrafts(l.drafts || []);
    }).catch(() => setFailed(true));
  }, []);
  useEffect(() => { if (signedIn) load(); }, [signedIn, load]);

  if (status === 'error' || failed) {
    return <FantasyPage title="Your game didn’t load"><Text>Check your connection and try again.</Text><Button onClick={() => (failed ? load() : window.location.reload())} sx={{ ...mainButton, mt: 2 }}>Try again</Button></FantasyPage>;
  }
  if (status === 'loading' || (signedIn && !leagues)) return <FantasyPage title="Fantasy 2027"><Text>Loading</Text></FantasyPage>;
  if (!signedIn) {
    return (
      <FantasyPage title="Pick 11 players for all of 2027">
        <Text>They score for you in every match of the big T20 leagues and in internationals, on the runs they add or save. Start a league and see who among your friends picked best.</Text>
        <Button component={Link} to="/fantasy/pick" sx={{ ...mainButton, mt: 2.5 }}>Pick your 11</Button>
        <Box sx={{ mt: 4 }}>
          <Heading>How it works</Heading>
          <Text>You have 100 credits, and better players cost more. On each match day one of your players is captain and counts double, up or down. You can swap 3 players a month.</Text>
          <Text>It’s free, and you only sign in when you save.{beforeStart() ? ' The game starts on 1 January.' : ' Your 11 scores from the day after you save it.'}</Text>
        </Box>
        {open && <Box sx={{ mt: 2 }}><SignIn next="/fantasy" sx={{ ...quietButton, color: colors.accent }}>Already playing? Sign in with Google</SignIn></Box>}
      </FantasyPage>
    );
  }
  // Once the 11 counts, the first line is about the next match day; before that, about getting ready.
  const news = team?.counting && ahead ? todaysNews(ahead.days, new Map(ahead.order.map((p) => [p.pid, p.name]))) : null;
  const starts = team && new Date(`${team.counts_from}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
  const turn = leagues.find((l) => l.draft?.yours);
  const title = turn ? `It’s your pick in ${turn.name}` : !team && leagues.length && leagues.every((l) => l.game === 'draft') ? 'Your leagues' : !team ? 'Pick your 11 to start' : news ? news.title : !leagues.length ? 'Your 11 is in. Now find some rivals' : team.counting ? 'Your leagues' : `Your 11 is in. It counts from ${starts}`;
  return (
    <FantasyPage nav="leagues" title={title}>
      {turn && <Button component={Link} to={`/fantasy/league/${turn.id}/draft`} sx={{ ...mainButton, mt: 2 }}>Go to the draft</Button>}
      {!turn && !team && !leagues.some((l) => l.game === 'draft') && <><Text>You can start or join a league first, but only an 11 scores.</Text><Button component={Link} to="/fantasy/pick" sx={{ ...mainButton, mt: 2 }}>Pick your 11</Button></>}
      {!turn && news?.act && <><Text>One of them can count double. Choose by the first ball, {until(news.by)}.</Text><Button component={Link} to="/fantasy/captain" sx={{ ...mainButton, mt: 2 }}>Set your captain</Button></>}
      {!turn && news && !news.act && <Button component={Link} to="/fantasy/scores" sx={{ ...mainButton, mt: 2 }}>See your scores</Button>}

      {leagues.length > 0 && (
        <Box component="ul" sx={{ listStyle: 'none', p: 0, m: 0, mt: 2 }}>
          {leagues.map((l) => (
            <Box component="li" key={l.id} sx={{ borderTop: `1px solid ${colors.border}` }}>
              <Box component={Link} to={`/fantasy/league/${l.id}`} sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) auto', gap: 2, alignItems: 'center', minHeight: 68, py: 1, color: 'inherit', textDecoration: 'none' }}>
                <Box sx={{ minWidth: 0 }}>
                  <Box sx={{ fontSize: 17, fontWeight: 600, overflowWrap: 'anywhere' }}>{l.name}</Box>
                  <Box sx={{ fontSize: 14, color: colors.textLo }}>{l.rank ? `${placeOf(l.rank)} of ${l.members}` : `${l.members} in it`}, as {l.team_name}</Box>
                  {l.draft && <Box sx={{ fontSize: 14, color: l.draft.yours ? colors.accent : colors.textLo }}>{l.tournament}{l.draft.finished ? '' : l.draft.yours ? ': your pick' : l.draft.started ? `: ${l.draft.on} to pick` : ': draft to come'}</Box>}
                  {l.gap && <Box sx={{ fontSize: 14, color: colors.textLo, overflowWrap: 'anywhere' }}>{l.gap.impact.toFixed(1)} {l.gap.ahead ? 'behind' : 'ahead of'} {l.gap.team_name}</Box>}
                </Box>
                <Box sx={{ textAlign: 'right' }}>
                  <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 20 }}>{signed1(l.impact)}</Box>
                  <Box sx={{ fontSize: 13, color: colors.textLo }}>Impact</Box>
                </Box>
              </Box>
            </Box>
          ))}
        </Box>
      )}

      <Box sx={{ mt: 4 }}>
        {starting || !leagues.length ? <><Heading>Start a league</Heading><StartLeague drafts={drafts} onCancel={leagues.length ? () => setStarting(false) : null} /></>
          : <Button onClick={() => setStarting(true)} sx={{ ...quietButton, color: colors.accent }}>Start another league</Button>}
      </Box>
      <Text sx={{ mt: 3, fontSize: 14, color: colors.textLo }}>To join a friend’s league, open the link they sent you.</Text>
    </FantasyPage>
  );
};

export default FantasyHome;
