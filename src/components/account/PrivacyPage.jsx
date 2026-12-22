import React, { useEffect } from 'react';
import { Box, Link, Typography } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';

// Short on purpose, and only what the code does: services/accounts.py (accounts), src/utils/analytics.js (usage).
const SECTIONS = [
  ['If you sign in', [
    'Google tells us your name, your email address and an id that stays the same if your email changes. We ask for nothing else and can’t see anything in your Google account.',
    'We keep those, and what you save, until you delete your account. Other people never see your email.',
    'One cookie keeps you signed in for up to 90 days. Signing out removes it.',
  ]],
  ['If you delete your account', [
    'Your name, email, Google id and saved things are removed from the database straight away. Database backups are overwritten in time.',
  ]],
  ['Whether or not you sign in', [
    'We count page views, searches and game plays under a random number your browser makes up, with your country. It isn’t linked to your account. We keep these for 90 days. Turning on Do Not Track in your browser stops it.',
    'We don’t show ads or sell data.',
  ]],
];

const PrivacyPage = () => {
  useEffect(() => { document.title = 'What we keep · Hindsight'; }, []);
  return (
    <Box component="main" sx={{ maxWidth: 620, mx: 'auto', px: 2, py: 4, color: colors.textHi }}>
      <Typography component="h1" sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 28, lineHeight: 1.15 }}>What Hindsight keeps about you</Typography>
      {SECTIONS.map(([title, lines]) => (
        <Box component="section" key={title} sx={{ mt: 3 }}>
          <Typography component="h2" sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 20 }}>{title}</Typography>
          {lines.map((l) => <Typography key={l} sx={{ mt: 1, color: colors.textMed, fontSize: 16, lineHeight: 1.55 }}>{l}</Typography>)}
        </Box>
      ))}
      <Link component={RouterLink} to="/account" sx={{ mt: 3, color: colors.accent, minHeight: 44, display: 'inline-flex', alignItems: 'center' }}>Your account</Link>
    </Box>
  );
};

export default PrivacyPage;
