import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import config from '../../config';
import { useSheet } from './useSheet';

/** Choosing one player, or one side: a search, and before anything is typed a few to start from. near: [[name, figure]]. */
const WhoSheet = ({ title, now, near = [], nearTitle, kind = 'player', look, onPick, onClose }) => {
  const { sheet, close } = useSheet(onClose); const find = useRef(null); const [text, setText] = useState(''); const [found, setFound] = useState(null); const t = text.trim();
  useEffect(() => { if (window.matchMedia?.('(pointer:fine)').matches) find.current?.focus(); }, []); // on a phone the keyboard would hide the list
  useEffect(() => {
    if (t.length < 2) { setFound(null); return undefined; }
    let gone = false;
    const timer = setTimeout(() => fetch(`${config.API_URL}/search/suggestions?q=${encodeURIComponent(t)}`).then((r) => r.json()).then((d) => { if (!gone) setFound([...new Set((d.suggestions || []).filter((s) => s.type === kind).map((s) => s.display_name || s.name))]); }).catch(() => { if (!gone) setFound([]); }), 180);
    return () => { gone = true; clearTimeout(timer); };
  }, [t, kind]);
  const list = t.length > 1 ? (found || []).map((n) => [n]) : near;
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label={title}>
      <div className="hs-sheet hs-slot" ref={sheet}>
        <div className="hs-head"><h2>{title}</h2><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <input className="hs-find" type="search" ref={find} placeholder={{ team: 'Any side', venue: 'Any ground' }[kind] || 'Any player'} aria-label="Search" value={text} onChange={(e) => setText(e.target.value)} />
        {t.length < 2 && near.length > 0 && <h3>{nearTitle}</h3>}
        {list.map(([n, v]) => <button key={n} type="button" className="hs-row" aria-pressed={n === now} onClick={() => onPick(n)}><span>{n}</span>{v && <small>{v}</small>}</button>)}
        {t.length > 1 && found && !found.length && <p>{{ team: 'No side', venue: 'No ground' }[kind] || 'Nobody'} by that name.</p>}
      </div>
    </div>, document.body);
};

export default WhoSheet;
