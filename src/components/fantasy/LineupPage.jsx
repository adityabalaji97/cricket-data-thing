import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Box, Button } from '@mui/material';
import { useParams } from 'react-router-dom';
import { colors } from '../../theme/hindsightDark';
import { useAccount } from '../../utils/account';
import { changed, moment, weekDates } from '../../utils/fantasyDraft';
import { ROLE_NAMES, ROLE_ORDER } from '../../utils/fantasyPicker';
import { FantasyPage, Heading, LeagueNav, Problem, SignIn, Tap, Text, fantasyApi, quietButton } from './fantasyUi';

// The week's 11 in a draft league (FANTASY_PLAN.md F10): tap a player, then who he changes places with. Each change saves itself.

const line = `1px solid ${colors.border}`;

const LineupPage = () => {
  const { id } = useParams();
  const { status, open, user } = useAccount();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(null);
  const [week, setWeek] = useState(null);
  const [held, setHeld] = useState(null);
  const [problem, setProblem] = useState('');
  const [said, setSaid] = useState('');
  const signedIn = Boolean(user);
  const path = `/leagues/${encodeURIComponent(id)}/lineup`;
  useEffect(() => { document.title = 'Your lineup · Hindsight'; }, []);
  const load = useCallback(() => fantasyApi(path).then(setData).catch(setFailed), [path]);
  useEffect(() => { if (signedIn) load(); }, [signedIn, load]);
  const byId = useMemo(() => new Map((data?.players || []).map((p) => [p.pid, p])), [data]);

  if (status === 'ready' && !signedIn) return <FantasyPage title="Sign in to set your lineup">{open && <SignIn next={`/fantasy/league/${id}/lineup`} />}</FantasyPage>;
  if (failed?.status) return <FantasyPage nav={<LeagueNav id={id} here="lineup" />} title="Not yet"><Text>{failed.message}</Text></FantasyPage>;
  if (status === 'error' || failed) return <FantasyPage title="Your lineup didn’t load"><Text>Check your connection and reload the page.</Text></FantasyPage>;
  if (!data) return <FantasyPage title="Your lineup"><Text>Loading</Text></FantasyPage>;

  const shown = data.weeks.find((w) => w.week === week) || data.weeks.find((w) => !w.locked) || data.weeks[data.weeks.length - 1];
  const swap = async (pid) => {
    setProblem('');
    setSaid('');
    if (held === null) { setHeld(pid); return; }
    if (held === pid) { setHeld(null); return; }
    const next = changed(shown, held, pid, byId);
    if (!next) { setHeld(pid); return; }
    const before = data;
    setHeld(null);
    setData({ ...data, weeks: data.weeks.map((w) => (w.week === shown.week ? { ...w, ...next } : w)) });
    try {
      setData(await fantasyApi(path, { week: shown.week, players: next.xi.concat(next.bench) }));
      setSaid('Saved.');
    } catch (e) { setData(before); setProblem(e.message); if (e.status === 409) load(); }
  };
  const games = Object.keys(shown.games).length ? shown.games : null;
  const Player = (pid, place) => {
    const p = byId.get(pid);
    const fits = held !== null && held !== pid && Boolean(changed(shown, held, pid, byId));
    const dim = held !== null && held !== pid && !fits;
    const n = games && (games[p.team] || 0);
    return (
      <Tap key={pid} disabled={shown.locked} aria-pressed={held === pid} onClick={() => swap(pid)}
        sx={{ width: '100%', display: 'grid', gridTemplateColumns: `${place ? '26px ' : ''}minmax(0,1fr) auto`, columnGap: 1, alignItems: 'center', minHeight: 56, py: 0.5, borderTop: line, color: dim ? colors.textLo : colors.textHi }}>
        {place && <Box component="span" sx={{ fontSize: 15, color: colors.textLo }}>{place}</Box>}
        <span style={{ minWidth: 0 }}>
          <Box component="span" sx={{ display: 'block', fontSize: 16, fontWeight: 600, color: held === pid ? colors.accent : 'inherit' }}>{p.name}</Box>
          <Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{ROLE_NAMES[p.role][0]}, {p.team}{p.gone ? '. Out of the tournament' : games ? `, ${n === 1 ? '1 match' : n ? `${n} matches` : 'no match'}` : ''}</Box>
        </span>
        <Box component="span" sx={{ fontSize: 15, fontWeight: 600, color: colors.accent }}>{held === pid ? 'Moving' : fits ? 'Swap' : ''}</Box>
      </Tap>
    );
  };
  return (
    <FantasyPage nav={<LeagueNav id={id} here="lineup" />} title={shown.locked ? `Week ${shown.week} is locked` : `Your 11 for week ${shown.week}`}>
      <Text sx={{ mt: 0.5, fontSize: 15, color: colors.textLo }}>{weekDates(shown)}. {shown.locked ? 'It counts as it stands.' : `Change it until ${moment(shown.locks_at)}.`}</Text>
      <Box role="group" aria-label="Week" sx={{ display: 'flex', gap: 2.5, mt: 1 }}>
        {data.weeks.map((w) => <Tap key={w.week} aria-pressed={w === shown} onClick={() => { setWeek(w.week); setHeld(null); setSaid(''); setProblem(''); }} sx={{ minHeight: 44, fontSize: 15, fontWeight: 600, color: w === shown ? colors.textHi : colors.textLo, borderBottom: `2px solid ${w === shown ? colors.accent : 'transparent'}` }}>Week {w.week}</Tap>)}
      </Box>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 2, minHeight: 60 }}>
      <Text sx={{ mt: 0 }} role="status">{held !== null ? `Now tap who changes places with ${byId.get(held).name}.` : said || (shown.locked ? '' : 'Tap a player to move him.')}</Text>
      {held !== null && <Button onClick={() => setHeld(null)} sx={{ ...quietButton, flex: 'none' }}>Cancel</Button>}
      </Box>
      <Problem>{problem}</Problem>
      <Box>{ROLE_ORDER.flatMap((r) => shown.xi.filter((p) => byId.get(p).role === r)).map((p) => Player(p))}</Box>
      {shown.xi.length < 11 && <Problem>{11 - shown.xi.length === 1 ? 'One spot is' : `${11 - shown.xi.length} spots are`} empty, because your squad is short of a role. Each costs 5 Impact.</Problem>}
      <Box sx={{ mt: 3 }}>
        <Heading>Bench</Heading>
        <Text>When the week is over, anyone in your 11 who didn’t play is replaced from here, top first. A spot nobody can fill costs 5 Impact.</Text>
        <Box sx={{ mt: 1.5 }}>{shown.bench.map((p, i) => Player(p, i + 1))}</Box>
      </Box>
      {!shown.locked && shown.week < data.weeks.length && <Text sx={{ fontSize: 14, color: colors.textLo }}>Later weeks follow this one until you change them.</Text>}
    </FantasyPage>
  );
};

export default LineupPage;
