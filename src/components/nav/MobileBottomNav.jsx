import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  BottomNavigation,
  BottomNavigationAction,
  Box,
  Paper,
  SwipeableDrawer,
} from '@mui/material';
import HomeRoundedIcon from '@mui/icons-material/HomeRounded';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import StadiumRoundedIcon from '@mui/icons-material/StadiumRounded';
import BoltRoundedIcon from '@mui/icons-material/BoltRounded';
import MenuRoundedIcon from '@mui/icons-material/MenuRounded';
import { NAV_ITEMS, PRIMARY_NAV_PATHS } from '../../navItems';
import MenuTiles from './MenuTiles';
import { lookColour, readLook } from '../look/useLook';
import { colors } from '../../theme/hindsightDark';
import { MOBILE_NAV_HEIGHT } from './navMetrics';

/** Height of the bar itself; the safe-area inset is added on top of this. */
export { MOBILE_NAV_HEIGHT };

/** Spacer for page content so the fixed bar never covers the last row of a page. */
export const MobileNavSpacer = () => (
  <Box sx={{ height: `calc(${MOBILE_NAV_HEIGHT + 12}px + env(safe-area-inset-bottom, 0px))` }} />
);

const PRIMARY_ICONS = {
  '/': <HomeRoundedIcon />,
  '/search': <SearchRoundedIcon />,
  '/venue': <StadiumRoundedIcon />,
  '/query': <BoltRoundedIcon />,
};

const MORE_VALUE = '__more__';

/**
 * Phone navigation: a fixed bottom bar for the four most-used pages plus a "More" sheet with a picture of every other one.
 */
const MobileBottomNav = () => {
  const location = useLocation();
  const [moreOpen, setMoreOpen] = useState(false);

  const primaryItems = PRIMARY_NAV_PATHS
    .map((path) => NAV_ITEMS.find((item) => item.path === path))
    .filter(Boolean);

  const path = location.pathname;
  const activeValue = PRIMARY_NAV_PATHS.includes(path) ? path : MORE_VALUE;

  return (
    <>
      <Paper
        component="nav"
        aria-label="Main navigation"
        square
        sx={{
          position: 'fixed',
          left: 0,
          right: 0,
          bottom: 0,
          zIndex: (theme) => theme.zIndex.appBar,
          borderTop: `1px solid ${colors.borderStrong}`,
          pb: 'env(safe-area-inset-bottom, 0px)',
          bgcolor: colors.surface1,
        }}
      >
        <BottomNavigation value={activeValue} showLabels>
          {primaryItems.map((item) => (
            <BottomNavigationAction
              key={item.path}
              value={item.path}
              label={item.short || item.label}
              icon={PRIMARY_ICONS[item.path]}
              component={Link}
              to={item.path}
              onClick={() => setMoreOpen(false)}
            />
          ))}
          <BottomNavigationAction
            value={MORE_VALUE}
            label="More"
            icon={<MenuRoundedIcon />}
            onClick={() => setMoreOpen(true)}
          />
        </BottomNavigation>
      </Paper>

      <SwipeableDrawer
        anchor="bottom"
        open={moreOpen}
        onOpen={() => setMoreOpen(true)}
        onClose={() => setMoreOpen(false)}
        disableSwipeToOpen
        PaperProps={{
          sx: {
            borderTopLeftRadius: 20,
            borderTopRightRadius: 20,
            border: `1px solid ${colors.borderStrong}`,
            maxHeight: '88vh',
            bgcolor: lookColour(readLook()),
            backgroundImage: 'none',
            pb: `calc(${MOBILE_NAV_HEIGHT}px + env(safe-area-inset-bottom, 0px))`,
          },
        }}
      >
        <Box sx={{ display: 'flex', justifyContent: 'center', pt: 1, pb: 0.5 }}>
          <Box sx={{ width: 36, height: 4, borderRadius: 2, bgcolor: colors.borderStrong }} />
        </Box>
        <MenuTiles open={moreOpen} onPick={() => setMoreOpen(false)} />
      </SwipeableDrawer>
    </>
  );
};

export default MobileBottomNav;
