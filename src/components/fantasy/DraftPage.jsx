import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Box, Button, InputBase } from '@mui/material';
import useMediaQuery from '@mui/material/useMediaQuery';
import { Link, Navigate, useParams } from 'react-router-dom';
import config from '../../config';
import { colors, fonts } from '../../theme/hindsightDark';
import { MOBILE_NAV_HEIGHT } from '../nav/navMetrics';
import { useAccount } from '../../utils/account';
import { moved } from '../../utils/fantasyDays';
import { clockWords, draftNews, isLive, teamOf, thisRound, timeLeft, whyNot } from '../../utils/fantasyDraft';
import { ROLE_NAMES, ROLE_ORDER, distinctNames, lastYear, signed } from '../../utils/fantasyPicker';
import { FantasyPage, Heading, Problem, SignIn, Tap, Text, fantasyApi, mainButton, quietButton, red } from './fantasyUi';

// The draft (FANTASY_PLAN.md F10; layout from docs/fantasy-ui/Draft.dc.html). The page asks the server what has changed every
// couple of seconds in a live draft, less often over days. Tapping a player chooses him; the bar at the bottom acts.

const line = `1px solid ${colors.border}`;
const VIEWS = [['players', 'Players'], ['wishlist', 'Wishlist'], ['squads', 'Squads']];

/** The time left on this turn, redrawn on its own so the list isn't. `skew`: the server's clock minus this one. */
const Clock = ({ due, skew, live, mine }) => {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), live ? 250 : 15000); return () => clearInterval(t); }, [live]);
  const left = new Date(due).getTime() - now - skew;
  return (
    <Box sx={{ textAlign: 'right', flex: 'none' }}>
      <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: live ? 31 : 24, lineHeight: 1.05, fontVariantNumeric: 'tabular-nums', color: live && left < 11000 && mine ? red : mine ? colors.accent : colors.textMed }}>{timeLeft(left, live)}</Box>
      <Box sx={{ fontSize: 13, color: colors.textLo, mt: 0.25 }}>{left <= 0 ? 'time’s up' : 'left'}</Box>
    </Box>
  );
};

const Star = ({ on }) => (
  <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><path d="M11 3l2.4 5.1 5.6.7-4.1 3.8 1.1 5.5-5-2.8-5 2.8 1.1-5.5L3 8.8l5.6-.7z" fill={on ? colors.accent : 'none'} stroke={on ? colors.accent : colors.textFaint} strokeWidth="1.6" strokeLinejoin="round" /></svg>
);

const Row = React.memo(({ player: p, on, dim, wished, onTap, onWish }) => (
  <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 44px', alignItems: 'center', borderBottom: line, bgcolor: on ? colors.surface2 : 'transparent' }}>
    <Tap aria-pressed={on} onClick={() => onTap(p.id)} sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 52px', columnGap: 1, alignItems: 'center', minHeight: 62, py: '6px', color: dim ? colors.textLo : colors.textHi }}>
      <span style={{ minWidth: 0 }}>
        <Box component="span" sx={{ display: 'block', fontSize: 16, fontWeight: 600, lineHeight: 1.25, color: on ? colors.accent : 'inherit' }}>{p.name}</Box>
        <Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{ROLE_NAMES[p.role][0]}, {p.team}</Box>
        <Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{p.matches ? `${p.matches} ${p.matches === 1 ? 'match' : 'matches'}${lastYear(p) ? `: ${lastYear(p)}` : ''}` : 'No big-league matches in 2026'}</Box>
      </span>
      <Box component="span" sx={{ textAlign: 'right', fontFamily: fonts.display, fontWeight: 700, fontSize: 18, color: p.impact < 0 ? red : 'inherit' }}>{signed(p.impact)}</Box>
    </Tap>
    <Tap aria-pressed={wished} aria-label={`${wished ? 'Take' : 'Put'} ${p.name} ${wished ? 'off' : 'on'} your wishlist`} onClick={() => onWish(p.id)} sx={{ width: 44, height: 62, display: 'grid', placeItems: 'center' }}><Star on={wished} /></Tap>
  </Box>
));

const DraftPage = () => {
  const { id } = useParams();
  const { status, open, user } = useAccount();
  const phone = useMediaQuery('(max-width:899.95px)');
  const [d, setD] = useState(null);
  const [skew, setSkew] = useState(0);
  const [players, setPlayers] = useState(null);
  const [failed, setFailed] = useState('');
  const [offline, setOffline] = useState(false);
  const [picked, setView] = useState(null);
  const [role, setRole] = useState('');
  const [query, setQuery] = useState('');
  const [chosen, setChosen] = useState(null);
  const [whose, setWhose] = useState(null);
  const [problem, setProblem] = useState('');
  const [said, setSaid] = useState('');
  const [busy, setBusy] = useState(false);
  const seen = useRef('');
  const asked = useRef(0);
  const signedIn = Boolean(user);
  const path = `/leagues/${encodeURIComponent(id)}/draft`;

  const take = useCallback((next, call) => {
    if (call < asked.current) return; // an older answer, overtaken by something this person did
    setSkew(new Date(next.now).getTime() - Date.now());
    setOffline(false);
    if (next.same) return;
    seen.current = next.version;
    setD(next);
  }, []);
  const look = useCallback(async () => {
    const call = asked.current;
    try { take(await fantasyApi(`${path}${seen.current ? `?seen=${encodeURIComponent(seen.current)}` : ''}`), call); } catch (e) {
      if (e.status === 404 || e.status === 422) setFailed('You aren’t in this league. Ask a friend in it for the invite link.');
      else setOffline(true);
    }
  }, [path, take]);
  const send = async (action, body) => {
    asked.current += 1;
    const call = asked.current;
    setProblem('');
    try { take(await fantasyApi(`${path}/${action}`, body), call); return true; } catch (e) { setProblem(e.message); look(); return false; }
  };

  useEffect(() => { if (signedIn) look(); }, [signedIn, look]);
  const every = !d || d.finished ? 0 : d.started && isLive(d.clock) ? 2000 : 15000;
  useEffect(() => {
    if (!every) return undefined;
    const tick = () => { if (!document.hidden) look(); };
    const timer = setInterval(tick, every);
    document.addEventListener('visibilitychange', tick);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', tick); };
  }, [every, look]);

  const key = d?.tournament.key;
  useEffect(() => {
    if (!key) return;
    fetch(`${config.API_URL}/fantasy-players/${key}`).then((r) => (r.ok ? r.json() : Promise.reject(new Error()))).then((x) => setPlayers(x.players)).catch(() => setOffline(true));
  }, [key]);

  const mine = Boolean(d?.started) && !d.finished && d.on === d.me;
  useEffect(() => { document.title = `${mine ? 'Your pick' : d?.finished ? 'Draft over' : 'Draft'} · Hindsight`; if (mine) navigator.vibrate?.(200); }, [mine, d?.finished]);

  const byId = useMemo(() => new Map((players || []).map((p) => [p.id, p])), [players]);
  const owner = useMemo(() => new Map((d?.picks || []).map((p) => [p.pid, p.member])), [d]);
  const labels = useMemo(() => distinctNames((d?.picks || []).map((p) => byId.get(p.pid)).filter(Boolean)), [d, byId]);
  const wishes = useMemo(() => (d?.wishlist || []).filter((p) => byId.has(p) && !owner.has(p) && !byId.get(p).gone), [d, byId, owner]);
  const setWishes = useCallback((next) => { setD((x) => ({ ...x, wishlist: next })); send('seat', { wishlist: next }); }, [path]); // eslint-disable-line react-hooks/exhaustive-deps
  const wish = useCallback((pid) => setWishes(wishes.includes(pid) ? wishes.filter((p) => p !== pid) : wishes.concat(pid)), [wishes, setWishes]);
  const tap = useCallback((pid) => { setProblem(''); setSaid(''); setChosen((c) => (c === pid ? null : pid)); }, []);
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (players || []).filter((p) => !owner.has(p.id) && !p.gone && (!role || p.role === role) && (!q || `${p.name} ${p.team}`.toLowerCase().includes(q)));
  }, [players, owner, role, query]);

  if (status === 'ready' && !signedIn) return <FantasyPage title="Sign in to see the draft">{open && <SignIn next={`/fantasy/league/${id}/draft`} />}</FantasyPage>;
  if (failed) return <FantasyPage title="This draft didn’t open"><Text>{failed}</Text><Button component={Link} to="/fantasy" sx={{ ...quietButton, color: colors.accent, mt: 1 }}>Your leagues</Button></FantasyPage>;
  if (!d || !players) return <FantasyPage title={offline || status === 'error' ? 'The draft didn’t load' : 'Opening the draft'}><Text>{offline || status === 'error' ? 'Check your connection. We’ll keep trying.' : 'Loading'}</Text></FantasyPage>;
  if (!d.started) return <Navigate to={`/fantasy/league/${id}`} replace />;

  const live = isLive(d.clock);
  const view = d.finished && picked !== 'players' ? 'squads' : picked || 'players';
  const news = draftNews(d);
  const me = d.people.find((p) => p.member === d.me);
  const pick = byId.get(chosen);
  const free = pick && !owner.has(pick.id);
  const why = free && !d.finished ? whyNot(d, pick) : '';
  const shown = whose ?? d.me;
  const squad = d.picks.filter((p) => p.member === shown).map((p) => ({ ...byId.get(p.pid), auto: p.auto })).filter((p) => p.id);
  const draft = async () => {
    setBusy(true);
    if (await send('pick', { player: pick.id })) { setSaid(`${pick.name} is yours.`); setChosen(null); }
    setBusy(false);
  };
  const remind = async () => {
    const url = `${window.location.origin}/fantasy/league/${id}/draft`;
    const text = `${teamOf(d, d.on)}, it’s your pick in ${d.league.name}:`;
    try { if (navigator.share) { await navigator.share({ text, url }); return; } } catch (e) { if (e?.name === 'AbortError') return; }
    try { await navigator.clipboard.writeText(`${text} ${url}`); setSaid('Reminder copied. Paste it to them.'); } catch { setSaid('Tell them it’s their pick.'); }
  };

  return (
    <Box component="main" sx={{ maxWidth: 640, mx: 'auto', px: { xs: 1, sm: 0 }, pt: 1, pb: '150px', color: colors.textHi }}>
      <Box sx={{ fontSize: 14, color: colors.textLo, overflowWrap: 'anywhere' }}>{d.league.name}</Box>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 2, mt: 0.5 }}>
        <Box sx={{ minWidth: 0 }}>
          <Box component="h1" sx={{ m: 0, fontFamily: fonts.display, fontWeight: 700, fontSize: 27, lineHeight: 1.15, overflowWrap: 'anywhere' }}>{news.title}</Box>
          <Box sx={{ mt: 0.5, fontSize: 15, color: colors.textLo }}>{news.hint}</Box>
        </Box>
        {!d.finished && <Clock due={d.due_at} skew={skew} live={live} mine={mine} />}
      </Box>
      {offline && <Problem>No connection. We’ll keep trying.</Problem>}
      {d.finished && (
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: '8px 24px', mt: 2 }}>
          {!d.tournament.practice && <Button component={Link} to={`/fantasy/league/${id}/lineup`} sx={mainButton}>Set your lineup</Button>}
          <Button component={Link} to={`/fantasy/league/${id}`} sx={d.tournament.practice ? mainButton : { ...quietButton, color: colors.accent }}>See the table</Button>
        </Box>
      )}
      {!d.finished && me?.autopilot && (
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 2, mt: 1.5, py: 0.5, borderTop: line, borderBottom: line }}>
          <Box sx={{ fontSize: 15, color: colors.textMed }}>We’re picking for you: your wishlist first, then the best left.</Box>
          <Button onClick={() => send('seat', { autopilot: false })} sx={{ ...quietButton, flex: 'none', color: colors.accent }}>I’ll pick</Button>
        </Box>
      )}

      {!d.finished && (
        <Box component="ol" aria-label="This round" sx={{ listStyle: 'none', p: 0, m: 0, mt: 2, display: 'grid', gridTemplateColumns: `repeat(${d.seats.length}, minmax(0,1fr))`, gap: 1 }}>
          {thisRound(d).map((s) => (
            <Box component="li" key={s.turn} aria-current={s.turn === d.turn ? 'step' : undefined} sx={{ borderTop: `3px solid ${s.turn === d.turn ? colors.accent : s.turn < d.turn ? colors.textFaint : colors.borderStrong}`, pt: '6px', minHeight: 48 }}>
              <Box sx={{ fontSize: 13, fontWeight: 600, lineHeight: 1.2, color: s.member === d.me ? colors.accent : colors.textHi, overflow: 'hidden', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflowWrap: 'anywhere' }}>{s.member === d.me ? 'You' : teamOf(d, s.member)}</Box>
              <Box sx={{ mt: '3px', fontSize: 13, lineHeight: 1.2, color: colors.textLo, overflow: 'hidden', textOverflow: 'ellipsis' }}>{s.pick ? labels.get(s.pick) || '' : s.turn === d.turn ? 'Picking' : s.turn < d.turn ? 'No pick' : ''}</Box>
            </Box>
          ))}
        </Box>
      )}
      {!d.finished && !live && !mine && <Button onClick={remind} sx={{ ...quietButton, color: colors.accent }}>Remind {teamOf(d, d.on)}</Button>}

      <Box role="tablist" aria-label="Draft" sx={{ display: 'flex', gap: 3, mt: 2, borderBottom: line }}>
        {VIEWS.filter(([k]) => !d.finished || k !== 'wishlist').map(([k, label]) => (
          <Tap key={k} role="tab" aria-selected={view === k} onClick={() => setView(k)} sx={{ minHeight: 48, mb: '-1px', fontSize: 15, fontWeight: 600, color: view === k ? colors.textHi : colors.textLo, borderBottom: `2px solid ${view === k ? colors.accent : 'transparent'}` }}>{label}{k === 'wishlist' && wishes.length ? ` ${wishes.length}` : ''}</Tap>
        ))}
      </Box>

      {view === 'players' && (
        <>
          <InputBase value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a player or team" type="search" fullWidth inputProps={{ 'aria-label': 'Find a player or team' }}
            sx={{ mt: 1.5, minHeight: 44, px: 1.5, borderRadius: '10px', bgcolor: colors.surface3, color: colors.textHi, fontSize: 16 }} />
          <Box role="group" aria-label="Role" sx={{ display: 'flex', gap: 2.5, overflowX: 'auto', scrollbarWidth: 'none' }}>
            {['', ...ROLE_ORDER].map((r) => <Tap key={r || 'all'} aria-pressed={role === r} onClick={() => setRole(r)} sx={{ flex: 'none', minWidth: 28, minHeight: 44, fontSize: 15, fontWeight: 600, color: role === r ? colors.accent : colors.textLo }}>{r ? ROLE_NAMES[r][1] : 'All'}</Tap>)}
          </Box>
          <Box aria-hidden="true" sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 52px 44px', columnGap: 1, fontSize: 13, color: colors.textLo, pb: '4px', borderBottom: line }}><span>In 2026’s big leagues and T20Is</span><Box sx={{ textAlign: 'right' }}>Impact</Box><Box sx={{ textAlign: 'center' }}>Wish</Box></Box>
          {rows.map((p) => <Row key={p.id} player={p} on={chosen === p.id} dim={!d.finished && Boolean(whyNot(d, p))} wished={wishes.includes(p.id)} onTap={tap} onWish={wish} />)}
          {!rows.length && <Text>Nobody left matches that.</Text>}
        </>
      )}

      {view === 'wishlist' && (
        <>
          <Text>If your time runs out, we pick the first player here you can still have. With nobody here, we pick the best left. Only you can see this.</Text>
          {wishes.length ? (
            <Box component="ol" sx={{ listStyle: 'none', p: 0, m: 0, mt: 1.5 }}>
              {wishes.map((pid, i) => (
                <Box component="li" key={pid} sx={{ display: 'grid', gridTemplateColumns: '26px minmax(0,1fr) 44px 44px 44px', alignItems: 'center', minHeight: 56, borderTop: line }}>
                  <Box sx={{ color: colors.textLo, fontSize: 15 }}>{i + 1}</Box>
                  <Tap onClick={() => tap(pid)} sx={{ minHeight: 48, minWidth: 0 }}>
                    <Box component="span" sx={{ display: 'block', fontSize: 16, fontWeight: 600, color: chosen === pid ? colors.accent : 'inherit' }}>{byId.get(pid).name}</Box>
                    <Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{ROLE_NAMES[byId.get(pid).role][0]}, {byId.get(pid).team}</Box>
                  </Tap>
                  {[-1, 1].map((by) => (
                    <Tap key={by} disabled={i + by < 0 || i + by >= wishes.length} aria-label={`Move ${byId.get(pid).name} ${by < 0 ? 'up' : 'down'}`} onClick={() => setWishes(moved(wishes, i, by))} sx={{ width: 44, height: 44, display: 'grid', placeItems: 'center', color: colors.textMed, '&:disabled': { opacity: 0.25 } }}>
                      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d={by < 0 ? 'M4 11l5-5 5 5' : 'M4 7l5 5 5-5'} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
                    </Tap>
                  ))}
                  <Tap aria-label={`Take ${byId.get(pid).name} off your wishlist`} onClick={() => wish(pid)} sx={{ width: 44, height: 44, display: 'grid', placeItems: 'center' }}><Star on /></Tap>
                </Box>
              ))}
            </Box>
          ) : <Text>Tap the star beside a player to add him.</Text>}
          {!d.finished && !me?.autopilot && (
            <Box sx={{ mt: 3 }}>
              <Heading>Can’t be here?</Heading>
              <Text>We can pick for you the moment each turn comes, so nobody waits.</Text>
              <Button onClick={() => send('seat', { autopilot: true })} sx={{ ...quietButton, color: colors.accent }}>Pick for me</Button>
            </Box>
          )}
        </>
      )}

      {view === 'squads' && (
        <>
          <Box role="group" aria-label="Whose squad" sx={{ display: 'flex', gap: 2.5, overflowX: 'auto', scrollbarWidth: 'none' }}>
            {d.people.map((p) => <Tap key={p.member} aria-pressed={shown === p.member} onClick={() => setWhose(p.member)} sx={{ flex: 'none', minHeight: 48, fontSize: 15, fontWeight: 600, color: shown === p.member ? colors.accent : colors.textLo }}>{p.member === d.me ? 'You' : p.team_name}</Tap>)}
          </Box>
          <Text sx={{ mt: 0 }}>{squad.length} of {d.rounds} players.{!d.finished && d.people.find((p) => p.member === shown)?.autopilot && shown !== d.me ? ' We’re picking for them.' : ''}</Text>
          {ROLE_ORDER.map((r) => {
            const these = squad.filter((p) => p.role === r);
            return these.length > 0 && (
              <Box key={r} sx={{ mt: 2 }}>
                <Box sx={{ fontSize: 15, fontWeight: 600, color: colors.textLo, pb: 0.5 }}>{these.length} {ROLE_NAMES[r][these.length === 1 ? 0 : 1].toLowerCase()}</Box>
                {these.map((p) => (
                  <Box key={p.id} sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 52px', alignItems: 'center', minHeight: 48, borderTop: line }}>
                    <Box sx={{ minWidth: 0 }}><Box sx={{ fontSize: 16, fontWeight: 600 }}>{p.name}</Box><Box sx={{ fontSize: 13, color: colors.textLo }}>{p.team}{p.gone ? '. Out of the tournament' : p.auto ? '. Picked automatically' : ''}</Box></Box>
                    <Box sx={{ textAlign: 'right', fontFamily: fonts.display, fontWeight: 700, fontSize: 18, color: p.impact < 0 ? red : 'inherit' }}>{signed(p.impact)}</Box>
                  </Box>
                ))}
              </Box>
            );
          })}
        </>
      )}
      <Text sx={{ fontSize: 14, color: colors.textLo, mt: 3 }}>{live ? `${clockWords(d.clock)} a pick.` : `${clockWords(d.clock)} a pick. The clock stops from midnight to 8 am in India.`} Impact is the runs a player added or saved for his side.</Text>

      {!d.finished && (
        <Box sx={{ position: 'fixed', left: 0, right: 0, bottom: phone ? `calc(${MOBILE_NAV_HEIGHT}px + env(safe-area-inset-bottom, 0px))` : 0, zIndex: 3, bgcolor: colors.surface1, borderTop: `1px solid ${colors.borderStrong}` }}>
          <Box sx={{ maxWidth: 640, mx: 'auto', px: 2, py: 1.25, minHeight: 70, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1.5 }}>
            <Box role="status" sx={{ flex: 1, minWidth: 0, fontSize: 15, lineHeight: 1.35, color: problem ? red : colors.textHi }}>
              {problem || (pick && !free ? `${pick.name} has gone to ${owner.get(pick.id) === d.me ? 'you' : teamOf(d, owner.get(pick.id))}.` : pick ? why || pick.name : said || (mine ? 'Your turn. Tap a player.' : wishes.length ? `First on your wishlist: ${byId.get(wishes[0]).name}` : 'Star the players you want while you wait.'))}
            </Box>
            {free && !mine && !wishes.includes(pick.id) && <Button onClick={() => wish(pick.id)} sx={{ ...mainButton, flex: 'none' }}>Add to wishlist</Button>}
            {free && mine && !why && <Button disabled={busy} onClick={draft} sx={{ ...mainButton, flex: 'none' }}>Draft him</Button>}
          </Box>
        </Box>
      )}
    </Box>
  );
};

export default DraftPage;
