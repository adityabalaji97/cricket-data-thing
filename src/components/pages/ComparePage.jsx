import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Autocomplete, Box, TextField } from '@mui/material';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { colors, fonts } from '../../theme/hindsightDark';
import ProfileCard from '../playerProfile/cards/ProfileCard';
import { ordinal, signed } from '../playerProfile/verdict/verdictFormat';
import { Eyebrow, PageFooter, PageSkeleton, usePageData } from '../pageKit/pageKit';
import MatchupView, { matchupQuery } from './MatchupView';

// Compare (the menu overhaul, 5 Nov 2026): one page in place of Batter Comparison, Matchups, Team Comparison and the
// Doppelgangers leaderboard. Two players side by side on every ranked measure from /player-compare (overall, by phase,
// by opponent; same pool, same window, so both dots sit on one spread), or a batter against a bowler from /matchup (MatchupView).

const A_COL = colors.accent;
const B_COL = '#5b9bf0';
const ROLE_NAMES = { bat: 'Batting', bowl: 'Bowling' };
// "Sharma" alone could be anyone: an initial and the surname.
const shortName = (n) => { const w = (n || '').split(' '); return w.length > 1 ? `${w[0][0]} ${w[w.length - 1]}` : n; };
// Column heads for a pair: first names ("Jasprit", "Arshdeep"), unless a name starts with initials or the two clash.
const pairNames = (a, b) => {
  const first = (n) => { const w = (n || '').split(' '); return w.length > 1 && !/^[A-Z]{1,3}$/.test(w[0]) ? w[0] : null; };
  const fa = first(a); const fb = first(b);
  return fa && fb && fa !== fb ? [fa, fb] : [shortName(a), shortName(b)];
};

const usePlayers = () => {
  const [players, setPlayers] = useState([]);
  useEffect(() => {
    fetch(`${config.API_URL}/players`).then((r) => r.json()).then((d) => setPlayers(Array.isArray(d) ? d : [])).catch(() => setPlayers([]));
  }, []);
  return players;
};

const Pills = ({ items, value, onChange, label }) => (
  <Box role="tablist" aria-label={label} sx={{ display: 'inline-flex', alignSelf: 'flex-start', border: `1px solid ${colors.borderStrong}`, borderRadius: '999px', p: '2px' }}>
    {items.map(([key, name]) => (
      <Box key={key} component="button" type="button" role="tab" aria-selected={key === value} onClick={() => onChange(key)}
        sx={{
          all: 'unset', cursor: 'pointer', fontFamily: fonts.display, fontWeight: 600, fontSize: 14, px: 1.75, py: '4px', borderRadius: '999px',
          bgcolor: key === value ? colors.accent : 'transparent', color: key === value ? colors.bg : colors.textMed,
          '&:focus-visible': { outline: `2px solid ${colors.accent}`, outlineOffset: 2 },
        }}>
        {name}
      </Box>
    ))}
  </Box>
);

const Picker = ({ label, value, onChange, options, colour }) => (
  <Autocomplete size="small" options={options} value={value || null} onChange={(_, v) => onChange(v)}
    renderInput={(params) => (
      <TextField {...params} label={label}
        sx={{ '& .MuiOutlinedInput-notchedOutline': { borderColor: colour }, '& label': { color: colour } }} />
    )}
    sx={{ flex: 1, minWidth: 0 }} />
);

// Each measure arrives with its own format from /player-compare.
const FORMATS = {
  signed2: (v) => signed(v, 2), signed1: (v) => signed(v, 1), int: (v) => String(Math.round(v)),
  dec1: (v) => v.toFixed(1), dec2: (v) => v.toFixed(2), pct: (v) => `${v.toFixed(1)}%`,
};
const show = (m, v) => (v === null || v === undefined ? '–' : (FORMATS[m.format] || FORMATS.dec1)(v));

// Label widths, measured in the fonts they render in, so the two values can be laid out without touching.
let measureCtx = null;
const textWidth = (text, font) => {
  if (typeof document === 'undefined') return text.length * 8;
  measureCtx = measureCtx || document.createElement('canvas').getContext('2d');
  measureCtx.font = font;
  return measureCtx.measureText(text).width;
};

/** The strip's width in px, kept current (labels are laid out in px). */
const useWidth = () => {
  const ref = useRef(null);
  const [w, setW] = useState(343);
  useEffect(() => {
    if (!ref.current || typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
};

/**
 * Where the two labels go on their shared line: centred on their dots when there's room; when they'd touch, parted
 * outwards (the left one ending at its dot, the right one starting at its dot); always inside the card.
 * xs, ws: the dots' x and the labels' widths, left dot first. Returns each label's left edge.
 */
export const placeLabels = ([x1, x2], [w1, w2], width, gap = 10, pad = 2) => {
  const clamp = (l, w) => Math.max(0, Math.min(width - w, l));
  let l1 = clamp(x1 - w1 / 2, w1);
  let l2 = clamp(x2 - w2 / 2, w2);
  if (l1 + w1 + gap <= l2) return [l1, l2];
  l1 = clamp(x1 + pad - w1, w1);
  l2 = clamp(x2 - pad, w2);
  if (l1 + w1 + gap > l2) {
    // Still touching (the dots sit together near an edge): pack them side by side, as near their dots as fits.
    l1 = Math.max(0, Math.min(l1, width - w1 - gap - w2));
    l2 = l1 + w1 + gap;
  }
  return [l1, l2];
};

/**
 * One measure, both players, on the pool's spread (better to the right). Both values sit on one line above it, each
 * by its own dot and in its player's colour, so the row reads (and screenshots) at a glance.
 */
const PairStrip = ({ m }) => {
  const W = 343; const H = 16;
  const [ref, cw] = useWidth();
  const q = m.quantiles || [];
  const va = m.a.value; const vb = m.b.value;
  const at = (f) => q[Math.min(q.length - 1, Math.max(0, Math.round(f * (q.length - 1))))];
  const lo = Math.min(at(0.02), va, vb);
  const hi = Math.max(at(0.98), va, vb);
  const span = hi - lo || 1;
  const x = (v) => {
    const t = (Math.min(hi, Math.max(lo, v)) - lo) / span;
    return 6 + (m.lower_is_better ? 1 - t : t) * (W - 12);
  };
  const aBetter = m.a.rank < m.b.rank;
  const bBetter = m.b.rank < m.a.rank;
  const labels = [
    { p: m.a, col: A_COL, better: aBetter, x: (x(va) / W) * cw },
    { p: m.b, col: B_COL, better: bBetter, x: (x(vb) / W) * cw },
  ].map((l) => ({
    ...l,
    w: textWidth(show(m, l.p.value), `${l.better ? 700 : 500} 15px ${fonts.display}`) + 4
      + textWidth(ordinal(l.p.rank), `10px ${fonts.mono}`) + 2,
  }));
  // Left dot first (a tie keeps player 1 on the left).
  const ordered = labels[1].x < labels[0].x ? [labels[1], labels[0]] : labels;
  const [l1, l2] = placeLabels(ordered.map((l) => l.x), ordered.map((l) => l.w), cw);
  ordered[0].left = l1; ordered[1].left = l2;
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: '2px', py: 0.5 }}>
      <Box component="span" sx={{ color: colors.textMed, fontSize: 13, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{m.label}</Box>
      <Box ref={ref} sx={{ position: 'relative', height: 38 }}>
        {labels.map((l) => (
          <Box key={l.col} sx={{ position: 'absolute', top: 0, left: l.left, display: 'flex', alignItems: 'baseline', gap: 0.5,
            whiteSpace: 'nowrap', lineHeight: 1 }}>
            <Box component="span" sx={{ fontFamily: fonts.display, fontWeight: l.better ? 700 : 500, fontSize: 15, color: l.col }}>
              {show(m, l.p.value)}
            </Box>
            <Box component="span" sx={{ fontFamily: fonts.mono, fontSize: 10, color: colors.textLo }}>{ordinal(l.p.rank)}</Box>
          </Box>
        ))}
        {q.length > 0 && (
          <Box component="svg" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true"
            sx={{ position: 'absolute', top: 21, left: 0, width: '100%', height: H }}>
            <rect x="0" y="7" width={W} height="2" rx="1" fill={colors.surface2} />
            {q.map((v, i) => <rect key={i} x={x(v) - 0.5} y="4" width="1" height="8" fill={colors.textGhost} opacity="0.8" />)}
            <rect x={x(m.median) - 0.75} y="0" width="1.5" height={H} fill={colors.textLo} />
            <circle cx={x(vb)} cy="8" r="5" fill={B_COL} stroke={colors.bg} strokeWidth="2" />
            <circle cx={x(va)} cy="8" r="5" fill={A_COL} stroke={colors.bg} strokeWidth="2" />
          </Box>
        )}
      </Box>
    </Box>
  );
};

const PlayersTab = ({ a, b, fmt, setParams, players }) => {
  const c = usePageData(a && b ? '/player-compare' : null, `a=${encodeURIComponent(a || '')}&b=${encodeURIComponent(b || '')}&format=${fmt}`);
  const roles = c.status === 'ready' ? c.data.roles || {} : {};
  const shared = ['bat', 'bowl'].filter((r) => roles[r]);
  const [role, setRole] = useState(null);
  const [section, setSection] = useState('Overall');
  const shown = shared.includes(role) ? role : shared[0];
  const sections = shown ? roles[shown].sections : [];
  const sec = sections.find((s) => s.title === section) || sections[0];
  const [na, nb] = shown ? pairNames(roles[shown].a, roles[shown].b) : [a, b];

  return (
    <>
      <Box sx={{ display: 'flex', gap: 1 }}>
        <Picker label="Player 1" value={a} onChange={(v) => setParams({ a: v || '' })} options={players} colour={A_COL} />
        <Picker label="Player 2" value={b} onChange={(v) => setParams({ b: v || '' })} options={players} colour={B_COL} />
      </Box>
      {(!a || !b) && <Box sx={{ color: colors.textLo, fontSize: 14 }}>Pick two players to put them side by side.</Box>}
      {a && b && c.status !== 'ready' && (
        c.status === 'empty' || c.status === 'error'
          ? <Box sx={{ color: colors.textLo, fontSize: 14 }}>This couldn't load just now. Try again shortly.</Box>
          : <PageSkeleton />
      )}
      {c.status === 'ready' && (
        !shown ? (
          <Box sx={{ color: colors.textLo, fontSize: 14 }}>
            {`They don't share a role with enough ${fmt === 'TEST' ? 'Tests' : `${fmt}s against strong sides`} since Jan ${c.data.window?.start_date?.slice(0, 4)}. If one bats and the other bowls, try the batter v bowler tab.`}
          </Box>
        ) : (
          <ProfileCard id="compare" title={`${ROLE_NAMES[shown]}, side by side`} player={`${a} v ${b}`}
            note={`Ranked among ${roles[shown].pool} players since Jan ${c.data.window.start_date.slice(0, 4)} · ${c.data.scope_label}`}>
            <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
              {shared.length > 1 && <Pills label="Role" items={shared.map((r) => [r, ROLE_NAMES[r]])} value={shown} onChange={setRole} />}
              {sections.length > 1 && <Pills label="Measures" items={sections.map((s) => [s.title, s.title])} value={sec.title} onChange={setSection} />}
            </Box>
            {/* The legend: whose colour is whose (each value sits by its dot, in its player's colour). */}
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: '4px 16px', fontSize: 13, fontWeight: 700 }}>
              {[[a, na, A_COL], [b, nb, B_COL]].map(([full, name, col]) => (
                <Box key={full} component={Link} to={`/player?name=${encodeURIComponent(full)}`}
                  sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.75, color: col, textDecoration: 'none', minWidth: 0 }}>
                  <Box component="span" sx={{ width: 10, height: 10, borderRadius: '50%', bgcolor: col, flex: 'none' }} />
                  <Box component="span" sx={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{name}</Box>
                </Box>
              ))}
            </Box>
            {sec.groups.map((g) => (
              <Box key={g.label || 'all'} sx={{ display: 'flex', flexDirection: 'column' }}>
                {g.label && <Box sx={{ mt: 0.75 }}><Eyebrow>{g.label}</Eyebrow></Box>}
                {g.metrics.map((m) => <PairStrip key={m.key} m={m} />)}
              </Box>
            ))}
            <Box sx={{ display: 'flex', justifyContent: 'space-between', fontFamily: fonts.mono, fontSize: 9.5, color: colors.textFaint }}>
              <span>← worse</span><span>│ median</span><span>better →</span>
            </Box>
            {sec.title !== 'Overall' && (
              <Box sx={{ fontSize: 11.5, color: colors.textLo }}>Phases and opponents need {fmt === 'TEST' ? 300 : 60} balls each; a missing row means one of them has fewer there.</Box>
            )}
          </ProfileCard>
        )
      )}
    </>
  );
};

const MatchupTab = ({ bat, bowl, fmt, setParams, players }) => {
  const m = usePageData(bat && bowl ? '/matchup' : null, `batter=${encodeURIComponent(bat || '')}&bowler=${encodeURIComponent(bowl || '')}&format=${fmt}`);
  return (
    <>
      <Box sx={{ display: 'flex', gap: 1 }}>
        <Picker label="Batter" value={bat} onChange={(v) => setParams({ bat: v || '' })} options={players} colour={A_COL} />
        <Picker label="Bowler" value={bowl} onChange={(v) => setParams({ bowl: v || '' })} options={players} colour={B_COL} />
      </Box>
      {(!bat || !bowl) && <Box sx={{ color: colors.textLo, fontSize: 14 }}>Pick a batter and a bowler: every ball between them.</Box>}
      {bat && bowl && (m.status === 'loading' || m.status === 'building') && <PageSkeleton note={m.status === 'building' ? 'Gathering every ball between them…' : null} />}
      {bat && bowl && m.status === 'empty' && <Box sx={{ color: colors.textLo, fontSize: 14 }}>{`They haven't met in a ${fmt === 'TEST' ? 'Test' : fmt} in the data.`}</Box>}
      {bat && bowl && m.status === 'error' && <Box sx={{ color: colors.textLo, fontSize: 14 }}>This couldn't load just now. Try again shortly.</Box>}
      {m.status === 'ready' && <MatchupView d={m.data} A={A_COL} B={B_COL} />}
    </>
  );
};

const ComparePage = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const q = useMemo(() => new URLSearchParams(location.search), [location.search]);
  const tab = q.get('tab') === 'matchup' ? 'matchup' : 'players';
  const fmt = ['ODI', 'TEST'].includes(q.get('format')) ? q.get('format') : 'T20';
  const players = usePlayers();
  const setParams = (patch) => {
    const next = new URLSearchParams(location.search);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    navigate({ search: `?${next.toString()}` }, { replace: true });
  };
  useEffect(() => { document.title = 'Compare · Hindsight'; }, []);

  return (
    <Box sx={{ maxWidth: 560, mx: 'auto', px: 2, pt: 1.5, pb: 3, display: 'flex', flexDirection: 'column', gap: 1.5, color: colors.textHi }}>
      <Box component="h1" sx={{ m: 0, fontFamily: fonts.display, fontWeight: 700, fontSize: 27 }}>Compare</Box>
      <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
        <Pills label="Compare" items={[['players', 'Two players'], ['matchup', 'Batter v bowler']]} value={tab} onChange={(t) => setParams({ tab: t === 'players' ? '' : t })} />
        <Pills label="Format" items={[['T20', 'T20'], ['ODI', 'ODI'], ['TEST', 'Test']]} value={fmt} onChange={(f) => setParams({ format: f === 'T20' ? '' : f })} />
      </Box>
      {tab === 'players'
        ? <PlayersTab a={q.get('a')} b={q.get('b')} fmt={fmt} setParams={setParams} players={players} />
        : <MatchupTab bat={q.get('bat')} bowl={q.get('bowl')} fmt={fmt} setParams={setParams} players={players} />}
      <PageFooter queryLink={tab === 'matchup' && q.get('bat') && q.get('bowl') ? matchupQuery(q.get('bat'), q.get('bowl'), fmt) : '/query'} primer={fmt === 'T20'} />
    </Box>
  );
};

export default ComparePage;
