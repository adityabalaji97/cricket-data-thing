import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import axios from 'axios';
import config from '../../config';
import { useFormat } from '../../context/FormatContext';
import { matchupHref, matchupOfQuery } from '../../utils/matchupLinks';
import { parseUrlParams } from '../../utils/urlParamParser';
import { track } from '../../utils/analytics';
import { playerHref } from '../common/PlayerLink';
import Card, { Icon, LookSwitch } from '../look/Card';
import { queryCard } from '../look/queryCards';
import ShareSheet from '../look/ShareSheet';
import { useLook } from '../look/useLook';
import '../look/look.css';
import { compareHref } from '../pages/ComparePage';
import FilterSheet, { GROUPABLE } from './FilterSheet';
import QueryTable from './QueryTable';
import { ASKABLE, MEASURES, fmtValue, measureAsked, metricOf, perspectiveOf, shapeAnswer } from './answerShape';
import { askedOrder, caveat, choices, FULL_MEMBERS, fullMembers, speedMark, wantsFinished, dropFloor, forMeasure, forSide, hasImpact, isRanking, lowerIsBetter, PRIMER, rankFor, usualMeasure } from './rankBy';
import { CATCH_MAP, CONDITION_FORMATS, GROUP_WORDS, datePresetOf, definition, datePresets, followLabel, forFielding, isCatchMap, forFormat, queryChips, queryInWords, questionAfterEdit, removeChip } from './qbWords';

// The query builder in the new look. The question is the way in: ask in plain words, or set it by the words and chips under the box. The answer is
// a line and one picture (look/queryCards.js), with every row and column a touch away. What the others do under the same filters (services/usual.py)
// arrives a moment after the answer. The query, its API (/query/deliveries) and its address are as they always were, so old links still open.

const SKIP_DEFAULTS = { limit: 1000, offset: 0, include_international: false, show_summary_rows: false, query_mode: 'delivery' };
const RECENT_KEY = 'hindsight.qb.recent';

/** The URL for a query: its filters (defaults left out), group-by and the question that made it. */
const toSearch = (filters, groupBy, q, m, fmtSlug = null, order = null) => {
  const p = new URLSearchParams();
  Object.entries(filters || {}).forEach(([k, v]) => {
    if (v == null || v === '' || (Array.isArray(v) && !v.length)) return;
    if (k in SKIP_DEFAULTS && v === SKIP_DEFAULTS[k]) return;
    if (Array.isArray(v)) v.forEach((x) => p.append(k, x)); else p.append(k, v);
  });
  (groupBy || []).forEach((g) => p.append('group_by', g));
  if (q) p.set('q', q);
  if (m) p.set('m', m);
  if (order) p.set('o', order);
  if (fmtSlug) p.set('fmt', fmtSlug); // always: whoever opens the link may have another format chosen
  return `?${p.toString()}`;
};

const hasQuery = (filters, groupBy) => (groupBy || []).length > 0 || Object.entries(filters || {}).some(([k, v]) => (
  !(k in SKIP_DEFAULTS) && k !== 'top_teams' && v != null && v !== '' && v !== false && !(Array.isArray(v) && !v.length)));

const readRecent = () => { try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]'); } catch { return []; } };
const saveRecent = (q, search) => {
  try {
    const list = [{ q, search, at: Date.now() }, ...readRecent().filter((r) => r.q !== q)].slice(0, 6);
    localStorage.setItem(RECENT_KEY, JSON.stringify(list));
  } catch { /* storage off */ }
};
const ago = (t) => {
  const d = Math.floor((Date.now() - t) / 86400000);
  return d <= 0 ? 'today' : d === 1 ? 'yesterday' : `${d} days ago`;
};

/** "Sixes" mid-sentence; Impact, WPA and RAA keep their capitals. */
const lowerFirst = (t) => (/^(Impact|WPA|RAA)/.test(t) ? t : t.charAt(0).toLowerCase() + t.slice(1));
const SHOWN = 6; // chips before "+3 more"

const Chip = ({ children, onClick, onRemove }) => (
  <span className="hs-chip"><button type="button" onClick={onClick}>{children}</button>{onRemove && <button type="button" aria-label={`Remove ${children}`} onClick={onRemove}>×</button>}</span>
);
const Wait = ({ text }) => <section className="hs-card hs-answer" aria-busy="true" aria-label="Answer loading"><p className="hs-why">{text}</p><div className="hs-wait" /></section>;
const Failed = ({ message, onRetry }) => <section className="hs-card" role="alert"><p>{message}</p>{onRetry && <div className="hs-acts"><button type="button" className="hs-btn" onClick={onRetry}>Try again</button></div>}</section>;
/** What to split an answer by next, the likeliest first. */
const NEXT = { bat: ['phase', 'bowl_kind', 'line,length', 'wagon_zone', 'year', 'bowl_style'], bowl: ['phase', 'bat_hand', 'line,length', 'year', 'wagon_zone', 'venue'], TEST: ['bowl_kind', 'line,length', 'home_away', 'year', 'innings', 'wagon_zone'] };
/** "Kohli: average 46.9 in Tests, 58.7 in ODIs, 42.6 in T20s". */
const formatsLine = (name, rows, k) => `${name}: ${lowerFirst(MEASURES[k].label)} ${rows.map((r) => `${fmtValue(metricOf(r, k), MEASURES[k].format)} in ${PAGE_FORMATS[r.format]}s`).join(', ')}`;
const SPLIT = { 'line,length': 'line and length', wagon_zone: 'area', bat_hand: 'left and right', bowl_style: 'type of bowling' };

// The page's formats and what their buttons say.
const PAGE_FORMATS = { ALL: 'All', T20: 'T20', ODI: 'ODI', TEST: 'Test' };
const LINK_FORMATS = { 'mens-t20': 'T20', 'mens-odi': 'ODI', 'mens-test': 'TEST', all: 'ALL' };
/** The format an address is about: its own, or T20 for a query that doesn't say (links made before 31 Dec 2026). The site remembers the last format
    a visitor chose, and a T20 link opened by someone last on ODIs gave ODI figures without a word. Null on the empty page. */
export const linkSlug = (search) => {
  const p = new URLSearchParams(search); const old = Object.entries(LINK_FORMATS).find(([, f]) => f === (p.get('format') || '').toUpperCase());
  return p.get('fmt') || (old && old[0]) || (hasQuery(parseUrlParams(search), p.getAll('group_by')) ? 'mens-t20' : null);
};

const QueryPage = () => {
  const [look, flip] = useLook();
  const location = useLocation();
  const navigate = useNavigate();
  const { formats, loading: formatsLoading, active, selectFormat, formatParams } = useFormat();
  const params = useMemo(() => new URLSearchParams(location.search), [location.search]);
  const question = params.get('q') || '';
  // A link without ?m= (saved before measures like Impact existed, or from "Recently asked") reads the measure
  // from its question, so "Highest aggregate batting impact…" ranks by Impact, not strike rate.
  const measure = params.get('m') || measureAsked(params.get('q'));
  const [text, setText] = useState(question || params.get('nl') || '');
  const [follow, setFollow] = useState('');
  const [parsing, setParsing] = useState(null);   // 'ask' | 'follow'
  const [parseError, setParseError] = useState(null); const [final, setFinal] = useState(false); // final: asking again would say the same
  // What the question asked that the query couldn't apply ("Couldn't apply: on Indian pitches"), shown above the answer
  // until the next question (12 Nov 2026: these were returned by the parser and never shown).
  const [notes, setNotes] = useState([]);
  const [run, setRun] = useState({ status: 'idle', data: null, qs: '' });
  const [runAttempt, setRunAttempt] = useState(0);
  const [options, setOptions] = useState(null);
  const [sheet, setSheet] = useState(null); // {focus}, while the filters are open
  const [sharing, setSharing] = useState(null); const [table, setTable] = useState(false); const [rowsShown, setRowsShown] = useState(10); const [allChips, setAllChips] = useState(false);
  const [suggest, setSuggest] = useState([]);
  const [recent, setRecent] = useState(readRecent);
  const nlRef = useRef(null);
  // While a ?nl= question is read, the box shows it (it was blank under the skeleton in dev's double effects).
  useEffect(() => { setText(question || params.get('nl') || ''); }, [question]); // eslint-disable-line react-hooks/exhaustive-deps

  // The address decides the format. "All" is also the site's default before anyone picks one, so on the empty page it only counts when chosen;
  // otherwise the page starts on T20.
  const slug = linkSlug(location.search);
  const [allChosen, setAllChosen] = useState(slug === 'all');
  useEffect(() => { if (slug) setAllChosen(slug === 'all'); }, [slug]);
  useEffect(() => { if (slug && slug !== active?.slug && (formats || []).some((f) => f.slug === slug)) selectFormat(slug); }, [slug, active?.slug, formats, selectFormat]);
  const fmt = LINK_FORMATS[slug] || (formatParams.format === 'ALL' && !allChosen ? 'T20' : formatParams.format);
  useEffect(() => {
    if (!slug && !formatsLoading && formatParams.format === 'ALL' && !allChosen) selectFormat('mens-t20');
  }, [slug, formatsLoading, formatParams.format, allChosen, selectFormat]);
  const groupBy = useMemo(() => params.getAll('group_by').filter((g) => (CONDITION_FORMATS[g] || [fmt]).includes(fmt)), [params, fmt]);
  const filters = useMemo(() => dropFloor(forFormat(parseUrlParams(location.search), fmt), question, groupBy), [location.search, fmt, question, groupBy]);
  const live = hasQuery(filters, groupBy);
  // Tests show once their data is loaded (GET /formats).
  const shownFormats = Object.keys(PAGE_FORMATS).filter((f) => f !== 'TEST' || (formats || []).some((x) => x.format === f && x.available));
  const slugFor = (f) => (f === 'ALL' ? 'all' : (formats || []).find((x) => x.format === f && (x.gender || 'male') === 'male')?.slug || `mens-${f.toLowerCase()}`);
  const setFmt = (f) => {
    setAllChosen(f === 'ALL');
    const to = slugFor(f); if (live) { const p = new URLSearchParams(location.search); p.delete('format'); p.set('fmt', to); navigate({ search: `?${p}` }); } else if (to !== active?.slug) selectFormat(to);
  };

  // Across formats every row says which one it is: a T20 strike rate and a Test one are never added together.
  const runGroups = useMemo(() => (fmt === 'ALL' && !groupBy.includes('format') && !isCatchMap(groupBy) ? [...groupBy, 'format'] : groupBy), [fmt, groupBy]);
  // What a ranking is ranked by, and which end comes first (?m=, ?o=; else the question's words; else the usual measure).
  const persp = perspectiveOf(filters, runGroups);
  const noImpact = PRIMER.includes(measure) && !hasImpact(filters, fmt);
  const by = noImpact ? null : forSide(ASKABLE.includes(measure) ? measure : null, persp, runGroups);
  const usual = usualMeasure(runGroups, filters, persp, fmt) || (persp === 'bowl' ? 'economy' : ['TEST', 'ALL'].includes(fmt) ? 'average' : 'strike_rate');
  const inWords = forSide(measureAsked(question), persp, runGroups);
  // "Worst death bowlers" names no measure but does say which end; a measure picked from the menu goes its own way.
  const order = ['asc', 'desc'].includes(params.get('o')) ? params.get('o') : !by || inWords === by || !inWords ? askedOrder(question, by || usual, persp) : null;
  const rank = useMemo(() => rankFor(runGroups, filters, by, order, persp, usual), [runGroups, filters, by, order, persp, usual]);
  const everySide = params.get('sides') === 'all';
  const members = fullMembers(rank, runGroups, filters, persp, fmt);

  // The filter sheet's options (players, teams, venues, lines, lengths...).
  useEffect(() => {
    let cancelled = false;
    fetch(`${config.API_URL}/query/deliveries/columns?format=${fmt}`).then((r) => r.json())
      .then((d) => { if (!cancelled) setOptions(d); }).catch(() => {});
    return () => { cancelled = true; };
  }, [fmt]);

  // Suggestions about the next fixture, in its format and our data's names (GET /query-suggestions).
  useEffect(() => {
    fetch(`${config.API_URL}/query-suggestions`).then((r) => (r.ok ? r.json() : null))
      .then((d) => { if (d?.items?.length) setSuggest(d); }).catch(() => {});
  }, []);

  // What visitors recently asked, site-wide (GET /query-recent); this browser's own list when there's none.
  const [asked, setAsked] = useState(null);
  useEffect(() => {
    fetch(`${config.API_URL}/query-recent`).then((r) => (r.ok ? r.json() : null))
      .then((d) => setAsked((d?.items || []).map((x) => ({ ...x, at: Date.parse(x.at) })))).catch(() => setAsked([]));
  }, []);
  const askedList = asked?.length ? asked : recent;

  // Run the query whenever the URL holds one.
  useEffect(() => {
    if (!live) { setRun({ status: 'idle', data: null, qs: '' }); return undefined; }
    let cancelled = false;
    const p = new URLSearchParams({ format: fmt, gender: 'male' });
    Object.entries(filters).forEach(([k, v]) => {
      if (v == null || v === '' || (Array.isArray(v) && !v.length)) return;
      if (k === 'query_mode' && v === 'delivery') return;
      if (['ODI', 'TEST'].includes(fmt) && (k === 'include_international' || k === 'top_teams')) return;
      if (k === 'top_teams' && !filters.include_international) return;
      if (Array.isArray(v)) v.forEach((x) => p.append(k, x)); else p.append(k, v);
    });
    runGroups.forEach((g) => p.append('group_by', g));
    if (isCatchMap(groupBy)) p.set('limit', 10000);  // a row a spot
    // No grouping returns raw balls, which the answer can't read ("Nothing matched" for /query?batters=Sanju+Samson,
    // where site search lands; 14 Nov 2026): one group by format is the totals row. The URL stays ungrouped.
    if (!runGroups.length) p.append('group_by', 'format');
    // A named bowler's own figures, however they're split: without this, a split by year or by home and away counts the
    // run-outs and byes on his balls (Bumrah's Tests at home: 63 wickets, not his 62).
    if ((filters.bowlers || []).length && !filters.metrics_perspective && perspectiveOf(filters, runGroups) === 'bowl') p.set('metrics_perspective', 'bowling');
    if (members && !everySide) FULL_MEMBERS.forEach((t) => p.append(members, t));
    if (rank) { p.set('rank_by', rank.by); p.set('rank_order', rank.order); }
    if (wantsFinished(rank, runGroups) && filters.over_max == null && filters.over_min == null) p.set('finished', 'true');
    if (nlRef.current) p.set('nl_ref', nlRef.current);
    const qs = p.toString();
    setRun({ status: 'loading', data: null, qs });
    track('query_run', { group_by: groupBy.join(',') });
    // A query over every ball can outrun the request: the server finishes it in the background and answers 503 until then
    // (services/slow_queries.py), so ask again for up to two minutes.
    let timer = null;
    const ask = (attempt) => axios.get(`${config.API_URL}/query/deliveries?${qs}`)
      .then((r) => { if (!cancelled) setRun({ status: 'ready', data: r.data, qs }); })
      .catch((e) => {
        if (cancelled) return;
        if (e.response?.status === 503 && attempt < 24) {
          setRun({ status: 'loading', data: null, qs, long: true });
          timer = setTimeout(() => ask(attempt + 1), 5000);
          return;
        }
        const d = e.response?.data?.detail;
        setRun({ status: 'error', data: null, qs, error: typeof d === 'string' ? d : 'The query could not run. Try removing a filter.' });
      });
    ask(0);
    return () => { cancelled = true; clearTimeout(timer); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search, fmt, runAttempt, rank?.by, rank?.order, members]);

  const go = useCallback((f0, g0, q, m = null, f2 = null, o = null) => {
    const { filters: f1, groupBy: g1 } = forFielding(f0, g0);
    const { filters: f, groupBy: g } = forMeasure(f1, g1, m);
    const search = toSearch(f, g, q, m, slugFor(f2 || fmt), o) + (new URLSearchParams(window.location.search).get('sides') === 'all' && !f2 ? '&sides=all' : '');
    navigate({ search }, { replace: false });
    if (q) { saveRecent(q, search); setRecent(readRecent()); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [navigate, fmt, formats]);

  // Plain English to a query; a follow-up sends the current query along as its context.
  const ask = async (q, mode = 'ask', fmtOverride = null) => {
    const t = (q || '').trim();
    if (!t || parsing) return;
    setParsing(mode);
    setParseError(null); setFinal(false);
    setNotes([]);
    track('nl_search', { follow_up: mode === 'follow' });
    try {
      const body = { query: t, format: fmtOverride || fmt };
      if (mode === 'follow') body.context = [question, queryInWords(filters, groupBy)].filter(Boolean).join(' — ');
      const { data } = await axios.post(`${config.API_URL}/nl2query/parse`, body);
      if (!data.success) { setParseError(data.error || "That question didn't parse. Try rephrasing it."); setFinal(Boolean(data.error)); return; }
      if (PAGE_FORMATS[data.format]) setFmt(data.format);
      nlRef.current = data.log_ref || null;
      setNotes(Array.isArray(data.warnings) ? data.warnings.filter(Boolean) : []);
      const merged = { ...parseUrlParams(''), ...data.filters };
      const label = mode === 'follow' ? followLabel(question, queryInWords(filters, groupBy), t) : t;
      setFollow('');
      // The measure the question asks about, when it names one ("most wickets"); otherwise the page's default.
      // Words the parser has no column for ("average score") pick the measure first; a follow-up keeps the one in use.
      const runFmt = PAGE_FORMATS[data.format] ? data.format : (fmtOverride || fmt);
      const mark = speedMark(t);
      if (mark) merged.min_runs = mark.minRuns;
      const g = mark ? mark.groupBy : data.group_by || [];
      if (!hasQuery(merged, g)) { setParseError('That didn’t match anything we count. Try a player, a side or a ground.'); setFinal(true); return; }
      if (caveat(t)) setNotes((was) => was.filter((w) => !/duck|maiden|fastest|quickest|fewest/i.test(w)));
      const side = perspectiveOf(merged, g);
      // The parser's own pick is a guess when the question names nothing ("best death bowlers"): Impact leads where there is any.
      const guess = isRanking(g, merged) && hasImpact(merged, runFmt) && usualMeasure(g, merged, side, runFmt) ? null : data.recommended_chart?.y_axis;
      const yAxis = measureAsked(t) || (mode === 'follow' ? measure : null) || guess;
      const o = measureAsked(t) ? askedOrder(t, forSide(yAxis, side, g), side) : mode === 'follow' ? order : null;
      go(dropFloor(merged, label, g), g, label, ASKABLE.includes(yAxis) ? yAxis : null, runFmt, o);
    } catch (e) {
      const d = e.response?.data?.detail;
      setParseError(typeof d === 'string' ? d : "That question didn't parse. Try again in a moment.");
    } finally {
      setParsing(null);
    }
  };

  // /query?nl=… (site search, the home page): ask that question straight away.
  const nlParam = params.get('nl');
  const askedNl = useRef(null);
  useEffect(() => {
    if (nlParam && askedNl.current !== nlParam) {
      askedNl.current = nlParam;
      setText(nlParam);
      ask(nlParam);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nlParam]);

  const chips = queryChips(filters, groupBy);
  // Arriving with a question (?nl= from the home ask box, or a stored query from a chip): an answer-shaped skeleton
  // until it's answered, never the empty page's suggestions and other visitors' recent questions (round 2 audit).
  const readingNl = Boolean(nlParam) && !live && !parseError;
  const waiting = readingNl || (live && (run.status === 'idle' || run.status === 'loading'));
  // With ?nl= in the URL the empty page stays hidden, a failed parse included (its card offers Try again).
  const empty = !live && !nlParam;
  // A scoring wheel needs the batter's hand to draw the field the right way round: for one named batter, ask the
  // query builder (one row by batting hand).
  const [hand, setHand] = useState(null);
  const oneBatter = (filters.batters || []).length === 1 ? filters.batters[0] : null;
  const wantsHand = (groupBy.includes('wagon_zone') || (groupBy.includes('line') && groupBy.includes('length'))) && oneBatter;
  useEffect(() => {
    setHand(null);
    if (!wantsHand) return;
    const p = new URLSearchParams({ format: fmt, batters: oneBatter, group_by: 'bat_hand' });
    axios.get(`${config.API_URL}/query/deliveries?${p}`)
      .then((r) => {
        const rows = (r.data?.data || []).filter((x) => x.bat_hand === 'LHB' || x.bat_hand === 'RHB').sort((a, b) => b.balls - a.balls);
        if (rows[0]) setHand(rows[0].bat_hand);
      }).catch(() => {});
  }, [wantsHand, oneBatter, fmt]);
  const answer = useMemo(() => (run.status === 'ready' ? shapeAnswer(run.data?.data, filters, runGroups, by, hand, fmt, run.data?.metadata?.rank, run.data?.metadata?.total_groups) : null), [run, filters, runGroups, by, hand, fmt]);
  // What the others do under the same filters; null until it is known, {of: null} where there is no such thing.
  const [others, setOthers] = useState(null);
  useEffect(() => {
    setOthers(null); setRowsShown(10);
    if (run.status !== 'ready' || !run.data?.data?.length || fmt === 'ALL') return undefined;
    let gone = false; let timer = null; const qs = new URLSearchParams(run.qs); ['rank_by', 'rank_order', 'finished', 'nl_ref'].forEach((k) => qs.delete(k)); qs.set('usual', 'true');
    const get = (n) => axios.get(`${config.API_URL}/query/deliveries?${qs}`).then((r) => { if (!gone) setOthers(r.data); })
      .catch((e) => { if (gone) return; if (e.response?.status === 503 && n < 10) timer = setTimeout(() => get(n + 1), 4000); else setOthers({ of: null }); });
    get(0); return () => { gone = true; clearTimeout(timer); };
  }, [run, fmt]);
  const ranking = answer?.type === 'ranked' && rank && ASKABLE.includes(answer.measure) ? answer : null;
  const setSides = (v) => { const p = new URLSearchParams(location.search); if (v) p.set('sides', v); else p.delete('sides'); navigate({ search: `?${p}` }); };
  const rerank = (m, o) => { go(filters, groupBy, question, m, null, o); };
  const groupKey = groupBy.join(',');
  const matchup = useMemo(() => (live ? matchupOfQuery(filters, fmt) : null), [live, filters, fmt]);

  const side = perspectiveOf(filters, runGroups);
  const person = (name, by) => go({ ...filters, [by === 'bowler' ? 'bowlers' : 'batters']: [name], min_balls: null }, groupBy.filter((g) => g !== by), null, by === side || ASKABLE.includes(measure) ? measure : null);
  /** Where a row of a ranking leads: a match to its scorecard, a name to the same question about it alone. */
  const onRow = (q) => {
    const r = q.row; if (!r) return null; if (r.match_id) return { to: `/scorecard/${r.match_id}` };
    const by = ['batter', 'bowler'].find((g) => groupBy.includes(g) && r[g]); if (by) return { onClick: () => person(r[by], by) };
    if (groupBy.includes('venue')) return { onClick: () => go({ ...filters, venue: r.venue, min_balls: null }, groupBy.filter((g) => g !== 'venue'), null, measure) };
    const team = ['batting_team', 'bowling_team'].find((g) => groupBy.includes(g) && r[g]); return team ? { onClick: () => go({ ...filters, [`${team}s`]: [r[team]], min_balls: null }, groupBy.filter((g) => g !== team), null, measure) } : null;
  };
  const data = useMemo(() => (run.data?.data || []).filter((r) => !r.is_summary), [run.data]);
  const card = answer && answer.type !== 'empty' ? queryCard(answer, data, { filters, groupBy, usual: others, fmt, persp: side, onRow, hand, rows: rowsShown }) : null;
  const inWordsNow = queryInWords(filters, groupBy); const title = question || inWordsNow;
  useEffect(() => { document.title = live && title ? `${title} · Hindsight` : 'Ask about any ball · Hindsight'; }, [live, title]);
  const stopFilters = useCallback(() => setSheet(null), []); const stopSharing = useCallback(() => setSharing(null), []);
  const editable = chips.filter((c) => c.key !== 'dates'); const few = allChips ? editable : editable.slice(0, SHOWN);
  const preset = datePresetOf(filters); const presets = datePresets();
  const setDates = (v) => (v === 'custom' ? setSheet({ focus: 'dates' }) : go({ ...filters, start_date: presets.find(([l]) => l === v)[1], end_date: null }, groupBy, questionAfterEdit(question, filters, { ...filters, start_date: 'x' }), measure, null, params.get('o')));
  const split = (g) => go(filters, g, question, measure, null, params.get('o'));
  const current = isCatchMap(groupBy) ? [] : groupBy; const open = GROUPABLE.filter((v) => (CONDITION_FORMATS[v] || [fmt]).includes(fmt) && !current.includes(v)); const next = (fmt === 'TEST' ? NEXT.TEST : NEXT[side]).filter((g) => g !== groupKey && !(g === 'bowl_kind' && (filters.bowl_kind || []).length) && !(g === 'phase' && (filters.over_min != null || filters.over_max != null))).slice(0, current.length ? 1 : 2);
  const measures = answer && !['catches', 'zones', 'empty'].includes(answer.type) && data[0]?.avg_total == null && ASKABLE.includes(answer.measure) ? [...new Set([answer.measure, ...choices(runGroups, filters, side, fmt)])] : [];
  const names = (side === 'bowl' ? filters.bowlers : filters.batters) || []; const since = filters.start_date && !filters.end_date ? { start: filters.start_date } : {};
  const beyond = live && run.status === 'ready' && answer?.type !== 'empty' ? [
    names.length === 1 && [`${names[0]}’s page`, playerHref(names[0], { fmt: fmt === 'ALL' ? 'T20' : fmt, ...since })], names.length === 2 && fmt !== 'ALL' && [`${names[0]} or ${names[1]}?`, compareHref({ a: names[0], b: names[1], format: fmt, role: side })], matchup && ['This matchup in pictures', matchupHref(matchup)]].filter(Boolean) : [];
  // Under the picture: more of a long ranking, the measure and its order, and the same answer as a table.
  const controls = answer && answer.type !== 'empty' && <>
    {card?.more > 0 && !table && <button type="button" className="hs-row" onClick={() => setRowsShown(rowsShown + 40)}><span>Show more</span><small>{card.more} in all</small></button>}
    <div className="hs-controls">
      {card && <div className="hs-toggle" role="group" aria-label="Shown as">{[['Picture', false], ['Table', true]].map(([w, v]) => <button key={w} type="button" aria-pressed={table === v} onClick={() => setTable(v)}>{w}</button>)}</div>}
      {measures.length > 1 && !(card?.whole && !table) && <select className="hs-word" aria-label="Measured by" value={answer.measure} onChange={(e) => rerank(e.target.value, ranking ? (lowerIsBetter(e.target.value, persp) ? 'asc' : 'desc') : null)}>{measures.map((m) => <option key={m} value={m}>{lowerFirst(MEASURES[m].label)}</option>)}</select>}
      {ranking && !card?.whole && <select className="hs-word" aria-label="Order" value={ranking.order} onChange={(e) => rerank(ranking.measure, e.target.value)}><option value="desc">highest first</option><option value="asc">lowest first</option></select>}
    </div></>;
  const said = [...notes, caveat(question), noImpact && answer && answer.type !== 'empty' && `${MEASURES[measure].label} needs men’s T20s since 2015, so this is ${lowerFirst(MEASURES[answer.measure].label)} instead.`].filter(Boolean);

  return (
    <div className="hs" data-look={look}><div className="hs-page hs-query">
      {empty && <div className="hs-top"><h1>Ask about any ball</h1></div>}
      <div className="hs-askrow"><form className="hs-askbox" onSubmit={(e) => { e.preventDefault(); ask(text); }}>
        <input value={text} onChange={(e) => setText(e.target.value)} aria-label="Ask a question" placeholder="Kohli v spin in the IPL" enterKeyHint="search" />
        <button type="submit" className="hs-icon" aria-label="Ask" disabled={Boolean(parsing)}><Icon d="M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16.2 16.2L21 21" /></button>
      </form><LookSwitch look={look} flip={flip} /></div>
      <div className="hs-set">
        <select className="hs-word" aria-label="Format" value={fmt} onChange={(e) => setFmt(e.target.value)}>{shownFormats.map((f) => <option key={f} value={f}>{PAGE_FORMATS[f] === 'All' ? 'All formats' : `${PAGE_FORMATS[f]}s`}</option>)}</select>
        <select className="hs-word" aria-label="Dates" value={preset} onChange={(e) => setDates(e.target.value)}>{presets.map(([l]) => <option key={l} value={l}>{l.toLowerCase()}</option>)}<option value="custom">{preset === 'custom' ? chips.find((c) => c.key === 'dates')?.label : 'choose dates'}</option></select>
        {few.map((c) => <Chip key={`${c.key}-${c.value ?? ''}`} onClick={() => setSheet({ focus: c.key })} onRemove={() => { const n = removeChip(filters, groupBy, c); go(n.filters, n.groupBy, questionAfterEdit(question, filters, n.filters), measure, null, params.get('o')); }}>{c.label}</Chip>)}
        {editable.length > SHOWN && <button type="button" className="hs-btn" onClick={() => setAllChips(!allChips)}>{allChips ? 'Fewer' : `+${editable.length - SHOWN} more`}</button>}
        {ranking && !filters.min_balls && ranking.minBalls > 1 && <Chip onClick={() => setSheet({ focus: 'min_balls' })}>{`${ranking.minBalls}+ balls`}</Chip>}
        {ranking && members && (everySide ? <button type="button" className="hs-btn" onClick={() => setSides(null)}>Full members only</button> : <Chip onClick={() => setSides('all')} onRemove={() => setSides('all')}>full members</Chip>)}
        <button type="button" className="hs-btn" onClick={() => setSheet({ focus: null })}>Filters</button>
      </div>
      {parseError && <Failed message={parseError} onRetry={final ? null : () => ask(text || nlParam || '')} />}

      {empty && <div className="hs-rows">
        {suggest.items?.length > 0 && <><h3>{suggest.label}</h3>{suggest.items.map((q) => <button key={q} type="button" className="hs-row" onClick={() => { if (suggest.format) setFmt(suggest.format); setText(q); ask(q, 'ask', suggest.format); }}><span>{q}</span><small>›</small></button>)}</>}
        {askedList.length > 0 && <><h3>{asked?.length ? 'Recently asked' : 'Your recent'}</h3>{askedList.slice(0, 5).map((r) => <button key={r.q} type="button" className="hs-row" onClick={() => navigate({ search: r.search })}><span>{r.q}</span><small>{ago(r.at)}</small></button>)}</>}
      </div>}

      {waiting && <Wait text={readingNl ? 'Reading the question…' : run.long ? 'Millions of balls in this one. Still counting…' : 'Counting every ball…'} />}
      {live && run.status === 'error' && <Failed message={run.error} onRetry={() => setRunAttempt((n) => n + 1)} />}
      {live && answer && said.map((n) => <p key={n} className="hs-note" role="note">{n}{/^Couldn/.test(n) ? '. The answer leaves this out.' : ''}</p>)}
      {live && answer?.type === 'empty' && <section className="hs-card" aria-label="Answer"><p>{answer.sentence.map((q) => q[0]).join('')}</p>{(filters.start_date || filters.end_date) && <div className="hs-acts"><button type="button" className="hs-btn" onClick={() => go({ ...filters, start_date: null, end_date: null }, groupBy, question, measure)}>Try any time</button></div>}</section>}
      {live && answer && answer.type !== 'empty' && <div className="hs-answer" role="region" aria-label="Answer">
        {card && !table ? <Card key={run.qs} card={{ ...card, extra: controls }} onShare={setSharing} /> : <section className="hs-card" id="answer"><div className="hs-head"><h2>{card?.title || (fmt === 'ALL' && names.length === 1 && data.length > 1 && groupBy.length === 0 ? formatsLine(names[0], data, answer.measure) : title)}</h2></div><QueryTable rows={data} groupBy={current.length ? current : runGroups} measure={answer.measure} persp={side} name={title} />{controls}</section>}
        <form className="hs-askbox more" onSubmit={(e) => { e.preventDefault(); ask(follow, 'follow'); }}>
          <input value={follow} onChange={(e) => setFollow(e.target.value)} aria-label="Refine this answer" placeholder={fmt === 'TEST' ? 'and with the new ball?' : 'and in the powerplay?'} />
          <button type="submit" disabled={!follow.trim() || Boolean(parsing)}>{parsing === 'follow' ? '…' : 'Ask'}</button>
        </form>
        {!card?.few && <div className="hs-splits"><span>Split by</span>
          {next.map((g) => <button key={g} type="button" onClick={() => split(g.split(','))}>{SPLIT[g] || GROUP_WORDS[g]}</button>)}
          <select aria-label="Split by" value="" onChange={(e) => split(e.target.value === 'none' ? [] : e.target.value === 'caught' ? CATCH_MAP : e.target.value.split(','))}><option value="" disabled>more</option>{groupBy.length > 0 && <option value="none">no split</option>}<option value="line,length">line and length</option><option value="caught">where caught</option>{GROUPABLE.filter((v) => (CONDITION_FORMATS[v] || [fmt]).includes(fmt)).map((v) => <option key={v} value={v}>{SPLIT[v] || GROUP_WORDS[v] || v}</option>)}</select>
          {current.length > 0 && <select aria-label="And split by" value="" onChange={(e) => split([...current, e.target.value])}><option value="" disabled>and by</option>{open.map((v) => <option key={v} value={v}>{SPLIT[v] || GROUP_WORDS[v] || v}</option>)}</select>}
        </div>}
        {beyond.length > 0 && <div className="hs-rows hs-more">{beyond.map(([w, to]) => <Link key={to} className="hs-row" to={to} onClick={() => window.scrollTo(0, 0)}><span>{w}</span><small>›</small></Link>)}</div>}
      </div>}
      <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet<br />Metrics: Himanish Ganjoo’s T20 Primer</div>
    </div>
    {sheet && <FilterSheet fmt={fmt} look={look} focus={sheet.focus} onClose={stopFilters} filters={filters} groupBy={groupBy} options={options} onApply={(f, g) => go(f, g, questionAfterEdit(question, filters, f), measure, null, params.get('o'))} />}
    {sharing && <ShareSheet card={card || sharing} name={definition(filters, groupBy, { format: PAGE_FORMATS[fmt] === 'All' ? 'all formats' : `${PAGE_FORMATS[fmt]}s`, by: ranking && MEASURES[ranking.measure].label.replace(/^[A-Z](?=[a-z])/, (w) => w.toLowerCase()), first: ranking && (rank.order === 'asc') !== Boolean(lowerIsBetter(ranking.measure, persp)) ? { asc: 'lowest', desc: 'highest' }[rank.order] : null })} look={look} kind="query_card" link={window.location.href.split('#')[0]} onClose={stopSharing} />}
    </div>
  );
};

export default QueryPage;
