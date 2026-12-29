import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import config from '../../config';
import { apiQuery } from '../../utils/matchupLinks';
import { num } from './kit';
import { HANDS, TYPE, cap } from './matchupCards';
import { useSheet } from './useSheet';

const UNDER = { pace: ['rap', 'lap'], spin: ['off', 'leg', 'sla', 'lws'] };

/** Who bats, or who bowls, in a matchup (GET /matchup-options): everyone on that side, hands or kinds of bowling, then its players, each with the
    balls it would leave against the other side as it stands; and a search for anybody else. onPick: called with the change to the address. */
const SideSheet = ({ side, ask, look, short, onPick, onClose }) => {
  const { sheet, close } = useSheet(onClose); const bat = side === 'bat'; const other = bat ? ask.bowl || ask.bowl_team || ask.bowl_type : ask.bat || ask.bat_team || ask.bat_hand;
  const team = bat ? ask.bat_team : ask.bowl_team; const now = bat ? ask.bat || ask.bat_hand : ask.bowl || ask.bowl_type; const named = Boolean(team || ask.bat || ask.bowl || (bat ? ask.bowl_team : ask.bat_team));
  const [text, setText] = useState(''); const [found, setFound] = useState(null); const [had, setHad] = useState(null); const find = useRef(null);
  useEffect(() => { if (window.matchMedia?.('(pointer:fine)').matches) find.current?.focus(); }, []); // on a phone the keyboard would hide the list
  useEffect(() => {
    if (!named) return undefined;
    let gone = false;
    fetch(`${config.API_URL}/matchup-options?side=${side}&${apiQuery(ask)}`).then((r) => (r.ok ? r.json() : null)).then((d) => { if (!gone) setHad(d || {}); }).catch(() => { if (!gone) setHad({}); });
    return () => { gone = true; };
  }, [side, ask, named]);
  const t = text.trim();
  useEffect(() => {
    if (t.length < 2) { setFound(null); return undefined; }
    let gone = false;
    const timer = setTimeout(() => fetch(`${config.API_URL}/search/suggestions?q=${encodeURIComponent(t)}`).then((r) => r.json()).then((d) => { if (!gone) setFound((d.suggestions || []).filter((s) => ['player', 'team'].includes(s.type))); }).catch(() => { if (!gone) setFound([]); }), 180);
    return () => { gone = true; clearTimeout(timer); };
  }, [t]);

  // A player off the list is part of the side shown; one found by searching stands alone, unless he is on the list too.
  const listed = new Map(had?.players || []);
  const pick = {
    all: () => onPick(bat ? { bat: null, bat_hand: null } : { bowl: null, bowl_type: null }),
    kind: (k, alone) => onPick(bat ? { bat_hand: k, bat: null, ...(alone ? { bat_team: null } : {}) } : { bowl_type: k, bowl: null, ...(alone ? { bowl_team: null } : {}) }),
    player: (n) => { const alone = team && !listed.has(n); onPick(bat ? { bat: n, bat_hand: null, ...(alone ? { bat_team: null } : {}) } : { bowl: n, bowl_type: null, ...(alone ? { bowl_team: null } : {}) }); },
    team: (n) => onPick(bat ? { bat_team: n, bat: null, bat_hand: null } : { bowl_team: n, bowl: null, bowl_type: null }),
  };
  const row = (key, label, n, on, act, set) => (
    <button key={key} type="button" className={`hs-row${set ? ' in' : ''}${n != null && n < 6 ? ' few' : ''}`} aria-pressed={on} disabled={n === 0} onClick={act}>
      <span>{label}</span>{n != null && <small>{n ? `${num(n)} ${n === 1 ? 'ball' : 'balls'}${n < 6 ? ', too few' : ''}` : 'never met'}</small>}
    </button>
  );
  const words = bat ? HANDS : TYPE; const kinds = bat ? had?.hands : had?.types; const match = (w) => w.toLowerCase().includes(t.toLowerCase());
  const others = [...new Map((found || []).map((s) => [s.type + (s.display_name || s.name), { ...s, n: s.display_name || s.name }])).values()].filter((s) => s.type === 'team' || !listed.has(s.n));
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label={bat ? 'Who bats' : 'Who bowls'}>
      <div className="hs-sheet hs-slot" ref={sheet}>
        <div className="hs-head"><h2>{bat ? 'Who bats' : 'Who bowls'}</h2><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <input className="hs-find" type="search" ref={find} placeholder={bat ? 'Any batter, side or hand' : 'Any bowler, side or kind'} aria-label="Search" value={text} onChange={(e) => setText(e.target.value)} />
        {t.length > 1 ? (
          <>
            {Object.keys(words).filter((k) => match(words[k])).map((k) => row(k, `${cap(words[k])}, any side`, null, false, () => pick.kind(k, true)))}
            {[...listed.keys()].filter(match).slice(0, 8).map((n) => row(n, n, listed.get(n), n === now, () => pick.player(n)))}
            {others.map((s) => row(s.type + s.n, s.type === 'team' ? s.n : `${s.n}${s.side ? `, ${s.side}` : ''}`, null, s.n === now, () => (s.type === 'team' ? pick.team(s.n) : pick.player(s.n))))}
            {found && !others.length && ![...listed.keys(), ...Object.values(words)].some(match) && <p>Nobody by that name.</p>}
          </>
        ) : named ? (
          <>
            {!had && <div className="hs-wait" aria-busy="true" />}
            {had && (team || other) && row('all', team ? `All of ${short(team)}` : bat ? 'Everyone' : 'All bowling', had.all ?? null, !now, pick.all)}
            {had && kinds && (bat ? Object.keys(HANDS).filter((k) => kinds[k]).map((k) => row(k, cap(HANDS[k]), kinds[k], now === k, () => pick.kind(k), true))
              : Object.keys(UNDER).filter((k) => kinds[k]).map((k) => [row(k, cap(TYPE[k]), kinds[k], now === k, () => pick.kind(k)), ...UNDER[k].filter((u) => kinds[u]).map((u) => row(u, cap(TYPE[u]), kinds[u], now === u, () => pick.kind(u), true))]))}
            {had?.players?.length > 0 && <h3>{bat ? 'Batters' : 'Bowlers'}, most balls first</h3>}
            {(had?.players || []).map(([n, b]) => row(n, n, b, n === now, () => pick.player(n)))}
          </>
        ) : (
          <>{Object.keys(words).map((k) => row(k, cap(words[k]), null, now === k, () => pick.kind(k), !['pace', 'spin'].includes(k) && !bat))}<p>Or type a name.</p></>
        )}
      </div>
    </div>, document.body);
};

export default SideSheet;
