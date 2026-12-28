import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { playerHref } from '../common/PlayerLink';
import { MEASURE, contest } from './teamCards';

const JOB = { openers: 'Opener', top: 'No. 3–4', middle: 'No. 5–7' };

/** Who else fits one place in the last XI (GET /intl-xi): the contenders by any of four measures, and the case for and against one of them. */
const SlotSheet = ({ data, slot, look, onClose }) => {
  const [k, setK] = useState(MEASURE[slot.kind][0][0]);
  const [who, setWho] = useState(slot.holder);
  const close = useRef(null); const sheet = useRef(null);
  useEffect(() => {
    const from = document.activeElement; const was = document.body.style.overflow; document.body.style.overflow = 'hidden'; close.current.focus();
    const key = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key !== 'Tab') return;
      const stops = [...sheet.current.querySelectorAll('button,a')]; const end = e.shiftKey ? stops[0] : stops[stops.length - 1];
      if (document.activeElement === end) { e.preventDefault(); (e.shiftKey ? stops[stops.length - 1] : stops[0]).focus(); }
    };
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('keydown', key); document.body.style.overflow = was; if (from?.focus) from.focus({ preventScroll: true }); };
  }, [onClose]);
  const { list, svg } = contest(slot, k); const c = slot.contenders.find((x) => x.name === who) || slot.contenders[0];
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label={`Who else fits: ${slot.holder}`}>
      <div className="hs-sheet hs-slot" ref={sheet}>
        <div className="hs-head"><h2>{JOB[slot.role] || slot.label}</h2><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <p>{(slot.had || []).map((h) => `${h.name} ${h.times}`).join(', ')} of the last {data.recent}</p>
        <div className="hs-views">{MEASURE[slot.kind].map(([m, name]) => <button key={m} type="button" aria-pressed={m === k} onClick={() => setK(m)}>{name}</button>)}</div>
        <div className="hs-over-pic">
          <div className="hs-pic" dangerouslySetInnerHTML={{ __html: svg }} />
          <div className="hs-hits" style={{ top: 0, bottom: 0 }}>{list.map((x) => <button key={x.name} type="button" aria-label={`${x.name}: the case`} aria-pressed={x.name === who} onClick={() => setWho(x.name)} />)}</div>
        </div>
        {c && (
          <div className="hs-case">
            <Link to={playerHref(c.name, { start: '2025-01-01', scope: 'all' })}>{c.name}</Link>
            {c.holder && <p>{slot.moved} v {data.last_opponent}</p>}
            {c.for && <p className="for">{c.for}</p>}
            {c.against && <p className="against">{c.against}</p>}
          </div>
        )}
        <div className="hs-foot"><span>touch a name for the case</span><span>in that role, all T20s since 2025</span></div>
      </div>
    </div>, document.body);
};

export default SlotSheet;
