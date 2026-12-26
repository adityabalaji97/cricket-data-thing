const formatDate = (value) => value.toISOString().split('T')[0];

export const getSeasonStartDate = (referenceDate = new Date(), yearsBack = 1) => (
  `${referenceDate.getFullYear() - yearsBack}-01-01`
);

export const DEFAULT_START_DATE = getSeasonStartDate();
export const TODAY = formatDate(new Date());

/**
 * Match preview history window, by format: from 1 January, 8 years back for ODIs (they are sparse),
 * 20 for Tests (a ground hosts one a year)
 * and 4 years back for T20s -- enough matches at most grounds for the numbers to mean something.
 * Keep in step with PREVIEW_WINDOW_YEARS in mcp_server/server.py (the connector's preview_match).
 */
export const PREVIEW_WINDOW_YEARS = { ODI: 8, T20: 4, TEST: 20 };

export const getPreviewStartDate = (format = 'T20', referenceDate = new Date()) => (
  getSeasonStartDate(referenceDate, PREVIEW_WINDOW_YEARS[format] || PREVIEW_WINDOW_YEARS.T20)
);

/**
 * Player profile window: 1 January, 6 years back (2020-01-01 in 2026). It was the fixed date
 * "2020-01-01", which silently widened every year while the other pages' windows rolled.
 */
export const PROFILE_WINDOW_YEARS = 6;
export const PROFILE_START_DATE = getSeasonStartDate(new Date(), PROFILE_WINDOW_YEARS);

