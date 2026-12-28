import { readFileSync } from 'fs';
import { countriesOf, queryChips, removeChip, withCountries } from '../qbWords';

test('countries are one filter, a chip each, and removable', () => {
  const one = withCountries({ dimension_filters: ['home_away:eq:away'] }, ['Australia']);
  expect(one.dimension_filters).toEqual(['home_away:eq:away', 'country:eq:Australia']);
  const two = withCountries(one, ['Australia', 'United Arab Emirates']);
  expect(two.dimension_filters).toEqual(['home_away:eq:away', 'country:in:Australia|United Arab Emirates']);
  const chips = queryChips(two, []);
  expect(chips.map((c) => c.label)).toEqual(expect.arrayContaining(['in Australia', 'in the UAE', 'away']));
  const after = removeChip(two, [], chips.find((c) => c.label === 'in the UAE')).filters;
  expect(countriesOf(after)).toEqual(['Australia']);
});

test('a country left out has its own chip', () => {
  const f = { dimension_filters: ['country:ne:India'] };
  const [chip] = queryChips(f, []);
  expect(chip.label).toBe('outside India');
  expect(removeChip(f, [], chip).filters.dimension_filters).toEqual([]);
});

test('no text box is small enough for an iPhone to zoom in on', () => {
  const css = readFileSync('src/index.css', 'utf8');
  expect(css).toMatch(/pointer: coarse[\s\S]*input[\s\S]*textarea[\s\S]*font-size: max\(16px, 1em\) !important/);
});
