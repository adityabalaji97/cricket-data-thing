import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { NAV_ITEMS, PRIMARY_NAV_PATHS, getPageTitleForPath } from '../../navItems';
import playerProfileUrl from '../../utils/playerProfileUrl';
import { readRecentEntities } from '../../utils/recentEntities';
import { Icon } from '../look/Card';
import { flipLook, loadLookFonts, useLookNow } from '../look/useLook';
import MenuTiles from './MenuTiles';
import '../look/look.css';

/**
 * The site's two bars, in the page's own colours. Phones: the name and the light or dark switch above, five places below. Wider
 * screens: the same places as words in the top bar. Search and More open over the page you're on.
 * Pages that are still dark only get dark bars, their name in the bar and no switch.
 */
const SUN = 'M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4';
const MOON = 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z';
const ICONS = { '/': 'M4 11.5L12 4.5l8 7M6.5 10v9.5h11V10', '/search': 'M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16.2 16.2L21 21', '/venue': 'M4 6.5h16v13H4zM4 10.5h16M8.5 4v4M15.5 4v4M9 15h6', '/query': 'M5 20V12M10 20V5M15 20V9M20 20v-6', more: 'M4 7h16M4 12h16M4 17h16' };
const PLACES = [...PRIMARY_NAV_PATHS.map((p) => [p, NAV_ITEMS.find((i) => i.path === p).short]), ['more', 'More']];
const BOTH_LOOKS = ['/', '/player', '/team', '/scorecards', '/matchups', '/compare', '/venue', '/fielding', '/query'];
export const hasBothLooks = (path) => BOTH_LOOKS.includes(path) || path.startsWith('/scorecard/');

const Mark = () => (
  <svg viewBox="0 0 64 64" aria-hidden="true"><rect x="13" y="6" width="6.5" height="20" rx="1.3" fill="var(--med)" /><rect x="9.6" y="25.6" width="13" height="36" rx="3" fill="var(--med)" />
    <circle cx="42" cy="22" r="19" fill="var(--bad)" /><path d="M33 8q9 14 0 28" fill="none" stroke="#fff" strokeWidth="2.4" strokeDasharray="3 3" /></svg>
);

const KIND = { player: 'Player', team: 'Team', venue: 'Ground' };
const hrefOf = (s) => (s.type === 'player' ? playerProfileUrl(s) : s.type === 'team' ? `/team?team=${encodeURIComponent(s.name)}&autoload=true` : `/venue?venue=${encodeURIComponent(s.name)}&autoload=true`);
const nameOf = (s) => s.display_name || s.details_name || s.name;
const plain = (t) => String(t || '').trim().toLowerCase().replace(/\s+/g, ' ');
const TRY = [{ type: 'player', name: 'Virat Kohli' }, { type: 'team', name: 'India' }, { type: 'venue', name: 'Wankhede Stadium, Mumbai' }];

/** Finding a player, a side or a ground; anything else typed is a question for the query builder. */
const Find = ({ onClose }) => {
  const navigate = useNavigate(); const [text, setText] = useState(''); const [found, setFound] = useState(null); const t = text.trim();
  useEffect(() => {
    if (t.length < 2) { setFound(null); return undefined; }
    let gone = false;
    const timer = setTimeout(() => fetch(`${config.API_URL}/search/suggestions?q=${encodeURIComponent(t)}`).then((r) => r.json())
      .then((d) => { if (!gone) setFound((d.suggestions || []).filter((s) => KIND[s.type]).slice(0, 7)); }).catch(() => { if (!gone) setFound([]); }), 180);
    return () => { gone = true; clearTimeout(timer); };
  }, [t]);
  const lately = readRecentEntities().filter((s) => KIND[s.type]).slice(0, 5); const list = t.length > 1 ? found || [] : lately.length ? lately : TRY; const ask = `/query?nl=${encodeURIComponent(t)}`;
  const go = (e) => { e.preventDefault(); if (!t) return; const same = list.find((s) => [s.name, s.display_name, s.details_name].map(plain).includes(plain(t))); navigate(same ? hrefOf(same) : ask); onClose(); };
  return (
    <form className="hb-drop" role="search" onSubmit={go}>
      {/* It opened because Search was pressed, so the keyboard is wanted. */}
      <input className="hs-find" type="search" autoFocus enterKeyHint="search" aria-label="Search players, teams and grounds" placeholder="Player, team or ground" value={text} onChange={(e) => setText(e.target.value)} />
      {list.map((s) => <Link key={`${s.type}${s.name}`} className="hs-row" to={hrefOf(s)} onClick={onClose}><span>{nameOf(s)}</span><small>{KIND[s.type]}</small></Link>)}
      {t.length > 1 && <Link className="hs-row" to={ask} onClick={onClose}><span>Ask “{t}”</span><small>Query</small></Link>}
    </form>
  );
};

const SiteBar = () => {
  const { pathname, search } = useLocation(); const chosen = useLookNow(); const both = hasBothLooks(pathname); const look = both ? chosen : 'night'; const [open, setOpen] = useState(null); const from = useRef(null);
  const close = useCallback(() => { setOpen(null); from.current?.focus?.({ preventScroll: true }); }, []); const shut = useCallback(() => setOpen(null), []);
  useEffect(loadLookFonts, []);
  useEffect(shut, [pathname, search, shut]);
  useEffect(() => {
    if (!open) return undefined;
    const was = document.body.style.overflow; document.body.style.overflow = 'hidden'; const key = (e) => { if (e.key === 'Escape') close(); }; document.addEventListener('keydown', key);
    return () => { document.body.style.overflow = was; document.removeEventListener('keydown', key); };
  }, [open, close]);
  const place = ([to, name], icon) => {
    const on = open ? open === to : to === pathname || (to === 'more' && !PRIMARY_NAV_PATHS.includes(pathname)); const inside = <>{icon && <Icon d={ICONS[to]} />}{name}</>;
    return to === 'more' || to === '/search'
      ? <button key={to} type="button" className={on ? 'on' : ''} aria-expanded={open === to} onClick={(e) => { from.current = e.currentTarget; setOpen(open === to ? null : to); }}>{inside}</button>
      : <Link key={to} to={to} className={on ? 'on' : ''} aria-current={to === pathname ? 'page' : undefined} onClick={shut}>{inside}</Link>;
  };
  return (
    <>
      <header className="hs hb-top" data-look={look}>
        <div>
          <Link className="hb-mark" to="/" aria-label="Hindsight home"><Mark />{both && 'Hindsight'}</Link>
          {!both && <h1>{getPageTitleForPath(pathname)}</h1>}
          <nav className="hb-links" aria-label="Main">{PLACES.slice(1).map((p) => place(p))}</nav>
          {both && <button type="button" className="hs-icon" role="switch" aria-checked={look === 'night'} aria-label="Dark" onClick={flipLook}><Icon d={look === 'night' ? SUN : MOON} /></button>}
        </div>
        {open === '/search' && <Find onClose={shut} />}
      </header>
      {open && <div className="hs hb-over" data-look={look} onClick={close} role="presentation">{open === 'more' && <div onClick={(e) => e.stopPropagation()} role="presentation"><MenuTiles look={look} onPick={shut} /></div>}</div>}
      <nav className="hs hb-foot" data-look={look} aria-label="Main navigation">{PLACES.map((p) => place(p, true))}</nav>
    </>
  );
};

export default SiteBar;
