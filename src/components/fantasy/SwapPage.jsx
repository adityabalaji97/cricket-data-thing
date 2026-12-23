import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Box, Button, InputBase } from '@mui/material';
import { useParams } from 'react-router-dom';
import config from '../../config';
import { colors, fonts } from '../../theme/hindsightDark';
import { useAccount } from '../../utils/account';
import { canSwap, moment } from '../../utils/fantasyDraft';
import { ROLE_NAMES, ROLE_ORDER, lastYear, signed } from '../../utils/fantasyPicker';
import { FantasyPage, Heading, LeagueNav, Problem, SignIn, Tap, Text, fantasyApi, quietButton, red } from './fantasyUi';

// The one swap a week in a draft league (FANTASY_PLAN.md F10): choose who comes in, then who goes. Before the swaps are decided
// it joins a list of wishes; after that it happens at once.

const line = `1px solid ${colors.border}`;

const SwapPage = () => {
  const { id } = useParams();
  const { status, open, user } = useAccount();
  const [data, setData] = useState(null);
  const [players, setPlayers] = useState(null);
  const [failed, setFailed] = useState(null);
  const [coming, setComing] = useState(null);
  const [role, setRole] = useState('');
  const [query, setQuery] = useState('');
  const [problem, setProblem] = useState('');
  const [said, setSaid] = useState('');
  const [sure, setSure] = useState(null);
  const signedIn = Boolean(user);
  const path = `/leagues/${encodeURIComponent(id)}/swaps`;
  useEffect(() => { document.title = 'Swap a player · Hindsight'; }, []);
  const load = useCallback(() => fantasyApi(path).then(async (d) => {
    const res = await fetch(`${config.API_URL}/fantasy-players/${d.tournament}`);
    if (!res.ok) throw new Error();
    setPlayers((await res.json()).players);
    setData(d);
  }).catch(setFailed), [path]);
  useEffect(() => { if (signedIn) load(); }, [signedIn, load]);
  const byId = useMemo(() => new Map((players || []).map((p) => [p.id, p])), [players]);
  const free = useMemo(() => {
    const q = query.trim().toLowerCase();
    const taken = new Set(data?.taken);
    return (players || []).filter((p) => !taken.has(p.id) && !p.gone && (!role || p.role === role) && (!q || `${p.name} ${p.team}`.toLowerCase().includes(q)));
  }, [players, data, role, query]);

  const nav = <LeagueNav id={id} here="swaps" />;
  if (status === 'ready' && !signedIn) return <FantasyPage title="Sign in to swap a player">{open && <SignIn next={`/fantasy/league/${id}/swaps`} />}</FantasyPage>;
  if (failed?.status) return <FantasyPage nav={nav} title="Not yet"><Text>{failed.message}</Text></FantasyPage>;
  if (status === 'error' || failed) return <FantasyPage title="The swaps didn’t load"><Text>Check your connection and reload the page.</Text></FantasyPage>;
  if (!data) return <FantasyPage title="Swap a player"><Text>Loading</Text></FantasyPage>;

  const nameOf = (pid) => byId.get(pid)?.name || 'A player';
  const save = async (swaps, words) => {
    setProblem('');
    setSaid('');
    setSure(null);
    try { setData(await fantasyApi(path, { swaps })); setComing(null); setSaid(words); } catch (e) { setProblem(e.message); if (e.status === 409 || e.status === 422) fantasyApi(path).then(setData).catch(() => {}); }
  };
  const squad = data.squad.map((p) => byId.get(p)).filter(Boolean);
  const into = byId.get(coming);
  const drop = (p) => {
    if (data.straight && sure !== p.id) { setSure(p.id); return; }
    const wanted = data.asked.concat({ in: into.id, out: p.id });
    if (data.straight) save([{ in: into.id, out: p.id }], `${into.name} is yours from week ${data.week}. ${p.name} has gone.`);
    else save(wanted, 'Added to your list.');
  };
  const past = data.past.filter((s) => s.done);
  const missed = data.past.filter((s) => !s.done && s.week === data.week);
  const full = !data.straight && data.asked.length >= data.most;

  if (into) {
    return (
      <FantasyPage nav={nav} title={`Who makes way for ${into.name}?`}>
        <Text>{data.straight ? 'This happens straight away and can’t be undone.' : 'He only goes if you get the swap.'}</Text>
        <Problem>{problem}</Problem>
        <Box sx={{ mt: 1.5 }}>
          {squad.map((p) => {
            const ok = canSwap(squad, p, into);
            return (
              <Tap key={p.id} disabled={!ok} onClick={() => drop(p)} sx={{ width: '100%', display: 'grid', gridTemplateColumns: 'minmax(0,1fr) auto', gap: 1, alignItems: 'center', minHeight: 56, borderTop: line, color: ok ? colors.textHi : colors.textLo }}>
                <span><Box component="span" sx={{ display: 'block', fontSize: 16, fontWeight: 600 }}>{p.name}</Box><Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{ROLE_NAMES[p.role][0]}, {p.team}{ok ? (p.gone ? '. Out of the tournament' : '') : '. You need him to put out an 11'}</Box></span>
                <Box component="span" sx={{ fontSize: 15, fontWeight: 600, color: sure === p.id ? red : colors.accent }}>{!ok ? '' : sure === p.id ? 'Yes, drop him' : 'Drop'}</Box>
              </Tap>
            );
          })}
        </Box>
        <Button onClick={() => { setComing(null); setSure(null); setProblem(''); }} sx={{ ...quietButton, mt: 1 }}>Choose someone else</Button>
      </FantasyPage>
    );
  }
  return (
    <FantasyPage nav={nav} title={!data.week ? 'No swaps left' : data.straight ? `You can still swap for week ${data.week}` : `One swap for week ${data.week}`}>
      {!data.week && <Text>There are no more weeks to swap for.</Text>}
      {data.week && <Text>{data.straight ? `First come, first served, until ${moment(data.locks_at)}.`
        : `Choose up to ${data.most} players you’d like, best first. On ${moment(data.decided_at)} the last-placed team gets first choice, and each team gets one.`}</Text>}
      {missed.length > 0 && data.straight && <Text>You didn’t get {missed.map((s) => nameOf(s.in)).join(' or ')}: somebody below you had first choice.</Text>}
      <Box role="status" sx={{ mt: 1, fontSize: 16, '&:empty': { display: 'none' } }}>{said}</Box>
      <Problem>{problem}</Problem>
      {data.asked.length > 0 && (
        <Box sx={{ mt: 2 }}>
          <Heading>Your list</Heading>
          <Box component="ol" sx={{ listStyle: 'none', p: 0, m: 0, mt: 1 }}>
            {data.asked.map((s, i) => (
              <Box component="li" key={s.in} sx={{ display: 'grid', gridTemplateColumns: '26px minmax(0,1fr) auto', alignItems: 'center', minHeight: 56, borderTop: line }}>
                <Box sx={{ color: colors.textLo, fontSize: 15 }}>{i + 1}</Box>
                <Box sx={{ minWidth: 0 }}><Box sx={{ fontSize: 16, fontWeight: 600 }}>{nameOf(s.in)}</Box><Box sx={{ fontSize: 13, color: colors.textLo }}>for {nameOf(s.out)}</Box></Box>
                <Button onClick={() => save(data.asked.filter((x) => x !== s), 'Taken off your list.')} aria-label={`Take ${nameOf(s.in)} off your list`} sx={quietButton}>Remove</Button>
              </Box>
            ))}
          </Box>
        </Box>
      )}
      {data.week && !full && (
        <Box sx={{ mt: 3 }}>
          <Heading>Nobody has these players</Heading>
          <InputBase value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a player or team" type="search" fullWidth inputProps={{ 'aria-label': 'Find a player or team' }} sx={{ mt: 1.5, minHeight: 44, px: 1.5, borderRadius: '10px', bgcolor: colors.surface3, color: colors.textHi, fontSize: 16 }} />
          <Box role="group" aria-label="Role" sx={{ display: 'flex', gap: 2.5, overflowX: 'auto', scrollbarWidth: 'none' }}>
            {['', ...ROLE_ORDER].map((r) => <Tap key={r || 'all'} aria-pressed={role === r} onClick={() => setRole(r)} sx={{ flex: 'none', minWidth: 28, minHeight: 44, fontSize: 15, fontWeight: 600, color: role === r ? colors.accent : colors.textLo }}>{r ? ROLE_NAMES[r][1] : 'All'}</Tap>)}
          </Box>
          {free.map((p) => {
            const listed = data.asked.some((s) => s.in === p.id);
            const fits = squad.some((o) => canSwap(squad, o, p));
            return (
              <Tap key={p.id} disabled={listed || !fits} onClick={() => { setComing(p.id); setSaid(''); setProblem(''); window.scrollTo?.(0, 0); }} sx={{ width: '100%', display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 48px 62px', columnGap: 1, alignItems: 'center', minHeight: 62, py: '6px', borderTop: line }}>
                <span style={{ minWidth: 0 }}><Box component="span" sx={{ display: 'block', fontSize: 16, fontWeight: 600 }}>{p.name}</Box><Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{ROLE_NAMES[p.role][0]}, {p.team}</Box><Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{lastYear(p) || 'No big-league matches in 2026'}</Box></span>
                <Box component="span" sx={{ textAlign: 'right', fontFamily: fonts.display, fontWeight: 700, fontSize: 18, color: p.impact < 0 ? red : 'inherit' }}>{signed(p.impact)}</Box>
                <Box component="span" sx={{ textAlign: 'right', fontSize: 15, fontWeight: 600, color: listed ? colors.textLo : colors.accent }}>{listed ? 'Listed' : 'Want'}</Box>
              </Tap>
            );
          })}
          {!free.length && <Text>Nobody free matches that.</Text>}
          <Text sx={{ fontSize: 14, color: colors.textLo }}>Impact is from the big leagues and T20Is in 2026.</Text>
        </Box>
      )}
      {past.length > 0 && (
        <Box sx={{ mt: 4 }}>
          <Heading>Swaps you’ve made</Heading>
          {past.map((s) => <Text key={s.week}>Week {s.week}: {nameOf(s.in)} in, {nameOf(s.out)} out.</Text>)}
        </Box>
      )}
    </FantasyPage>
  );
};

export default SwapPage;
