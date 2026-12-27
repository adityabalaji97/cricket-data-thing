import React from 'react';
import { Box } from '@mui/material';
import { colors, fonts } from '../../theme/hindsightDark';

// Where catches were taken, one dot a spot, on the feed's 0-363 grid: a fixed view of the ground, its middle at 181,181,
// the boundary about 181 out, the batter at 180,164 facing down the page (services/fielding.py). Shared by the Fielding
// page, a profile's fielding card and the query builder's "Where caught".
export const BANDS = [['behind', 'Behind the bat', '#ffffff'], ['infield', 'Infield', '#5b9bf0'], ['deep', 'In the deep', colors.accent]];
const BAT = [180, 164]; const KEEPER = 75; const DEEP = 110;

/** Which band a spot is in: the same rule as the API's. */
export const bandOf = (x, y) => {
  const r = Math.hypot(x - BAT[0], y - BAT[1]);
  if (y <= BAT[1] && r <= KEEPER) return 'behind';
  return r < DEEP ? 'infield' : 'deep';
};

/** Each band's share of the catches with a spot, in whole percents. */
export const bandShares = (points) => {
  const total = points.reduce((a, p) => a + p.n, 0);
  return Object.fromEntries(BANDS.map(([k]) => [k, total ? Math.round((100 * points.filter((p) => bandOf(p.x, p.y) === k).reduce((a, p) => a + p.n, 0)) / total) : 0]));
};

const CatchMap = ({ points, shares }) => {
  const s = shares || bandShares(points);
  // Hundreds of dots print over one another: fade them so the crowded spots stand out.
  const faint = points.length > 400 ? 0.28 : points.length > 150 ? 0.55 : 0.85;
  return (
    <>
      <Box component="svg" viewBox="-8 -8 379 379" role="img" sx={{ width: '100%', maxWidth: 420, alignSelf: 'center' }}
        aria-label={BANDS.map(([k, l]) => `${l} ${s[k]}%`).join(', ')}>
        <circle cx="181" cy="181" r="185" fill="#12301c" stroke="rgba(255,255,255,0.22)" />
        <circle cx={BAT[0]} cy={BAT[1] + 17} r="84" fill="none" stroke="rgba(255,255,255,0.18)" strokeDasharray="4 5" />
        <rect x="176" y="160" width="9" height="42" rx="2" fill="#c9b27c" />
        {points.map((p) => {
          const dx = p.x - 181; const dy = p.y - 181; const d = Math.hypot(dx, dy); const k = d > 183 ? 183 / d : 1;
          return <circle key={`${p.x}-${p.y}`} cx={181 + dx * k} cy={181 + dy * k} r={4 + Math.min(3, (p.n - 1) * 0.8)}
            fill={BANDS.find(([b]) => b === bandOf(p.x, p.y))[2]} fillOpacity={faint} stroke={colors.bg} strokeWidth={points.length > 400 ? 0 : 1} />;
        })}
      </Box>
      <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 1 }}>
        {BANDS.map(([k, label, c]) => (
          <Box key={k} sx={{ minWidth: 0 }}>
            <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 22, lineHeight: 1.1 }}>{s[k]}%</Box>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.6, fontSize: 12, color: colors.textMed, whiteSpace: 'nowrap' }}>
              <Box component="i" sx={{ width: 9, height: 9, borderRadius: '50%', bgcolor: c, flexShrink: 0 }} />{label}
            </Box>
          </Box>
        ))}
      </Box>
    </>
  );
};

export default CatchMap;
