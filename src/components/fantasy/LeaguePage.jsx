import React, { useCallback, useEffect, useState } from 'react';
import { Box, Button } from '@mui/material';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { useAccount } from '../../utils/account';
import { dayTab } from '../../utils/fantasyDays';
import { ordered, signed1, verdict } from '../../utils/fantasyTable';
import { raceLine } from '../look/raceLine';
import '../look/look.css';
import DraftLobby from './DraftLobby';
import { FantasyPage, Field, Heading, LeagueNav, Problem, SignIn, Text, fantasyApi, mainButton, quietButton } from './fantasyUi';

// One league: the table with both scores, the invite link, and who is in it (FANTASY_PLAN.md F6; layout from
// docs/fantasy-ui/Main.dc.html).

const COLUMNS = '22px minmax(0,1fr) 68px 60px 16px';

const Invite = ({ league, onNewLink }) => {
  const [said, setSaid] = useState('');
  const about = league.draft ? `Draft against me in ${league.name} on Hindsight, for ${league.draft.tournament}:` : `Join my Hindsight fantasy league, ${league.name}. Pick 11 for all of 2027:`;
  const link = `${window.location.origin}/fantasy/join/${league.code}`;
  const share = async () => {
    setSaid('');
    try {
      if (navigator.share) { await navigator.share({ title: `Join ${league.name}`, text: about, url: link }); return; }
    } catch (e) { if (e?.name === 'AbortError') return; }
    try { await navigator.clipboard.writeText(link); setSaid('Link copied. Paste it to your friends.'); } catch { setSaid('Copy the link above and send it to your friends.'); }
  };
  return (
    <Box sx={{ mt: 4 }}>
      <Heading>Invite friends</Heading>
      <Text sx={{ overflowWrap: 'anywhere', userSelect: 'all' }}>{link.replace(/^https?:\/\//, '')}</Text>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: '8px 24px', mt: 1.5 }}>
        <Button onClick={share} sx={mainButton}>Send the link</Button>
        {onNewLink && <Button onClick={() => onNewLink().then((ok) => ok && setSaid('The old link has stopped working.'))} sx={quietButton}>Make a new link</Button>}
      </Box>
      <Box role="status" sx={{ mt: 1, fontSize: 15, color: colors.textMed }}>{said}</Box>
    </Box>
  );
};

/** The race so far, once there are two match days. A tap on a name under it writes that team's line. */
const Race = ({ rows }) => {
  const [shown, setShown] = useState(null);
  const picture = raceLine(rows, shown);
  if (!picture || rows.filter((r) => r.line?.length).length < 2) return null;
  return (
    <Box className="hs" data-look="night" sx={{ mt: 3, '&&': { background: 'none', fontFamily: 'inherit' } }}>
      <Heading>The race</Heading>
      <Box className="hs-pic" sx={{ mt: 1.5, maxWidth: 520 }} dangerouslySetInnerHTML={{ __html: picture }} />
      {rows.length > 3 && <Box sx={{ display: 'flex', flexWrap: 'wrap', columnGap: 2 }}>
        {rows.filter((r) => r.line?.length && !r.you).map((r) => (
          <button key={r.member} type="button" aria-pressed={shown === r.member} onClick={() => setShown(shown === r.member ? null : r.member)}
            style={{ minHeight: 44, fontSize: 14, fontWeight: 600, color: shown === r.member ? 'var(--p1-t)' : 'var(--lo)' }}>{r.team_name}</button>
        ))}
      </Box>}
    </Box>
  );
};

const LeaguePage = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const { status, open, user } = useAccount();
  const [league, setLeague] = useState(null);
  const [gone, setGone] = useState('');
  const [by, setBy] = useState('impact');
  const [managing, setManaging] = useState(false);
  const [sure, setSure] = useState(null); // 'leave' or a member id waiting for a second tap
  const [name, setName] = useState('');
  const [problem, setProblem] = useState('');
  const signedIn = Boolean(user);

  const load = useCallback(() => fantasyApi(`/leagues/${encodeURIComponent(id)}`).then((l) => { setLeague(l); setName(l.table.find((r) => r.you).team_name); setGone(''); })
    .catch((e) => setGone(e.status === 404 || e.status === 422 ? 'You aren’t in this league. Ask a friend in it for the invite link.' : 'Check your connection and reload the page.')), [id]);
  useEffect(() => { if (signedIn) load(); }, [signedIn, load]);
  useEffect(() => { document.title = league ? `${league.name} · Hindsight` : 'League · Hindsight'; }, [league]);

  // Before a draft: friends arriving, and the draft starting, show up by themselves.
  const waiting = Boolean(league?.draft && !league.draft.started);
  useEffect(() => {
    if (!waiting) return undefined;
    const t = setInterval(() => { if (!document.hidden && !managing) load(); }, 4000);
    return () => clearInterval(t);
  }, [waiting, managing, load]);

  const act = async (action, body = {}) => {
    setProblem('');
    setSure(null);
    try { await fantasyApi(`/leagues/${id}/${action}`, body); if (action !== 'leave') await load(); return true; } catch (e) { setProblem(e.message); return false; }
  };

  if (status === 'error') return <FantasyPage title="The league didn’t load"><Text>Check your connection and reload the page.</Text></FantasyPage>;
  if (status === 'ready' && !signedIn) return <FantasyPage title="Sign in to see your league">{open && <SignIn next={`/fantasy/league/${id}`} />}</FantasyPage>;
  if (gone) return <FantasyPage nav="leagues" title="This league didn’t open"><Text>{gone}</Text><Button component={Link} to="/fantasy" sx={{ ...quietButton, color: colors.accent, mt: 1 }}>Your leagues</Button></FantasyPage>;
  if (league?.draft?.started && !league.draft.finished) return <Navigate to={`/fantasy/league/${id}/draft`} replace />;
  if (!league) return <FantasyPage title="Opening the league"><Text>Loading</Text></FantasyPage>;

  const started = Date.now() >= new Date(`${league.starts}T00:00:00+05:30`).getTime();
  const me = league.table.find((r) => r.you);
  const sortButton = (key, label) => (
    <Box component="button" type="button" aria-pressed={by === key} onClick={() => setBy(key)}
      sx={{ minHeight: 44, border: 0, p: 0, background: 'none', font: 'inherit', fontSize: 14, fontWeight: 600, textAlign: 'right', cursor: 'pointer', color: by === key ? colors.accent : colors.textLo, '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>{label}</Box>
  );
  return (
    <FantasyPage nav={league.draft?.finished ? <LeagueNav id={id} here="table" /> : 'leagues'}
      title={waiting ? (league.table.length === 1 ? 'Now invite your friends' : league.runs ? 'Start the draft when everyone’s in' : 'The draft hasn’t started yet') : league.draft && !started ? 'The squads are set' : verdict(league.table, started)}>
      <Text sx={{ mt: 0.5, color: colors.textLo, fontSize: 15, overflowWrap: 'anywhere' }}>{league.name}{waiting ? `. ${league.draft.tournament}, ${league.table.length} of up to ${league.draft.most} people in.` : started ? '' : `. ${league.draft ? league.draft.tournament : 'The game'} starts on ${new Date(`${league.starts}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', timeZone: 'UTC' })}.`}</Text>
      {waiting && !league.runs && league.table.length > 1 && <Text>{league.table.find((r) => r.runs)?.team_name} starts it. This page moves on by itself when they do.</Text>}
      {waiting && <DraftLobby league={league} onStart={async (clock) => { await fantasyApi(`/leagues/${id}/draft/start`, { clock }); navigate(`/fantasy/league/${id}/draft`); }} />}
      {league.draft?.finished && <Button component={Link} to={`/fantasy/league/${id}/draft`} sx={{ ...quietButton, color: colors.accent }}>See the draft</Button>}
      {!me.picked && !league.draft && <Button component={Link} to="/fantasy/pick" sx={{ ...mainButton, mt: 2 }}>Pick your 11</Button>}

      {!waiting && <><Box sx={{ mt: 1.5 }}>
        <Box sx={{ display: 'grid', gridTemplateColumns: COLUMNS, columnGap: 1, alignItems: 'center', fontSize: 14, color: colors.textLo }}>
          <span /><span>Team</span>{sortButton('impact', 'Impact')}{sortButton('classic', 'Classic')}
        </Box>
        {ordered(league.table, by).map((r) => {
          const opens = r.picked && (started || r.you || Boolean(league.draft));
          return (
          <Box key={r.member} component={opens ? Link : 'div'} to={opens ? `/fantasy/league/${id}/team/${r.member}` : undefined}
            sx={{ display: 'grid', gridTemplateColumns: COLUMNS, columnGap: 1, alignItems: 'center', minHeight: 60, py: 0.75, borderTop: `1px solid ${colors.border}`, color: 'inherit', textDecoration: 'none' }}>
            <Box sx={{ fontSize: 15, color: colors.textLo }}>{r.rank || ''}</Box>
            <Box sx={{ minWidth: 0 }}>
              <Box sx={{ fontSize: 16, fontWeight: 600, overflowWrap: 'anywhere', color: r.you ? colors.accent : colors.textHi }}>{r.team_name}</Box>
              <Box sx={{ fontSize: 13, color: colors.textLo }}>{r.picked && r.recent ? `${dayTab(r.recent.day)}: ${signed1(r.recent.impact)}`
                : [r.runs ? (r.you ? 'You run the league' : 'Runs the league') : r.you && 'You', !r.picked && 'No 11 yet'].filter(Boolean).join('. ')}</Box>
            </Box>
            <Box sx={{ textAlign: 'right', fontFamily: fonts.display, fontWeight: 700, fontSize: by === 'impact' ? 20 : 16, color: r.picked ? (r.impact < 0 ? '#ef6a6e' : colors.textHi) : colors.textFaint }}>{signed1(r.impact)}</Box>
            <Box sx={{ textAlign: 'right', fontSize: by === 'classic' ? 18 : 15, fontWeight: by === 'classic' ? 700 : 400, color: r.picked ? colors.textMed : colors.textFaint }}>{Math.round(r.classic).toLocaleString('en-IN')}</Box>
            {opens ? <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5L10.5 8 6 12.5" fill="none" stroke={colors.textLo} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg> : <span />}
          </Box>
          );
        })}
      </Box>
      {by === 'impact' && <Race rows={league.table} />}
      <Text sx={{ fontSize: 14, color: colors.textLo }}>Impact decides the winner: runs your players added or saved for their side. Classic is the usual fantasy points for runs, wickets and catches. Scores update every morning.</Text></>}

      {(!league.draft || waiting) && <Invite league={league} onNewLink={league.runs ? () => act('link') : null} />}

      <Box sx={{ mt: 4, borderTop: `1px solid ${colors.border}`, pt: 1 }}>
        <Button onClick={() => { setManaging(!managing); setSure(null); setProblem(''); }} aria-expanded={managing} sx={quietButton}>{managing ? 'Close settings' : 'League settings'}</Button>
        {managing && (
          <>
            <form onSubmit={(e) => { e.preventDefault(); act('name', { team_name: name }); }}>
              <Field label="Your team’s name" value={name} onChange={setName} />
              <Button type="submit" disabled={!name.trim() || name.trim() === me.team_name} sx={{ ...mainButton, mt: 1.5 }}>Save the name</Button>
            </form>
            {league.runs && league.table.length > 1 && (
              <Box sx={{ mt: 3 }}>
                <Heading>Remove someone</Heading>
                {league.table.filter((r) => !r.you).map((r) => (
                  <Box key={r.member} sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 2, minHeight: 48 }}>
                    <Box sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>{r.team_name}</Box>
                    <Button onClick={() => (sure === r.member ? act('remove', { member: r.member }) : setSure(r.member))} sx={{ ...quietButton, flex: 'none', color: sure === r.member ? '#ef6a6e' : colors.textMed }}>{sure === r.member ? 'Yes, remove them' : 'Remove'}</Button>
                  </Box>
                ))}
                <Text sx={{ fontSize: 14, color: colors.textLo }}>Removing someone also changes the invite link.</Text>
              </Box>
            )}
            <Box sx={{ mt: 3 }}>
              {sure === 'leave' && <Text>{league.table.length === 1 ? 'You’re the only one here, so this deletes the league.' : `${!league.draft ? 'Your 11 stays yours, but you’ll need the link to come back.' : waiting ? 'You’ll need the link to come back.' : 'Your players go back to the free list, and you can’t come back.'}${league.runs ? ' Whoever joined after you will run the league.' : ''}`}</Text>}
              <Button onClick={async () => { if (sure !== 'leave') setSure('leave'); else if (await act('leave')) navigate('/fantasy', { replace: true }); }} sx={{ ...quietButton, color: '#ef6a6e' }}>{sure === 'leave' ? 'Yes, leave' : 'Leave the league'}</Button>
            </Box>
          </>
        )}
        <Problem>{problem}</Problem>
      </Box>
    </FantasyPage>
  );
};

export default LeaguePage;
