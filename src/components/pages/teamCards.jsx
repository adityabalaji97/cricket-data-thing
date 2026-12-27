import React from 'react';
import { Box } from '@mui/material';
import { colors, fonts } from '../../theme/hindsightDark';
import ProfileCard from '../playerProfile/cards/ProfileCard';
import { ordinal } from '../pageKit/pageKit';

// What the team page's cards share across formats (TeamPage.jsx, TestTeamCards.jsx).

export const RatingCard = ({ team, rating }) => {
  const pts = rating.series;
  const W = 340; const H = 160; const L = 36; const R = 12; const T = 16; const B = 136;
  const lo = Math.min(...pts.map((p) => p.elo)) - 20; const hi = Math.max(...pts.map((p) => p.elo)) + 20;
  const sx = (i) => L + (i / Math.max(1, pts.length - 1)) * (W - L - R);
  const sy = (v) => B - ((v - lo) / (hi - lo)) * (B - T);
  const ticks = [0, 1, 2, 3].map((k) => Math.round((lo + ((hi - lo) * k) / 3) / 10) * 10);
  const years = [];
  pts.forEach((p, i) => { const y = p.date.slice(0, 4); if (!years.find((x) => x.y === y)) years.push({ y, i }); });
  const end = pts[pts.length - 1];
  const path = pts.map((p, i) => `${i ? 'L' : 'M'}${sx(i).toFixed(1)},${sy(p.elo).toFixed(1)}`).join(' ');
  return (
    <ProfileCard id="rating" title="Rating" player={team} note={`Elo after each match · ${ordinal(rating.rank)} of ${rating.of} now`}>
      <Box component="svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Rating, ${pts[0].elo} to ${end.elo}`} sx={{ width: '100%', display: 'block' }}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={sy(v)} y2={sy(v)} stroke={colors.border} />
            <text x={L - 5} y={sy(v) + 3} textAnchor="end" style={{ fontFamily: fonts.mono, fontSize: 11, fill: colors.textLo }}>{v}</text>
          </g>
        ))}
        {years.map(({ y, i }) => (
          <text key={y} x={sx(i)} y={H - 6} style={{ fontFamily: fonts.mono, fontSize: 11, fill: colors.textLo }}>{y}</text>
        ))}
        <path d={path} fill="none" stroke={colors.accent} strokeWidth="2" />
        <circle cx={sx(pts.length - 1)} cy={sy(end.elo)} r="4" fill={colors.accent} />
        <text x={sx(pts.length - 1) - 7} y={sy(end.elo) - 8} textAnchor="end"
          style={{ fontFamily: fonts.mono, fontSize: 12, fontWeight: 600, fill: colors.textHi, paintOrder: 'stroke', stroke: colors.surface1, strokeWidth: 3 }}>{end.elo}</text>
      </Box>
    </ProfileCard>
  );
};

// Each measure's place among the sides, worst to best. rows: [{key, label, value, rank, of}]
export const RankRows = ({ rows }) => (
  <>
    <Box sx={{ display: 'flex', justifyContent: 'space-between', fontFamily: fonts.mono, fontSize: 11, color: colors.textLo }}>
      <span>← worst</span><span>best →</span>
    </Box>
    {rows.map((r) => {
      const left = r.of > 1 ? (100 * (r.of - r.rank)) / (r.of - 1) : 50;
      const top = r.rank <= Math.max(1, Math.round(r.of / 4));
      return (
        <Box key={r.key} sx={{ mt: 0.75 }}>
          <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) auto 72px', columnGap: 1.25, alignItems: 'baseline', whiteSpace: 'nowrap' }}>
            <Box component="span" sx={{ fontSize: 13.5, overflow: 'hidden', textOverflow: 'ellipsis' }}>{r.label}</Box>
            <Box component="span" sx={{ fontFamily: fonts.mono, fontWeight: 600, fontSize: 14 }}>{r.value}</Box>
            <Box component="span" sx={{ fontFamily: fonts.mono, fontSize: 11.5, textAlign: 'right', color: top ? colors.accent : colors.textLo }}>{`${ordinal(r.rank)} of ${r.of}`}</Box>
          </Box>
          <Box sx={{ position: 'relative', height: 10, mt: 0.5, borderBottom: `1px solid ${colors.borderStrong}` }}>
            <Box sx={{ position: 'absolute', left: '50%', top: 0, height: 10, width: '1.5px', bgcolor: colors.textLo }} />
            <Box sx={{ position: 'absolute', top: 2, left: `${left}%`, width: 10, height: 10, ml: '-5px', borderRadius: '50%', bgcolor: top ? colors.accent : colors.textMed }} />
          </Box>
        </Box>
      );
    })}
  </>
);
