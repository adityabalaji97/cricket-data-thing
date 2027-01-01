import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { usePageData } from '../pageKit/pageKit';
import Card from './Card';
import ShareSheet from './ShareSheet';
import Stack from './Stack';
import Trail, { tapped } from './Trail';
import { readPath, writePath } from './behind';
import { around, pageOf, periodCards, span } from './periodCards';
import { turn } from './periods';
import { useSheet } from './useSheet';

const FORMAT = { TEST: 'Tests', ODI: 'ODIs', T20: 'T20s' };

/** Where "now" starts, and where "then" does: whole years, so no story can be cut to the day. */
const When = ({ career: [first, last], then, now, look, big, onPick, onClose }) => {
  const { sheet, close } = useSheet(onClose); const years = Array.from({ length: last - first + 1 }, (_, i) => String(first + i)); const three = String(last - 2);
  const chip = (y, on, go) => <button key={y} type="button" className="hs-btn" aria-pressed={on} onClick={go}>{y}</button>;
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label="Which years?">
      <div className="hs-sheet hs-slot" ref={sheet}>
        <div className="hs-head"><h2>Which years?</h2><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <div className="hs-acts">{three > years[0] && <button type="button" className="hs-btn" aria-pressed={now[0] === three && then[0] === years[0]} onClick={() => onPick(null, null)}>Last three years v before</button>}{big && <button type="button" className="hs-btn" aria-pressed={big.year === now[0]} onClick={() => onPick(big.year)}>{big.year}, the biggest change{big.kind ? ` v ${big.kind}` : ''}</button>}</div>
        <h3>Now starts in</h3><div className="hs-acts tn-years">{years.filter((y) => y > then[0]).map((y) => chip(y, y === now[0], () => onPick(y)))}</div>
        <h3>Before starts in</h3><div className="hs-acts tn-years">{years.filter((y) => y < now[0]).map((y) => chip(y, y === then[0], () => onPick(now[0], y === years[0] ? null : y)))}</div>
      </div>
    </div>, document.body);
};

/**
 * Two sides of one question: a batter then and now, or two batters (GET /sides-page), each against the field on the same balls. Five cards, and behind every row the
 * balls it is made of, a tap at a time. q: what the address asks ({a, b, format, since, split, from, row, part}); to(patch, replace): goes to another address.
 * href(patch): that address; extra: cards of the caller's for two batters, by id; onWho: to choose another player.
 */
const TwoSides = ({ q, scope, look, to, href, controls, share, extra, onWho }) => {
  const self = q.a === q.b; const { format } = q; const ask = useMemo(() => ({ a: q.a, ...(self ? {} : { b: q.b }), format, scope }), [q.a, q.b, self, format, scope]);
  const query = new URLSearchParams({ ...ask, ...(self ? { ...(q.split ? { split: q.split } : {}), ...(q.from ? { since: q.from } : {}) } : q.since ? { since: q.since } : {}) }).toString(); const { status, data } = usePageData('/sides-page', query);
  const who = JSON.stringify(ask); const last = useRef({}); if (status === 'ready') last.current = { who, data }; const d = status === 'ready' ? data : last.current.who === who && (status === 'loading' || status === 'building') ? last.current.data : null; // the page stays while other years load
  const page = useMemo(() => (d?.nodes ? pageOf(d) : null), [d]); const big = useMemo(() => (page && !page.two && !q.from ? turn(page) : null), [page, q.from]); const [open, setOpen] = useState({}); const [asking, setAsking] = useState(false); const [sharing, setSharing] = useState(null);
  const split = useCallback((y, from = q.from) => { setAsking(false); to({ split: y, from, row: null, part: null }, true); }, [to, q.from]); const shut = useCallback(() => to({ row: null, part: null }, true), [to]); const stop = useCallback(() => setAsking(false), []);
  const cards = useMemo(() => { if (!page) return []; const own = periodCards(page, page.sides[0], page.sides[1], { open, onYear: split }); const by = Object.fromEntries(extra.map((c) => [c.id, c])); const [years, ...rest] = own; const at = rest.findIndex((c) => c.id === 'faced'); return [by.worth, years, ...rest.slice(0, at + 1), by.shared, by.innings, ...rest.slice(at + 1), by.both].filter(Boolean); }, [page, open, split, extra]);
  const path = useMemo(() => readPath(q.row), [q.row]); const name = d?.names?.[0] || q.a; const other = self ? null : d?.names?.[1] || q.b; const [then, now] = page?.sides || [];
  useEffect(() => { document.title = `${self ? `${name}, then and now` : `${name} v ${other}`} · Hindsight`; }, [name, other, self]);
  const tap = (e) => { const row = tapped(e); if (row) to({ row, part: null }); };
  const line = page && around(page);
  return (
    <div className={page?.two || !self ? 'tn-two' : ''}>
      <div className="hs-top"><h1 className="hs-q">{self
        ? <><button type="button" aria-label={`${name}. Change`} onClick={() => onWho('a')}>{name}</button>{page ? <>: <button type="button" className="tn-then" aria-label={`Then: ${span(then)}. Change`} onClick={() => setAsking(true)}>{span(then)}</button> or <button type="button" className="tn-now" aria-label={`Now: ${span(now)}. Change`} onClick={() => setAsking(true)}>{span(now)}</button>?</> : ', then and now'}</>
        : <><button type="button" className="p1" aria-label={`${name}. Change`} onClick={() => onWho('a')}>{name}</button> or <button type="button" className="p2" aria-label={`${other}. Change`} onClick={() => onWho('b')}>{other}</button>?</>}</h1><div>{share}</div></div>
      {controls}
      {line && <p className="tn-line">{line}</p>}
      {page && now[0] === now[1] && !page.two && <p className="tn-line">{now[0]} is one year so far.</p>}
      {big && big.year !== now[0] && <div className="hs-acts tn-big"><button type="button" className="hs-btn" onClick={() => split(big.year)}>Split at {big.year}, the biggest change{big.kind ? ` v ${big.kind}` : ''} ›</button></div>}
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
      {asking && page && d.career && <When career={d.career} then={then} now={now} look={look} big={big} onPick={(y, from) => split(y, from)} onClose={stop} />}
      {page && path.length > 0 && <Trail page={page} ask={ask} path={path} phase={q.part || ''} look={look} onGo={(next, part, further) => to({ row: writePath(next), part: part || null }, !further)} onClose={shut} />}
      {sharing && <ShareSheet card={{ ...sharing, note: (sharing.note || '').replace(/;? ?tap .*$/, ''), svg: page.two ? sharing.svg.replace(/var\(--s1e?\)/g, 'var(--p1)').replace(/var\(--s2\)/g, 'var(--p2)') : sharing.svg }} name={`${page.two ? `${name} or ${other}?` : `${name}: ${span(then)} or ${span(now)}?`} ${FORMAT[format]}${page.two ? ` since ${now[0].slice(1)}` : ''}`} look={look} kind={page.two ? 'compare_card' : 'then_now'} link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

export default TwoSides;
