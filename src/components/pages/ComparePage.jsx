import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { matchupHref } from '../../utils/matchupLinks';
import { playerHref } from '../common/PlayerLink';
import Card from '../look/Card';
import ShareSheet from '../look/ShareSheet';
import Stack from '../look/Stack';
import WhoSheet from '../look/WhoSheet';
import { compareCards, figure, sides } from '../look/compareCards';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { usePageData } from '../pageKit/pageKit';
import ShareButton from '../ui/ShareButton';
import TwoSides from '../look/TwoSides';

// Two players (/compare?a=…&b=…), or one against himself (the same name twice: split, the first year of "now", and from). Batting is GET /sides-page (look/TwoSides),
// with the Impact, same-bowlers and innings cards of GET /compare-page, which draws all of bowling. The heading's names and the line under it are the controls; every
// state has its own address: format, role=bowl, in (a competition, or all), since, and row and part for what is open behind a row.

const FORMATS = [['T20', 'T20s'], ['ODI', 'ODIs'], ['TEST', 'Tests']];
const LEAGUES = ['IPL', 'T20I', 'BBL', 'PSL', 'CPL', 'SA20', 'T20 Blast', 'ILT20', 'MLC'];
const YEARS = ['2015', '2018', '2020', '2022', '2023', '2024', '2025'];
const EXAMPLES = [
  ['Two batters', [['Virat Kohli', 'Rohit Sharma'], ['Travis Head', 'Abhishek Sharma'], ['Steven Smith', 'Joe Root', { format: 'TEST' }], ['Virat Kohli', 'Babar Azam', { format: 'ODI' }]]],
  ['Two bowlers', [['Jasprit Bumrah', 'Rashid Khan', { role: 'bowl' }], ['Pat Cummins', 'Jasprit Bumrah', { role: 'bowl', format: 'TEST' }]]],
  ['Then and now', [['Steven Smith', 'Steven Smith', { format: 'TEST', split: '2020' }], ['Ishan Kishan', 'Ishan Kishan', { split: '2026' }], ['Rohit Sharma', 'Rohit Sharma', { format: 'ODI', split: '2022' }]]],
  ['Two all-rounders', [['Ravindra Jadeja', 'Axar Patel', { role: 'bowl' }]]],
];
export const compareHref = (q) => { const p = new URLSearchParams(); ['a', 'b', 'format', 'role', 'in', 'since', 'split', 'from', 'row', 'part'].forEach((k) => { if (q[k] && !(k === 'format' && q[k] === 'T20')) p.set(k, q[k]); }); const s = p.toString(); return `/compare${s ? `?${s}` : ''}`; };

const NONE = [];
const Word = ({ label, value, options, onChange }) => <select className="hs-word" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>{options.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select>;

const ComparePage = () => {
  const { search } = useLocation(); const navigate = useNavigate(); const [look] = useLook(); const [sharing, setSharing] = useState(null); const [who, setWho] = useState(null);
  const q = useMemo(() => { const p = new URLSearchParams(search); const o = {}; ['a', 'b', 'format', 'role', 'in', 'since', 'split', 'from', 'row', 'part', 'tab', 'bat', 'bowl'].forEach((k) => { if (p.get(k)) o[k] = p.get(k); }); o.format = ['ODI', 'TEST'].includes(o.format) ? o.format : 'T20'; return o; }, [search]);
  const { a, b, format } = q; const t20 = format === 'T20'; const start = t20 ? String(new Date().getFullYear() - 2) : '2015'; /* as default_since on the server */ const asked = ['bat', 'bowl'].includes(q.role) && !(q.a && q.a === q.b) ? q.role : null; const since = q.since || start; const where = format === 'TEST' ? 'all' : q.in || 'strong'; const both = Boolean(a && b); const self = both && a === b; const asked2 = both && !self;
  const { status, data: d } = usePageData(asked2 ? '/compare-page' : null, asked2 ? new URLSearchParams({ a, b, format, ...(asked ? { role: asked } : {}), scope: where, since }).toString() : '');
  const role = asked || (self ? 'bat' : d?.role) || null; const sides2 = role === 'bat'; // the server's choice, unless the address says
  const [A, B] = both && status === 'ready' && d.names ? d.names : [a, b];
  const href = useCallback((patch) => { const next = { ...q, ...patch }; if (patch.a || patch.b) Object.assign(next, { split: patch.split || null, from: null, row: null, part: null }); return compareHref(next); }, [q]);
  const to = useCallback((patch, replace) => { setWho(null); navigate(href(patch), { replace: Boolean(replace), preventScrollReset: true }); }, [href, navigate]);
  const pick = (n) => { if (self) to({ a: n, b: n }); else to({ [who]: n, ...(n === q[who === 'a' ? 'b' : 'a'] ? { role: null, since: null } : {}) }); };
  const cards = useMemo(() => (asked2 && status === 'ready' ? compareCards(d) : []), [asked2, status, d]); const extra = useMemo(() => cards.filter((c) => ['worth', 'both', 'shared', 'innings'].includes(c.id)), [cards]); const title = both ? `${A} or ${B}?` : 'Compare two players';
  useEffect(() => { if (!sides2) document.title = `${both ? `${A} v ${B}` : 'Compare'} · Hindsight`; }, [A, B, both, sides2]);
  if (q.tab === 'matchup') return <Navigate to={matchupHref({ format, bat: q.bat, bowl: q.bowl })} replace />;

  const share = <ShareButton variant="icon" kind="compare" title={`${self ? `${a}, then and now.` : title} On Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />;
  const other = who === 'a' ? 'b' : 'a'; const near = (both && status === 'ready' && d.like?.[other] ? d.like[other] : []).map(([n, v]) => [n, figure(d, v)]);
  const places = [['strong', 'against strong sides'], ...(t20 ? LEAGUES.map((l) => [l, `in ${l === 'T20I' ? 'T20Is' : `the ${l}`}`]) : []), ['all', 'against anyone']]; const N = d?.names ? sides(d) : [];
  const fresh = { split: null, from: null, row: null, part: null };
  const controls = (
    <div className="hs-ask">
      {self ? 'Batting' : <Word label="Batting or bowling" value={role || 'bat'} options={[['bat', 'Batting'], ['bowl', 'Bowling']]} onChange={(v) => to({ role: v, row: null, part: null })} />}{' in '}
      <Word label="Format" value={format} options={FORMATS} onChange={(v) => to({ format: v, in: null, since: null, ...fresh })} />{' '}
      {format !== 'TEST' && <><Word label="Where" value={where} options={places} onChange={(v) => to({ in: v === 'strong' ? null : v, row: null, part: null })} />{' '}</>}
      {!self && <Word label="Years" value={since} options={[...new Set([...YEARS, since])].sort().map((y) => [y, `since ${y}`])} onChange={(v) => to({ since: v === start ? null : v, row: null, part: null })} />}
    </div>
  );
  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        {!sides2 && (
          <div className="hs-top">
            <h1 className="hs-q">
              {both || a || b ? <><button type="button" className="p1" aria-label={`${A || 'First player'}. Change`} onClick={() => setWho('a')}>{A || 'Someone'}</button> or <button type="button" className="p2" aria-label={`${B || 'Second player'}. Change`} onClick={() => setWho('b')}>{B || 'someone else'}</button>?</> : title}
            </h1>
            <div>{both && share}</div>
          </div>
        )}
        {both && !sides2 && controls}
        {sides2 && <TwoSides key={`${a}|${b}|${format}|${where}`} q={{ ...q, since: self ? null : since }} scope={where} look={look} to={to} href={href} controls={controls} share={share} extra={self ? NONE : extra} onWho={setWho} />}
        {!both && (
          <div className="hs-rows">
            {!a && !b && <div className="hs-acts"><button type="button" className="hs-btn on" onClick={() => setWho('a')}>Pick two players</button></div>}
            {EXAMPLES.map(([h, list]) => <React.Fragment key={h}><h3>{h}</h3>{list.map(([x, y, more = {}]) => <Link key={x + y} className="hs-row" to={compareHref({ a: x, b: y, ...more })} onClick={() => window.scrollTo(0, 0)}><span>{x === y ? `${x}, then and now` : `${x} or ${y}?`}<small>{FORMATS.find((f) => f[0] === (more.format || 'T20'))[1]}</small></span></Link>)}</React.Fragment>)}
          </div>
        )}
        {asked2 && !sides2 && (status === 'loading' || status === 'building') && <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>}
        {asked2 && !sides2 && (status === 'error' || status === 'empty') && <p className="hs-msg">This couldn’t load just now. Try again shortly.</p>}
        {asked2 && !sides2 && status === 'ready' && d.missing && <div className="hs-msg"><p>{d.missing.join(' and ')} {d.missing.length > 1 ? 'have' : 'has'} hardly {role === 'bat' ? 'batted' : 'bowled'} in this.</p><div className="hs-acts"><button type="button" className="hs-btn" onClick={() => to({ role: role === 'bat' ? 'bowl' : 'bat' })}>{role === 'bat' ? 'Bowling' : 'Batting'}</button>{where !== 'all' && <button type="button" className="hs-btn" onClick={() => to({ in: 'all', since: '2015' })}>Everything since 2015</button>}</div></div>}
        {!sides2 && cards.length > 0 && <Stack>{cards.map((c) => <Card key={search + c.id} card={c} onShare={setSharing} />)}</Stack>}
        {both && <div className="hs-acts">{(self ? [A] : [A, B]).map((n) => <Link key={n} className="hs-btn" to={playerHref(n, { fmt: format })}>{n}</Link>)}{status === 'ready' && d.both && [[a, b, N[0], N[1]], [b, a, N[1], N[0]]].map(([x, y, m, n]) => <Link key={x} className="hs-btn" to={matchupHref({ format, bat: x, bowl: y })}>{m} facing {n}</Link>)}</div>}
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet{t20 && <><br />Metrics: Himanish Ganjoo’s T20 Primer</>}</div>
      </div>
      {who && <WhoSheet title={self ? 'Which player?' : who === 'a' ? 'First player' : 'Second player'} now={q[who]} near={near} nearTitle={`${{ T20: 'Impact', ODI: role === 'bat' ? 'Strike rate' : 'Economy', TEST: 'Average' }[format]} closest to ${other === 'a' ? N[0] : N[1]}`} look={look} onPick={(n) => { if (!both && who === 'a' && !b) { navigate(compareHref({ ...q, a: n })); setWho('b'); /* straight on to the second */ } else pick(n); }} onClose={() => setWho(null)} />}
      {sharing && <ShareSheet card={sharing} name={`${A} v ${B}: ${[role === 'bat' ? 'batting' : 'bowling', FORMATS.find((f) => f[0] === format)[1], where === 'strong' ? 'v strong sides' : where === 'all' ? '' : where, `since ${since}`].filter(Boolean).join(', ')}`} look={look} kind="compare_card" link={window.location.href.split('#')[0]} onClose={() => setSharing(null)} />}
    </div>
  );
};

export default ComparePage;
