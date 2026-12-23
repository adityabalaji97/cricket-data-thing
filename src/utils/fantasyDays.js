// Match days in words (FANTASY_PLAN.md F7). A day is an Indian date ("2027-01-05"); times are shown where the viewer is.

const IST = 'Asia/Kolkata';
export const todayIST = (now = new Date()) => now.toLocaleDateString('en-CA', { timeZone: IST });
export const beforeStart = (now = new Date()) => todayIST(now) < '2027-01-01';
const noon = (day) => new Date(`${day}T12:00:00Z`);
const plus = (day, n) => new Date(noon(day).getTime() + n * 86400000).toISOString().slice(0, 10);

/** "today", "tomorrow", "yesterday", "on Saturday 9 January". */
export const dayWords = (day, now = new Date()) => {
  const today = todayIST(now);
  if (day === today) return 'today';
  if (day === plus(today, 1)) return 'tomorrow';
  if (day === plus(today, -1)) return 'yesterday';
  return `on ${noon(day).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })}`;
};

/** For a row of days: "Today", "Tomorrow", "Sat 9". */
export const dayTab = (day, now = new Date()) => {
  const words = dayWords(day, now);
  if (!words.startsWith('on ')) return words[0].toUpperCase() + words.slice(1);
  const d = noon(day);
  return `${d.toLocaleDateString('en-GB', { weekday: 'short', timeZone: 'UTC' })} ${d.getUTCDate()}`;
};

export const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });

/** "in 40 minutes", "at 7:00 pm": how long is left, once it is close. */
export const until = (iso, now = new Date()) => {
  const minutes = Math.ceil((new Date(iso) - now) / 60000);
  if (minutes <= 0) return 'now';
  return minutes < 60 ? `in ${minutes} minute${minutes === 1 ? '' : 's'}` : `at ${clock(iso)}`;
};

/** What the front page says first: {title, act} where `act` means a captain is still to choose. `days` is the captain page's. */
export const todaysNews = (days, names, now = new Date()) => {
  const next = days.find((d) => d.day === todayIST(now)) || days[0];
  if (!next) return { title: 'None of your 11 play in the next week', act: false };
  const when = dayWords(next.day, now);
  const captain = names.get(next.captain ?? next.stand_in);
  const over = next.locked || now >= new Date(next.locks_at);
  if (when === 'today' && (over || next.captain)) return { title: captain ? `${captain} is your captain today` : 'Your 11 play today', act: false };
  const n = next.players.length;
  return { title: `${n === 1 ? 'One' : n} of your 11 ${n === 1 ? 'plays' : 'play'} ${when}`, act: !next.captain, by: next.locks_at };
};

/** Move one along a list: a new list, or the same one when it is already at the end. */
export const moved = (list, from, by) => {
  const to = from + by;
  if (to < 0 || to >= list.length) return list;
  const next = list.slice();
  [next[from], next[to]] = [next[to], next[from]];
  return next;
};
