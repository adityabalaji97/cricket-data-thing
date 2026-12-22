import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Button } from '@mui/material';
import { useNavigate, useParams } from 'react-router-dom';
import { useAccount } from '../../utils/account';
import { FantasyPage, Field, Problem, SignIn, Text, fantasyApi, mainButton } from './fantasyUi';

// Where an invite link lands (FANTASY_PLAN.md F6). Name your team, sign in if you aren't, and you're in. The name waits in
// this tab through Google, so nothing is typed twice; then straight to picking an 11, or to the table if there is one.

const WAITING = 'hindsight.fantasy.join';
const quietly = (fn) => { try { return fn(); } catch { return null; } };

const JoinPage = () => {
  const { code } = useParams();
  const navigate = useNavigate();
  const { status, open, user } = useAccount();
  const [league, setLeague] = useState(null);
  const [problem, setProblem] = useState('');
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const resumed = useRef(false);
  useEffect(() => { document.title = 'Join a league · Hindsight'; }, []);

  const signedIn = Boolean(user);
  useEffect(() => {
    if (status !== 'ready') return;
    fantasyApi(`/invite/${encodeURIComponent(code)}`).then((found) => {
      if (found.id) navigate(`/fantasy/league/${found.id}`, { replace: true });
      else setLeague(found);
    }).catch((e) => { setLeague(false); setProblem(e.message); });
  }, [code, status, signedIn, navigate]);

  const join = useCallback(async (teamName) => {
    setBusy(true);
    setProblem('');
    try {
      const { id } = await fantasyApi('/join', { code, team_name: teamName });
      const { team } = await fantasyApi('/team');
      navigate(team ? `/fantasy/league/${id}` : '/fantasy/pick', { replace: true });
    } catch (e) {
      setProblem(e.message);
      setBusy(false);
    }
  }, [code, navigate]);

  // Back from Google: finish what was asked for before leaving.
  useEffect(() => {
    if (!signedIn || !league || resumed.current) return;
    resumed.current = true;
    const kept = quietly(() => JSON.parse(sessionStorage.getItem(WAITING)));
    quietly(() => sessionStorage.removeItem(WAITING));
    if (kept?.code === code && kept.name) { setName(kept.name); join(kept.name); }
  }, [signedIn, league, code, join]);

  if (league === false) return <FantasyPage title="This invite doesn’t work"><Text>{problem}</Text></FantasyPage>;
  if (status === 'error') return <FantasyPage title="The invite didn’t load"><Text>Check your connection and reload the page.</Text></FantasyPage>;
  if (!league) return <FantasyPage title="Opening your invite"><Text>Just a moment.</Text></FantasyPage>;
  const ready = Boolean(name.trim());
  const keep = () => quietly(() => sessionStorage.setItem(WAITING, JSON.stringify({ code, name })));
  return (
    <FantasyPage title={`Join ${league.name}`}>
      <Text>{league.members === 1 ? 'One person is' : `${league.members} people are`} in. Pick 11 players once and they play for you all year, scored on every match in the big T20 leagues.</Text>
      <form onSubmit={(e) => { e.preventDefault(); if (signedIn && ready && !busy) join(name); }}>
        <Field label="Name your team" value={name} onChange={setName} placeholder="What your friends will see" />
        <Problem>{problem}</Problem>
        {signedIn ? <Button type="submit" disabled={!ready || busy} sx={{ ...mainButton, mt: 2.5 }}>Join the league</Button>
          : open ? <SignIn next={`/fantasy/join/${code}`} before={keep} disabled={!ready} />
            : <Text>Signing in isn’t open yet, so try this link again later.</Text>}
      </form>
      {!signedIn && open && <Text sx={{ fontSize: 14, mt: 2 }}>Friends see your team name, never your name or email.</Text>}
    </FantasyPage>
  );
};

export default JoinPage;
