import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Box, Button, InputBase, Link, Typography } from '@mui/material';
import useMediaQuery from '@mui/material/useMediaQuery';
import { Link as RouterLink, useSearchParams } from 'react-router-dom';
import config from '../../config';
import { colors, fonts } from '../../theme/hindsightDark';
import { MOBILE_NAV_HEIGHT } from '../nav/navMetrics';
import { inAppBrowser, openOutsideUrl, signInUrl, useAccount } from '../../utils/account';
import { ROLES, SIZE, canAdd, preparePool, rulesFor, validate } from '../../utils/fantasyRules';
import { ROLE_NAMES, ROLE_ORDER, SEASON_SORTS, SORTS, creditsLeft, distinctNames, fillRest, guide, lastYear, readDraft, readInvite, sameTeam,
  saveAfterSignIn, signed, slotsFor, takeSaveAfterSignIn, toPlayer, writeDraft, writeInvite } from '../../utils/fantasyPicker';
import { FantasyNav, Field } from './fantasyUi';

// Pick 11 for the year game (FANTASY_PLAN.md F5; layout from docs/fantasy-ui/Pick.dc.html). The rules answer each tap in the
// browser; the server checks again on save. Anyone can pick; signing in is only for saving. Somebody who came from an invite
// names their team at the save, and joins the league the moment the 11 is in.

const RULES = rulesFor('year');
const PAGE = 50;
const HERE = '/fantasy/pick';
const reset = { border: 0, background: 'none', p: 0, m: 0, font: 'inherit', color: 'inherit', textAlign: 'left', cursor: 'pointer',
  '&:focus-visible': { outline: `2px solid ${colors.accent}`, outlineOffset: '2px' }, '&:disabled': { cursor: 'default' } };
const Tap = React.forwardRef(({ sx, ...props }, ref) => <Box ref={ref} component="button" type="button" sx={{ ...reset, ...sx }} {...props} />);
const main = { minHeight: 48, borderRadius: '10px', textTransform: 'none', fontSize: 16, fontWeight: 600, px: 2.5, whiteSpace: 'nowrap',
  bgcolor: colors.accent, color: colors.bg, '&:hover': { bgcolor: colors.accentHover }, '&.Mui-disabled': { bgcolor: colors.surface3, color: colors.textLo } };
const quiet = { minHeight: 48, textTransform: 'none', fontSize: 16, fontWeight: 600, color: colors.textMed };

const api = async (path, options = {}) => {
  const res = await fetch(`${config.API_URL}${path}`, { credentials: 'include', ...options });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(typeof body.detail === 'string' ? body.detail : ''), { status: res.status });
  return body;
};

const Spot = ({ spot, name, onDrop, onChoose }) => {
  const { player, role } = spot;
  const line = player ? colors.accent : role ? colors.textFaint : colors.borderStrong;
  return (
    <Tap disabled={!player && !role} onClick={() => (player ? onDrop(player) : onChoose(role))}
      aria-label={player ? `Drop ${player.name}` : role ? `Choose ${ROLES[role].one}` : 'Open spot, any role'}
      sx={{ minHeight: 48, minWidth: 0, pt: '5px', borderTop: `2px solid ${line}` }}>
      <Box component="span" sx={{ display: 'block', fontSize: 14, fontWeight: 600, lineHeight: 1.2, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', color: player ? colors.textHi : colors.textMed }}>
        {player ? name : role ? ROLE_NAMES[role][0] : 'Any role'}
      </Box>
      <Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{player ? player.price.toFixed(1) : role ? 'Needed' : 'Open'}</Box>
    </Tap>
  );
};

// The team sheet: one line a player, Impact as a bar from a shared zero line. Tap a line to drop him, or an open one to fill it.
const LOSS = '#ef6a6e';
const line = { display: 'grid', gridTemplateColumns: '18px minmax(0,1fr) 116px 36px 14px', columnGap: '8px', alignItems: 'center' };
const SheetLine = ({ spot, number, value, most, onDrop, onChoose }) => {
  const { player: p, role } = spot;
  const width = p ? Math.max(1, (Math.abs(value) / most) * 34) : 0;
  return (
    <Tap disabled={!p && !role} onClick={() => (p ? onDrop(p) : onChoose(role))}
      aria-label={p ? `Drop ${p.name}, Impact ${signed(value)}, ${p.price.toFixed(1)} credits` : role ? `Choose ${ROLES[role].one}` : 'Open spot, any role'}
      sx={{ ...line, width: '100%', minHeight: { xs: 44, md: 36 }, borderTop: `1px solid ${colors.border}`, fontSize: 15 }}>
      <Box component="span" sx={{ fontSize: 13, color: colors.textLo }}>{number}</Box>
      <Box component="span" sx={{ fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', color: p ? colors.textHi : colors.textLo }}>
        {p ? p.name : role ? ROLE_NAMES[role][0] : 'Any role'}
      </Box>
      {p ? (
        <Box component="span" sx={{ position: 'relative', height: 20, '&::before': { content: '""', position: 'absolute', left: '50%', top: -8, bottom: -8, borderLeft: `1px solid ${colors.borderStrong}` } }}>
          <Box component="span" sx={{ position: 'absolute', top: 4, height: 12, borderRadius: '2px', width, bgcolor: value < 0 ? LOSS : colors.accent, ...(value < 0 ? { right: '50%' } : { left: '50%' }) }} />
          <Box component="span" sx={{ position: 'absolute', top: 0, lineHeight: '20px', fontSize: 13, fontWeight: 600, ...(value < 0 ? { left: 'calc(50% + 6px)' } : { right: 'calc(50% + 6px)' }) }}>{signed(value)}</Box>
        </Box>
      ) : <Box component="span" sx={{ fontSize: 13, color: colors.textLo, textAlign: 'center' }}>{role ? 'Needed' : 'Open'}</Box>}
      <Box component="span" sx={{ textAlign: 'right', fontWeight: 600 }}>{p ? p.price.toFixed(1) : ''}</Box>
      {p ? <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 3l8 8M11 3l-8 8" stroke={colors.textLo} strokeWidth="1.6" strokeLinecap="round" /></svg> : <span />}
    </Tap>
  );
};
const TeamSheet = ({ picked, now, onDrop, onChoose }) => {
  const of = (p) => (now ? p.season_impact : p.impact) || 0;
  const most = Math.max(100, ...picked.map((p) => Math.abs(of(p))));
  return (
    <Box role="group" aria-label="Your 11">
      <Box aria-hidden="true" sx={{ ...line, fontSize: 13, color: colors.textLo, pb: '4px' }}>
        <span /><span /><Box component="span" sx={{ textAlign: 'center' }}>Impact, {now ? 2027 : 2026}</Box><Box component="span" sx={{ textAlign: 'right' }}>Price</Box><span />
      </Box>
      {slotsFor(picked).map((spot, i) => <SheetLine key={spot.player ? spot.player.id : `open${i}`} spot={spot} number={i + 1} value={spot.player ? of(spot.player) : 0} most={most} onDrop={onDrop} onChoose={onChoose} />)}
    </Box>
  );
};

const Row = React.memo(({ player: p, on, refusal, showRole, season, onTap }) => {
  const dim = !on && Boolean(refusal);
  const played = season ? p.season_matches : p.matches;
  const impact = season ? p.season_impact : p.impact;
  const did = lastYear(p);
  return (
    <Tap aria-pressed={on} aria-label={`${on ? 'Drop' : 'Pick'} ${p.name}, ${p.price.toFixed(1)} credits`} onClick={() => onTap(p, on, refusal)}
      sx={{ width: '100%', display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 56px 44px 24px', columnGap: '10px', alignItems: 'center', minHeight: 60, py: '6px', borderBottom: `1px solid ${colors.border}`, color: dim ? colors.textLo : colors.textHi }}>
      <span style={{ minWidth: 0 }}>
        <Box component="span" sx={{ display: 'block', fontSize: 16, fontWeight: 600, lineHeight: 1.25 }}>{p.name}</Box>
        <Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{showRole ? `${ROLE_NAMES[p.role][0]}, ` : ''}{p.country}, {played ? `${played} ${played === 1 ? 'match' : 'matches'}` : 'no matches'}</Box>
        {did && <Box component="span" sx={{ display: 'block', fontSize: 13, color: colors.textLo }}>{season ? 'In 2026: ' : ''}{did}</Box>}
      </span>
      <Box component="span" sx={{ textAlign: 'right', fontSize: 15, fontWeight: 600, color: impact < 0 ? LOSS : 'inherit' }}>{signed(impact)}</Box>
      <Box component="span" sx={{ textAlign: 'right', fontFamily: fonts.display, fontWeight: 700, fontSize: 19 }}>{p.price.toFixed(1)}</Box>
      <svg width="24" height="24" viewBox="0 0 22 22" aria-hidden="true">
        <circle cx="11" cy="11" r="10" fill={on ? colors.accent : 'transparent'} stroke={on ? colors.accent : dim ? colors.borderStrong : colors.textFaint} strokeWidth="1.5" />
        <path d={on ? 'M6.5 11.3l3 3 6-6.4' : 'M11 6.8v8.4M6.8 11h8.4'} fill="none" stroke={on ? colors.bg : dim ? colors.textGhost : colors.textMed} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </Tap>
  );
});

const PickPage = () => {
  const account = useAccount();
  const phone = useMediaQuery('(max-width:899.95px)');
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [ids, setIds] = useState(null);
  const [saved, setSaved] = useState(undefined); // undefined: not known yet; null: none; else {players, counts_from}
  const [tab, setTab] = useState('WK');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('price');
  const [shown, setShown] = useState(PAGE);
  const [note, setNote] = useState('');
  const [ask, setAsk] = useState(''); // '' | 'signin' | 'replace'
  const [busy, setBusy] = useState(false);
  const [dropped, setDropped] = useState(null); // the player just taken out, for one tap to put him back
  const [invite, setInvite] = useState(null); // {code, name, go, league}: the league this 11 is being picked for
  const [joined, setJoined] = useState(null); // {id, league, name}
  const joining = useRef(false);
  const listTop = useRef(null);
  const listAt = useRef(null); // where the list starts, and whether the 11 was shown as a sheet
  const scrolled = useRef(null);
  const settled = useRef(false);
  useEffect(() => { document.title = 'Pick your 11 · Hindsight'; }, []);

  const load = () => { setFailed(false); api('/fantasy-players').then(setData).catch(() => setFailed(true)); };
  useEffect(load, []);
  const { players, byId, ready } = useMemo(() => {
    const all = (data?.players || []).map(toPlayer);
    return { players: all, byId: new Map(all.map((p) => [p.id, p])), ready: preparePool(all, RULES) };
  }, [data]);

  // The 11 to start from: one carried in the link (from an in-app browser), else the unsaved one in this browser.
  useEffect(() => {
    if (!data || ids) return;
    const carried = (params.get('team') || '').split(',').map(Number).filter(Boolean);
    const start = (carried.length ? carried : readDraft() || []).filter((id, i, a) => byId.has(id) && a.indexOf(id) === i).slice(0, SIZE);
    setIds(start);
    if (params.get('join')) writeInvite({ code: params.get('join') });
    if (carried.length) { writeDraft(start); setParams({}, { replace: true }); }
  }, [data, ids, byId, params, setParams]);

  const picked = useMemo(() => (ids || []).map((id) => byId.get(id)).filter(Boolean), [ids, byId]);
  const started = Boolean(data) && Date.now() >= new Date(`${data.starts}T00:00:00+05:30`).getTime();
  // Once the saved 11 counts, changes are transfers: measured from the 11 that counts today, so today's can be undone.
  const moving = Boolean(saved?.counting);
  const base = moving ? saved.players.filter((id) => !saved.today?.in.includes(id)).concat(saved.today?.out || []) : [];
  const moves = moving ? (ids || []).filter((id) => !base.includes(id)).length : 0;
  const allowed = moving ? saved.transfers_left + (saved.today?.in.length || 0) : 0;
  const complete = picked.length === SIZE && !validate(picked, RULES).length;
  const isSaved = Boolean(saved) && sameTeam(saved.players, ids || []);

  // A phone picks from the small grid, so the list stays close, and gets the team sheet once there are 11. The swap changes the
  // height above the list: show the finished sheet, and otherwise keep the list still under the finger.
  const full = picked.length === SIZE;
  const sheet = !phone || full;
  useLayoutEffect(() => {
    const at = listTop.current?.previousElementSibling?.getBoundingClientRect().bottom;
    const was = listAt.current;
    if (at === undefined) return;
    if (was && was.sheet !== sheet && window.scrollY > 0) {
      // From where it was before the tap: near the end of the list the browser has already moved for the shorter page.
      window.scrollTo(0, sheet ? 0 : Math.max(0, (scrolled.current ?? window.scrollY) + at + window.scrollY - was.top));
    }
    listAt.current = { sheet, top: at + window.scrollY };
  });

  const change = (next) => {
    scrolled.current = window.scrollY; setIds(next); writeDraft(next.length ? next : null); setAsk(''); setDropped(null); };
  const save = async (replacing) => {
    setBusy(true);
    setNote('');
    try {
      const { team } = await api('/fantasy/team', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ players: ids }) });
      setSaved(team);
      writeDraft(null);
      setAsk('');
      setNote(moving ? (team.today ? 'Done. It counts from tomorrow, and you can undo it until then.' : 'Undone. Your 11 stays as it was.') : replacing ? 'Your saved 11 is updated.' : 'Your 11 is saved.');
    } catch (e) {
      if (e.status === 401) setAsk('signin');
      else setNote(e.message || 'Your 11 didn’t save. It’s still here: check your connection and try again.');
    }
    setBusy(false);
  };

  // Signed in: fetch the saved 11 once, then settle it against the one in this browser.
  const userKey = account.user?.email;
  useEffect(() => {
    if (account.status !== 'ready') return;
    if (!userKey) { setSaved(null); return; }
    api('/fantasy/team', { cache: 'no-store' }).then(({ team }) => setSaved(team)).catch(() => setNote('Your saved 11 didn’t load. Reload the page to see it.'));
  }, [account.status, userKey]);
  useEffect(() => {
    if (!data || !ids || saved === undefined || !userKey || settled.current) return;
    settled.current = true;
    const back = takeSaveAfterSignIn();
    if (saved && (!ids.length || saved.counting || sameTeam(saved.players, ids))) { setIds(saved.players); writeDraft(null); return; }
    if (back && complete) { if (saved) setAsk('replace'); else save(false); }
  }, [data, ids, saved, userKey, complete]); // eslint-disable-line react-hooks/exhaustive-deps

  // An invite waiting in this browser: whose league it is, or nothing if it has died or they are already in.
  useEffect(() => {
    if (account.status !== 'ready' || !ids) return;
    const kept = readInvite();
    if (!kept) return;
    api(`/fantasy/invite/${encodeURIComponent(kept.code)}`, { cache: 'no-store' }).then((found) => {
      if (found.id) writeInvite(null); else setInvite({ ...kept, league: found.name });
    }).catch((e) => { if (e.status === 404) { writeInvite(null); setNote('The invite you opened has stopped working. Your 11 is still here, so ask your friend for a new link.'); } });
  }, [account.status, userKey, Boolean(ids)]); // eslint-disable-line react-hooks/exhaustive-deps
  const keepInvite = (next) => { writeInvite(next); setInvite(next); };
  // They asked to join and their 11 is saved: join, whether that was just now or before going to Google.
  useEffect(() => {
    if (!userKey || !saved || !invite?.go || joining.current) return;
    joining.current = true;
    setBusy(true);
    api('/fantasy/join', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: invite.code, team_name: invite.name }) })
      .then(({ id }) => { setJoined({ id, league: invite.league, name: invite.name.trim() }); keepInvite(null); setNote(''); setAsk((a) => (a === 'name' ? '' : a)); })
      .catch((e) => { keepInvite(e.status === 404 ? null : { ...invite, go: false }); setNote(e.message || 'Your 11 is saved, but joining didn’t work. Try again.'); setAsk(e.status === 404 ? '' : 'name'); })
      .finally(() => { joining.current = false; setBusy(false); });
  }, [userKey, saved, invite]);

  const drop = (p) => {
    change(ids.filter((id) => id !== p.id));
    setNote(`${p.name} is out.`);
    setDropped(p.id);
    if (moving) { setTab(p.role); setQuery(''); setShown(PAGE); }  // his replacement is nearly always the same kind of player
  };
  const look = (role) => { setTab(role); setQuery(''); setShown(PAGE); setNote(''); setDropped(null); };
  const choose = (role) => { look(role); listTop.current?.scrollIntoView({ block: 'start' }); };
  const tapRow = (p, on, refusal) => {
    if (on) drop(p);
    else if (refusal) setNote(refusal);
    else { change(ids.concat(p.id)); setNote(''); }
  };
  const fill = () => {
    const next = fillRest(picked, players, ready, RULES);
    if (next) { change(next.map((p) => p.id)); setNote('Filled on 2026 Impact for the credits you had left. Drop anyone you don’t want.'); }
    else setNote('No legal 11 fits these picks, so drop an expensive player and try again.');
  };

  // Judge players on this season once it has scores; last year's Impact is then one of the sorts.
  const sorts = useMemo(() => (players.some((p) => p.season_matches) ? SEASON_SORTS : SORTS), [players]);
  const scored = sorts === SEASON_SORTS;
  const season = scored && sort !== 'last';
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return players.filter((p) => (q ? `${p.name} ${p.country}`.toLowerCase().includes(q) : p.role === tab)).sort(sorts[sort][1]);
  }, [players, query, tab, sort, sorts]);
  const visible = rows.slice(0, shown).map((p) => {
    const on = ids?.includes(p.id);
    return { p, on, refusal: on ? '' : canAdd(p, picked, ready, RULES).message };
  });

  if (failed) {
    return (
      <Box component="main" sx={{ maxWidth: 640, mx: 'auto', px: 1.5, py: 4, color: colors.textHi }}>
        <Typography component="h1" sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 26, mb: 1 }}>The players didn’t load</Typography>
        <Typography sx={{ color: colors.textMed, mb: 2 }}>Check your connection and try again. Your picks are safe in this browser.</Typography>
        <Button onClick={load} sx={main}>Try again</Button>
      </Box>
    );
  }
  if (!data || !ids) return <Box component="main" sx={{ maxWidth: 640, mx: 'auto', px: 1.5, py: 4, minHeight: '70vh', color: colors.textMed }}>Loading the players</Box>;
  if (!players.length) {
    return (
      <Box component="main" sx={{ maxWidth: 640, mx: 'auto', px: 1.5, py: 4, color: colors.textHi }}>
        <Typography component="h1" sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 26, mb: 1 }}>Picking isn’t open yet</Typography>
        <Typography sx={{ color: colors.textMed }}>Prices for 2027 are on their way.</Typography>
      </Box>
    );
  }

  const next = guide(picked, RULES);
  const left = creditsLeft(picked, RULES);
  const counts = saved?.counts_from && new Date(`${saved.counts_from}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
  const spare = Math.max(0, allowed - moves);
  const transfers = (n) => `${n || 'No'} transfer${n === 1 ? '' : 's'}`;
  const headline = isSaved && joined ? `You’re in ${joined.league}` : moving ? (isSaved || picked.length === SIZE ? `${transfers(spare)} left` : next.headline) : isSaved ? 'Your 11 is saved' : next.headline;
  const labels = distinctNames([...new Set((ids || []).concat(base))].map((id) => byId.get(id)).filter(Boolean));
  const name = (id) => labels.get(id) || '';
  const going = moving ? { in: ids.filter((id) => !base.includes(id)), out: base.filter((id) => !ids.includes(id)) } : null;
  const total = picked.reduce((a, p) => a + ((scored ? p.season_impact : p.impact) || 0), 0);
  const again = (
    <Tap onClick={full ? () => { change([]); setNote(''); } : fill} sx={{ minHeight: 48, fontSize: 14, fontWeight: 600, color: colors.accent }}>
      {full ? 'Start again' : 'Fill the rest'}
    </Tap>
  );
  const inJoined = isSaved && joined;
  const hint = inJoined ? `You’re ${joined.name}. ${saved.counting ? '' : `Your 11 counts from ${counts}, and you can change it until then.`}` : moving ? (saved.today && isSaved ? `From tomorrow: ${saved.today.in.map(name).join(', ')} in, ${saved.today.out.map(name).join(', ')} out.`
    : picked.length < SIZE ? next.hint : 'Tap a player to drop him, then pick another. It counts from tomorrow.')
    : isSaved ? `It counts from ${counts}, and you can change it until then.` : started && !saved && picked.length === SIZE ? 'It will count from the day after you save it.' : next.hint;
  const app = inAppBrowser();
  const outside = openOutsideUrl(`${window.location.origin}${HERE}?team=${ids.join(',')}${invite ? `&join=${encodeURIComponent(invite.code)}` : ''}`);
  const naming = Boolean(invite) && (ask === 'signin' || ask === 'name');
  const named = Boolean(invite?.name.trim());
  const save11 = () => {
    setNote('');
    if (invite && (!saved || isSaved)) setAsk(userKey ? 'name' : 'signin');
    else if (!userKey) setAsk('signin');
    else save(Boolean(saved));
  };

  return (
    <Box component="main" sx={{ maxWidth: { xs: 640, md: 1040 }, mx: 'auto', px: { xs: 1, sm: 0, md: 2 }, pb: '150px', color: colors.textHi, overflowAnchor: 'none' }}>
      {userKey && <FantasyNav here="pick" />}
      <Box sx={{ display: { md: 'grid' }, gridTemplateColumns: { md: '380px minmax(0,1fr)' }, columnGap: 5, alignItems: 'start' }}>
      <Box sx={{ position: { md: 'sticky' }, top: { md: 72 } }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 2, pt: 1 }}>
        <Box sx={{ minWidth: 0 }}>
          <Typography component="h1" sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 26, lineHeight: 1.15 }}>{headline}</Typography>
          <Typography sx={{ mt: 0.5, fontSize: 15, lineHeight: 1.35, color: colors.textLo, minHeight: 41 }}>{hint}</Typography>
          {invite?.league && !joined && !isSaved && <Typography sx={{ mt: 0.5, fontSize: 15, lineHeight: 1.35, overflowWrap: 'anywhere' }}>You’ll join {invite.league} when you save.</Typography>}
        </Box>
        <Box sx={{ textAlign: 'right', flex: 'none' }}>
          <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 31, lineHeight: 1, color: colors.accent }}>{left.toFixed(1)}</Box>
          <Box sx={{ fontSize: 13, color: colors.textLo, mt: 0.5 }}>credits left</Box>
        </Box>
      </Box>

      {sheet ? (
        <Box sx={{ mt: 1.5 }}>
          <TeamSheet picked={picked} now={scored} onDrop={drop} onChoose={choose} />
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', minHeight: 48, borderTop: `1px solid ${colors.border}`, fontSize: 15 }}>
            <span>{picked.length ? <><b>{signed(total).replace(/(\d)(\d{3})$/, '$1,$2')}</b> Impact between them</> : ''}</span>
            {!moving && again}
          </Box>
        </Box>
      ) : (
        <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0,1fr))', gap: '8px 10px', mt: 1.5 }}>
          {slotsFor(picked).map((spot, i) => <Spot key={spot.player ? spot.player.id : `open${i}`} spot={spot} name={spot.player && name(spot.player.id)} onDrop={drop} onChoose={choose} />)}
          {!moving && again}
        </Box>
      )}

      </Box>
      <Box sx={{ minWidth: 0 }}>
      <Typography sx={{ mt: { xs: 2, md: 1 }, fontSize: 14, lineHeight: 1.45, color: colors.textLo }}>
        Impact is the runs a player added or saved for his side. A higher price means we expect more from him in 2027. At most five players from one country.{moving ? ' You get 3 more transfers each month and can hold 6.' : ''}
      </Typography>
      <Box ref={listTop} sx={{ position: 'sticky', top: phone ? 52 : 0, zIndex: 2, bgcolor: colors.bg, mt: 1, pt: 0.5, scrollMarginTop: phone ? '52px' : 0 }}>
        <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
          <InputBase value={query} onChange={(e) => { setQuery(e.target.value); setShown(PAGE); setNote(''); setDropped(null); }} placeholder="Find a player or country" type="search"
            inputProps={{ 'aria-label': 'Find a player or country' }} sx={{ flex: 1, minWidth: 0, minHeight: 44, px: 1.5, borderRadius: '10px', bgcolor: colors.surface3, color: colors.textHi, fontSize: 16 }} />
          <Box component="label" sx={{ display: 'flex', alignItems: 'center', gap: 0.75, fontSize: 14, color: colors.textLo }}>
            Sort
            <Box component="select" value={sort} onChange={(e) => { setSort(e.target.value); setShown(PAGE); }}
              sx={{ minHeight: 44, border: 0, borderRadius: '10px', bgcolor: colors.surface3, color: colors.textHi, font: 'inherit', fontSize: 16, px: 1 }}>
              {Object.entries(sorts).map(([k, [label]]) => <option key={k} value={k}>{label}</option>)}
            </Box>
          </Box>
        </Box>
        <Box role="group" aria-label="Role" sx={{ display: 'flex', justifyContent: 'space-between', borderBottom: `1px solid ${colors.border}` }}>
          {ROLE_ORDER.map((r) => {
            const on = tab === r && !query; const n = picked.filter((p) => p.role === r).length;
            return (
              <Tap key={r} aria-pressed={on} onClick={() => look(r)} sx={{ minHeight: 50, borderBottom: `2px solid ${on ? colors.accent : 'transparent'}`, color: on ? colors.textHi : colors.textLo }}>
                <Box component="span" sx={{ display: 'block', fontSize: 15, fontWeight: 600 }}>{ROLE_NAMES[r][1]}</Box>
                <Box component="span" sx={{ display: 'block', fontSize: 13, color: n < ROLES[r].min ? colors.textHi : colors.textLo }}>{n} of {ROLES[r].min}-{ROLES[r].max}</Box>
              </Tap>
            );
          })}
        </Box>
        <Box aria-hidden="true" sx={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 56px 44px 24px', columnGap: '10px', fontSize: 13, color: colors.textLo, py: '4px', textAlign: 'right' }}>
          <Box sx={{ textAlign: 'left' }}>In {season ? 2027 : 2026}</Box><Box>Impact</Box><Box>Price</Box>
        </Box>
      </Box>

      {visible.map(({ p, on, refusal }) => <Row key={p.id} player={p} on={on} refusal={refusal} showRole={Boolean(query)} season={season} onTap={tapRow} />)}
      {!rows.length && <Typography sx={{ py: 3, color: colors.textMed }}>Nobody matches “{query}”. Try a surname or a country.</Typography>}
      {rows.length > shown && <Button onClick={() => setShown(shown + PAGE)} sx={{ ...quiet, mt: 1, px: 0 }}>Show {Math.min(PAGE, rows.length - shown)} more</Button>}
      </Box>
      </Box>

      <Box sx={{ position: 'fixed', left: 0, right: 0, bottom: phone ? `calc(${MOBILE_NAV_HEIGHT}px + env(safe-area-inset-bottom, 0px))` : 0, zIndex: 3, bgcolor: colors.surface1, borderTop: `1px solid ${colors.borderStrong}` }}>
        <Box sx={{ maxWidth: { xs: 640, md: 1040 }, mx: 'auto', px: 2, py: 1.25, display: 'flex', flexWrap: ask ? 'wrap' : 'nowrap', alignItems: 'center', justifyContent: 'space-between', gap: 1.5 }}>
          <Box role="status" sx={{ flex: ask ? '1 1 100%' : 1, minWidth: 0, fontSize: 15, lineHeight: 1.35, color: note || ask ? colors.textHi : colors.textLo }}>
            {ask === 'replace' ? 'You already have a saved 11. Save this one instead?'
              : ask === 'signin' && app ? `Google doesn’t allow signing in inside ${app}. Open this page in your phone’s browser to save.`
                : naming ? note || (ask === 'name' ? `Join ${invite.league} with this 11.` : `Sign in to save your 11 and join ${invite.league}. Friends see your team’s name, never your name or email.`)
                : ask === 'signin' ? 'Sign in to keep your 11. Friends will never see your email.'
                : note || (going?.in.length && moves <= allowed && picked.length === SIZE && !isSaved ? `${going.in.map(name).join(', ')} in, ${going.out.map(name).join(', ')} out, from tomorrow.` : '')
                  || (moves > allowed ? `This needs ${transfers(moves)} and you have ${allowed}, so put someone back.` : `${picked.length} of 11 picked, ${left.toFixed(1)} credits left`)}
          </Box>
          {ask === 'replace' && (
            <>
              <Button onClick={() => { setIds(saved.players); writeDraft(null); setAsk(''); setNote('Kept your saved 11.'); }} sx={quiet}>Keep the saved one</Button>
              <Button disabled={busy} onClick={() => save(true)} sx={main}>Save this one</Button>
            </>
          )}
          {naming && !app && <Box sx={{ flexBasis: '100%', mt: -2 }}><Field label="Name your team" value={invite.name} onChange={(v) => keepInvite({ ...invite, name: v })} placeholder="What your friends will see" /></Box>}
          {ask === 'name' && (
            <>
              <Button onClick={() => { keepInvite(null); setNote(''); setAsk(''); if (!isSaved) save(Boolean(saved)); }} sx={quiet}>{isSaved ? 'Don’t join' : 'Save without joining'}</Button>
              <Button disabled={busy || !named} onClick={() => { setNote(''); keepInvite({ ...invite, go: true }); if (!isSaved) save(Boolean(saved)); }} sx={main}>{isSaved ? 'Join the league' : 'Save and join'}</Button>
            </>
          )}
          {ask === 'signin' && (
            <>
              <Button onClick={() => setAsk('')} sx={quiet}>Keep editing</Button>
              {app ? outside && <Button href={outside} sx={main}>Open in your browser</Button>
                : <Button href={signInUrl(HERE)} disabled={naming && !named} onClick={() => { saveAfterSignIn(); if (naming) writeInvite({ ...invite, go: true }); }} sx={main}>Continue with Google</Button>}
              <Link href="/privacy" sx={{ flexBasis: '100%', minHeight: 44, display: 'flex', alignItems: 'center', fontSize: 14, color: colors.textLo }}>What we keep</Link>
            </>
          )}
          {!ask && moving && !sameTeam(base, ids) && (
            <Button onClick={() => { change(base); setNote(saved.today ? 'Save to undo today’s transfers.' : ''); }} sx={quiet}>Undo</Button>
          )}
          {!ask && isSaved && (inJoined ? <Button component={RouterLink} to={`/fantasy/league/${joined.id}`} sx={main}>See the league</Button>
            : invite?.league ? <Button onClick={save11} sx={main}>Join the league</Button>
              : <Button component={RouterLink} to="/fantasy" sx={main}>Your leagues</Button>)}
          {!ask && !moving && dropped && <Button onClick={() => { change(ids.concat(dropped)); setNote(''); }} sx={main}>Undo</Button>}
          {!ask && !isSaved && (moving || !dropped) && (
            <Button disabled={!complete || moves > allowed || busy || account.status === 'loading' || (Boolean(userKey) && saved === undefined)}
              onClick={save11} sx={main}>
              {moving ? (moves ? `Make ${transfers(moves)}` : 'Save') : saved ? 'Save changes' : 'Save my 11'}
            </Button>
          )}
        </Box>
      </Box>
    </Box>
  );
};

export default PickPage;
