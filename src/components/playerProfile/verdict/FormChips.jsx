import React from 'react';
import { Box, Tooltip } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import { colors, fonts } from '../../../theme/hindsightDark';
import { getTeamAbbr } from '../../../utils/teamAbbreviations';

const BAND = 2; // points of win chance either side of zero that count as level

/** Win chance a player added in a match, bat and ball together, in points out of 100; null where there is no win model. */
export const winChance = (g) => {
  const parts = [g.bowl?.wpa, g.bat?.wpa].filter((v) => v !== null && v !== undefined);
  return parts.length ? 100 * parts.reduce((a, v) => a + v, 0) : null;
};

export const tone = (points) => {
  if (points === null) return 'none';
  if (points > BAND) return 'up';
  if (points < -BAND) return 'down';
  return 'flat';
};

const STYLE = {
  up: { bg: 'rgba(182,242,74,0.13)', border: 'rgba(182,242,74,0.45)', glyph: '▲', glyphColour: colors.accent },
  down: { bg: 'rgba(229,72,77,0.16)', border: 'rgba(229,72,77,0.5)', glyph: '▼', glyphColour: '#f87171' },
  flat: { bg: colors.surface1, border: colors.borderStrong, glyph: '●', glyphColour: colors.textFaint },
  none: { bg: 'transparent', border: colors.borderStrong, glyph: ' ', glyphColour: colors.textFaint },
};

const short = (team) => {
  const a = getTeamAbbr(team);
  return a && a !== team ? a : (team || '?').replace(/\s*\(.*\)$/, '').slice(0, 4).toUpperCase();
};

// The last 8 games, coloured by win chance added (bat and ball together), which counts both runs and wickets: a 0/16 in
// four overs can be a good spell, and so is a 2/7. Games with no win model (The Hundred, ODIs) stay neutral with a dashed edge. Each chip opens the match's
// scorecard.
const FormChips = ({ games }) => {
  if (!games || !games.length) return null;
  // "105* (112)" is wider than a chip on a phone: if any score is that long, every chip has its balls on a line below.
  const long = games.some((g) => g.bat && `${g.bat.runs}${g.bat.wickets ? '' : '*'} (${g.bat.balls})`.length > 7);
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: `repeat(${games.length}, minmax(0, 1fr))`, gap: '4px' }}>
      {games.map((g) => {
        const points = winChance(g);
        const t = tone(points);
        const st = STYLE[t];
        const parts = [];
        if (g.bowl) parts.push(`Bowling ${g.bowl.wickets}/${g.bowl.runs} (${g.bowl.balls} balls)`);
        if (g.bat) parts.push(`Batting ${g.bat.runs}${g.bat.wickets ? '' : '*'} off ${g.bat.balls}`);
        const par = points === null
          ? 'No win model for this match'
          : `${points > 0.5 ? '+' : ''}${Math.round(points) || 0} points of win chance`;
        return (
          <Tooltip key={g.match_id} placement="top"
            title={`v ${g.opponent} · ${g.date} · ${g.competition}. ${parts.join('; ')}. ${par}. Tap for the scorecard.`}>
            <Box component={RouterLink} to={`/scorecard/${g.match_id}`}
              aria-label={`v ${g.opponent}, ${g.date}: scorecard`}
              sx={{
                borderRadius: '8px', py: '3px', display: 'flex', flexDirection: 'column', alignItems: 'center', minWidth: 0,
                bgcolor: st.bg, border: `1px ${t === 'none' ? 'dashed' : 'solid'} ${st.border}`,
                color: colors.textHi, textDecoration: 'none',
                '&:hover, &:focus-visible': { borderColor: colors.accent, outline: 'none' },
              }}>
              <Box component="span" sx={{ fontSize: 11, lineHeight: 1, height: 11, color: st.glyphColour }}>{st.glyph}</Box>
              {g.bowl && (
                <Box component="span" sx={{ fontFamily: fonts.display, fontWeight: 600, fontSize: 12.5, lineHeight: 1.15, whiteSpace: 'nowrap' }}>
                  {g.bowl.wickets}/{g.bowl.runs}
                </Box>
              )}
              {g.bat && (
                <Box component="span" sx={{ fontFamily: fonts.display, fontWeight: g.bowl ? 500 : 600, fontSize: g.bowl ? 11 : 12.5, lineHeight: 1.15, color: g.bowl ? colors.textMed : colors.textHi, whiteSpace: 'nowrap' }}>
                  {g.bat.runs}{g.bat.wickets ? '' : '*'}
                  <Box component="span" sx={{ color: colors.textLo, fontWeight: 500, ...(long ? { display: 'block', textAlign: 'center', fontSize: 11 } : {}) }}>{long ? '' : ' '}({g.bat.balls})</Box>
                </Box>
              )}
              <Box component="span" sx={{ fontFamily: fonts.mono, fontSize: 11, color: colors.textLo, mt: '1px' }}>{short(g.opponent)}</Box>
            </Box>
          </Tooltip>
        );
      })}
    </Box>
  );
};

export default FormChips;
