import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { playerHref } from '../common/PlayerLink';
import { MEASURE, contest, plain } from './teamCards';
import { useSheet } from './useSheet';

const JOB = { openers: 'Opener', top: 'No. 3–4', middle: 'No. 5–7' };

/** Who else fits one place in the last XI (GET /intl-xi): the contenders by any of four measures, and the case for and against one of them. */
const SlotSheet = ({ data, slot, look, onClose }) => {
  const [k, setK] = useState(MEASURE[slot.kind][0][0]);
  const [who, setWho] = useState(slot.holder);
  const { sheet, close } = useSheet(onClose);
  const { list, svg } = contest(slot, k); const c = slot.contenders.find((x) => x.name === who) || slot.contenders[0];
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label={`Who else fits: ${slot.holder}`}>
      <div className="hs-sheet hs-slot" ref={sheet}>
        <div className="hs-head"><h2>{JOB[slot.role] || slot.label}</h2><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <p>{(slot.had || []).map((h) => `${plain(h.name)} ${h.times}`).join(', ')} of the last {data.recent}</p>
        <div className="hs-views">{MEASURE[slot.kind].map(([m, name]) => <button key={m} type="button" aria-pressed={m === k} onClick={() => setK(m)}>{name}</button>)}</div>
        <div className="hs-over-pic">
          <div className="hs-pic" dangerouslySetInnerHTML={{ __html: svg }} />
          <div className="hs-hits" style={{ top: 0, bottom: 0 }}>{list.map((x) => <button key={x.name} type="button" aria-label={`${x.name}: the case`} aria-pressed={x.name === who} onClick={() => setWho(x.name)} />)}</div>
        </div>
        {c && (
          <div className="hs-case">
            <Link to={playerHref(c.name, { start: '2025-01-01', scope: 'all' })}>{plain(c.name)}</Link>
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
