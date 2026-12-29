/** A side's page, in a format (T20s are the page's own default). */
export const teamHref = (team, format) => `/team?team=${encodeURIComponent(team)}${format && format !== 'T20' ? `&format=${format}` : ''}`;
