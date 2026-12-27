import React from 'react';
import { Box } from '@mui/material';
import { colors, fonts } from '../../theme/hindsightDark';
import { usePageData } from '../pageKit/pageKit';
import ProfileCard from '../playerProfile/cards/ProfileCard';
import CatchMap from './CatchMap';

const MIN_CATCHES = 5;
const Tile = ({ label, value }) => (
  <Box sx={{ minWidth: 0 }}>
    <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 20, lineHeight: 1.1 }}>{value}</Box>
    <Box sx={{ fontSize: 12, color: colors.textLo, whiteSpace: 'nowrap' }}>{label}</Box>
  </Box>
);

/** One player in the field, in one format: catches, run-outs, and where the catches were taken. Nothing for a player with few
 * catches, or none we hold. */
const NAMES = { T20: 'T20s', ODI: 'ODIs', TEST: 'Tests' };
const FielderCard = ({ player, fmt = 'T20', onEmpty = null }) => {
  const q = React.useMemo(() => new URLSearchParams({ name: player, format: fmt }).toString(), [player, fmt]);
  const { status, data } = usePageData('/fielding/player', q);
  if (status === 'loading' || status === 'building') return null;
  if (status !== 'ready' || data.catches < MIN_CATCHES) return onEmpty;
  const tiles = [['Catches', data.catches], ['A match', data.per_match.toFixed(2)], ...(data.keeper ? [['Stumpings', data.stumpings]] : []), ['Run-outs', data.run_outs]];
  return (
    <ProfileCard id="fielding" title="In the field" player={player}
      note={`${data.matches} ${NAMES[fmt]} since ${data.since}${data.map ? ` · ${data.map.plotted} catches with a spot` : ''}`}>
      <Box sx={{ display: 'grid', gridTemplateColumns: `repeat(${tiles.length}, minmax(0, 1fr))`, gap: 1 }}>
        {tiles.map(([l, v]) => <Tile key={l} label={l} value={v} />)}
      </Box>
      {data.map && <CatchMap points={data.map.points} shares={data.map.bands} />}
    </ProfileCard>
  );
};

export default FielderCard;
