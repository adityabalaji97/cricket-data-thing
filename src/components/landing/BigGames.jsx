import React, { useEffect, useState } from 'react';
import { Box, Typography } from '@mui/material';
import { Link } from 'react-router-dom';
import config from '../../config';
import { colors, fonts } from '../../theme/hindsightDark';
import { track } from '../../utils/analytics';
import { SectionHeader } from './sectionKit';

// The recent games most visitors came for, best first (services/big_games.py ranks them): the first as a card with why it was
// won, the rest as rows. A result from last night shows before its balls are loaded; it has no scorecard yet, and says so.

const FORMATS = { ODI: 'ODI', TEST: 'Test', T20: 'T20I' };
const plain = (team) => String(team || '').replace(/ \(Men\)$/, '');
// "20 overs" says nothing beside a T20 total; an innings that ended early does. An all-out side is "242", as scorecards print it.
export const scoreLine = (score) => String(score || '').replace(/\/10\b/g, '').replace(/ \((?:20|50)(?:\.0)?\)$/, '');

export const dayLabel = (iso, now = Date.now()) => {
  const today = new Date(now + 5.5 * 3600e3).toISOString().slice(0, 10);
  const days = Math.round((Date.parse(today) - Date.parse(iso)) / 864e5);
  if (days <= 0) return 'Today';
  if (days === 1) return 'Yesterday';
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
};

const best = (g) => [g.bat && `${g.bat.name} ${g.bat.runs} (${g.bat.balls})`, g.bowl?.wickets > 0 && `${g.bowl.name} ${g.bowl.wickets}/${g.bowl.runs}`]
  .filter(Boolean).join(' · ');

const Sides = ({ g, big }) => [[g.team1, g.team1_score], [g.team2, g.team2_score]].map(([team, score]) => {
  const won = g.winner === team;
  return (
    <Box key={team} sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 1.5 }}>
      <Typography sx={{ color: won || !g.winner ? colors.textHi : colors.textLo, fontFamily: fonts.display, fontWeight: won ? 700 : 600,
        fontSize: big ? { xs: 22, md: 26 } : 16, lineHeight: 1.3, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{plain(team)}</Typography>
      <Typography sx={{ color: won || !g.winner ? colors.textHi : colors.textLo, fontFamily: fonts.display, fontWeight: won ? 700 : 600,
        fontSize: big ? { xs: 22, md: 26 } : 16, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap', flexShrink: 0 }}>{scoreLine(score)}</Typography>
    </Box>
  );
});

const Game = ({ g, big }) => {
  const link = g.loaded ? { component: Link, to: `/scorecard/${g.match_id}`, onClick: () => track('landing_game', { place: big ? 'lead' : 'row' }) } : {};
  const said = big && g.why ? g.why : best(g);
  return (
    <Box {...link} sx={{ display: 'block', textDecoration: 'none', minWidth: 0, bgcolor: colors.surface1, border: `1px solid ${colors.border}`,
      borderRadius: big ? '20px' : '14px', px: big ? 2 : 1.75, py: big ? 1.75 : 1.25, ...(g.loaded && { '&:hover': { bgcolor: colors.surface2 } }) }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 1, mb: 0.5 }}>
        <Typography sx={{ color: colors.textLo, fontFamily: fonts.mono, fontSize: 12 }}>{g.league || FORMATS[g.format]} · {dayLabel(g.ended)}</Typography>
        <Typography sx={{ color: g.loaded ? colors.accent : colors.textLo, fontFamily: fonts.mono, fontSize: 12, whiteSpace: 'nowrap' }}>
          {g.loaded ? 'Scorecard ›' : 'Scorecard soon'}
        </Typography>
      </Box>
      <Sides g={g} big={big} />
      <Typography sx={{ color: colors.textMed, fontSize: 13, mt: 0.5, lineHeight: 1.4 }}>{plain(g.result_text)}</Typography>
      {said && <Typography sx={{ color: big && g.why ? colors.textHi : colors.textLo, fontSize: big ? 14 : 13, lineHeight: 1.4, mt: big ? 0.75 : 0.25 }}>{said}</Typography>}
    </Box>
  );
};

const BigGames = () => {
  const [games, setGames] = useState(undefined); // undefined: asking; null: failed
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let cancelled = false;
    fetch(`${config.API_URL}/recent-matches/big?count=6`).then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d) => { if (!cancelled) setGames(d.games || []); }).catch(() => { if (!cancelled) setGames(null); });
    return () => { cancelled = true; };
  }, [tries]);
  if (games && !games.length) return null;

  return (
    <Box component="section" aria-label="Recent big games" sx={{ mb: { xs: 3.75, md: 5.5 } }}>
      <SectionHeader title="Recent big games" action={(
        <Box component={Link} to="/scorecards" sx={{ display: 'inline-flex', alignItems: 'center', minHeight: 44, my: -1.5, color: colors.accent,
          fontFamily: fonts.mono, fontSize: 12, textDecoration: 'none', whiteSpace: 'nowrap' }}>All scorecards ›</Box>)} />
      {games === undefined && <Box aria-busy="true" sx={{ height: { xs: 850, md: 465 }, borderRadius: '20px', bgcolor: colors.surface1 }} />}
      {games === null && (
        <Box component="button" type="button" onClick={() => { setGames(undefined); setTries((n) => n + 1); }}
          sx={{ width: '100%', minHeight: 56, borderRadius: '14px', bgcolor: colors.surface1, border: `1px solid ${colors.border}`, color: colors.textMed,
            fontFamily: fonts.body, fontSize: 14, cursor: 'pointer' }}>Couldn&apos;t load the games. Try again</Box>
      )}
      {games && (
        <Box sx={{ display: 'grid', gap: 1, gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: 'repeat(2, minmax(0, 1fr))' } }}>
          {games.map((g, i) => <Game key={g.match_id} g={g} big={i === 0 || (i === 1 && !games[0].loaded)} />)}
        </Box>
      )}
    </Box>
  );
};

export default BigGames;
