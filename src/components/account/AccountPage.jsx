import React, { useEffect, useRef, useState } from 'react';
import { Box, Button, Link, Typography } from '@mui/material';
import { Link as RouterLink, useSearchParams } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { deleteAccount, inAppBrowser, openOutsideUrl, signInUrl, signOut, useAccount } from '../../utils/account';

// Sign in, sign out, delete (FANTASY_PLAN.md F3). Not linked from the menu until the fantasy game opens.

const SIGN_IN_NOTES = {
  cancelled: 'You stopped at Google, so nothing was saved. You can try again.',
  failed: 'Google didn’t finish signing you in. Please try again.',
};

const button = { minHeight: 48, textTransform: 'none', fontSize: 16, fontWeight: 600, borderRadius: '10px', px: 3 };
const white = { ...button, bgcolor: colors.textHi, color: colors.bg, '&:hover': { bgcolor: '#fff' } };
const plain = { ...button, color: colors.textMed, px: 0, justifyContent: 'flex-start' };

const Page = ({ title, children }) => (
  <Box component="main" sx={{ maxWidth: 520, mx: 'auto', px: 2, py: 4, color: colors.textHi, display: 'flex', flexDirection: 'column', gap: 2, alignItems: 'flex-start' }}>
    <Typography component="h1" sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 28, lineHeight: 1.15 }}>{title}</Typography>
    {children}
  </Box>
);
const Text = (props) => <Typography sx={{ color: colors.textMed, fontSize: 16, lineHeight: 1.5 }} {...props} />;

const OpenOutside = ({ app }) => {
  const [copied, setCopied] = useState(false);
  const link = openOutsideUrl(window.location.href);
  const copy = async () => {
    try { await navigator.clipboard.writeText(window.location.href); setCopied(true); } catch { setCopied(false); }
  };
  return (
    <>
      <Text>Google doesn’t allow signing in inside {app}. Open this page in your phone’s browser first.</Text>
      {link ? <Button href={link} sx={white}>Open in your browser</Button> : (
        <Button onClick={copy} sx={white}>{copied ? 'Copied. Paste it in Safari' : 'Copy the link'}</Button>
      )}
    </>
  );
};

const AccountPage = () => {
  const { status, open, user, reload } = useAccount();
  const [params] = useSearchParams();
  const [deleting, setDeleting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const keep = useRef(null);
  useEffect(() => { document.title = 'Your account · Hindsight'; }, []);
  useEffect(() => { if (deleting) keep.current?.focus(); }, [deleting]);

  const run = async (action, done) => {
    setBusy(true);
    setNote('');
    try {
      await action();
      setDeleting(false);
      setNote(done);
      await reload();
    } catch {
      setNote('That didn’t work. Check your connection and try again.');
    }
    setBusy(false);
  };
  const said = <Box role="status" sx={{ color: colors.textHi, fontSize: 16, '&:empty': { display: 'none' } }}>{note}</Box>;

  if (status === 'loading') return <Page title="Your account"><Text>Loading</Text></Page>;
  if (status === 'error') {
    return <Page title="Your account didn’t load"><Text>Check your connection and try again.</Text><Button onClick={reload} sx={white}>Try again</Button></Page>;
  }
  if (user) {
    return (
      <Page title={`Signed in as ${user.name || user.email}`}>
        {user.name && <Text>{user.email}</Text>}
        {said}
        <Button disabled={busy} onClick={() => run(signOut, 'You’re signed out.')} sx={white}>Sign out</Button>
        {deleting ? (
          <Box sx={{ borderTop: `1px solid ${colors.border}`, pt: 2, mt: 1, width: '100%', display: 'flex', flexDirection: 'column', gap: 1.5, alignItems: 'flex-start' }}>
            <Text>This removes your name, email and everything saved to your account, on every device. It can’t be undone.</Text>
            <Button ref={keep} onClick={() => setDeleting(false)} sx={white}>Keep my account</Button>
            <Button disabled={busy} onClick={() => run(deleteAccount, 'Your account is deleted.')} sx={{ ...plain, color: colors.red }}>Delete my account</Button>
          </Box>
        ) : <Button onClick={() => setDeleting(true)} sx={plain}>Delete account</Button>}
        <Link component={RouterLink} to="/privacy" sx={{ color: colors.accent, minHeight: 44, display: 'inline-flex', alignItems: 'center' }}>What we keep</Link>
      </Page>
    );
  }
  const app = inAppBrowser();
  return (
    <Page title={open ? 'Sign in to Hindsight' : 'Signing in isn’t open yet'}>
      {note ? said : <Text role="status">{open ? SIGN_IN_NOTES[params.get('signin')] || 'Everything on the site works without an account. Sign in to save things to yours.' : 'Everything on the site works without an account.'}</Text>}
      {open && (app ? <OpenOutside app={app} /> : <Button href={signInUrl('/account')} sx={white}>Continue with Google</Button>)}
      <Link component={RouterLink} to="/privacy" sx={{ color: colors.accent, minHeight: 44, display: 'inline-flex', alignItems: 'center' }}>What we keep</Link>
    </Page>
  );
};

export default AccountPage;
