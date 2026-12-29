import React, { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { NAV_ITEMS, PRIMARY_NAV_PATHS } from '../../navItems';
import { useFormat } from '../../context/FormatContext';
import { loadLookFonts, readLook } from '../look/useLook';
import TilePicture from './tilePictures';
import '../look/look.css';

/** Every page that isn't in the bottom bar, as a picture and its name: one screen, nothing to scroll. */
const MenuTiles = ({ onPick, open = true }) => {
  const { pathname } = useLocation();
  const { isDefaultFormat } = useFormat();
  const [look, setLook] = useState(readLook);
  useEffect(() => { if (open) { loadLookFonts(); setLook(readLook()); } }, [open]);
  const items = NAV_ITEMS.filter((i) => !PRIMARY_NAV_PATHS.includes(i.path));
  return (
    <nav className="hs hs-tiles" data-look={look} aria-label="All pages">
      {items.map((i) => (
        <Link key={i.path} to={i.path} onClick={onPick} aria-current={pathname === i.path ? 'page' : undefined}>
          <TilePicture path={i.path} />
          <span>{i.tile || i.label}{i.t20Only && !isDefaultFormat ? <small>Men’s T20</small> : null}</span>
        </Link>
      ))}
    </nav>
  );
};

export default MenuTiles;
