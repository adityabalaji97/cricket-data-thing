import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Box, Button } from '@mui/material';
import { Link, useParams } from 'react-router-dom';
import { colors } from '../../theme/hindsightDark';
import { useAccount } from '../../utils/account';
import { clock, dayTab, dayWords, moved, until } from '../../utils/fantasyDays';
import { FantasyPage, Heading, LeagueNav, Problem, SignIn, Text, fantasyApi, mainButton, quietButton } from './fantasyUi';

// Match day (FANTASY_PLAN.md F7; layout from docs/fantasy-ui/Today.dc.html): one tap makes somebody captain. The order
// below it decides on the days you forget.

const line = `1px solid ${colors.border}`;
const plain = { border: 0, p: 0, background: 'none', font: 'inherit', color: 'inherit', textAlign: 'left', cursor: 'pointer',
  '&:focus-visible': { outline: `2px solid ${colors.accent}`, outlineOffset: '2px' }, '&:disabled': { cursor: 'default' } };

const Choice = ({ player, on, standIn, locked, onPick }) => (
  <Box component="button" type="button" role="radio" aria-checked={on} disabled={locked} onClick={onPick}
    sx={{ ...plain, width: '100%', display: 'grid', gridTemplateColumns: 'minmax(0,1fr) auto', gap: 2, alignItems: 'center', minHeight: 64, py: 1, borderTop: line }}>
    <span style={{ minWidth: 0 }}>
      <Box component="span" sx={{ display: 'block', fontSize: 17, fontWeight: 600, color: on ? colors.accent : colors.textHi }}>{player.name}</Box>
      {(player.matches || []).map((m) => (
        <Box component="span" key={m.starts_at} sx={{ display: 'block', fontSize: 14, color: colors.textLo }}>{m.team} v {m.against}, {clock(m.starts_at)}</Box>
      ))}
      {standIn && !on && <Box component="span" sx={{ display: 'block', fontSize: 14, color: colors.textMed }}>Captain if you choose nobody</Box>}
    </span>
    <Box component="span" sx={{ fontSize: 15, fontWeight: 600, color: on ? colors.accent : colors.textHi }}>
      {on ? 'Captain' : locked ? '' : 'Make captain'}
    </Box>
  </Box>
);

const CaptainPage = () => {
  const { id } = useParams(); // a draft league's own team; without it, the year game's
  const base = id ? `/leagues/${encodeURIComponent(id)}` : '';
  const nav = id ? <LeagueNav id={id} here="captain" /> : 'captain';
  const { status, open, user } = useAccount();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(null);
  const [day, setDay] = useState(null);
  const [others, setOthers] = useState(false);
  const [problem, setProblem] = useState('');
  const [said, setSaid] = useState('');
  const [order, setOrder] = useState([]);
  const [now, setNow] = useState(() => new Date());
  const latest = useRef(0);
  const signedIn = Boolean(user);
  useEffect(() => { document.title = 'Your captain · Hindsight'; }, []);
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 20000); return () => clearInterval(t); }, []);

  const load = useCallback(() => fantasyApi(`${base}/captain`).then((d) => { setData(d); setOrder(d.order); setFailed(null); return d; }).catch((e) => { setFailed(e); return null; }), [base]);
  useEffect(() => { if (signedIn) load(); }, [signedIn, load]);

  if (status === 'ready' && !signedIn) return <FantasyPage title="Sign in to set your captain">{open && <SignIn next={id ? `/fantasy/league/${id}/captain` : '/fantasy/captain'} />}</FantasyPage>;
  if (id && failed?.status) return <FantasyPage nav={nav} title="Not yet"><Text>{failed.message}</Text></FantasyPage>;
  if (failed?.status === 404) return <FantasyPage nav="captain" title="Pick your 11 first"><Text>Then choose who counts double on each match day.</Text><Button component={Link} to="/fantasy/pick" sx={{ ...mainButton, mt: 2 }}>Pick your 11</Button></FantasyPage>;
  if (status === 'error' || failed) return <FantasyPage title="Your captain didn’t load"><Text>Check your connection and reload the page.</Text></FantasyPage>;
  if (!data) return <FantasyPage title="Your captain"><Text>Loading</Text></FantasyPage>;

  const isLocked = (d) => d.locked || now >= new Date(d.locks_at);
  const days = data.days;
  const shown = days.find((d) => d.day === day) || days.find((d) => !isLocked(d)) || days[0];
  const locked = shown && isLocked(shown);
  const nameOf = (pid) => data.order.find((p) => p.pid === pid)?.name || shown?.players.find((p) => p.pid === pid)?.name;
  const captain = shown && (shown.captain || (locked ? shown.stand_in : null));
  const playing = new Set(shown?.players.map((p) => p.pid));

  const pick = async (pid) => {
    const call = latest.current + 1;
    latest.current = call;
    const target = shown.day;
    setProblem('');
    setSaid('');
    const put = (value) => setData((d) => ({ ...d, days: d.days.map((x) => (x.day === target ? { ...x, captain: value } : x)) }));
    const before = shown.captain;
    put(pid);
    try {
      await fantasyApi(`${base}/captain`, { day: target, player: pid });
      if (latest.current === call) setSaid(`${nameOf(pid)} counts double ${dayWords(target, now)}.`);
    } catch (e) {
      if (latest.current !== call) return;
      put(before);
      setProblem(e.message);
      if (e.status === 409) load();
    }
  };
  const saveOrder = async () => {
    setProblem('');
    try {
      const { from_day: from } = await fantasyApi(`${base}/captain-order`, { players: order.map((p) => p.pid) });
      await load();
      setSaid(`Your order counts from ${dayWords(from, now).replace(/^on /, '')}.`);
    } catch (e) { setProblem(e.message); }
  };
  const reordered = order.some((p, i) => p.pid !== data.order[i]?.pid);
  const count = shown?.players.length;

  return (
    <FantasyPage nav={nav} title={shown ? `${count === 1 ? 'One' : count} of your 11 ${count === 1 ? 'plays' : 'play'} ${dayWords(shown.day, now)}` : 'None of your 11 play in the next week'}>
      {shown ? (
        <>
          <Text sx={{ mt: 0.5, fontSize: 15, color: colors.textLo }}>
            {locked ? `${nameOf(captain)} is captain and counts double, up or down.` : `Your captain counts double, up or down. Choose by the first ball, ${until(shown.locks_at, now)}.`}
          </Text>
          {days.length > 1 && (
            <Box role="group" aria-label="Match day" sx={{ display: 'flex', gap: 2.5, overflowX: 'auto', mt: 1.5 }}>
              {days.map((d) => (
                <Box component="button" type="button" key={d.day} aria-pressed={d === shown} onClick={() => { setDay(d.day); setOthers(false); setSaid(''); setProblem(''); }}
                  sx={{ ...plain, flex: 'none', minHeight: 44, fontSize: 15, fontWeight: 600, color: d === shown ? colors.textHi : colors.textLo, borderBottom: `2px solid ${d === shown ? colors.accent : 'transparent'}` }}>{dayTab(d.day, now)}</Box>
              ))}
            </Box>
          )}
          <Box role="radiogroup" aria-label={`Captain ${dayWords(shown.day, now)}`} sx={{ mt: 1 }}>
            {shown.players.map((p) => <Choice key={p.pid} player={p} on={p.pid === captain} standIn={!shown.captain && p.pid === shown.stand_in} locked={locked} onPick={() => pick(p.pid)} />)}
            {(others || (captain && !playing.has(captain))) && data.order.filter((p) => !playing.has(p.pid) && !p.bench).map((p) => (
              <Choice key={p.pid} player={p} on={p.pid === captain} locked={locked} onPick={() => pick(p.pid)} />
            ))}
          </Box>
          {!locked && !others && <Button onClick={() => setOthers(true)} sx={{ ...quietButton, borderTop: line, width: '100%', borderRadius: 0 }}>My player’s match isn’t listed</Button>}
        </>
      ) : <Text>Come back nearer their next match. Until then, your captain order below covers you.</Text>}
      <Box role="status" sx={{ mt: 1.5, fontSize: 16, minHeight: 24 }}>{said}</Box>
      <Problem>{problem}</Problem>

      <Box sx={{ mt: 3 }}>
        <Heading>If you forget</Heading>
        <Text>The highest player here who plays that day is captain, and takes over if the one you chose doesn’t play.</Text>
        <Box component="ol" sx={{ listStyle: 'none', p: 0, m: 0, mt: 1.5 }}>
          {order.map((p, i) => (
            <Box component="li" key={p.pid} sx={{ display: 'grid', gridTemplateColumns: '26px minmax(0,1fr) 44px 44px', alignItems: 'center', minHeight: 48, borderTop: line }}>
              <Box sx={{ color: colors.textLo, fontSize: 15 }}>{i + 1}</Box>
              <Box sx={{ fontSize: 16, fontWeight: 600, overflowWrap: 'anywhere' }}>{p.name}</Box>
              {[-1, 1].map((by) => (
                <Box component="button" type="button" key={by} disabled={i + by < 0 || i + by >= order.length} aria-label={`Move ${p.name} ${by < 0 ? 'up' : 'down'}`} onClick={() => setOrder(moved(order, i, by))}
                  sx={{ ...plain, width: 44, height: 44, display: 'grid', placeItems: 'center', color: colors.textMed, '&:disabled': { opacity: 0.25 } }}>
                  <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d={by < 0 ? 'M4 11l5-5 5 5' : 'M4 7l5 5 5-5'} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
                </Box>
              ))}
            </Box>
          ))}
        </Box>
        {reordered && <Button onClick={saveOrder} sx={{ ...mainButton, mt: 1.5 }}>Save this order</Button>}
      </Box>
    </FantasyPage>
  );
};

export default CaptainPage;
