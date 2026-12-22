import React, { useId } from 'react';
import { Box, Button, InputBase, Typography } from '@mui/material';
import config from '../../config';
import { colors, fonts } from '../../theme/hindsightDark';
import { inAppBrowser, openOutsideUrl, signInUrl } from '../../utils/account';

// Pieces the fantasy screens share (FANTASY_PLAN.md F5, F6).

export const fantasyApi = async (path, body) => {
  const res = await fetch(`${config.API_URL}/fantasy${path}`, {
    credentials: 'include',
    cache: 'no-store',
    ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  });
  const answer = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(typeof answer.detail === 'string' ? answer.detail : 'That didn’t work. Check your connection and try again.'), { status: res.status });
  return answer;
};

export const mainButton = {
  minHeight: 48, borderRadius: '10px', textTransform: 'none', fontSize: 16, fontWeight: 600, px: 2.5, bgcolor: colors.accent, color: colors.bg,
  '&:hover': { bgcolor: colors.accentHover }, '&.Mui-disabled': { bgcolor: colors.surface3, color: colors.textLo },
};
export const quietButton = { minHeight: 44, textTransform: 'none', fontSize: 16, fontWeight: 600, color: colors.textMed, px: 0, justifyContent: 'flex-start' };

export const FantasyPage = ({ title, children }) => (
  <Box component="main" sx={{ maxWidth: 560, mx: 'auto', px: { xs: 1, sm: 0 }, pt: 1, pb: 4, color: colors.textHi, minHeight: '60vh' }}>
    <Typography component="h1" sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 27, lineHeight: 1.15, textWrap: 'balance', overflowWrap: 'anywhere' }}>{title}</Typography>
    {children}
  </Box>
);

export const Text = ({ sx, ...props }) => <Typography sx={{ mt: 1, fontSize: 16, lineHeight: 1.5, color: colors.textMed, ...sx }} {...props} />;
export const Heading = (props) => <Typography component="h2" sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 20 }} {...props} />;
export const Problem = ({ children }) => <Box role="alert" sx={{ mt: 1.5, fontSize: 16, lineHeight: 1.45, color: '#ef6a6e', '&:empty': { display: 'none' } }}>{children}</Box>;

export const Field = ({ label, value, onChange, ...props }) => {
  const id = useId();
  return (
    <Box sx={{ mt: 2 }}>
      <Box component="label" htmlFor={id} sx={{ display: 'block', fontSize: 15, fontWeight: 600, mb: 0.75 }}>{label}</Box>
      <InputBase id={id} value={value} onChange={(e) => onChange(e.target.value)} inputProps={{ maxLength: 30, autoComplete: 'off' }} fullWidth
        sx={{ minHeight: 48, px: 1.5, borderRadius: '10px', bgcolor: colors.surface3, color: colors.textHi, fontSize: 16 }} {...props} />
    </Box>
  );
};

/** "Continue with Google", or how to get out of an app Google won't sign people in inside. `before` runs on the way out. */
export const SignIn = ({ next, before, disabled }) => {
  const app = inAppBrowser();
  if (!app) return <Button href={signInUrl(next)} onClick={before} disabled={disabled} sx={{ ...mainButton, mt: 2.5 }}>Continue with Google</Button>;
  const outside = openOutsideUrl(`${window.location.origin}${next}`);
  return (
    <>
      <Text>Google doesn’t allow signing in inside {app}. Open this page in your phone’s browser first.</Text>
      {outside && <Button href={outside} sx={{ ...mainButton, mt: 2 }}>Open in your browser</Button>}
    </>
  );
};
