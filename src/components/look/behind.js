import { num } from './kit';
import { AREAS, LENGTHS, LINES, SHOTS, areaPair, cap, of, shotsIn, span } from './periodCards';
import { TYPE } from './matchupCards';
import { clearly, cuts, familiar, rowsPic, worth } from './rows';

/**
 * Behind a row: a set of filters, both sides, and what is inside it. A node is each side's [balls, runs, outs, squares, the field's runs on the same balls, the
 * field's outs, the field's own balls counted as the player's, the field's squares, and in Tests and ODIs for the row opened, [the player's false shots, the field's on the same shots] in a hundred]; the field's results are null where it is thin. A side with under 6 balls is only
 * [1 or 0, the field's balls], and never says more (the tracking licence).
 *
 * What may be shown (cricket review, 1 Jan 2027): everything from 6 balls up, with its balls and outs, against what the field does with the same balls. Rows go by
 * how many balls they are, never by how much they changed. "changed" follows one rule here and on the page (clearly, in rows.js).
 */
const FULL = 150; const OPEN = 12; const TOP = 4; const DEEP = 3; const ARM = { pace: ['rap', 'lap'], spin: ['off', 'leg', 'sla', 'lws'] };
const PHASE = { powerplay: 'Powerplay', middle: 'Middle', death: 'Death', new: 'New ball', old: 'Old ball' }; const KIND = { pace: 'Pace', spin: 'Spin' };
const TYPES = Object.fromEntries(Object.entries(TYPE).filter(([k]) => !KIND[k]).map(([k, v]) => [k, cap(v)]));
const WORDS = { kind: KIND, type: TYPES, phase: PHASE, length: LENGTHS, line: LINES, shot: SHOTS, zone: AREAS };
const TITLE = { kind: 'Pace or spin', type: 'Who bowls it', length: 'Lengths', line: 'Lines', shot: 'Shots', zone: 'Where the runs go' };
// What a follower asks next, by what was tapped last. Phase is a switch over all of it.
const NEXT = { kind: ['length', 'shot', 'zone', 'type'], type: ['length', 'line', 'shot', 'zone'], phase: ['kind', 'length', 'shot', 'zone'], length: ['shot', 'line', 'zone'], line: ['shot', 'length', 'zone'], shot: ['length', 'zone', 'line'], zone: ['shot', 'length'] };

export const trailWord = ([k, v], format) => (k === 'shot' ? shotsIn(format) : WORDS[k])?.[v] || v;
export const keyOf = (path) => path.map((p) => p.join('=')).sort().join('|');
const tot = (v) => (v?.length > 2 ? { b: v[0], r: v[1], w: v[2], ss: v[3], er: v[4], ew: v[5], field: v[4] != null, all: v[6], es: v[7], miss: v[8] } : { b: 0, few: !!v?.[0], r: 0, w: 0, all: v?.[1] || 0 });
const withPhase = (path, phase) => (phase ? [...path, ['phase', phase]] : path);

/** The parts of an innings as a switch: [{code, name, balls: [each side]}], all first. None when the trail began at one. */
export const phasesOf = (format, nodes, path) => (path.some(([k]) => k === 'phase') ? [] : ['', ...(format === 'TEST' ? ['new', 'old'] : ['powerplay', 'middle', 'death'])].map((code) => ({ code, name: code ? PHASE[code] : 'All', balls: (nodes[keyOf(withPhase(path, code))] || [null, null]).map((v) => (v?.length > 2 ? num(v[0]) : v?.[0] ? '<6' : '0')) })));

/** {left, keys, parts: [{id, title, svg, more}], say} for a path in a phase, or null when neither side has 6 balls. */
export const inside = (page, then, now, nodes, path, phase, every = {}) => {
  const here = withPhase(path, phase); const node = nodes[keyOf(here)]; if (!node || node.every((v) => v.length < 3)) return null; const F = page.format; const pair = node.map(tot); const [a, b] = pair; const least = Math.min(a.b, b.b); const has = Object.fromEntries(here); const last = path[path.length - 1][0];
  const count = (t) => (t.b ? num(t.b) : t.few ? 'under 6' : 'no'); const left = `${count(a)} balls ${of(then)}, ${count(b)} ${of(now)}`; const child = (k, v) => keyOf([...here.filter(([d]) => !(k === 'type' && d === 'kind')), [k, v]]);
  const parts = []; const scored = !has.zone; // an area is all scoring shots
  if (scored) parts.push({ id: 'result', svg: rowsPic([{ rows: [{ name: 'How well', n: [a.b, b.b], plain: ['', ''].map(() => ' '), raw: pair, well: pair.map((t) => worth(t, F)), apart: clearly(a, b, F, keyOf(here)) }] }], then, now, { heads: ['', 'runs per 100 balls, v the field'] }) }, { id: 'known', svg: familiar(pair, then, now, F) });
  const deep = here.filter(([k]) => k !== 'phase').length; const spot = has.length && has.line && (has.kind || has.type); // one more question is kept for a bowler, a length and a line
  if (deep < DEEP || (deep === DEEP && spot)) NEXT[last].filter((k) => !has[k] && !(k === 'type' && has.kind && last !== 'kind')).forEach((k) => {
    const words = k === 'shot' ? shotsIn(F) : WORDS[k]; const all = Object.keys(words).filter((v) => k !== 'type' || !has.kind || ARM[has.kind].includes(v)).map((v) => { const n = nodes[child(k, v)]; return n && { v, name: words[v], key: child(k, v), sides: n.map(tot), tap: (deep < DEEP || spot) && Math.max(...n.map((q) => tot(q).b)) >= OPEN ? `${k}=${v}` : '' }; }).filter(Boolean);
    if (k === 'zone') { if ([0, 1].some((i) => all.reduce((t, q) => t + q.sides[i].b, 0) < 30)) return; const open = Object.fromEntries(all.map((q) => [q.v, q.tap])); parts.push({ id: k, title: TITLE[k], svg: areaPair([0, 1].map((i) => Object.fromEntries(all.map((q) => [q.v, q.sides[i].r]))), then, now, page.hand, (v) => open[v]) }); return; }
    const rows = cuts(all, F, { ticks: k !== 'type', scored }); if (!rows.length) return; const shown = every[k] || rows.length <= TOP + 1 ? rows : rows.slice(0, TOP);
    parts.push({ id: k, title: TITLE[k], more: rows.length - shown.length, svg: rowsPic([{ rows: shown }], then, now, { heads: ['how often', scored ? 'runs per 100 balls, v the field' : ''] }) });
  });
  const taps = path.length; return { left, keys: [{ name: span(then), mark: now.name ? 'p1' : 'then' }, { name: span(now), mark: now.name ? 'p2' : 'past' }, { name: 'the field', mark: 'bar' }, { name: 'luck', mark: 'luck' }], parts, say: least < FULL || taps > 2 ? `${taps} ${taps === 1 ? 'tap' : 'taps'}, ${count(a.b < b.b ? a : b)} balls left: a lead, not a finding.` : '' };
};

// The same filters in the query builder: a year to a row for one player, a row each for two.
const STYLES = { rap: ['RF', 'RFM', 'RMF', 'RM'], lap: ['LF', 'LFM', 'LMF', 'LM'], off: ['OB'], leg: ['LB', 'LBG'], sla: ['SLA'], lws: ['LWS'] };
const OVERS = { T20: { powerplay: [0, 5], middle: [6, 14], death: [15, 19] }, ODI: { powerplay: [0, 9], middle: [10, 39], death: [40, 49] } };
export const askFor = (page, then, now, path) => {
  const q = new URLSearchParams(); const add = (k, v) => [].concat(v).forEach((x) => q.append(k, x)); add('fmt', { TEST: 'mens-test', ODI: 'mens-odi', T20: 'mens-t20' }[page.format]); add('batters', page.two || page.name);
  path.forEach(([k, v]) => { if (k === 'kind') add('bowl_kind', `${v} bowler`); if (k === 'type') add('bowl_style', STYLES[v]); if (k === 'length') add('length', v); if (k === 'line') add('line', { OFF: ['OUTSIDE_OFFSTUMP', 'WIDE_OUTSIDE_OFFSTUMP'], STUMPS: ['ON_THE_STUMPS'], LEG: ['DOWN_LEG', 'WIDE_DOWN_LEG'] }[v]);
    if (k === 'shot') add('shot_family', v === 'DEFENCE' && page.format !== 'T20' ? ['DEFENCE', 'WORK_PUSH'] : v); if (k === 'zone' && page.hand[0] === page.hand[1]) add('wagon_zone', page.hand[0] === 'LHB' ? 9 - v : v); /* the query builder's areas are places on the ground: no one area for a right- and a left-hander */ const o = k === 'phase' && OVERS[page.format]?.[v]; if (o) { add('over_min', o[0]); add('over_max', o[1]); } });
  add('start_date', `${then[0].slice(-4)}-01-01`); add('end_date', `${now[1].slice(-4)}-12-31`); add('group_by', page.two ? 'batter' : 'year'); return `/query?${q}`;
};

/** 'kind=pace|length=FULL', as the address has it, and back. */
export const readPath = (row) => (row || '').split('|').map((p) => p.split('=')).filter(([k, v]) => WORDS[k]?.[v]);
export const writePath = (path) => path.map((p) => p.join('=')).join('|');
/** Each side's years, as the server is asked for them. */
export const yearsOf = (page) => page.sides.map((q) => q.map((y) => y.slice(-4)).join('-')).join(',');
