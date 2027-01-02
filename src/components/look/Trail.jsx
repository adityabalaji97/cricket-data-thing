import React, { useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { usePageData } from '../pageKit/pageKit';
import { askFor, inside, keyOf, phasesOf, trailWord, writePath, yearsOf } from './behind';
import { useSheet } from './useSheet';

/** A tap, or Enter, on a row of a picture: what the row opens, or null. */
export const tapped = (e) => { const g = e.target.closest?.('[data-tap]'); if (!g || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return null; e.preventDefault(); return g.dataset.tap; };

/**
 * What is behind a row, a tap at a time: "Pace › Good length › Drive", and in which part of the innings. Every step keeps the ones before it and says how many balls
 * are left. path: [[cut, value]], in the order tapped; onGo(path, phase, further): further for a step the back button should undo; ask: who and in what, as GET /sides-behind takes it.
 */
const Trail = ({ page, ask, path, phase, look, onGo, onClose }) => {
  const { sheet, close } = useSheet(onClose); const row = writePath(path); const { status, data } = usePageData('/sides-behind', new URLSearchParams({ ...ask, years: yearsOf(page), path: row }).toString());
  const nodes = useMemo(() => ({ ...page.nodes, ...data?.nodes }), [page, data]); const [all, setAll] = useState(''); const every = useMemo(() => Object.fromEntries(all.split(' ').filter((k) => k.startsWith(`${row}:`)).map((k) => [k.slice(row.length + 1), true])), [all, row]);
  const ready = status === 'ready'; const view = useMemo(() => (ready ? inside(page, nodes, path, phase, every) : null), [ready, page, nodes, path, phase, every]); const phases = ready ? phasesOf(page.format, nodes, path) : []; const say = (p) => trailWord(p, page.format);
  const tap = (e) => { const next = tapped(e); if (!next) return; const [k, v] = next.split('='); onGo([...path.filter(([d]) => !(k === 'type' && d === 'kind')), [k, v]], phase, true); sheet.current.parentElement.scrollTop = 0; };
  return createPortal(
    <div className={`hs hs-over${page.two ? ' tn-two' : page.sides.length > 2 ? ' tn-three' : ''}`} data-look={look} role="dialog" aria-modal="true" aria-label={`${page.name}: ${path.map(say).join(', ')}`}>
      <div className="hs-sheet hs-slot tn-trail" ref={sheet}>
        <div className="hs-head"><p>{page.name}</p><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <h2>{path.map((p, i) => <React.Fragment key={keyOf([p])}>{i > 0 && <i> › </i>}{i < path.length - 1 ? <button type="button" onClick={() => onGo(path.slice(0, i + 1), phase)}>{say(p)}</button> : <span>{say(p)}</span>}</React.Fragment>)}{phase && <i> · {trailWord(['phase', phase])}</i>}</h2>
        {phases.length > 0 && <div className="hs-views tn-phases">{phases.map((p) => <button key={p.code} type="button" aria-pressed={p.code === phase} onClick={() => onGo(path, p.code)}>{p.name}{p.balls.length > 2 ? p.balls.map((n, i) => <small key={page.sides[i][0]}>{n}</small>) : <small>{p.balls.join(' · ')}</small>}</button>)}</div>}
        {!ready && (status === 'error' || status === 'empty') && <p className="tn-say">This couldn’t load just now. Try again shortly.</p>}
        {!ready && (status === 'loading' || status === 'building') && <div aria-busy="true"><div className="hs-wait" /></div>}
        {ready && !view && <p className="tn-say">Under 6 balls on every side.</p>}
        {view && (
          // eslint-disable-next-line jsx-a11y/no-static-element-interactions
          <div onClick={tap} onKeyDown={tap}>
            <p className="tn-left">{view.left}</p>
            <div className="hs-keys">{view.keys.map((k) => <span key={k.name} className={k.mark}>{k.name}</span>)}</div>
            {/* The pictures are our own markup; names in them are escaped (kit.js). */}
            {view.parts.map((p) => <React.Fragment key={p.id}>{p.title && <h3>{p.title}</h3>}<div className="hs-pic" dangerouslySetInnerHTML={{ __html: p.svg }} />{p.more > 0 && <button type="button" className="hs-btn" onClick={() => setAll(`${all} ${row}:${p.id}`)}>{p.more} more ›</button>}</React.Fragment>)}
            {view.say && <p className="tn-say">{view.say}</p>}
          </div>
        )}
        <div className="hs-acts">{path.length > 1 && <button type="button" className="hs-btn" onClick={() => onGo(path.slice(0, -1), phase)}>‹ {say(path[path.length - 2])}</button>}<Link className="hs-btn" to={askFor(page, phase ? [...path, ['phase', phase]] : path)}>Open in the query builder ›</Link></div>
      </div>
    </div>, document.body);
};

export default Trail;
