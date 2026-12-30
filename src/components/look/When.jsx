import React, { useState } from 'react';
import { FORMAT_WORDS } from '../pageKit/pageKit';

/** The page's question line: its words, then the format and the years as underlined words to change. win: pageKit's readWindow; from: the first day of the data shown; career: what the longest period is called. */
const When = ({ children, win, formats, from, onChange, career = 'all years' }) => {
  const [dates, setDates] = useState(null); // {start, end} while they are being chosen
  const setPeriod = (period) => {
    if (period === 'dates') { setDates({ start: win.start || from || '', end: win.end || '' }); return; }
    setDates(null);
    if (period !== 'custom') onChange({ period });
  };
  const recent = win.period === 'recent' && from ? `since ${from.slice(0, 4)}` : 'recent years';
  const ok = dates && dates.start && (!dates.end || dates.end >= dates.start);
  return (
    <>
      <div className="hs-ask">
        {children}
        {formats.length < 2 ? `${FORMAT_WORDS[win.fmt]}s` : <select className="hs-word" aria-label="Format" value={win.fmt} onChange={(e) => onChange({ fmt: e.target.value })}>
          {formats.map((f) => <option key={f} value={f}>{FORMAT_WORDS[f]}s</option>)}
        </select>}{' '}
        <select className="hs-word" aria-label="Period" value={dates ? 'dates' : win.period} onChange={(e) => setPeriod(e.target.value)}>
          <option value="recent">{recent}</option>
          <option value="career">{career}</option>
          {win.period === 'custom' && <option value="custom">{`${win.start}${win.end ? ` to ${win.end}` : ' on'}`}</option>}
          <option value="dates">choose dates</option>
        </select>
      </div>
      {dates && (
        <div className="hs-pick" style={{ marginTop: 8 }}>
          {[['start', 'From'], ['end', 'To']].map(([k, l]) => <input key={k} type="date" aria-label={l} value={dates[k]} onChange={(e) => setDates({ ...dates, [k]: e.target.value })} />)}
          <button type="button" className="hs-btn on" style={{ justifyContent: 'center' }} disabled={!ok}
            onClick={() => { onChange({ period: 'custom', start: dates.start, end: dates.end || null }); setDates(null); }}>Show</button>
        </div>
      )}
    </>
  );
};

export default When;
