import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Box, MenuItem, Select } from '@mui/material';
import { useLocation, useNavigate } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { Eyebrow, PageFooter, PageSkeleton, usePageData } from '../pageKit/pageKit';
import ProfileCard from '../playerProfile/cards/ProfileCard';
import PlayerLink from '../common/PlayerLink';
import { BANDS } from '../fielding/CatchMap';
import FielderCard from '../fielding/FielderCard';

// Fielding (27 Dec 2026): who takes the most catches in a format, where each fielder takes them, and how that differs by
// format. The format, the league and the open fielder are kept in the address bar.
const FORMAT_NAMES = { TEST: 'Tests', ODI: 'ODIs', T20: 'T20s' };
const LEAGUE_NAMES = { T20I: 'T20Is' };

const Tabs = ({ items, value, onChange, label }) => (
  <Box role="tablist" aria-label={label} sx={{ display: 'inline-flex', border: `1px solid ${colors.borderStrong}`, borderRadius: '999px', p: '2px' }}>
    {items.map(([k, l]) => (
      <Box key={k} component="button" type="button" role="tab" aria-selected={k === value} onClick={() => onChange(k)}
        sx={{ all: 'unset', cursor: 'pointer', fontFamily: fonts.display, fontWeight: 600, fontSize: 13, px: 1.5, minHeight: 32, display: 'inline-flex', alignItems: 'center',
          borderRadius: '999px', bgcolor: k === value ? colors.accent : 'transparent', color: k === value ? colors.bg : colors.textLo,
          '&:focus-visible': { outline: `2px solid ${colors.accent}`, outlineOffset: 2 } }}>{l}</Box>
    ))}
  </Box>
);

const Board = ({ rows, keepers, open, onOpen }) => {
  const max = rows[0]?.catches || 1;
  return (
    <Box component="ol" sx={{ listStyle: 'none', m: 0, p: 0 }}>
      {rows.map((r, i) => (
        <Box component="li" key={r.player} sx={{ borderBottom: `1px solid ${colors.border}` }}>
          <Box component="button" type="button" aria-pressed={r.player === open} onClick={() => onOpen(r.player)}
            sx={{ all: 'unset', boxSizing: 'border-box', cursor: 'pointer', width: '100%', minHeight: 44, py: 0.75, display: 'grid', columnGap: 1, alignItems: 'center',
              gridTemplateColumns: '22px minmax(0, 1fr) 40px', '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>
            <Box component="span" sx={{ fontFamily: fonts.mono, fontSize: 12, color: colors.textLo }}>{i + 1}</Box>
            <Box component="span" sx={{ minWidth: 0 }}>
              <Box component="span" sx={{ display: 'flex', justifyContent: 'space-between', gap: 1, whiteSpace: 'nowrap' }}>
                <Box component="span" sx={{ fontWeight: 600, fontSize: 14.5, color: r.player === open ? colors.accent : colors.textHi, overflow: 'hidden', textOverflow: 'ellipsis' }}>{r.player}</Box>
                <Box component="span" sx={{ fontSize: 12, color: colors.textLo }}>{`${r.per_match.toFixed(2)} a match${keepers ? ` · ${r.stumpings} st` : ''}`}</Box>
              </Box>
              <Box component="span" sx={{ display: 'block', height: 4, mt: 0.5, borderRadius: 2, bgcolor: r.player === open ? colors.accent : '#5b6b85', width: `${(100 * r.catches) / max}%` }} />
            </Box>
            <Box component="span" sx={{ fontFamily: fonts.mono, fontSize: 15, textAlign: 'right' }}>{r.catches}</Box>
          </Box>
        </Box>
      ))}
    </Box>
  );
};

const FormatBars = ({ formats }) => (
  <ProfileCard id="by-format" title="Where catches are taken" note="Catches with a recorded spot, all matches we hold">
    {formats.map((f) => (
      <Box key={f.format}>
        <Eyebrow right={<Box component="span" sx={{ fontSize: 12, color: colors.textLo }}>{`${f.catches.toLocaleString('en-US')} catches`}</Box>}>{FORMAT_NAMES[f.format]}</Eyebrow>
        <Box sx={{ display: 'flex', height: 26, borderRadius: '6px', overflow: 'hidden', mt: 0.5 }} role="img"
          aria-label={BANDS.map(([k, l]) => `${l} ${f[k]}%`).join(', ')}>
          {BANDS.map(([k, , c]) => (
            <Box key={k} sx={{ width: `${f[k]}%`, bgcolor: c, color: colors.bg, fontFamily: fonts.mono, fontSize: 12, fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>{f[k]}%</Box>
          ))}
        </Box>
      </Box>
    ))}
    <Box sx={{ display: 'flex', gap: 1.5, fontSize: 12, color: colors.textMed, whiteSpace: 'nowrap' }}>
      {BANDS.map(([k, l, c]) => (
        <Box key={k} component="span" sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.6 }}>
          <Box component="i" sx={{ width: 9, height: 9, borderRadius: '50%', bgcolor: c }} />{l}
        </Box>
      ))}
    </Box>
  </ProfileCard>
);

const FieldingPage = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const params = useMemo(() => new URLSearchParams(location.search), [location.search]);
  const fmt = ['ODI', 'TEST'].includes(params.get('format')) ? params.get('format') : 'T20';
  const league = fmt === 'T20' ? params.get('league') || '' : '';
  const chosen = params.get('player');
  const [side, setSide] = useState('fielders');
  const card = useRef(null);
  useEffect(() => { document.title = 'Fielding · Hindsight'; }, []);
  const board = usePageData('/fielding', new URLSearchParams({ format: fmt, ...(league ? { league } : {}) }).toString());
  const where = usePageData('/fielding/where', '');
  const set = (patch) => {
    const q = new URLSearchParams(location.search);
    Object.entries(patch).forEach(([k, v]) => (v ? q.set(k, v) : q.delete(k)));
    navigate({ search: q.toString() ? `?${q}` : '' }, { replace: true });
  };
  const rows = board.data?.[side] || [];
  const open = chosen || rows[0]?.player;
  const pick = (name) => { set({ player: name }); card.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' }); };
  return (
    <Box sx={{ maxWidth: 640, mx: 'auto', px: 2, pt: 2.5, pb: 3, display: 'flex', flexDirection: 'column', gap: 1.5, color: colors.textHi }}>
      <Box>
        <Box component="h1" sx={{ m: 0, fontFamily: fonts.display, fontWeight: 700, fontSize: 27, lineHeight: 1.05 }}>Fielding</Box>
        <Box sx={{ color: colors.textLo, fontSize: 13.5, mt: 0.5 }}>Who takes the catches, and where.</Box>
      </Box>
      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', flexWrap: 'wrap' }}>
        <Tabs label="Format" items={[['T20', 'T20'], ['ODI', 'ODI'], ['TEST', 'Test']]} value={fmt}
          onChange={(k) => set({ format: k === 'T20' ? null : k, league: null, player: null })} />
        <Tabs label="Fielders or keepers" items={[['fielders', 'Fielders'], ['keepers', 'Keepers']]} value={side} onChange={(k) => { setSide(k); set({ player: null }); }} />
        {fmt === 'T20' && <Select size="small" value={league} displayEmpty onChange={(e) => set({ league: e.target.value, player: null })} inputProps={{ 'aria-label': 'Competition' }}
          sx={{ fontSize: 13.5, borderRadius: '999px', height: 36 }}>
          <MenuItem value="">All T20s</MenuItem>
          {[...new Set([...(board.data?.leagues || []), ...(league ? [league] : [])])].map((l) => <MenuItem key={l} value={l}>{LEAGUE_NAMES[l] || l}</MenuItem>)}
        </Select>}
      </Box>
      <Box ref={card} sx={{ scrollMarginTop: '72px', display: 'flex', flexDirection: 'column', gap: 1 }}>
        {open && (
          <>
            <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 21 }}><PlayerLink name={open} /></Box>
            <FielderCard key={`${open}-${fmt}`} player={open} fmt={fmt} onEmpty={<Box sx={{ color: colors.textLo, fontSize: 14 }}>No fielding numbers for {open} in {FORMAT_NAMES[fmt]}.</Box>} />
          </>
        )}
      </Box>
      {board.status === 'ready' && rows.length > 0 && (
        <ProfileCard id="most-catches" title="Most catches" note={`${FORMAT_NAMES[fmt]} since ${board.data.since}; ${board.data.coverage}% of our matches name the fielders`}>
          <Board rows={rows} keepers={side === 'keepers'} open={open} onOpen={pick} />
        </ProfileCard>
      )}
      {(board.status === 'loading' || board.status === 'building') && <PageSkeleton />}
      {board.status === 'error' && <Box role="alert" sx={{ color: colors.textMed, fontSize: 14 }}>Fielding couldn’t load. Try again in a moment.</Box>}
      {where.data?.formats?.length > 0 && <FormatBars formats={where.data.formats} />}
      <PageFooter queryLink={`/query?${new URLSearchParams([['fmt', { T20: 'mens-t20', ODI: 'mens-odi', TEST: 'mens-test' }[fmt]], ...(open ? [['dimension_filters', `fielder:in:${open}`]] : []), ['dismissal', 'caught'], ['group_by', 'wagon_x'], ['group_by', 'wagon_y']])}`} primer={false} />
    </Box>
  );
};

export default FieldingPage;
