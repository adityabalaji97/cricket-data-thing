import React from 'react';

// A small drawing for each page of the menu: the picture that page is known for, with no figures in it (nothing here is data).
// 72 by 48, in the look's colours: blue and red are more and less, --p1 and --p2 two players.
const ring = { fill: 'none', stroke: 'var(--ring)', strokeWidth: 1.5 };
const line = { fill: 'none', strokeWidth: 2.5, strokeLinecap: 'round', strokeLinejoin: 'round' };
const Pitch = ({ x = 33, y = 15, h = 18 }) => <rect x={x} y={y} width="6" height={h} rx="1" fill="var(--ring)" />;
const Ground = () => <ellipse cx="36" cy="24" rx="30" ry="21" {...ring} />;

const PICTURES = {
  '/player': (
    <><Ground /><Pitch />
      {[[60, 12], [64, 22], [54, 38], [14, 10], [36, 4]].map(([x, y]) => <path key={`${x}${y}`} d={`M36 18L${x} ${y}`} {...line} stroke="var(--good)" />)}
      {[[12, 33], [24, 42]].map(([x, y]) => <path key={`${x}${y}`} d={`M36 18L${x} ${y}`} {...line} strokeWidth="1.5" stroke="var(--lo)" />)}</>
  ),
  '/team': (
    <><path d="M6 24L18 28L30 17L42 21L54 10L66 7" {...line} stroke="var(--ink)" /><circle cx="66" cy="7" r="3.5" fill="var(--accent)" />
      {['good', 'good', 'bad', 'good', 'good'].map((c, i) => <rect key={i} x={6 + i * 12.6} y="36" width="9.6" height="9.6" rx="2" fill={`var(--${c})`} />)}</>
  ),
  '/matchups': (
    <><path d="M36 2V46" stroke="var(--ring)" strokeWidth="1.5" />
      {[24, -13, 17, -26].map((w, i) => <rect key={i} x={w > 0 ? 38 : 34 + w} y={4 + i * 11} width={Math.abs(w)} height="7.5" rx="2" fill={w > 0 ? 'var(--good)' : 'var(--bad)'} />)}</>
  ),
  '/compare': (
    <>{[[12, 46], [30, 58], [22, 38], [16, 62]].map(([a, b], i) => (
      <g key={i}><path d={`M${a} ${7 + i * 11.3}H${b}`} stroke="var(--line)" strokeWidth="3" /><circle cx={i % 2 ? b : a} cy={7 + i * 11.3} r="4.2" fill="var(--p1)" /><circle cx={i % 2 ? a : b} cy={7 + i * 11.3} r="4.2" fill="var(--p2)" /></g>))}</>
  ),
  '/team-builder': (
    <>{[...Array(11)].map((_, i) => { const row = i < 5 ? 0 : i < 9 ? 1 : 2; const n = [5, 4, 2][row]; const k = i - [0, 5, 9][row]; const x = 36 + (k - (n - 1) / 2) * 13;
      return <circle key={i} cx={x} cy={9 + row * 15} r="5" fill={i === 9 ? 'none' : i === 2 ? 'var(--accent)' : 'var(--ink)'} stroke={i === 9 ? 'var(--accent)' : 'none'} strokeWidth="1.8" strokeDasharray="3 2.4" />; })}</>
  ),
  '/venues': (
    <><ellipse cx="36" cy="24" rx="31" ry="21" fill="var(--mid)" /><ellipse cx="36" cy="24" rx="31" ry="21" {...ring} /><ellipse cx="36" cy="24" rx="15" ry="13" {...ring} strokeDasharray="3 3" /><Pitch y={16} h={16} />
      <path d="M36 24L64 15" {...line} strokeWidth="2" stroke="var(--accent)" /></>
  ),
  '/scorecards': (
    <><path d="M5 44C14 38 18 37 26 30S42 23 48 17S60 10 67 5" {...line} stroke="var(--a)" /><path d="M5 44C12 42 20 34 28 33S40 27 47 25S54 19 58 18" {...line} stroke="var(--b)" />
      {[[26, 30, 'a'], [28, 33, 'b'], [47, 25, 'b']].map(([x, y, c]) => <circle key={`${x}${c}`} cx={x} cy={y} r="3" fill="var(--card)" stroke={`var(--${c})`} strokeWidth="2" />)}</>
  ),
  '/fielding': (
    <>{[31, 34, 37].map((x) => <path key={x} d={`M${x} 30V44`} stroke="var(--ring)" strokeWidth="2" strokeLinecap="round" />)}
      <path d="M8 27C18 4 50 1 63 17" fill="none" stroke="var(--lo)" strokeWidth="1.8" strokeDasharray="1 5" strokeLinecap="round" /><circle cx="63" cy="17" r="4.5" fill="var(--bad)" />
      <path d="M53 27C55 37 69 37 71 27" {...line} strokeWidth="3" stroke="var(--ink)" />{[[8, 33], [19, 38], [51, 42]].map(([x, y]) => <circle key={x} cx={x} cy={y} r="3" fill="var(--accent)" />)}</>
  ),
  '/fantasy': (
    <>{[[10, -9], [36, 9]].map(([x, r]) => <rect key={x} x={x + 1} y="7" width="24" height="33" rx="4" fill="var(--mid)" stroke="var(--ring)" strokeWidth="1.5" transform={`rotate(${r} ${x + 13} 24)`} />)}
      <rect x="23" y="4" width="26" height="38" rx="4" fill="var(--card)" stroke="var(--ink)" strokeWidth="1.8" /><circle cx="36" cy="17" r="5.5" fill="var(--ink)" /><path d="M28 33a8 8 0 0 1 16 0z" fill="var(--ink)" /><circle cx="49" cy="8" r="6.5" fill="var(--accent)" /><text x="49" y="11.2" textAnchor="middle" fontSize="9" fontWeight="700" style={{ fill: 'var(--on)' }}>C</text></>
  ),
  '/games': (
    <>{[0, 1, 2].map((r) => [0, 1, 2, 3, 4].map((c) => { const f = r === 0 ? c === 3 : r === 1 ? c === 1 || c === 3 || c === 4 : false;
      return <rect key={`${r}${c}`} x={5 + c * 12.8} y={3 + r * 14.6} width="10.8" height="12.4" rx="2.5" fill={f ? 'var(--accent)' : r === 2 ? 'none' : 'var(--mid)'} stroke={r === 2 ? 'var(--ring)' : 'none'} strokeWidth="1.5" />; }))}</>
  ),
  '/notes': (
    <><rect x="14" y="2" width="44" height="44" rx="4" fill="var(--mid)" /><path d="M20 10H48M20 40H42" stroke="var(--ink)" strokeWidth="2.5" strokeLinecap="round" />
      {[8, 14, 10, 18].map((h, i) => <rect key={i} x={21 + i * 8} y={34 - h} width="5.5" height={h} rx="1" fill={i === 3 ? 'var(--accent)' : 'var(--lo)'} />)}</>
  ),
};

const TilePicture = ({ path }) => <svg viewBox="0 0 72 48" aria-hidden="true">{PICTURES[path]}</svg>;

export const hasPicture = (path) => Boolean(PICTURES[path]);
export default TilePicture;
