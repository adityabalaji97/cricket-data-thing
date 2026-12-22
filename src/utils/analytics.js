/**
 * First-party product analytics (POST /events -> app_events; see routers/usage.py).
 *
 * Counts what people do -- page views, queries, shares, game plays -- so adoption can be
 * tracked week over week. It stores nothing personal: a random per-browser id (localStorage)
 * and a session id that expires after 30 idle minutes. Do Not Track is honoured, and every
 * failure is silent: analytics must never break the page.
 */
import config from '../config';

const ANON_KEY = 'hindsight.anon';
const SESSION_KEY = 'hindsight.session';
const SESSION_IDLE_MS = 30 * 60 * 1000;
const FLUSH_MS = 5000;

let queue = [];
let timer = null;

const randomId = () => {
  try {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  } catch {
    // fall through
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
};

const disabled = () => {
  try {
    return navigator.doNotTrack === '1' || window.doNotTrack === '1';
  } catch {
    return false;
  }
};

const anonId = () => {
  try {
    let id = localStorage.getItem(ANON_KEY);
    if (!id) {
      id = randomId();
      localStorage.setItem(ANON_KEY, id);
    }
    return id;
  } catch {
    return 'no-storage';
  }
};

const sessionId = () => {
  try {
    const now = Date.now();
    const stored = JSON.parse(sessionStorage.getItem(SESSION_KEY) || 'null');
    const id = stored && now - stored.last < SESSION_IDLE_MS ? stored.id : randomId();
    sessionStorage.setItem(SESSION_KEY, JSON.stringify({ id, last: now }));
    return id;
  } catch {
    return null;
  }
};

const flush = () => {
  if (timer) {
    clearTimeout(timer);
    timer = null;
  }
  if (!queue.length) return;
  const events = queue.slice(0, 50);
  queue = queue.slice(50);
  const body = JSON.stringify({
    anon_id: anonId(),
    session_id: sessionId(),
    referrer: (document.referrer || '').slice(0, 200) || null,
    events,
  });
  try {
    fetch(`${config.API_URL}/events`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body,
      keepalive: true,
    }).catch(() => {});
  } catch {
    // ignore
  }
  if (queue.length) flush();
};

/** An invite link lets whoever has it into a league, so its code stays out of every count, ours and Vercel's. */
export const withoutCodes = (path) => path.replace(/(\/fantasy\/join\/)[^/?#]+/, '$1-');

/** Record an event: snake_case name, optional small props object, optional path (default: the page's, with its query). */
export const track = (event, props, path) => {
  if (disabled()) return;
  queue.push({
    event,
    // 1000, not 200: a query builder run's link carries its whole question, and a cut one can't be replayed.
    path: withoutCodes(path || `${window.location.pathname}${window.location.search}`).slice(0, 1000),
    props: props || undefined,
  });
  if (!timer) timer = setTimeout(flush, FLUSH_MS);
};

// Pages whose query changes as you use them (19-0: every pick rewrites ?p=): one page view per visit, logged without the
// query. What happened there is its own event (19-0's game_start / game_result). 13 Nov 2026.
export const QUIET_QUERY_PATHS = ['/games/19-0', '/games/15-0'];
const quiet = (pathname) => QUIET_QUERY_PATHS.some((p) => pathname.startsWith(p));
export const pageViewKey = (location) => (quiet(location.pathname) ? location.pathname : `${location.pathname}${location.search}`);

export const trackPageView = () => {
  const { pathname } = window.location;
  track('page_view', undefined, quiet(pathname) ? pathname : undefined);
};

if (typeof document !== 'undefined') {
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flush();
  });
}
