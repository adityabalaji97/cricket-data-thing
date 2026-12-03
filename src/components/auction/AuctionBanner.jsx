import React from 'react';
import { Box } from '@mui/material';
import { Link } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';

// The way in to /auction (AUCTION_PAGE_PLAN.md A5): a one-line card on Landing and the IPL team pages until the morning after the
// auction (17 Dec 2026, IST). No menu item.
const UNTIL = Date.parse('2026-12-17T00:00:00+05:30');

export const auctionBannerLive = (now = Date.now()) => now < UNTIL;

const AuctionBanner = ({ sx }) => {
  if (!auctionBannerLive()) return null;
  return (
    <Box component={Link} to="/auction"
      sx={{ display: 'flex', alignItems: 'center', gap: 1.25, minHeight: 52, px: 1.75, borderRadius: '14px', textDecoration: 'none',
        bgcolor: colors.surface1, border: `1px solid ${colors.border}`, color: colors.textHi,
        '&:hover, &:focus-visible': { borderColor: colors.accent, outline: 'none' }, ...sx }}>
      <Box sx={{ fontFamily: fonts.mono, fontSize: 11.5, letterSpacing: '0.08em', color: colors.accent, flex: 'none' }}>AUCTION LIST</Box>
      <Box sx={{ fontSize: 14, color: colors.textMed, flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
        All 282 players, set by set
      </Box>
      <Box sx={{ color: colors.textLo, fontSize: 18 }}>›</Box>
    </Box>
  );
};

export default AuctionBanner;
