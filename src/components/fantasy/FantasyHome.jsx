import React, { useCallback, useEffect, useState } from 'react';
import { Box, Button } from '@mui/material';
import { Link, useNavigate } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { useAccount } from '../../utils/account';
import { placeOf, signed1 } from '../../utils/fantasyTable';
import { FantasyPage, Field, Heading, Problem, SignIn, Text, fantasyApi, mainButton, quietButton } from './fantasyUi';

// The year game's front page (FANTASY_PLAN.md F6): the next thing to do, the leagues you're in, and starting one.

const StartLeague = ({ onCancel }) => {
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
      const { id } = await fantasyApi('/leagues', { name, team_name: team });
      navigate(`/fantasy/league/${id}`);
    } catch (err) {
      setProblem(err.message);
      setBusy(false);
    }
  };
  return (
    <form onSubmit={start}>
      <Field label="Name the league" value={name} onChange={setName} autoFocus={Boolean(onCancel)} />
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
  const [failed, setFailed] = useState(false);
  const [starting, setStarting] = useState(false);
  useEffect(() => { document.title = 'Fantasy · Hindsight'; }, []);
  const signedIn = Boolean(user);
  const load = useCallback(() => {
    setFailed(false);
    Promise.all([fantasyApi('/team'), fantasyApi('/leagues')]).then(([t, l]) => { setTeam(t.team); setLeagues(l.leagues); }).catch(() => setFailed(true));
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
        {open && <Box sx={{ mt: 4 }}><Heading>Already playing?</Heading><SignIn next="/fantasy" /></Box>}
      </FantasyPage>
    );
  }
  return (
    <FantasyPage title={!team ? 'Pick your 11 to start' : leagues.length ? 'Your leagues' : 'Your 11 is in. Now find some rivals'}>
      {!team && <Text>You can start or join a league first, but only an 11 scores.</Text>}
      {team ? (
        <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px 24px', mt: 2 }}>
          <Button component={Link} to="/fantasy/captain" sx={mainButton}>Set your captain</Button>
          <Button component={Link} to="/fantasy/pick" sx={{ ...quietButton, color: colors.accent }}>Your 11</Button>
          <Button component={Link} to="/fantasy/scores" sx={{ ...quietButton, color: colors.accent }}>Your scores</Button>
        </Box>
      ) : <Button component={Link} to="/fantasy/pick" sx={{ ...mainButton, mt: 2 }}>Pick your 11</Button>}

      {leagues.length > 0 && (
        <Box component="ul" sx={{ listStyle: 'none', p: 0, m: 0, mt: 2 }}>
          {leagues.map((l) => (
            <Box component="li" key={l.id} sx={{ borderTop: `1px solid ${colors.border}` }}>
              <Box component={Link} to={`/fantasy/league/${l.id}`} sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) auto', gap: 2, alignItems: 'center', minHeight: 68, py: 1, color: 'inherit', textDecoration: 'none' }}>
                <Box sx={{ minWidth: 0 }}>
                  <Box sx={{ fontSize: 17, fontWeight: 600, overflowWrap: 'anywhere' }}>{l.name}</Box>
                  <Box sx={{ fontSize: 14, color: colors.textLo }}>{l.rank ? `${placeOf(l.rank)} of ${l.members}` : `${l.members} in it`}, as {l.team_name}</Box>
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
        {starting || !leagues.length ? <><Heading>Start a league</Heading><StartLeague onCancel={leagues.length ? () => setStarting(false) : null} /></>
          : <Button onClick={() => setStarting(true)} sx={{ ...quietButton, color: colors.accent }}>Start another league</Button>}
      </Box>
      <Text sx={{ mt: 3, fontSize: 14, color: colors.textLo }}>To join a friend’s league, open the link they sent you.</Text>
    </FantasyPage>
  );
};

export default FantasyHome;
