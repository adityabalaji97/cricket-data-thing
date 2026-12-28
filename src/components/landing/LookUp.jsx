import React from 'react';
import { Box, Typography } from '@mui/material';
import { Link } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { track } from '../../utils/analytics';
import { SectionHeader } from './sectionKit';

// What the site can do, each shown by a question it answers (landing audit, 28 Dec 2026): these pages sat behind "More", and
// over a third of the people who opened the home page left from it. Owner: curate the questions; each link opens its answer.
export const LOOK_UPS = [
  { key: 'splits', name: 'Splits', ask: 'Is Kohli better at home or away in Tests?', to: '/query?fmt=mens-test&batters=Virat+Kohli&group_by=home_away' },
  { key: 'matchup', name: 'Batter v bowler', ask: 'Who wins, Kohli or Bumrah?', to: '/compare?tab=matchup&bat=Virat%20Kohli&bowl=Jasprit%20Bumrah' },
  { key: 'catches', name: 'Catch maps', ask: 'Where does Joe Root take his catches?', to: '/fielding?format=TEST&player=Joe%20Root' },
  { key: 'player', name: 'Player profiles', ask: 'What makes Bumrah so hard to hit?', to: '/player?name=Jasprit%20Bumrah' },
  { key: 'venue', name: 'Grounds', ask: 'Is the Wankhede a chasing ground?', to: '/venue?venue=Wankhede%20Stadium' },
  { key: 'lineup', name: 'Lineup Lab', ask: 'What is CSK’s best XI?', to: '/team-builder' },
];

const LookUp = () => (
  <Box component="section" aria-label="What you can look up" sx={{ mb: { xs: 3.75, md: 5.5 } }}>
    <SectionHeader title="What you can look up" />
    <Box sx={{ display: 'grid', gap: 1, gridTemplateColumns: { xs: 'repeat(2, minmax(0, 1fr))', md: 'repeat(3, minmax(0, 1fr))' } }}>
      {LOOK_UPS.map((x) => (
        <Box key={x.key} component={Link} to={x.to} onClick={() => track('landing_lookup', { key: x.key })}
          sx={{ display: 'block', minHeight: 44, p: 1.5, borderRadius: '14px', bgcolor: colors.surface1, border: `1px solid ${colors.border}`,
            textDecoration: 'none', '&:hover': { bgcolor: colors.surface2 } }}>
          <Typography sx={{ color: colors.accent, fontFamily: fonts.mono, fontSize: 12, mb: 0.5 }}>{x.name}</Typography>
          <Typography sx={{ color: colors.textHi, fontFamily: fonts.display, fontWeight: 600, fontSize: 16, lineHeight: 1.25 }}>{x.ask}</Typography>
        </Box>
      ))}
    </Box>
  </Box>
);

export default LookUp;
