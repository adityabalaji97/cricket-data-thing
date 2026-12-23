import React, { useCallback, useEffect, useState } from 'react';
import { Box, Button } from '@mui/material';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { colors } from '../../theme/hindsightDark';
import { useAccount } from '../../utils/account';
import { beforeStart } from '../../utils/fantasyDays';
import { writeInvite } from '../../utils/fantasyPicker';
import { FantasyPage, Field, Problem, SignIn, Text, fantasyApi, mainButton, quietButton } from './fantasyUi';

const NAME = 'hindsight.fantasy.draftName'; // the team name, kept while they are away signing in
const kept = (value) => { try { if (value === undefined) return sessionStorage.getItem(NAME) || ''; sessionStorage.setItem(NAME, value); } catch { /* it can be typed again */ } return ''; };

// Where an invite link lands (FANTASY_PLAN.md F6). Somebody new picks their 11 first; the invite waits in this browser, and
// saving the 11 is where they name the team, sign in and join (PickPage). Somebody with an 11 joins here.

const JoinPage = () => {
  const { code } = useParams();
  const navigate = useNavigate();
  const { status, open, user } = useAccount();
  const [league, setLeague] = useState(null);
  const [problem, setProblem] = useState('');
  const [name, setName] = useState(kept);
  const [busy, setBusy] = useState(false);
  const [has11, setHas11] = useState(null);
  useEffect(() => { document.title = 'Join a league · Hindsight'; }, []);

  const signedIn = Boolean(user);
  useEffect(() => {
    if (status !== 'ready') return;
    fantasyApi(`/invite/${encodeURIComponent(code)}`).then(async (found) => {
      if (found.id) { navigate(`/fantasy/league/${found.id}`, { replace: true }); return; }
      setHas11(signedIn && found.game !== 'draft' ? Boolean((await fantasyApi('/team')).team) : false);
      setLeague(found);
    }).catch((e) => { setLeague(false); setProblem(e.message); });
  }, [code, status, signedIn, navigate]);

  const join = useCallback(async (teamName) => {
    setBusy(true);
    setProblem('');
    try {
      const { id } = await fantasyApi('/join', { code, team_name: teamName });
      writeInvite(null);
      navigate(`/fantasy/league/${id}`, { replace: true });
    } catch (e) {
      setProblem(e.message);
      setBusy(false);
    }
  }, [code, navigate]);

  if (league === false) {
    return (
      <FantasyPage title="This invite doesn’t work">
        <Text>{problem}</Text>
        <Text>You can still pick your 11 now, and join when you have a new link.</Text>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px 24px', mt: 2 }}>
          <Button component={Link} to="/fantasy/pick" sx={mainButton}>Pick your 11</Button>
          <Button component={Link} to="/fantasy" sx={{ ...quietButton, color: colors.accent }}>Start your own league</Button>
        </Box>
      </FantasyPage>
    );
  }
  if (status === 'error') return <FantasyPage title="The invite didn’t load"><Text>Check your connection and reload the page.</Text></FantasyPage>;
  if (!league) return <FantasyPage title="Opening your invite"><Text>Just a moment.</Text></FantasyPage>;
  const ready = Boolean(name.trim());
  const others = league.members - 1;
  const from = `${league.run_by} invited you${others > 0 ? `, and ${others === 1 ? 'one other is' : `${others} others are`} in` : ''}.`;
  if (league.game === 'draft') {
    const shut = league.started || others + 1 >= league.most;
    return (
      <FantasyPage title={shut ? (league.started ? 'Their draft has already started' : `${league.name} is full`) : `Join ${league.name}`}>
        {shut ? <><Text>{league.started ? 'Nobody else can join now.' : `${league.most} people is the most for ${league.tournament}.`} You can start a league of your own.</Text><Button component={Link} to="/fantasy" sx={{ ...mainButton, mt: 2 }}>Start a league</Button></> : (
          <>
            <Text>{from} It’s a draft for {league.tournament}: you take turns picking players, and nobody else can have yours. They score for you in every match.</Text>
            <Text>It’s free.</Text>
            <form onSubmit={(e) => { e.preventDefault(); if (ready && !busy && signedIn) join(name); }}>
              <Field label="Name your team" value={name} onChange={(v) => { setName(v); kept(v); }} placeholder="What your friends will see" />
              <Problem>{problem}</Problem>
              {signedIn ? <Button type="submit" disabled={!ready || busy} sx={{ ...mainButton, mt: 2.5 }}>Join the league</Button> : open && <SignIn next={`/fantasy/join/${code}`} />}
            </form>
            <Text sx={{ fontSize: 14, mt: 2, color: colors.textLo }}>Friends see your team name, never your name or email.</Text>
          </>
        )}
      </FantasyPage>
    );
  }
  if (has11) {
    return (
      <FantasyPage title={`Join ${league.name}`}>
        <Text>{from} Your 11 plays in every league you join.</Text>
        <form onSubmit={(e) => { e.preventDefault(); if (ready && !busy) join(name); }}>
          <Field label="Name your team" value={name} onChange={setName} placeholder="What your friends will see" />
          <Problem>{problem}</Problem>
          <Button type="submit" disabled={!ready || busy} sx={{ ...mainButton, mt: 2.5 }}>Join the league</Button>
        </form>
      </FantasyPage>
    );
  }
  return (
    <FantasyPage title={`Join ${league.name}`}>
      <Text>{from} It’s a fantasy cricket game for the whole of 2027: pick 11 players once, and they score for you in every big T20 league and T20 international.</Text>
      <Text>It’s free. {beforeStart() ? 'The game starts on 1 January, and you can change your 11 until then.' : 'Your 11 scores from the day after you save it.'}</Text>
      <Button component={Link} to="/fantasy/pick" onClick={() => writeInvite({ code })} sx={{ ...mainButton, mt: 2.5 }}>Pick your 11</Button>
      {!signedIn && open && <Box sx={{ mt: 2 }}><SignIn next={`/fantasy/join/${code}`} sx={{ ...quietButton, color: colors.accent }}>Already have an 11? Sign in with Google</SignIn></Box>}
      <Text sx={{ fontSize: 14, mt: 2, color: colors.textLo }}>Friends see your team name, never your name or email.</Text>
    </FantasyPage>
  );
};

export default JoinPage;
