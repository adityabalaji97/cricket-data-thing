import React, { useMemo, useState } from 'react';
import { MEASURES, fmtValue, metricOf, rowLabel } from './answerShape';
import { GROUP_WORDS } from './qbWords';

// Every row and column of an answer: sort by any heading, choose the columns, take it away as a file.

const BASE = ['balls', 'runs', 'wickets', 'strike_rate', 'economy', 'average', 'balls_per_dismissal', 'impact', 'impact_per_100', 'raa', 'waa', 'wpa', 'dot_percentage', 'boundary_percentage', 'control_percentage', 'fours', 'sixes', 'innings_count'];
const TEAM = [['avg_total', 'Average total', 'dec1'], ['highest_total', 'Highest', 'int'], ['lowest_total', 'Lowest', 'int'], ['avg_wickets', 'Wickets lost', 'dec1'], ['run_rate', 'Runs an over', 'dec2'], ['powerplay_run_rate', 'Powerplay', 'dec2'], ['middle_run_rate', 'Middle overs', 'dec2'], ['death_run_rate', 'Death overs', 'dec2'], ['pct_200_plus', '200 or more', 'pct0'], ['win_percentage', 'Won', 'pct0'], ['innings_count', 'Innings', 'int']];
const HEAD = { balls: 'Balls', runs: 'Runs', wickets: 'Out', strike_rate: 'SR', economy: 'An over', average: 'Average', balls_per_dismissal: 'Balls/out', impact: 'Impact', impact_per_100: 'Per 100', raa: 'RAA', waa: 'WAA', wpa: 'WPA', dot_percentage: 'Dots', boundary_percentage: 'Bdry', control_percentage: 'Control', fours: '4s', sixes: '6s', innings_count: 'Inns' };
const quote = (v) => (/[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);

const QueryTable = ({ rows, groupBy, measure, persp, name }) => {
  const team = rows.some((r) => r.avg_total != null);
  const every = useMemo(() => (team ? TEAM.map(([k, label, format]) => ({ k, label, format, of: (r) => r[k] })) : [...new Set([...(MEASURES[measure] ? [measure] : []), ...BASE])].filter((k) => rows.some((r) => metricOf(r, k) != null))
    .map((k) => ({ k, label: k === 'wickets' && persp === 'bowl' ? 'Wkts' : HEAD[k] || MEASURES[k].label, format: MEASURES[k].format, of: (r) => metricOf(r, k) }))), [rows, measure, persp, team]);
  const [off, setOff] = useState([]); const [choosing, setChoosing] = useState(false); const [sort, setSort] = useState(null); const [most, setMost] = useState(50);
  const cols = every.filter((c) => !off.includes(c.k)); const groups = groupBy.filter((g) => rows.some((r) => r[g] != null)); const label = (r, g) => rowLabel(r, [g]).replace(/^[a-z]/, (c) => c.toUpperCase());
  const shown = useMemo(() => {
    if (!sort) return rows;
    const c = every.find((q) => q.k === sort.k); const of = c ? c.of : (r) => r[sort.k]; const way = sort.up ? 1 : -1;
    return [...rows].sort((a, b) => { const [x, y] = [of(a), of(b)]; if (x == null || y == null) return (x == null) - (y == null); return way * (typeof x === 'number' || !Number.isNaN(Number(x)) ? Number(x) - Number(y) : String(x).localeCompare(String(y))); });
  }, [rows, sort, every]);
  const save = () => {
    const lines = [[...groups.map((g) => GROUP_WORDS[g] || g), ...cols.map((c) => c.label)], ...shown.map((r) => [...groups.map((g) => label(r, g)), ...cols.map((c) => { const v = c.of(r); return v == null ? '' : String(Math.round(v * 1000) / 1000); })])];
    const url = URL.createObjectURL(new Blob([lines.map((l) => l.map((v) => quote(String(v))).join(',')).join('\n')], { type: 'text/csv;charset=utf-8' }));
    Object.assign(document.createElement('a'), { href: url, download: `hindsight-${(name || 'query').toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 60)}.csv` }).click(); setTimeout(() => URL.revokeObjectURL(url), 2000);
  };
  const Head = ({ k, children, first, named }) => <th scope="col" className={first ? 'first' : named ? 'named' : ''} aria-sort={sort?.k === k ? (sort.up ? 'ascending' : 'descending') : 'none'}><button type="button" onClick={() => setSort(sort?.k === k ? { k, up: !sort.up } : { k, up: Boolean(first) })}>{children}{sort?.k === k ? (sort.up ? ' ↑' : ' ↓') : ''}</button></th>;
  return (
    <>
      <div className="hs-table"><table>
        <thead><tr>{groups.map((g, i) => <Head key={g} k={g} named first={i === 0}>{(GROUP_WORDS[g] || g).replace(/^./, (c) => c.toUpperCase())}</Head>)}{cols.map((c) => <Head key={c.k} k={c.k}>{c.label}</Head>)}</tr></thead>
        <tbody>{shown.slice(0, most).map((r, i) => <tr key={groups.map((g) => r[g]).join('|') || i}>{groups.map((g, j) => <th key={g} scope="row" className={j === 0 ? 'first' : ''}>{label(r, g)}</th>)}{cols.map((c) => <td key={c.k}>{fmtValue(c.of(r), c.format)}</td>)}</tr>)}</tbody>
      </table></div>
      {choosing && <div className="hs-chips wrap">{every.map((c) => <button key={c.k} type="button" className="hs-btn" aria-pressed={!off.includes(c.k)} onClick={() => setOff(off.includes(c.k) ? off.filter((k) => k !== c.k) : [...off, c.k])}>{c.label}</button>)}</div>}
      <div className="hs-acts">{shown.length > most && <button type="button" className="hs-btn" onClick={() => setMost(most + 200)}>More rows</button>}<button type="button" className="hs-btn" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>Columns</button><button type="button" className="hs-btn" onClick={save}>Download</button></div>
    </>
  );
};

export default QueryTable;
