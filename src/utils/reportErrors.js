/**
 * Faults only the browser sees, as client_error events (utils/analytics.js -> app_events; the usage report lists them): a page
 * that broke, an uncaught error, and a request of ours that got no answer, which the API can't record when Heroku or Vercel
 * gave up first. Each fault once a page load, five at most, no personal data.
 */
import { track } from './analytics';

const MAX = 5;
const SLOW_MS = 20000;
// Not ours to fix: browser noise, extensions, and scripts from other sites (which browsers report with no detail).
const NOISE = /ResizeObserver loop|^Script error|extension:\/\/|AbortError|The user aborted|webkit\.messageHandlers|Load failed$|Failed to fetch$|NetworkError when/i;

let sent = new Set();
export const resetReports = () => { sent = new Set(); };

export const reportError = (kind, error, extra) => {
  try {
    const said = String(error?.message ? `${error.name || 'Error'}: ${error.message}` : error || '').split('\n')[0]
      .replace(/\w+:\/\/\S+/g, '<link>').slice(0, 300);
    if (!said || NOISE.test(said) || NOISE.test(String(error?.stack || '').slice(0, 2000)) || sent.has(said) || sent.size >= MAX) return;
    sent.add(said);
    track('client_error', { kind, error: said, ...extra });
  } catch {
    // reporting must never break the page
  }
};

/** A finished request to our API, if it failed. A quick 503 is a page still being built: the page asks again. */
export const failedRequest = ({ name, responseStatus: status, duration }, origin = window.location.origin) => {
  if (!status || status < 500 || (status === 503 && duration < SLOW_MS)) return null;
  const url = new URL(name, origin);
  // Not /api/events: reporting that reporting failed.
  if (url.origin !== origin || !url.pathname.startsWith('/api/') || url.pathname === '/api/events') return null;
  // The first two parts name what was asked for; the rest can hold a player, or a league's code.
  return `${status} from ${url.pathname.split('/').slice(0, 3).join('/')}`;
};

export const watchErrors = () => {
  window.addEventListener('error', (e) => { if (e.error || e.message) reportError('script', e.error || e.message); });
  window.addEventListener('unhandledrejection', (e) => reportError('promise', e.reason));
  try {
    new window.PerformanceObserver((list) => list.getEntries().forEach((entry) => {
      const failed = failedRequest(entry);
      if (failed) reportError('request', failed, { ms: Math.round(entry.duration) });
    })).observe({ type: 'resource', buffered: true });
  } catch {
    // older browsers: the API's own log covers most of these
  }
};
