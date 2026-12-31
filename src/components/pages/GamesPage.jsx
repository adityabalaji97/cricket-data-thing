import React, { useEffect } from 'react';
import { Box, Typography } from '@mui/material';
import { Link } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { Kicker, kitColors as C, sectionTitleSx } from '../landing/sectionKit';

// Daily games (growth plan G2): the day's puzzles, with this browser's played state.
const DAILY_LAUNCH = Date.UTC(2026, 8, 26);
const istToday = () => new Date(Date.now() + 5.5 * 3600 * 1000).toISOString().slice(0, 10);
const dailyNumber = () => Math.floor((Date.parse(`${istToday()}T00:00:00Z`) - DAILY_LAUNCH) / 86400000) + 1;
const playedToday = (game) => {
  try {
    return JSON.parse(localStorage.getItem(`hindsight.daily.${game}.stats`) || '{}').lastPlayed === istToday();
  } catch {
    return false;
  }
};

const TodaysGamesSection = () => {
  const number = dailyNumber();
  // 19-0 isn't daily (every draft is its own deal): it sits under the daily four as "Anytime", with no played tick.
  const anytime = [{ key: 'nineteen_oh', to: '/games/19-0', title: '19-0', blurb: 'Draft an IPL XI from 19 seasons. Can it make the playoffs in all 19?' },
    { key: 'fifteen_oh', to: '/games/15-0', title: '15-0', blurb: 'The BBL version: an XI from 15 seasons of the Big Bash. Can it go 15-0?' }];
  const games = [
    { key: 'call_it', to: '/games/call-it', title: 'Call It', blurb: 'Five real chases, frozen mid-game. Did they win it?' },
    { key: 'higher_lower', to: '/games/higher-lower', title: 'Higher or Lower', blurb: 'Tap the player-season with the higher Impact. Ten pairs a day.' },
    { key: 'player_journeys', to: '/games/player-journeys', title: 'Player Journeys', blurb: 'Name the IPL player from their franchise path.' },
    { key: 'guess_innings', to: '/games/guess-innings', title: 'Guess the Innings', blurb: 'Whose innings was it? A score line and a wagon wheel.' },
  ];
  return (
    <Box component="section" sx={{ mb: { xs: 3.75, md: 5.5 } }}>
      <Kicker>Daily · #{number}</Kicker>
      <Typography sx={{ ...sectionTitleSx, fontSize: { xs: 20, md: 24 }, mb: 1.5 }}>Today&apos;s games</Typography>
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, 1fr)', lg: 'repeat(4, 1fr)' }, gap: 1.25 }}>
        {games.map((game) => {
          const done = playedToday(game.key);
          return (
            <Box
              key={game.key}
              component={Link}
              to={game.to}
              sx={{ p: 2, borderRadius: 2.5, bgcolor: C.surface, border: `1px solid ${done ? C.hairline : 'rgba(182,242,74,0.35)'}`, textDecoration: 'none', display: 'block', '&:hover': { bgcolor: C.raised } }}
            >
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                <Typography sx={{ color: C.hi, fontFamily: fonts.display, fontWeight: 700, fontSize: 20 }}>{game.title}</Typography>
                <Typography sx={{ color: done ? C.soft : C.lime, fontFamily: fonts.mono, fontSize: 12 }}>{done ? 'Played ✓' : 'Play →'}</Typography>
              </Box>
              <Typography sx={{ color: C.soft, fontSize: 13.5, mt: 0.5 }}>{game.blurb}</Typography>
            </Box>
          );
        })}
      </Box>
      <Box sx={{ mt: 2.5 }}><Kicker>Anytime</Kicker></Box>
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, 1fr)', lg: 'repeat(4, 1fr)' }, gap: 1.25 }}>
        {anytime.map((game) => (
          <Box key={game.key} component={Link} to={game.to}
            sx={{ p: 2, borderRadius: 2.5, bgcolor: C.surface, border: '1px solid rgba(182,242,74,0.35)', textDecoration: 'none', display: 'block', '&:hover': { bgcolor: C.raised } }}>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
              <Typography sx={{ color: C.hi, fontFamily: fonts.display, fontWeight: 700, fontSize: 20 }}>{game.title}</Typography>
              <Typography sx={{ color: C.lime, fontFamily: fonts.mono, fontSize: 12 }}>Play →</Typography>
            </Box>
            <Typography sx={{ color: C.soft, fontSize: 13.5, mt: 0.5 }}>{game.blurb}</Typography>
          </Box>
        ))}
      </Box>
    </Box>
  );
};

// Daily games (the menu overhaul, 5 Nov 2026): the four daily games in one place instead of four
// menu entries.
const GamesPage = () => {
  useEffect(() => { document.title = 'Daily games · Hindsight'; }, []);
  return (
    <Box sx={{ maxWidth: 960, mx: 'auto', px: 2, pt: 2, pb: 3, color: colors.textHi }}>
      <TodaysGamesSection />
    </Box>
  );
};

export default GamesPage;
