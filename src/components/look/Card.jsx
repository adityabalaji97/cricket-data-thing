import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';

export const Icon = ({ d }) => <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
const SUN = 'M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4';
const MOON = 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z';
const UP = 'M12 15V4m0 0L8 8m4-4l4 4M5 13v6h14v-6';
const INFO = 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M12 11v5M12 8v.01';
const day = (iso) => { const d = new Date(`${iso}T00:00:00`); return `${d.getDate()} ${d.toLocaleString('en', { month: 'short' })} ${d.getFullYear()}`; };

/** Scorebook or Floodlit (useLook.js). */
export const LookSwitch = ({ look, flip }) => (
  <button type="button" className="hs-icon" role="switch" aria-checked={look === 'night'} aria-label="Dark" onClick={flip}><Icon d={look === 'night' ? SUN : MOON} /></button>
);

const Match = ({ m }) => {
  const inside = (
    <>
      {m.sides.map((s) => <React.Fragment key={s.team}>{s.won ? <b>{s.team}</b> : <span>{s.team}</span>}{s.won ? <b>{s.score}</b> : <span>{s.score}</span>}</React.Fragment>)}
      <small>{m.result}, {day(m.date)}</small>
    </>
  );
  return m.id ? <Link className="hs-match" to={`/scorecard/${m.id}`}>{inside}</Link> : <div className="hs-match">{inside}</div>;
};

/**
 * One question and its picture. card: {id, title, svg, note, sample, claim, keys? (names, or {name, mark: good|bad|bar}), figure?, figs?, top?, rows?, points?, extra?, about?, query?, small?,
 * views?: [{name, svg, note}], drawings of the same thing to switch between, start?: which first, onView?: told of a switch,
 * hits?: {from, to, items: [{label, to} or {label, onClick}]}, a row of the picture each, from and to as shares of its height (across: the columns, when a row holds several, starting at left%), tap?: {label, to, at}, the whole picture as one button: at(share across, or null from the keyboard), down to share `to` of its height, pic?: the drawing for a shared picture, when the page's is too long}.
 */
const Card = ({ card: given, onShare }) => {
  const [view, setView] = useState(given.start || 0);
  const card = given.views ? { ...given, ...given.views[view] } : given;
  useEffect(() => setView(given.start || 0), [given.start]);
  const [open, setOpen] = useState(false);
  const [dot, setDot] = useState(null);
  const html = useMemo(() => ({ __html: card.svg }), [card.svg]);
  const touch = (e) => {
    const c = card.points && e.target.closest?.('[data-dot]');
    if (c) setDot((was) => (was === card.points[c.dataset.dot] ? null : card.points[c.dataset.dot]));
  };
  const about = card.about?.what || card.query;
  return (
    <section className="hs-card" id={card.id}>
      <div className="hs-head">
        <h2>{card.title}</h2>
        <div>
          {about && <button type="button" className="hs-icon" aria-label={`About: ${card.title}`} aria-expanded={open} onClick={() => setOpen(!open)}><Icon d={INFO} /></button>}
          {card.svg && <button type="button" className="hs-icon" aria-label={`Share: ${card.title}`} onClick={() => onShare(card)}><Icon d={UP} /></button>}
        </div>
      </div>
      {card.figure && <div className="hs-fig">{card.figure}</div>}
      {card.figs && <div className="hs-figs">{card.figs.map(([v, l]) => <div key={l}><b>{v}</b><span>{l}</span></div>)}</div>}
      {card.keys && <div className="hs-keys">{card.keys.map((k) => <span key={k.name || k} className={k.mark}>{k.name || k}</span>)}</div>}
      {/* The picture is our own markup, with everything from the data escaped (kit.js). */}
      {card.svg && card.tap && (
        <div className="hs-over-pic">
          <div className="hs-pic" dangerouslySetInnerHTML={html} />
          <button type="button" className="hs-tap" style={{ bottom: `${100 * (1 - card.tap.to)}%` }} aria-label={card.tap.label} onClick={(e) => { const box = e.currentTarget.getBoundingClientRect(); card.tap.at(e.detail ? (e.clientX - box.left) / box.width : null); }} />
        </div>
      )}
      {card.svg && !card.hits && !card.tap && <div className="hs-pic" onClick={touch} dangerouslySetInnerHTML={html} />}
      {card.svg && card.hits && (
        <div className="hs-over-pic">
          <div className="hs-pic" dangerouslySetInnerHTML={html} />
          <div className="hs-hits" style={{ top: `${100 * card.hits.from}%`, bottom: `${100 * (1 - card.hits.to)}%`, ...(card.hits.across ? { gridTemplateColumns: card.hits.across, left: `${card.hits.left || 0}%` } : {}) }}>
            {card.hits.items.map((h, i) => (h.to ? <Link key={`${h.label}${i}`} to={h.to} aria-label={h.label} /> : h.onClick ? <button key={`${h.label}${i}`} type="button" aria-label={h.label} onClick={h.onClick} /> : <span key={`${h.label}${i}`} />))}
          </div>
        </div>
      )}
      {dot && <div className="hs-dot" role="status"><span>{dot.total} in {dot.year}, {dot.won ? 'defended' : 'chased down'}</span>{dot.match_id && <Link to={`/scorecard/${dot.match_id}`}>Scorecard</Link>}</div>}
      {given.views?.length > 1 && <div className="hs-views">{given.views.map((v, i) => <button key={v.name} type="button" aria-pressed={i === view} onClick={() => { setView(i); given.onView?.(i); }}>{v.name}</button>)}</div>}
      {card.extra && <div className="hs-extra">{card.extra}</div>}
      {card.rows?.map((m) => <Match key={m.id || m.date + m.sides[0].team} m={m} />)}
      {open && (
        <div className="hs-about">
          {card.about?.what && <p>{card.about.what}</p>}
          {card.about?.method && <p>{card.about.method}</p>}
          {(card.about?.definitions || []).map((d) => <p key={d.term}>{d.term}: {d.meaning}</p>)}
          {card.query && <Link to={card.query.replace(/^https?:\/\/[^/]+/, '')}>Open in the query builder</Link>}
        </div>
      )}
      <div className="hs-foot"><span>{card.note}</span><span>{card.sample}{card.small ? ', small sample' : ''}</span></div>
    </section>
  );
};

export default Card;
