import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Box } from '@mui/material';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';
import TuneRoundedIcon from '@mui/icons-material/TuneRounded';
import FlightRoundedIcon from '@mui/icons-material/FlightRounded';
import { useLocation, useNavigate } from 'react-router-dom';
import config from '../../config';
import { colors, fonts } from '../../theme/hindsightDark';
import DetailSheet from '../ui/DetailSheet';
import PlayerSheet from '../auction/PlayerSheet';
import {
  BASES, IPL_SIDES, ROLES, activeCount, applyFilters, describe, haystack, money, parseUrl, ranked, short, statLine, toUrl,
} from '../auction/auctionModel';

// The IPL 2027 auction list (AUCTION_PAGE_PLAN.md): all 282 players in the order they come up on 16 Dec, set by set, with each
// one's numbers. Search and filters narrow the order, never re-sort it; "Ranked by Impact" is the other view. One call
// (GET /auction/data), rebuilt every morning with the night's matches. Descriptive only: no "value", no predicted prices.

const mono = { fontFamily: fonts.mono, fontVariantNumeric: 'tabular-nums' };
const EMPTY = { q: '', role: [], base: [], ipl26: [], state: [], from: null, cap: null, smat: null, view: null, scope: null, set: null, p: null };

function usePageData() {
  const [state, setState] = useState({ status: 'loading', data: null });
  useEffect(() => {
    let alive = true; let tries = 0;
    const go = () => fetch(`${config.API_URL}/auction/data`)
      .then((r) => {
        if (r.status === 503 && tries < 8) { tries += 1; setTimeout(go, 4000); return null; }
        return r.ok ? r.json() : Promise.reject(r.status);
      })
      .then((d) => { if (alive && d) { d.players.forEach((p) => { p._hay = haystack(p); }); setState({ status: 'ok', data: d }); } })
      .catch(() => alive && setState({ status: 'error', data: null }));
    go();
    return () => { alive = false; };
  }, []);
  return state;
}

const Chip = ({ on, onClick, children, icon, label }) => (
  <Box component="button" type="button" onClick={onClick} aria-pressed={on} aria-label={label}
    sx={{ flex: 'none', display: 'inline-flex', alignItems: 'center', gap: 0.5, minHeight: 34, px: 1.4, borderRadius: '999px',
      border: `1px solid ${on ? colors.accent : colors.borderStrong}`, bgcolor: on ? colors.accentSoft : 'transparent',
      color: on ? colors.accent : colors.textMed, fontFamily: fonts.body, fontSize: 13.5, fontWeight: 600, cursor: 'pointer',
      whiteSpace: 'nowrap', '&:focus-visible': { outline: `2px solid ${colors.accent}`, outlineOffset: 2 } }}>
    {icon}{children}
  </Box>
);

const Segmented = ({ value, options, onChange, label }) => (
  <Box role="radiogroup" aria-label={label} sx={{ display: 'flex', p: '3px', borderRadius: '12px', bgcolor: colors.surface2, border: `1px solid ${colors.border}` }}>
    {options.map(([k, text]) => (
      <Box key={k} component="button" type="button" role="radio" aria-checked={value === k} onClick={() => onChange(k)}
        sx={{ flex: 1, minHeight: 36, border: 0, borderRadius: '9px', cursor: 'pointer', fontFamily: fonts.body, fontSize: 13.5, fontWeight: 600,
          bgcolor: value === k ? colors.surface3 : 'transparent', color: value === k ? colors.textHi : colors.textLo,
          boxShadow: value === k ? `inset 0 0 0 1px ${colors.borderStrong}` : 'none' }}>
        {text}
      </Box>
    ))}
  </Box>
);

const Where = ({ p, brief }) => (
  <Box component="span" sx={{ color: colors.textLo, fontWeight: 400, whiteSpace: 'nowrap' }}>
    {p.overseas && <FlightRoundedIcon sx={{ fontSize: 13, mr: 0.3, verticalAlign: '-2px', transform: 'rotate(45deg)' }} aria-label="overseas" />}
    {short(p)}{brief ? '' : ` · ${p.age}`}
  </Box>
);

const StatLine = ({ p, scope }) => {
  const s = statLine(p, scope);
  if (!s) {
    return <Box sx={{ fontSize: 12.5, color: colors.textFaint }}>{p.last_played ? `Last T20 in our data: ${p.last_played}` : 'No T20s in our data yet'}</Box>;
  }
  return (
    <Box sx={{ fontSize: 12.5, color: colors.textMed, display: 'flex', gap: 0.75, alignItems: 'baseline', minWidth: 0 }}>
      {!scope && (
        <Box component="span" sx={{ ...mono, fontSize: 11, color: s.scope.startsWith('SMAT') ? colors.accent : colors.textLo, flex: 'none' }}>
          {s.scope.replace('T20s since 20', "Since '")}
        </Box>
      )}
      <Box component="span" sx={{ ...mono, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{s.text}</Box>
    </Box>
  );
};

// Name, where and age on the first line with the price (or Impact) on the right; the stat line runs under both.
const Row = ({ p, onOpen, lead, right, narrow = false, scope }) => (
  <Box component="button" type="button" onClick={() => onOpen(p.sr)}
    sx={{ width: '100%', display: 'grid', gridTemplateColumns: '34px minmax(0,1fr) auto', columnGap: 1, rowGap: 0.2, alignItems: 'baseline',
      textAlign: 'left', minHeight: 58, py: 1, px: 0.5, border: 0, borderBottom: `1px solid ${colors.border}`, bgcolor: 'transparent',
      color: 'inherit', cursor: 'pointer', '&:hover, &:focus-visible': { bgcolor: colors.surface2, outline: 'none' } }}>
    <Box sx={{ ...mono, fontSize: 12, color: colors.textFaint, textAlign: 'right' }}>{lead}</Box>
    <Box sx={{ fontSize: 15, fontWeight: 600, color: p.has_data ? colors.textHi : colors.textMed, overflow: 'hidden', textOverflow: 'ellipsis',
      whiteSpace: 'nowrap', minWidth: 0 }}>
      {p.name} <Where p={p} brief={narrow} />
    </Box>
    {right}
    <Box sx={{ gridColumn: narrow ? '2 / 3' : '2 / 4', gridRow: 2, minWidth: 0 }}>
      <StatLine p={p} scope={scope} />
      {p.trait === 'dot40' && <Box sx={{ ...mono, fontSize: 11, color: colors.accent, mt: 0.25 }}>● 40%+ dot balls</Box>}
    </Box>
  </Box>
);

const Price = ({ p }) => (
  <Box sx={{ ...mono, fontSize: 13.5, color: p.base_lakh >= 100 ? colors.textHi : colors.textLo, textAlign: 'right', pr: 0.5 }}>
    {money(p.base_lakh)}
  </Box>
);

const SetHeader = ({ s, shown }) => (
  <Box id={`set-${s.code}`} sx={{ position: 'sticky', top: { xs: 53, md: 0 }, zIndex: 2, bgcolor: colors.bg, pt: 1.5, pb: 0.75, scrollMarginTop: { xs: 60, md: 8 },
    borderBottom: `1px solid ${colors.borderStrong}`, display: 'flex', alignItems: 'baseline', gap: 1 }}>
    <Box sx={{ ...mono, fontSize: 11.5, color: colors.accent, letterSpacing: '0.06em' }}>{s.code}</Box>
    <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 16, color: colors.textHi, flex: 1, minWidth: 0 }}>{s.label}</Box>
    <Box sx={{ ...mono, fontSize: 11.5, color: colors.textLo }}>{shown === s.count ? s.count : `${shown} of ${s.count}`}</Box>
  </Box>
);

function FiltersSheet({ open, st, set, data, onClose }) {
  const states = useMemo(() => [...new Set(data.players.map((p) => p.state).filter(Boolean))].sort(), [data]);
  const toggle = (k, v) => set({ [k]: st[k].includes(v) ? st[k].filter((x) => x !== v) : [...st[k], v] });
  const Group = ({ title, children }) => (
    <Box sx={{ mb: 2 }}>
      <Box sx={{ ...mono, fontSize: 11.5, letterSpacing: '0.08em', textTransform: 'uppercase', color: colors.textLo, mb: 0.75 }}>{title}</Box>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>{children}</Box>
    </Box>
  );
  return (
    <DetailSheet open={open} onClose={onClose} title="Filters" subtitle={`${activeCount(st)} on`}
      footer={<Chip onClick={() => set({ ...EMPTY, view: st.view, scope: st.scope, q: st.q })}>Clear filters</Chip>}>
      <Group title="Base price">{BASES.map(([k, t]) => <Chip key={k} on={st.base.includes(k)} onClick={() => toggle('base', k)}>{t}</Chip>)}</Group>
      <Group title="Role">{ROLES.map(([k, t]) => <Chip key={k} on={st.role.includes(k)} onClick={() => toggle('role', k)}>{t}</Chip>)}</Group>
      <Group title="Indian or overseas">
        <Chip on={st.from === 'in'} onClick={() => set({ from: st.from === 'in' ? null : 'in' })}>Indian</Chip>
        <Chip on={st.from === 'os'} onClick={() => set({ from: st.from === 'os' ? null : 'os' })}>Overseas</Chip>
      </Group>
      <Group title="Capped or uncapped">
        <Chip on={st.cap === 'c'} onClick={() => set({ cap: st.cap === 'c' ? null : 'c' })}>Capped</Chip>
        <Chip on={st.cap === 'u'} onClick={() => set({ cap: st.cap === 'u' ? null : 'u' })}>Uncapped</Chip>
      </Group>
      <Group title="State side">{states.map((s) => <Chip key={s} on={st.state.includes(s)} onClick={() => toggle('state', s)}>{s}</Chip>)}</Group>
      <Group title="In an IPL 2026 squad">{IPL_SIDES.map((t) => <Chip key={t} on={st.ipl26.includes(t)} onClick={() => toggle('ipl26', t)}>{t}</Chip>)}</Group>
    </DetailSheet>
  );
}

function SetsSheet({ open, data, counts, onPick, onClose }) {
  return (
    <DetailSheet open={open} onClose={onClose} title="Jump to a set" subtitle="In the order they come up">
      <Box sx={{ display: 'grid', gap: 0.25 }}>
        {data.sets.map((s, i) => (
          <Box key={s.code} component="button" type="button" onClick={() => onPick(s.code)} disabled={!counts[s.code]}
            sx={{ display: 'grid', gridTemplateColumns: '28px 52px 1fr auto', alignItems: 'center', gap: 1, minHeight: 40, border: 0,
              bgcolor: 'transparent', color: counts[s.code] ? colors.textHi : colors.textGhost, textAlign: 'left', cursor: 'pointer',
              borderBottom: `1px solid ${colors.border}`, fontFamily: fonts.body, fontSize: 14 }}>
            <Box sx={{ ...mono, fontSize: 11.5, color: colors.textFaint }}>{i + 1}</Box>
            <Box sx={{ ...mono, fontSize: 12, color: colors.accent }}>{s.code}</Box>
            <Box>{s.label}</Box>
            <Box sx={{ ...mono, fontSize: 12, color: colors.textLo }}>{counts[s.code] || 0}</Box>
          </Box>
        ))}
      </Box>
    </DetailSheet>
  );
}

const ImpactBar = ({ share }) => (
  <Box sx={{ position: 'relative', height: 6, bgcolor: 'rgba(255,255,255,0.05)', borderRadius: '3px', mt: 0.6 }}>
    <Box sx={{ position: 'absolute', left: share >= 0 ? 0 : 'auto', right: share < 0 ? 0 : 'auto', top: 0, bottom: 0,
      width: `${Math.max(2, Math.abs(share) * 100)}%`, bgcolor: share >= 0 ? colors.accent : colors.textGhost, borderRadius: '3px' }} />
  </Box>
);

const AuctionPage = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { status, data } = usePageData();
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [setsOpen, setSetsOpen] = useState(false);
  const st = useMemo(() => parseUrl(location.search, data), [location.search, data]);
  const view = st.view || 'order';
  const scope = st.scope || 'recent';

  useEffect(() => { document.title = 'IPL 2027 auction list · Hindsight'; }, []);

  const set = useCallback((patch, push = false) => {
    navigate({ search: toUrl({ ...st, ...patch }), hash: '' }, { replace: !push });
  }, [navigate, st]);

  const visible = useMemo(() => (data ? applyFilters(data.players, st) : []), [data, st]);
  const counts = useMemo(() => visible.reduce((m, p) => ({ ...m, [p.set]: (m[p.set] || 0) + 1 }), {}), [visible]);
  const setOf = useMemo(() => Object.fromEntries((data?.sets || []).map((s) => [s.code, s])), [data]);
  const open = (sr) => set({ p: sr }, true);
  const close = () => (window.history.length > 1 && location.key !== 'default' ? navigate(-1) : set({ p: null }));

  if (status === 'loading') {
    return <Box sx={{ px: 2, pt: 4, color: colors.textLo, maxWidth: 640, mx: 'auto' }}>Loading the auction list…</Box>;
  }
  if (status === 'error') {
    return <Box sx={{ px: 2, pt: 4, color: colors.textLo, maxWidth: 640, mx: 'auto' }}>The auction list didn’t load. Try again in a minute.</Box>;
  }

  const n = activeCount(st);
  const filtered = n > 0 || st.q;
  const withData = data.players.filter((p) => p.has_data).length;
  const sheetPlayer = st.p ? data.players.find((p) => p.sr === st.p) : null;
  const rk = view === 'impact' ? ranked(data, scope, visible) : null;

  return (
    <Box sx={{ px: 2, pb: 6, maxWidth: 640, mx: 'auto', color: colors.textHi }}>
      <Box sx={{ pt: 3, pb: 1.5 }}>
        <Box sx={{ ...mono, fontSize: 12, letterSpacing: '0.1em', color: colors.accent }}>IPL 2027 AUCTION · 16 DECEMBER</Box>
        <Box component="h1" sx={{ m: 0, mt: 0.5, fontFamily: fonts.display, fontWeight: 700, fontSize: 30, lineHeight: 1.1 }}>
          {data.players.length} players, in the order they come up
        </Box>
        <Box sx={{ color: colors.textLo, fontSize: 14, mt: 0.75, lineHeight: 1.45, display: filtered || view !== 'order' ? 'none' : 'block' }}>
          {data.sets.length} sets, from the capped batters to the last uncapped all-rounder. Tap anyone for his numbers; they refresh every morning.
        </Box>
      </Box>

      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, px: 1.5, minHeight: 46, borderRadius: '12px', bgcolor: colors.input,
        border: `1px solid ${colors.borderStrong}`, '&:focus-within': { borderColor: colors.accent } }}>
        <SearchRoundedIcon sx={{ fontSize: 20, color: colors.textLo }} />
        <Box component="input" value={st.q} onChange={(e) => set({ q: e.target.value })} placeholder="Name, state or country"
          aria-label="Search the auction list"
          sx={{ flex: 1, minWidth: 0, border: 0, outline: 0, bgcolor: 'transparent', color: colors.textHi, fontFamily: fonts.body, fontSize: 16 }} />
        {st.q && (
          <Box component="button" type="button" aria-label="Clear search" onClick={() => set({ q: '' })}
            sx={{ border: 0, bgcolor: 'transparent', color: colors.textLo, display: 'flex', p: 0.5, cursor: 'pointer' }}>
            <CloseRoundedIcon sx={{ fontSize: 20 }} />
          </Box>
        )}
      </Box>

      <Box sx={{ display: 'flex', gap: 0.75, overflowX: 'auto', py: 1.25, mx: -2, px: 2, scrollbarWidth: 'none', '&::-webkit-scrollbar': { display: 'none' },
        maskImage: 'linear-gradient(to right, #000 85%, transparent)', WebkitMaskImage: 'linear-gradient(to right, #000 85%, transparent)' }}>
        <Chip on={n > 0} onClick={() => setFiltersOpen(true)} icon={<TuneRoundedIcon sx={{ fontSize: 17 }} />} label="Filters">
          {n > 0 ? `Filters · ${n}` : 'Filters'}
        </Chip>
        <Chip on={st.cap === 'u'} onClick={() => set({ cap: st.cap === 'u' ? null : 'u' })}>Uncapped</Chip>
        <Chip on={!!st.smat} onClick={() => set({ smat: st.smat ? null : '1' })}>Playing SMAT 2026</Chip>
        <Chip on={st.from === 'os'} onClick={() => set({ from: st.from === 'os' ? null : 'os' })}>Overseas</Chip>
        {ROLES.map(([k, t]) => (
          <Chip key={k} on={st.role.includes(k)} onClick={() => set({ role: st.role.includes(k) ? st.role.filter((x) => x !== k) : [...st.role, k] })}>{t}</Chip>
        ))}
      </Box>

      <Segmented label="View" value={view} onChange={(v) => set({ view: v === 'order' ? null : v })}
        options={[['order', 'Auction order'], ['impact', 'Ranked by Impact']]} />
      {view === 'impact' && (
        <Box sx={{ mt: 0.75 }}>
          <Segmented label="Scope" value={scope} onChange={(v) => set({ scope: v === 'recent' ? null : v })}
            options={[['recent', 'T20s since 2024'], ['smat', 'SMAT 2026']]} />
        </Box>
      )}

      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1, mt: 1.25, mb: 0.5, minHeight: 32 }}>
        <Box sx={{ fontSize: 13, color: colors.textLo, minWidth: 0 }}>
          {filtered
            ? <><Box component="span" sx={{ ...mono, color: colors.textHi }}>{visible.length}</Box> of {data.players.length} · {describe(st, (c) => setOf[c]?.label || c)}</>
            : <>{withData} of {data.players.length} have T20 numbers in our data</>}
        </Box>
        {view === 'order' && !st.set && visible.length > 0 && (
          <Box component="button" type="button" onClick={() => setSetsOpen(true)}
            sx={{ flex: 'none', minHeight: 32, px: 1.25, borderRadius: '8px', border: `1px solid ${colors.borderStrong}`, bgcolor: 'transparent',
              color: colors.textMed, fontFamily: fonts.body, fontSize: 13, cursor: 'pointer' }}>
            Jump to set
          </Box>
        )}
        {filtered && (
          <Box component="button" type="button" onClick={() => set({ ...EMPTY, view: st.view, scope: st.scope })}
            sx={{ flex: 'none', minHeight: 32, px: 1, border: 0, bgcolor: 'transparent', color: colors.accent, fontFamily: fonts.body, fontSize: 13, cursor: 'pointer' }}>
            Clear
          </Box>
        )}
      </Box>

      {visible.length === 0 && (
        <Box sx={{ mt: 3, p: 2.5, borderRadius: '14px', bgcolor: colors.surface1, border: `1px solid ${colors.border}`, textAlign: 'center' }}>
          <Box sx={{ fontWeight: 600, mb: 0.5 }}>No one in the list matches</Box>
          <Box sx={{ color: colors.textLo, fontSize: 13.5 }}>{describe(st, (c) => setOf[c]?.label || c)}</Box>
        </Box>
      )}

      {view === 'order' && data.sets.filter((s) => counts[s.code]).map((s) => (
        <Box key={s.code} component="section" aria-label={s.label}>
          <SetHeader s={s} shown={counts[s.code]} />
          {visible.filter((p) => p.set === s.code).map((p) => (
            <Row key={p.sr} p={p} onOpen={open} lead={p.sr} right={<Price p={p} />} />
          ))}
        </Box>
      ))}

      {view === 'impact' && (
        <Box>
          <Box sx={{ fontSize: 12.5, color: colors.textLo, lineHeight: 1.45, my: 1 }}>
            {scope === 'smat' ? 'Runs added or saved this SMAT season' : 'Runs added or saved per 100 balls since 2024'}, against an average player in
            the same spot: batters on batting, bowlers on bowling, all-rounders on both. {data.rules.rank_min_balls[scope]}+ balls. It describes
            what happened; it barely repeats year to year.
          </Box>
          {rk.rows.map(({ p, rank, value, share }) => (
            <Row key={p.sr} p={p} onOpen={open} lead={rank} narrow scope={scope}
              right={(
                <Box sx={{ width: 76, gridRow: 'span 2', alignSelf: 'start', pr: 0.5 }}>
                  <Box sx={{ ...mono, fontSize: 14, textAlign: 'right', color: value >= 0 ? colors.textHi : colors.textLo }}>
                    {value > 0 ? '+' : ''}{scope === 'smat' ? Math.round(value) : value.toFixed(1)}
                    <Box component="span" sx={{ fontSize: 11, color: colors.textFaint, ml: 0.4 }}>{scope === 'smat' ? 'runs' : '/100b'}</Box>
                  </Box>
                  <ImpactBar share={share} />
                  <Box sx={{ ...mono, fontSize: 11.5, color: colors.textLo, textAlign: 'right', mt: 0.4 }}>{money(p.base_lakh)}</Box>
                </Box>
              )} />
          ))}
          {rk.rest.length > 0 && (
            <Box sx={{ mt: 3 }}>
              <Box sx={{ ...mono, fontSize: 11.5, letterSpacing: '0.08em', textTransform: 'uppercase', color: colors.textLo, pb: 0.75,
                borderBottom: `1px solid ${colors.borderStrong}` }}>
                Not ranked · under {data.rules.rank_min_balls[scope]} balls · {rk.rest.length}
              </Box>
              {rk.rest.map((p) => <Row key={p.sr} p={p} onOpen={open} lead={p.sr} right={<Price p={p} />} />)}
            </Box>
          )}
        </Box>
      )}

      <Box sx={{ mt: 4, fontSize: 12, color: colors.textFaint, lineHeight: 1.5 }}>
        The official list of 3 December, in auction order. Numbers are men’s T20s in our data: SMAT 2026 so far, and T20s since 2024
        (since 2022 for anyone with none since). Rates need {data.rules.min_balls} balls; below that, counts only. Older SMAT seasons are
        incomplete in our data, and state T20 leagues aren’t in it. Updated {data.built_at.slice(0, 10)}.
      </Box>

      <FiltersSheet open={filtersOpen} st={st} set={set} data={data} onClose={() => setFiltersOpen(false)} />
      <SetsSheet open={setsOpen} data={data} counts={counts} onClose={() => setSetsOpen(false)}
        onPick={(code) => { setSetsOpen(false); setTimeout(() => document.getElementById(`set-${code}`)?.scrollIntoView({ block: 'start' }), 50); }} />
      {sheetPlayer && <PlayerSheet p={sheetPlayer} set={setOf[sheetPlayer.set]} onClose={close} />}
    </Box>
  );
};

export default AuctionPage;
