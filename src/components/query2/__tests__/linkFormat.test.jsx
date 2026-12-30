import React from 'react';
import { act, render, waitFor } from '@testing-library/react';
import axios from 'axios';
import QueryPage, { linkSlug } from '../QueryPage';
import { FormatProvider } from '../../../context/FormatContext';

jest.mock('axios', () => ({ get: jest.fn(), post: jest.fn() }));
jest.mock('react-router-dom', () => {
  const at = {};
  return { useLocation: () => { const { search } = global.location; if (at.search !== search) { at.now = { search }; at.search = search; } return at.now; },
    useNavigate: () => () => {}, Link: ({ children }) => children };
}, { virtual: true });

const FORMATS = [['T20', 'mens-t20'], ['ODI', 'mens-odi'], ['TEST', 'mens-test']]
  .map(([format, slug]) => ({ format, slug, gender: 'male', label: format, available: true, phases: [] }));

// The page's code can arrive before GET /formats does; it then settled on T20 for good.
test.each([['mens-test', 'TEST'], ['mens-odi', 'ODI']])('a %s link never runs as T20, however late the formats come', async (slug, format) => {
  const url = `/query?fmt=${slug}&batters=Joe+Root&group_by=year`;
  window.history.replaceState({}, '', url);
  window.localStorage.clear();
  let answer;
  global.fetch = jest.fn((u) => (/\/formats$/.test(u) ? new Promise((done) => { answer = done; })
    : Promise.resolve({ ok: true, json: () => Promise.resolve({}) })));
  axios.get.mockResolvedValue({ data: { data: [] } });
  const asked = () => axios.get.mock.calls.map(([u]) => new URLSearchParams(u.split('?')[1]).get('format'));

  render(<FormatProvider><QueryPage /></FormatProvider>);
  await waitFor(() => expect(asked().length).toBeGreaterThan(0));
  await act(async () => { answer({ ok: true, json: () => Promise.resolve({ formats: FORMATS }) }); });
  expect([...new Set(asked())]).toEqual([format]);
  expect(new URLSearchParams(window.location.search).get('fmt')).toBe(slug);
  axios.get.mockClear();
});

test('a query link that names no format is T20, whatever the visitor last chose; the empty page keeps their choice', () => {
  expect(linkSlug('?batters=Virat+Kohli')).toBe('mens-t20'); expect(linkSlug('?group_by=batter&fmt=mens-odi')).toBe('mens-odi'); expect(linkSlug('?batters=Joe+Root&format=TEST')).toBe('mens-test'); expect(linkSlug('?q=hello')).toBe(null); expect(linkSlug('')).toBe(null);
});
