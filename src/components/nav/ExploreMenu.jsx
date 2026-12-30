/** The desktop site menu: an "Explore" button and a right-hand drawer with the four main pages and a picture of every other one. */
import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Box, Button, IconButton } from '@mui/material';
import MenuIcon from '@mui/icons-material/Menu';
import CloseIcon from '@mui/icons-material/Close';
import { NAV_ITEMS, PRIMARY_NAV_PATHS } from '../../navItems';
import MenuTiles from './MenuTiles';
import { readLook } from '../look/useLook';
import { colors, fonts } from '../../theme/hindsightDark';

export const ExploreButton = ({ onClick, compact = false }) => (
  <Button
    type="button"
    onClick={onClick}
    startIcon={<MenuIcon />}
    aria-label="Open the site menu"
    sx={{
      minWidth: compact ? 42 : 116,
      width: compact ? 42 : 'auto',
      height: 42,
      px: compact ? 0 : 1.5,
      borderRadius: 2,
      color: colors.bg,
      bgcolor: colors.accent,
      fontFamily: fonts.mono,
      fontWeight: 700,
      fontSize: 11,
      flexShrink: 0,
      '& .MuiButton-startIcon': { mr: compact ? 0 : 0.9 },
      '&:hover': { bgcolor: colors.accentHover },
    }}
  >
    {compact ? '' : 'Explore'}
  </Button>
);

const ExploreMenu = ({ open, onClose }) => {
  const { pathname } = useLocation();

  return (
    <>
      <Box
        onClick={onClose}
        sx={{
          position: 'fixed',
          inset: 0,
          zIndex: 1300,
          bgcolor: 'rgba(0,0,0,0.45)',
          opacity: open ? 1 : 0,
          pointerEvents: open ? 'auto' : 'none',
          transition: 'opacity 0.28s cubic-bezier(0.22,1,0.36,1)',
        }}
      />
      <Box
        className="hs"
        data-look={readLook()}
        role="dialog"
        aria-label="Site menu"
        aria-hidden={!open}
        sx={{
          position: 'fixed',
          top: 0,
          right: 0,
          bottom: 0,
          width: { xs: '86%', sm: 380 },
          zIndex: 1301,
          borderLeft: '1px solid var(--line)',
          p: 1,
          overflowY: 'auto',
          transform: open ? 'translateX(0)' : 'translateX(102%)',
          visibility: open ? 'visible' : 'hidden',
          pointerEvents: open ? 'auto' : 'none',
          transition: open
            ? 'transform 0.28s cubic-bezier(0.22,1,0.36,1)'
            : 'transform 0.28s cubic-bezier(0.22,1,0.36,1), visibility 0s linear 0.28s',
          boxShadow: '0 0 60px rgba(0,0,0,0.5)',
        }}
      >
        <Box sx={{ display: 'flex', justifyContent: 'flex-end' }}>
          <IconButton aria-label="Close the site menu" onClick={onClose} sx={{ color: 'var(--ink)', width: 44, height: 44 }}>
            <CloseIcon />
          </IconButton>
        </Box>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, px: 1.5, pb: 1 }}>
          {PRIMARY_NAV_PATHS.map((path) => NAV_ITEMS.find((item) => item.path === path)).map((item) => (
            <Box key={item.path} component={Link} to={item.path} onClick={onClose} aria-current={pathname === item.path ? 'page' : undefined}
              sx={{ minHeight: 44, display: 'inline-flex', alignItems: 'center', px: 1, fontWeight: 600, fontSize: 16, textDecoration: 'none', color: 'var(--ink)',
                boxShadow: pathname === item.path ? 'inset 0 -2px var(--accent)' : 'none', '&:hover': { boxShadow: 'inset 0 -2px var(--ring)' } }}>
              {item.short || item.label}
            </Box>
          ))}
        </Box>
        <MenuTiles open={open} onPick={onClose} />
      </Box>
    </>
  );
};

export default ExploreMenu;
