import React from 'react';
import { render, screen } from '@testing-library/react';
import { NAV_ITEMS, PRIMARY_NAV_PATHS } from '../../../navItems';
import MenuTiles from '../MenuTiles';
import { hasPicture } from '../tilePictures';

jest.mock('react-router-dom', () => ({
  Link: ({ to, children, ...rest }) => <a href={to} {...rest}>{children}</a>, useLocation: () => ({ pathname: '/team' }),
}), { virtual: true });
jest.mock('../../../context/FormatContext', () => ({ useFormat: () => ({ isDefaultFormat: true }) }));

test('every page outside the bottom bar is a tile with a picture of its own', () => {
  const paths = NAV_ITEMS.map((i) => i.path).filter((p) => !PRIMARY_NAV_PATHS.includes(p));
  expect(paths.filter((p) => !hasPicture(p))).toEqual([]);
  render(<MenuTiles />);
  expect(screen.getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(paths);
  expect(screen.getByRole('link', { name: 'Teams' }).getAttribute('aria-current')).toBe('page');
});
