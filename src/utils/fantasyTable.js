// A league table's words and order (FANTASY_PLAN.md F6). The server ranks by Impact; Classic is the other way to look.

export const placeOf = (n) => {
  const tens = n % 100;
  const end = tens >= 11 && tens <= 13 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th';
  return `${n}${end}`;
};

/** +12.5, −3.0, 0.0: one decimal, with a real minus sign. */
export const signed1 = (n) => {
  const x = Math.round(n * 10) / 10;
  return `${x > 0 ? '+' : x < 0 ? '−' : ''}${Math.abs(x).toFixed(1)}`;
};

/** "4th in Sunday Sloggers, 93.4 behind Reverse Sweepers". */
export const standing = (league) => {
  if (!league.rank) return '';
  const { gap } = league;
  return `${placeOf(league.rank)} in ${league.name}${gap ? `, ${gap.impact.toFixed(1)} ${gap.ahead ? 'behind' : 'ahead of'} ${gap.team_name}` : ''}`;
};

/** The rows by Impact as the server ranked them, or by Classic with their own places. People with no 11 stay last. */
export const ordered = (rows, by) => {
  if (by === 'impact') return rows;
  const picked = rows.filter((r) => r.picked).sort((a, b) => b.classic - a.classic || b.impact - a.impact);
  const placed = picked.some((r) => r.played);
  return picked.map((r) => ({ ...r, rank: !placed ? null : 1 + picked.filter((o) => o.classic > r.classic).length })).concat(rows.filter((r) => !r.picked));
};

/** What the table says about you, in a sentence. */
export const verdict = (rows, started) => {
  const me = rows.find((r) => r.you);
  const picked = rows.filter((r) => r.picked);
  if (!me?.picked) return started ? 'Pick your 11 to start scoring' : 'Pick your 11 before the game starts';
  if (rows.length === 1) return 'You’re the only one here, so invite your friends';
  if (!picked.some((r) => r.played)) return started ? 'Nobody has scored yet' : `${picked.length} of ${rows.length} have picked their 11`;
  const classic = ordered(rows, 'classic').find((r) => r.you).rank;
  const tied = picked.filter((r) => r.rank === me.rank).length > 1;
  const where = me.rank === 1 ? (tied ? 'You share the lead' : 'You lead') : `You’re ${placeOf(me.rank)}`;
  return classic === me.rank ? `${where} on Impact and Classic` : `${where} on Impact. Classic has you ${placeOf(classic)}`;
};
