import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Box, CircularProgress, Divider, Menu, MenuItem } from '@mui/material';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { matchupHref, matchupOfQuery } from '../../utils/matchupLinks';
import axios from 'axios';
import config from '../../config';
import { colors, fonts } from '../../theme/hindsightDark';
import { useFormat } from '../../context/FormatContext';
import { parseUrlParams } from '../../utils/urlParamParser';
import { track } from '../../utils/analytics';
import { PageFooter } from '../pageKit/pageKit';
import AnswerCard from './AnswerCard';
import FilterSheet from './FilterSheet';
import { ASKABLE, MEASURES, measureAsked, perspectiveOf, shapeAnswer } from './answerShape';
import { askedOrder, caveat, choices, FULL_MEMBERS, fullMembers, speedMark, wantsFinished, dropFloor, forMeasure, forSide, hasImpact, isRanking, lowerIsBetter, PRIMER, rankFor, usualMeasure } from './rankBy';
import { CATCH_MAP, CONDITION_FORMATS, followLabel, forFielding, isCatchMap, forFormat, groupChipsFor, queryChips, queryInWords, questionAfterEdit, removeChip } from './qbWords';

// The query builder, rebuilt for the phone (QUERY_BUILDER_PLAN.md, signed off 5 Nov 2026). The question is the way in:
// a plain-English bar, then the answer (a sentence, the chart that fits, the rows), the query as editable chips,
// group-by chips and a follow-up box that refines the current query. Filters live in a bottom sheet. The query itself,
// its API (/query/deliveries) and its shareable URL are the old page's, so old links still open.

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
  // ODI links carry their format (App.js applies ?fmt=), so a shared ODI answer opens in ODIs.
  if (fmtSlug && fmtSlug !== 'mens-t20') p.set('fmt', fmtSlug);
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

const Chip = ({ children, onClick, onRemove, tone = 'set' }) => (
  <Box component="span" sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5, borderRadius: '999px', fontSize: 13.5,
    border: `1px ${tone === 'add' ? 'dashed' : 'solid'} ${tone === 'suggest' ? 'rgba(182,242,74,0.45)' : tone === 'add' ? colors.accent : colors.borderStrong}`,
    bgcolor: tone === 'set' ? colors.surface2 : 'transparent', color: tone === 'set' ? colors.textHi : colors.accent }}>
    <Box component="button" type="button" onClick={onClick}
      sx={{ all: 'unset', cursor: 'pointer', position: 'relative', pl: 1.25, pr: onRemove ? 0.25 : 1.25, py: 0.85, '&::after': { content: '""', position: 'absolute', inset: '-5px 0' }, '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>
      {children}
    </Box>
    {onRemove && (
      <Box component="button" type="button" aria-label={`Remove ${children}`} onClick={onRemove}
        sx={{ all: 'unset', cursor: 'pointer', position: 'relative', display: 'inline-flex', py: 1.1, pl: 0.75, pr: 1.1, color: colors.textLo, '&::after': { content: '""', position: 'absolute', inset: '-6px 0' }, '&:hover': { color: colors.textHi } }}>
        <CloseRoundedIcon sx={{ fontSize: 15 }} />
      </Box>
    )}
  </Box>
);

/** "Sixes" mid-sentence; Impact, WPA and RAA keep their capitals. */
const lowerFirst = (s) => (/^(Impact|WPA|RAA)/.test(s) ? s : s.charAt(0).toLowerCase() + s.slice(1));

const Eyebrow = ({ children }) => (
  <Box sx={{ fontFamily: fonts.mono, fontSize: 10.5,   color: colors.textLo }}>{children}</Box>
);

// The answer card's outline while a question is read or counted: a sentence, a chart, two rows.
const AnswerSkeleton = ({ text }) => {
  const bar = (w, h = 14, mt = 0) => <Box sx={{ width: w, height: h, mt, borderRadius: '6px', bgcolor: colors.surface2 }} />;
  return (
    <Box component="section" aria-busy="true" aria-label="Answer loading"
      sx={{ bgcolor: colors.surface1, border: `1px solid ${colors.borderStrong}`, borderRadius: '18px', p: 1.75, display: 'flex', flexDirection: 'column', gap: 1.25 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, color: colors.textLo, fontSize: 14 }}>
        <CircularProgress size={16} sx={{ color: colors.accent }} /> {text}
      </Box>
      <Box>{bar('92%', 18)}{bar('64%', 18, 0.75)}</Box>
      {bar('100%', 220)}
      <Box>{bar('100%', 36)}{bar('100%', 36, 0.75)}{bar('100%', 36, 0.75)}</Box>
    </Box>
  );
};

// A failed parse or run: the message and a 44px Try again, in the answer's place.
const ErrorCard = ({ message, onRetry }) => (
  <Box component="section" role="alert" sx={{ bgcolor: colors.surface1, border: '1px solid rgba(229,72,77,0.45)', borderRadius: '18px',
    p: 1.75, display: 'flex', flexDirection: 'column', gap: 1, alignItems: 'flex-start' }}>
    <Box sx={{ color: colors.textHi, fontSize: 14.5, lineHeight: 1.4 }}>{message}</Box>
    <Box component="button" type="button" onClick={onRetry}
      sx={{ all: 'unset', cursor: 'pointer', minHeight: 44, px: 2, display: 'inline-flex', alignItems: 'center', borderRadius: '10px',
        border: '1px solid rgba(182,242,74,0.45)', color: colors.accent, fontFamily: fonts.mono, fontSize: 12, fontWeight: 700,
        '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>
      Try again
    </Box>
  </Box>
);

// The page's formats and what their buttons say.
const PAGE_FORMATS = { ALL: 'All', T20: 'T20', ODI: 'ODI', TEST: 'Test' };
const LINK_FORMATS = { 'mens-odi': 'ODI', 'mens-test': 'TEST' };

const QueryPage = ({ isMobile }) => {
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
  const [parseError, setParseError] = useState(null);
  // What the question asked that the query couldn't apply ("Couldn't apply: on Indian pitches"), shown above the answer
  // until the next question (12 Nov 2026: these were returned by the parser and never shown).
  const [notes, setNotes] = useState([]);
  const [run, setRun] = useState({ status: 'idle', data: null, qs: '' });
  const [runAttempt, setRunAttempt] = useState(0);
  const [options, setOptions] = useState(null);
  const [sheet, setSheet] = useState({ open: false, focus: null });
  const [suggest, setSuggest] = useState([]);
  const [recent, setRecent] = useState(readRecent);
  const nlRef = useRef(null);
  // While a ?nl= question is read, the box shows it (it was blank under the skeleton in dev's double effects).
  useEffect(() => { setText(question || params.get('nl') || ''); }, [question]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { document.title = 'Query · Hindsight'; }, []);

  // "All" is also the site's default before anyone picks a format, so it only counts here when chosen: from the button, a
  // question that compares formats, or a link with fmt=all. Otherwise the page starts on T20.
  const [allChosen, setAllChosen] = useState(params.get('fmt') === 'all');
  useEffect(() => { if (params.get('fmt')) setAllChosen(params.get('fmt') === 'all'); }, [params]);
  // Until GET /formats answers the site knows only T20 and All, so a link's own format is read from its address. Settling on
  // T20 in that gap stuck: a shared Test link gave T20 numbers (27 Dec 2026).
  const linked = formatsLoading && !(formats || []).some((f) => f.slug === params.get('fmt')) ? LINK_FORMATS[params.get('fmt')] : null;
  const fmt = linked || (formatParams.format === 'ALL' && !allChosen ? 'T20' : formatParams.format);
  useEffect(() => {
    if (!formatsLoading && formatParams.format === 'ALL' && !allChosen) selectFormat('mens-t20');
  }, [formatsLoading, formatParams.format, allChosen, selectFormat]);
  const groupBy = useMemo(() => params.getAll('group_by').filter((g) => (CONDITION_FORMATS[g] || [fmt]).includes(fmt)), [params, fmt]);
  const filters = useMemo(() => dropFloor(forFormat(parseUrlParams(location.search), fmt), question, groupBy), [location.search, fmt, question, groupBy]);
  const live = hasQuery(filters, groupBy);
  // Tests show once their data is loaded (GET /formats).
  const shownFormats = Object.keys(PAGE_FORMATS).filter((f) => f !== 'TEST' || (formats || []).some((x) => x.format === f && x.available));
  const slugFor = (f) => (f === 'ALL' ? 'all' : (formats || []).find((x) => x.format === f && (x.gender || 'male') === 'male')?.slug || `mens-${f.toLowerCase()}`);
  const setFmt = (f) => {
    setAllChosen(f === 'ALL');
    const slug = slugFor(f);
    if (slug !== active?.slug) selectFormat(slug);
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
    setParseError(null);
    setNotes([]);
    track('nl_search', { follow_up: mode === 'follow' });
    try {
      const body = { query: t, format: fmtOverride || fmt };
      if (mode === 'follow') body.context = [question, queryInWords(filters, groupBy)].filter(Boolean).join(' — ');
      const { data } = await axios.post(`${config.API_URL}/nl2query/parse`, body);
      if (!data.success) { setParseError(data.error || "That question didn't parse. Try rephrasing it."); return; }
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
  const wantsHand = groupBy.includes('wagon_zone') && oneBatter;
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
  const [rankMenu, setRankMenu] = useState(null);
  const ranking = answer?.type === 'ranked' && rank && ASKABLE.includes(answer.measure) ? answer : null;
  const setSides = (v) => { const p = new URLSearchParams(location.search); if (v) p.set('sides', v); else p.delete('sides'); navigate({ search: `?${p}` }); };
  const rerank = (m, o) => { setRankMenu(null); go(filters, groupBy, question, m, null, o); };
  const groupKey = groupBy.join(',');
  const matchup = useMemo(() => (live ? matchupOfQuery(filters, fmt) : null), [live, filters, fmt]);

  return (
    <Box sx={{ maxWidth: 640, mx: 'auto', px: 2, pt: 1.5, pb: 3, display: 'flex', flexDirection: 'column', gap: 1.5, color: colors.textHi }}>
      {empty && <Box component="h1" sx={{ m: 0, fontFamily: fonts.display, fontWeight: 700, fontSize: 27, lineHeight: 1.1 }}>Ask the ball-by-ball data</Box>}

      <Box component="form" onSubmit={(e) => { e.preventDefault(); ask(text); }}
        sx={{ display: 'flex', alignItems: 'center', gap: 1, border: `1.5px solid ${colors.accent}`, borderRadius: '16px', bgcolor: colors.surface1, pl: 1.5, pr: 1, py: 0.75 }}>
        {parsing === 'ask' ? <CircularProgress size={18} sx={{ color: colors.accent }} /> : <SearchRoundedIcon sx={{ color: colors.accent }} />}
        <Box component="input" value={text} onChange={(e) => setText(e.target.value)} aria-label="Ask a question"
          placeholder="Ask anything about any ball"
          sx={{ all: 'unset', flex: 1, minWidth: 0, fontSize: 15.5, py: 0.75, color: colors.textHi, '&::placeholder': { color: colors.textLo } }} />
      </Box>
      {/* Which format the question is about. */}
      <Box role="tablist" aria-label="Format" sx={{ display: 'inline-flex', border: `1px solid ${colors.borderStrong}`, borderRadius: '999px', p: '2px', alignSelf: 'flex-start' }}>
          {shownFormats.map((f) => (
            <Box key={f} component="button" type="button" role="tab" aria-selected={f === fmt} onClick={() => setFmt(f)}
              sx={{ all: 'unset', cursor: 'pointer', position: 'relative', '&::after': { content: '""', position: 'absolute', inset: '-8px 0' }, fontFamily: fonts.display, fontWeight: 600, fontSize: 13.5, px: 1.75, py: '5px', borderRadius: '999px',
                bgcolor: f === fmt ? colors.accent : 'transparent', color: f === fmt ? colors.bg : colors.textLo }}>{PAGE_FORMATS[f]}</Box>
          ))}
        </Box>
      {parseError && <ErrorCard message={parseError} onRetry={() => ask(text || nlParam || '')} />}

      {live && (
        <Box sx={{ display: 'flex', flexWrap: 'wrap', columnGap: 0.75, rowGap: 1.25 }}>
          {chips.map((c) => (
            <Chip key={`${c.key}-${c.value ?? ''}`} onClick={() => setSheet({ open: true, focus: c.key === 'dates' ? 'dates' : c.key })}
              onRemove={() => { const n = removeChip(filters, groupBy, c); go(n.filters, n.groupBy, questionAfterEdit(question, filters, n.filters), measure, null, params.get('o')); }}>
              {c.label}
            </Chip>
          ))}
          {ranking && !filters.min_balls && ranking.minBalls > 1 && (
            <Chip onClick={() => setSheet({ open: true, focus: 'min_balls' })}>{`${ranking.minBalls}+ balls`}</Chip>
          )}
          {ranking && (
            <Chip tone="suggest" onClick={(e) => setRankMenu(e.currentTarget)}>{`Ranked by ${lowerFirst(MEASURES[ranking.measure].label)}${ranking.order === 'asc' ? ', lowest first' : ''}`}</Chip>
          )}
          {ranking && members && (everySide
            ? <Chip tone="add" onClick={() => setSides(null)}>Full members only</Chip>
            : <Chip onClick={() => setSides('all')} onRemove={() => setSides('all')}>full members</Chip>)}
          <Chip tone="add" onClick={() => setSheet({ open: true, focus: null })}>+ Add filter</Chip>
          {ranking && (
            <Menu anchorEl={rankMenu} open={Boolean(rankMenu)} onClose={() => setRankMenu(null)}>
              {[['desc', 'Highest first'], ['asc', 'Lowest first']].map(([o, label]) => (
                <MenuItem key={o} role="menuitemradio" aria-checked={ranking.order === o} onClick={() => rerank(ranking.measure, o)}>
                  <Box component="span" aria-hidden sx={{ width: 22, color: colors.accent }}>{ranking.order === o ? '✓' : ''}</Box>{label}
                </MenuItem>
              ))}
              <Divider />
              {choices(runGroups, filters, persp, fmt).map((k) => (
                <MenuItem key={k} selected={k === ranking.measure} onClick={() => rerank(k, lowerIsBetter(k, persp) ? 'asc' : 'desc')}>{MEASURES[k].label}</MenuItem>
              ))}
            </Menu>
          )}
        </Box>
      )}

      {empty && (
        <>
          {suggest.items?.length > 0 && (
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75 }}>
              <Eyebrow>{suggest.label}</Eyebrow>
              <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
                {suggest.items.map((s) => <Chip key={s} tone="suggest" onClick={() => { if (suggest.format) setFmt(suggest.format); setText(s); ask(s, 'ask', suggest.format); }}>{s}</Chip>)}
              </Box>
            </Box>
          )}
          {askedList.length > 0 && (
            <Box sx={{ display: 'flex', flexDirection: 'column' }}>
              <Eyebrow>{asked?.length ? 'Recently asked' : 'Your recent'}</Eyebrow>
              {askedList.map((r) => (
                <Box key={r.q} component="button" type="button" onClick={() => navigate({ search: r.search })}
                  sx={{ all: 'unset', cursor: 'pointer', display: 'flex', justifyContent: 'space-between', gap: 1, py: 1, borderBottom: `1px solid ${colors.border}`, fontSize: 14.5 }}>
                  <Box component="span" sx={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.q}</Box>
                  <Box component="span" sx={{ color: colors.textLo, fontSize: 12, whiteSpace: 'nowrap' }}>{ago(r.at)}</Box>
                </Box>
              ))}
            </Box>
          )}
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75 }}>
            <Eyebrow>Or build one</Eyebrow>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
              <Chip tone="add" onClick={() => setSheet({ open: true, focus: 'batters' })}>+ Add filter</Chip>
            </Box>
          </Box>
        </>
      )}

      {waiting && <AnswerSkeleton text={readingNl ? 'Reading the question…' : run.long ? 'Millions of balls in this one. Still counting…' : 'Counting every ball…'} />}
      {live && run.status === 'error' && <ErrorCard message={run.error} onRetry={() => setRunAttempt((n) => n + 1)} />}
      {live && answer && notes.length > 0 && (
        <Box role="note" sx={{ border: '1px solid rgba(240,180,41,0.45)', bgcolor: 'rgba(240,180,41,0.08)', borderRadius: '12px', px: 1.5, py: 1, fontSize: 13.5, color: colors.textHi }}>
          {notes.map((n) => <Box key={n}>{n}</Box>)}
          {notes.some((n) => /^Couldn/.test(n)) && <Box sx={{ fontSize: 12, color: colors.textLo, mt: 0.25 }}>The answer below leaves these out.</Box>}
        </Box>
      )}
      {live && answer && caveat(question) && (
        <Box role="note" sx={{ border: '1px solid rgba(240,180,41,0.45)', bgcolor: 'rgba(240,180,41,0.08)', borderRadius: '12px', px: 1.5, py: 1, fontSize: 13.5, color: colors.textHi }}>{caveat(question)}</Box>
      )}
      {live && answer && noImpact && answer.type !== 'empty' && (
        <Box role="note" sx={{ border: '1px solid rgba(240,180,41,0.45)', bgcolor: 'rgba(240,180,41,0.08)', borderRadius: '12px', px: 1.5, py: 1, fontSize: 13.5, color: colors.textHi }}>
          {`${MEASURES[measure].label} needs men’s T20s since 2015, so this is ${MEASURES[answer.measure].label.toLowerCase()} instead.`}
        </Box>
      )}
      {live && answer && (
        <AnswerCard answer={answer} results={run.data} filters={filters} groupBy={groupBy} isMobile={isMobile}
          apiQueryString={run.qs} autoGraphic={params.get('graphic') === '1'} />
      )}
      {matchup && run.status === 'ready' && answer?.type !== 'empty' && (
        <Box component={Link} to={matchupHref(matchup)} onClick={() => window.scrollTo(0, 0)}
          sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1, minHeight: 48, px: 1.75, border: `1px solid ${colors.borderStrong}`, borderRadius: '14px', bgcolor: colors.surface1, color: colors.textHi, textDecoration: 'none', fontWeight: 600, fontSize: 15, '&:hover': { borderColor: colors.accent } }}>
          <span>See this matchup in pictures</span><Box component="span" aria-hidden sx={{ color: colors.accent }}>›</Box>
        </Box>
      )}

      {live && answer?.type === 'empty' && (filters.start_date || filters.end_date) && (
        <Box sx={{ display: 'flex' }}>
          <Chip tone="add" onClick={() => go({ ...filters, start_date: null, end_date: null }, groupBy, question, measure)}>
            Try any time
          </Chip>
        </Box>
      )}

      {live && run.status === 'ready' && (
        <>
          <Box component="form" onSubmit={(e) => { e.preventDefault(); ask(follow, 'follow'); }}
            sx={{ display: 'flex', alignItems: 'center', gap: 1, border: `1px dashed ${colors.borderStrong}`, borderRadius: '14px', px: 1.5, py: 0.5 }}>
            <Box component="input" value={follow} onChange={(e) => setFollow(e.target.value)} aria-label="Refine this answer"
              placeholder={fmt === 'TEST' ? '…and with the new ball? only since 2024?' : '…and in the powerplay? only since 2024?'}
              sx={{ all: 'unset', flex: 1, minWidth: 0, fontSize: 14.5, py: 0.9, color: colors.textHi, '&::placeholder': { color: colors.textLo } }} />
            <Box component="button" type="submit" disabled={!follow.trim() || Boolean(parsing)}
              sx={{ all: 'unset', cursor: 'pointer', color: follow.trim() ? colors.accent : colors.textLo, fontWeight: 600, fontSize: 14 }}>
              {parsing === 'follow' ? <CircularProgress size={16} sx={{ color: colors.accent }} /> : 'Ask'}
            </Box>
          </Box>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
            {groupChipsFor(fmt).map(([label, g]) => {
              const on = g.join(',') === groupKey;
              return (
                <Box key={label} component="button" type="button" onClick={() => go(filters, on ? [] : g, question, measure, null, params.get('o'))}
                  sx={{ all: 'unset', cursor: 'pointer', border: `1px solid ${on ? colors.accent : colors.borderStrong}`, color: on ? colors.accent : colors.textMed,
                    borderRadius: '10px', px: 1.25, minHeight: 42, display: 'inline-flex', alignItems: 'center', fontSize: 13, '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>{label}</Box>
              );
            })}
            <Box component="button" type="button"
              onClick={() => (isCatchMap(groupBy) ? go({ ...filters, dismissal: [] }, [], question, measure) : go({ ...filters, dismissal: ['caught'] }, CATCH_MAP, question, measure))}
              sx={{ all: 'unset', cursor: 'pointer', border: `1px solid ${isCatchMap(groupBy) ? colors.accent : colors.borderStrong}`, color: isCatchMap(groupBy) ? colors.accent : colors.textMed,
                borderRadius: '10px', px: 1.25, minHeight: 42, display: 'inline-flex', alignItems: 'center', fontSize: 13, '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>Where caught</Box>
          </Box>
        </>
      )}

      <PageFooter />
      <FilterSheet fmt={fmt} open={sheet.open} focus={sheet.focus} onClose={() => setSheet({ open: false, focus: null })}
        filters={filters} groupBy={groupBy} options={options} onApply={(f, g) => go(f, g, questionAfterEdit(question, filters, f), measure, null, params.get('o'))} />
    </Box>
  );
};

export default QueryPage;
