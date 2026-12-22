// Accounts in the browser (FANTASY_PLAN.md F3; server: routers/accounts.py). The session is an HttpOnly cookie, so nothing
// here can read it and nothing is kept in localStorage: ask /account/me.
import { useCallback, useEffect, useState } from 'react';
import config from '../config';

const call = async (path, options = {}) => {
  const res = await fetch(`${config.API_URL}/account${path}`, { credentials: 'include', cache: 'no-store', ...options });
  if (!res.ok) throw new Error(`account ${res.status}`);
  return res.json();
};
const post = (path, body = {}) => call(path, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
});

/** Where "Continue with Google" goes; `next` is the page on this site to come back to. */
export const signInUrl = (next) => `${config.API_URL}/account/google/start?next=${encodeURIComponent(next)}`;
export const signOut = () => post('/sign-out');
export const deleteAccount = () => post('/delete', { confirm: 'delete' });

/** { status: 'loading' | 'ready' | 'error', open, user, reload }. Asks again when the page is shown from the back/forward
 * cache, so going back after signing out never shows the last person's page. */
export const useAccount = () => {
  const [state, setState] = useState({ status: 'loading', open: false, user: null });
  const reload = useCallback(async () => {
    try {
      const { open, user } = await call('/me');
      setState({ status: 'ready', open, user });
    } catch {
      setState({ status: 'error', open: false, user: null });
    }
  }, []);
  useEffect(() => {
    reload();
    const shown = (e) => {
      if (!e.persisted) return;
      setState({ status: 'loading', open: false, user: null });
      reload();
    };
    window.addEventListener('pageshow', shown);
    return () => window.removeEventListener('pageshow', shown);
  }, [reload]);
  return { ...state, reload };
};

/** The app whose built-in browser this is, or null. Google refuses to sign people in inside these. */
export const inAppBrowser = (ua = navigator.userAgent) => {
  const known = [['Instagram', /Instagram/], ['Facebook', /FBAN|FBAV|FB_IAB/], ['X', /Twitter/], ['LinkedIn', /LinkedInApp/],
    ['Snapchat', /Snapchat/], ['TikTok', /musical_ly|BytedanceWebview|TikTok/i], ['LINE', /\bLine\//]];
  const hit = known.find(([, re]) => re.test(ua));
  if (hit) return hit[0];
  if (/Android.*; wv\)/.test(ua)) return 'this app';
  if (/iPhone|iPad/.test(ua) && /AppleWebKit/.test(ua) && !/Safari\//.test(ua)) return 'this app';
  return null;
};

/** A link that opens this page in the phone's own browser (Android only; an iPhone app can't be made to). */
export const openOutsideUrl = (href, ua = navigator.userAgent) => (/Android/.test(ua)
  ? `intent://${href.replace(/^https?:\/\//, '')}#Intent;scheme=https;action=android.intent.action.VIEW;end` : null);
