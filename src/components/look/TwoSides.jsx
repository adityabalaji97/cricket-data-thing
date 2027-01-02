import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { usePageData } from '../pageKit/pageKit';
import Card from './Card';
import ShareSheet from './ShareSheet';
import Stack from './Stack';
import Trail, { tapped } from './Trail';
import { readPath, writePath } from './behind';
import { around, month, pageOf, periodCards, span } from './periodCards';
import { turn } from './periods';
import { useSheet } from './useSheet';

const FORMAT = { TEST: 'Tests', ODI: 'ODIs', T20: 'T20s' };

const first = (d) => (d.length > 4 ? d : `${d}-01-01`); const DAY = 'a date…';
const long = (d) => (d.length > 4 ? `${+d.slice(8)} ${month(d)}` : d);

/** The periods: where each starts, a year or any day, two of them or three. onPick(split, from): 'split' as the address has it. */
const When = ({ page, career: [from, to], days, look, found, onPick, onClose }) => {
  const { sheet, close } = useSheet(onClose); const years = Array.from({ length: to - from + 1 }, (_, i) => String(from + i)); const three = String(to - 2); const begin = page.sides[0][0] === days[0] ? years[0] : page.sides[0][0];
  const [starts, setStarts] = useState([begin, ...page.sides.slice(1).map((s) => s[0])]); const set = (i, v) => setStarts(starts.map((d, k) => (k === i ? v : d)));
  const inside = starts.every((d) => /^\d{4}(-\d\d-\d\d)?$/.test(d) && first(d) <= days[1]); const ok = inside && starts.every((d, i) => !i || first(d) > (i === 1 && first(starts[0]) < days[0] ? days[0] : first(starts[i - 1])));
  const more = () => { const last = starts[starts.length - 1]; const next = years.find((y) => `${y}-01-01` > first(last)); setStarts([...starts, next || days[1]]); };
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label="Which periods?">
      <div className="hs-sheet hs-slot" ref={sheet}>
        <div className="hs-head"><h2>Which periods?</h2><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <div className="hs-acts">{found && <button type="button" className="hs-btn" aria-pressed={found.on} onClick={() => onPick(found.split)}>{found.words}</button>}{three > years[0] && <button type="button" className="hs-btn" onClick={() => onPick(null)}>Last three years v before</button>}</div>
        <div className="tn-starts">{starts.map((d, i) => (
          // eslint-disable-next-line react/no-array-index-key
          <div key={i}>
            <label htmlFor={`tn-start-${i}`}>{['First', 'Second', 'Third'][i]} starts</label>
            <select id={`tn-start-${i}`} className="hs-word" value={d.length === 4 ? d : DAY} onChange={(e) => set(i, e.target.value === DAY ? (d && first(d) > days[0] ? first(d) : days[0]) : e.target.value)}>{years.map((y) => <option key={y} value={y}>{y}</option>)}<option value={DAY}>{DAY}</option></select>
            {d.length !== 4 && <input type="date" aria-label={`${['First', 'Second', 'Third'][i]} period’s first day`} value={d} min={days[0]} max={days[1]} onChange={(e) => set(i, e.target.value)} />}
            {i === 2 && <button type="button" className="hs-x" aria-label="Remove the third period" onClick={() => setStarts(starts.slice(0, 2))}>×</button>}
          </div>))}
        </div>
        {!ok && <p className="tn-say">Each period has to start after the one before, and by {long(days[1])}.</p>}
        <div className="hs-acts">{starts.length < 3 && <button type="button" className="hs-btn" onClick={more}>Add a third period</button>}<button type="button" className="hs-btn on" disabled={!ok} onClick={() => onPick(starts.slice(1).join(','), starts[0] === years[0] ? null : starts[0])}>Show</button></div>
      </div>
    </div>, document.body);
};

/**
 * Two sides of one question: a batter in two periods or three, or two batters (GET /sides-page), each against the field on the same balls. Five cards, and behind every row the
 * balls it is made of, a tap at a time. q: what the address asks ({a, b, format, since, split, from, row, part}); to(patch, replace): goes to another address.
 * href(patch): that address; extra: cards of the caller's for two batters, by id; onWho: to choose another player.
 */
const TwoSides = ({ q, scope, look, to, href, controls, share, extra, onWho }) => {
  const self = q.a === q.b; const { format } = q; const ask = useMemo(() => ({ a: q.a, ...(self ? {} : { b: q.b }), format, scope }), [q.a, q.b, self, format, scope]);
  const query = new URLSearchParams({ ...ask, ...(self ? { ...(q.split ? { split: q.split } : {}), ...(q.from ? { since: q.from } : {}) } : q.since ? { since: q.since } : {}) }).toString(); const { status, data } = usePageData('/sides-page', query);
  const who = JSON.stringify(ask); const last = useRef({}); if (status === 'ready') last.current = { who, data }; const d = status === 'ready' ? data : last.current.who === who && (status === 'loading' || status === 'building') ? last.current.data : null; // the page stays while other years load
  const page = useMemo(() => (d?.nodes ? pageOf(d) : null), [d]); const found = useMemo(() => { // where his matches split by themselves; failing that, the year he changed most
    if (!page || page.two) return null; const at = page.breaks; if (at.length) { const split = at.join(','); return { split, on: page.sides.slice(1).map((s) => s[0]).join(',') === split, words: `Where it changed: ${at.map(month).join(' and ')}` }; }
    const big = q.from || page.sides.length > 2 || page.sides[1].label ? null : turn(page); return big && { split: big.year, on: big.year === page.sides[1][0], words: `${big.year}, the biggest change${big.kind ? ` v ${big.kind}` : ''}` };
  }, [page, q.from]); const [open, setOpen] = useState({}); const [asking, setAsking] = useState(false); const [sharing, setSharing] = useState(null);
  const split = useCallback((y, from = q.from) => { setAsking(false); to({ split: y, from, row: null, part: null }, true); }, [to, q.from]); const shut = useCallback(() => to({ row: null, part: null }, true), [to]); const stop = useCallback(() => setAsking(false), []); const when = useCallback(() => setAsking(true), []);
  const cards = useMemo(() => { if (!page) return []; const own = periodCards(page, { open, onYear: split, onWhen: when }); const by = Object.fromEntries(extra.map((c) => [c.id, c])); const [years, ...rest] = own; const at = rest.findIndex((c) => c.id === 'faced'); return [by.worth, years, ...rest.slice(0, at + 1), by.shared, by.innings, ...rest.slice(at + 1), by.both].filter(Boolean); }, [page, open, split, when, extra]);
  const path = useMemo(() => readPath(q.row), [q.row]); const name = d?.names?.[0] || q.a; const other = self ? null : d?.names?.[1] || q.b; const S = page?.sides || []; const now = S[S.length - 1]; const full = (s) => s.full || span(s);
  useEffect(() => { document.title = `${self ? `${name}, then and now` : `${name} v ${other}`} · Hindsight`; }, [name, other, self]);
  const tap = (e) => { const row = tapped(e); if (row) to({ row, part: null }); };
  const line = page && around(page);
  return (
    <div className={page?.two || !self ? 'tn-two' : S.length > 2 ? 'tn-three' : ''}>
      <div className="hs-top"><h1 className="hs-q">{self
        ? <><span className="tn-word"><button type="button" aria-label={`${name}. Change`} onClick={() => onWho('a')}>{name}</button>{page && ':'}</span>{page ? <>{' '}{S.map((s, i) => <React.Fragment key={s[0]}>{i > 0 && (i < S.length - 1 ? ' ' : ' or ')}<span className="tn-word"><button type="button" className={!i ? 'tn-then' : i < S.length - 1 ? 'tn-mid' : 'tn-now'} aria-label={`${full(s)}. Change`} onClick={when}>{full(s)}</button>{i === S.length - 1 ? '?' : i < S.length - 2 ? ',' : ''}</span></React.Fragment>)}</> : ', then and now'}</>
        : <><button type="button" className="p1" aria-label={`${name}. Change`} onClick={() => onWho('a')}>{name}</button> or <button type="button" className="p2" aria-label={`${other}. Change`} onClick={() => onWho('b')}>{other}</button>?</>}</h1><div>{share}</div></div>
      {controls}
      {line && <p className="tn-line">{line}</p>}
      {page && now[0] === now[1] && now[0].length === 4 && !page.two && <p className="tn-line">{now[0]} is one year so far.</p>}
      {found && !found.on && <div className="hs-acts tn-big"><button type="button" className="hs-btn" onClick={() => split(found.split, null)}>{found.words} ›</button></div>}
      {!page && !d && (status === 'loading' || status === 'building') && <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>}
      {(status === 'error' || status === 'empty') && <p className="hs-msg">This couldn’t load just now. Try again shortly.</p>}
      {d?.missing && <p className="hs-msg">No {FORMAT[format]} here for {d.missing.join(' or ')}.</p>}
      {d?.short && <p className="hs-msg">{name} hasn’t batted in {FORMAT[format]} over enough years to set now against then.</p>}
      {cards.length > 0 && (
        // eslint-disable-next-line jsx-a11y/no-static-element-interactions
        <div onClick={tap} onKeyDown={tap} style={status === 'ready' ? undefined : { opacity: 0.55 }} aria-busy={status !== 'ready'}>
          <Stack>{cards.map((c) => <Card key={c.id} card={c.more ? { ...c, extra: <button type="button" className="hs-btn" onClick={() => setOpen({ ...open, [c.id]: true })}>{c.more} more ›</button> } : c} onShare={setSharing} />)}</Stack>
        </div>
      )}
      {!self && page && <div className="hs-acts">{[q.a, q.b].map((n, i) => <Link key={n} className="hs-btn" to={href({ a: n, b: n, since: null })}>{d.names[i]}, then and now</Link>)}</div>}
      {asking && page && d.career && <When page={page} career={d.career} days={d.days} look={look} found={found} onPick={(at, from = null) => split(at, from)} onClose={stop} />}
      {page && path.length > 0 && <Trail page={page} ask={ask} path={path} phase={q.part || ''} look={look} onGo={(next, part, further) => to({ row: writePath(next), part: part || null }, !further)} onClose={shut} />}
      {sharing && <ShareSheet card={{ ...sharing, note: (sharing.note || '').replace(/;? ?tap .*$/, ''), svg: page.two ? sharing.svg.replace(/var\(--s1e?\)/g, 'var(--p1)').replace(/var\(--s2\)/g, 'var(--p2)') : sharing.svg }} name={`${page.two ? `${name} or ${other}?` : `${name}: ${S.slice(0, -1).map(full).join(', ')} or ${full(now)}?`} ${FORMAT[format]}${page.two ? ` since ${now[0].slice(1)}` : ''}`} look={look} kind={page.two ? 'compare_card' : 'then_now'} link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

export default TwoSides;
