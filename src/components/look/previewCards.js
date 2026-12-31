import { bars, num, sign, svg } from './kit';
import { DRAWN } from './groundCards';
import { runBars } from './matchRow';
import { call } from './names';
import { contests, head, inningsBands, lanes, lately, record, share, split, spread, steps } from './previewDraw';

/**
 * The match preview's pictures, from GET /preview-page, the answer first: {id, part, title, claim, svg, keys, note, sample} for Card,
 * plus `games` (the last meetings) and `men` (who may play), which the page fills in as links.
 */
export const PARTS = [['expect', 'Expect'], ['ground', 'Ground'], ['sides', 'Sides'], ['players', 'Players']];

/** Links to the cards of the old preview land on the picture that answers the same thing. */
export const MOVED = { glance: 'expect', par: 'expect', 'test-day': 'day', 'test-position': 'stand', results: 'enough', totals: 'enough', 'recent-results': 'enough',
  'test-results': 'expect', 'test-innings': 'innings', 'test-chases': 'innings', 'test-recent': 'innings', phases: 'plays', 'pace-spin': 'plays', 'innings-shape': 'plays', 'winning-phases': 'plays', 'boundary-zones': 'plays', 'test-pace-spin': 'expect',
  'where-won': 'sides', 'phase-strength': 'sides', rating: 'expect', form: 'sides', 'test-v-kind': 'sides', 'test-country': 'expect', 'head-to-head': 'meetings', 'last-meeting': 'meetings',
  'key-battles': 'contests', 'test-battles': 'contests', 'death-hitters': 'xi', 'death-bowlers': 'xi', 'suits-ground': 'xi', 'form-strips': 'xi', milestones: 'xi', 'ground-records': 'xi', 'how-they-bowl': 'xi', xis: 'xi',
  'test-batters': 'players', 'test-bowlers': 'players' };

const r5 = (v) => Math.round(v / 5) * 5;
const the = (c) => (/^(West Indies|United |Netherlands)/.test(c || '') ? `the ${c.replace('United Arab Emirates', 'UAE').replace('United States of America', 'USA')}` : c);
const GROUNDS = [[/^Vidarbha/, 'Nagpur'], [/^Narendra Modi/, 'Ahmedabad'], [/^Feroz Shah Kotla|^Arun Jaitley/, 'Delhi'], [/^Holkar/, 'Indore'], [/^M\.? ?A\.? Chidambaram/, 'Chepauk'], [/^Brisbane Cricket Ground/, 'the Gabba'], [/^Melbourne Cricket Ground/, 'the MCG'], [/^Sydney Cricket Ground/, 'the SCG'], [/^Kennington Oval/, 'the Oval']];
/** A ground as people say it: "Wankhede", "Nagpur". */
export const place = (venue) => {
  const known = GROUNDS.find(([r]) => r.test(venue || '')); if (known) return known[1];
  const [name, ...town] = (venue || '').split(', ');
  if (/Association/.test(name) && town.length) return town[town.length - 1];
  const short = name.replace(/ (National |International )?(Cricket )?(Stadium|Ground)( Complex)?$/, '').replace(/ (International|National)$/, '');
  return /^(County|National|International|Central|University|Cricket|Riverside|The)$/.test(short) ? town[town.length - 1] || name : short || name; // "County Ground, Bristol" is Bristol
};
/** A league side by its town, or its own name where a town has two. National sides stay whole. */
export const sideWord = (name, league) => {
  if (!league) return name.replace('United Arab Emirates', 'UAE').replace('United States of America', 'USA');
  if (/^Royal Challengers |^Sunrisers Hyderabad|^(Sydney|Melbourne) /.test(name)) return name.split(' ').pop();
  const w = name.split(' ');
  return w.length < 2 || name.length < 9 || /^(MI|Team)$/.test(w[0]) ? name : /^(St|Saint|New|North|South|East|West|Northern|Southern|Eastern|Western|Central|Abu|Los|San|Desert|Gulf|Sunrisers)$/.test(w[0]) && w.length > 2 ? w.slice(0, 2).join(' ') : w[0];
};
export const sidesOf = (d) => { const s = [d.team1, d.team2].map((n) => sideWord(n, d.league)); return s[0] === s[1] ? [d.team1, d.team2] : s; };

const PHASE = { powerplay: 'Powerplay', middle: 'Middle', death: 'Death' };
const plural = (n, one) => `${num(n)} ${one}${n === 1 ? '' : 's'}`;
/** "2021–26", the years the numbers cover. */
const span = (w) => { const a = w.start_date.slice(0, 4); const b = (w.end_date || new Date().toISOString()).slice(0, 4); return a === b ? a : `${a}–${b.slice(2)}`; };

const strength = (step, [a, b]) => (step == null ? '' : step === 0 ? 'little between them' : `${step < 0 ? a : b} ${Math.abs(step) > 1 ? '' : 'slightly '}stronger`);
const meetings = (d, names) => {
  const m = d.meetings; if (!m) return null; const word = (s) => (s === d.team1 ? names[0] : s === d.team2 ? names[1] : s); const test = d.format === 'TEST';
  const games = m.last.map((g) => {
    const order = [...new Set(g.innings.map((i) => i.side))]; const line = (s, by) => g.innings.filter((i) => i.side === s).map((i) => i.score).join(by); const won = g.winner && word(g.winner);
    const how = !g.winner ? (test ? 'Drawn' : 'No winner') : test ? `${won} won` : g.winner === order[0] ? `${won} won batting first` : `${won} won chasing${g.cut ? ', rain-cut target,' : ''}`;
    return { id: g.id, date: g.date, say: `${how} at ${place(g.venue)}`, chance: g.chance, sides: order.map((s) => ({ name: word(s), score: line(s, ' & '), won: s === g.winner })),
      runs: test ? runBars(order.map((s) => ({ line: line(s, '&') })), order.indexOf(g.winner)) : '' };
  });
  return { id: 'meetings', part: test ? 'players' : 'sides', // last on a Test's page, and the section links keep one order
    title: 'When they last met', games, keys: games.some((g) => g.chance) ? [{ name: 'winner ahead', mark: 'past' }, { name: 'behind', mark: 'bad' }] : undefined,
    sample: `last ${games.length} of ${m.n}${m.country ? ` in ${the(m.country)}` : ''}, ${span(d.window)}` };
};
const met = (d, names, keys, sample) => (d.met?.length ? { id: 'contests', part: 'players', title: 'Player v player', keys: [...keys.map((k) => ({ ...k, name: `${k.name} batting` })), { name: '× out', mark: 'none' }], note: 'runs', sample,
  svg: contests(d.met.map((r) => ({ n: `${call(r.bat)} v ${call(r.bowl)}`, runs: r.runs, balls: r.balls, outs: r.outs, c: r.side === d.team1 ? 'p1' : 'p2' }))) } : null);

/** Which day of a Test is next to be played, from its fixture: {day, on: being played, soon: starts within a day}, or null when it's over or far off. */
export const dayOf = (f, now = Date.now()) => {
  if (!f) return null;
  if (f.isLive && f.day) { const day = f.day + (f.stumps ? 1 : 0); return day > 5 ? null : { day, on: !f.stumps, soon: true }; }
  const start = f.startUtc ? Date.parse(f.startUtc) : NaN; return { day: 1, on: false, soon: start - now < 864e5 };
};
/** What each day of a Test here is usually like, opening on the one being played or next. */
const dayCard = (d, today) => {
  const list = d.ground.days || []; if (!list.length) return null; const now = today?.day || 1; const years = span(d.window);
  const views = list.map((q) => {
    const spot = { here: 'here', country: `in ${the(d.ground.country)}`, all: 'in all countries' }[q.where]; const spin = q.spin >= 50; const of = (v) => (spin ? v : 100 - v); const runs = { ...q.runs, lo: r5(q.runs.lo), hi: r5(q.runs.hi) }; const on = q.n - q.won - q.drawn; const w = q.wickets;
    const usual = (k, v = q.usual?.[k]) => q.usual && { v, word: `all Tests ${v}${k === 'spin' ? '%' : ''}` };
    const rows = head(15, 'Runs in the day', `middle ${q.runs.mid}`) + spread(54, runs, { usual: usual('runs'), each: q.each?.map((e) => e[0]) }) + head(120, 'Wickets in the day', `middle ${w.mid}`) + spread(159, w, { usual: usual('wickets'), each: q.each?.map((e) => e[1]) })
      + head(225, `Wickets to ${spin ? 'spin' : 'pace'}`, `${of(q.spin)}%`) + share(248, of(q.spin), { usual: usual('spin', q.usual && of(q.usual.spin)) });
    const over = q.won + q.drawn > 0; const title = `Day ${q.day}: ${runs.lo} to ${runs.hi} runs, ${w.lo === w.hi ? w.lo : `${w.lo} to ${w.hi}`} wickets`;
    return { name: today?.on && q.day === now ? 'Today' : `Day ${q.day}`, title, claim: title, keys: q.each ? [{ name: 'a Test', mark: 'past' }, { name: `middle half ${spot}`, mark: 'past old' }] : [{ name: `middle half ${spot}`, mark: 'past' }], sample: `${plural(q.n, 'Test')} ${spot} that reached day ${q.day}, ${years}`,
      svg: svg(`0 0 380 ${over ? 356 : 288}`, rows + (over ? split(310, q.day === 5 ? 'How it ended' : 'By the close', [{ n: q.won, word: 'had a winner', c: 'r2', o: 1 }, { n: q.drawn, word: 'drawn', c: 'ring', o: 0.75 }, { n: on, word: 'went on', c: 'r2', o: 0.32 }]) : ''), `${title}. ${spin ? 'Spin' : 'Pace'} takes ${of(q.spin)}% of the wickets`) };
  });
  const start = Math.max(0, list.findIndex((q) => q.day === now));
  return { id: 'day', part: 'expect', what: 'What usually happens', title: views[start].title, sample: views[start].sample, views, start, about: { what: 'The bar is the middle half of those days, the thin line the middle eight in ten. Days cut short by rain or by the end of a match are counted.' } };
};
/** How Tests ended for sides placed as the one batting is after stumps, or was last night while play is on (GET /fixtures/{id}/test-day). */
const standCard = (stand) => {
  if (!stand) return null; const v = (k) => stand.payload.rows.find((r) => r.name === k)?.value || 0;
  return { id: 'stand', part: 'expect', title: stand.title.split(':')[0], sample: stand.sample, note: stand.within ? `within ${stand.within} runs and a wicket` : '',
    svg: svg('0 0 380 62', split(15, 'For the side batting', [{ n: v('Won'), word: 'won', c: 'r2', o: 1 }, { n: v('Drew'), word: 'drew', c: 'ring', o: 0.75 }, { n: v('Lost'), word: 'lost', c: 'r2', o: 0.32 }]), stand.title) };
};

const redBall = (d, names, keys, { today, stand } = {}) => {
  const g = d.ground; const where = the(g.country); const years = span(d.window); const visitor = !g.host ? null : g.host === d.team1 ? d.team2 : d.team1; const colour = (s) => (s === d.team1 ? 'p1' : 'p2'); const word = (s) => (s === d.team1 ? names[0] : names[1]);
  const wickets = g.spin.share == null ? '' : g.spin.share >= 50 ? `Spin takes ${g.spin.share}% of wickets` : `Pace takes ${100 - g.spin.share}% of wickets`;
  const r = visitor && g.records[visitor];
  const away = !visitor ? '' : r.n ? `${word(visitor)} have won ${r.won || 'none'} of ${r.n} in ${where}` : `${word(visitor)} haven’t played in ${where} since ${d.window.start_date.slice(0, 4)}`;
  const spot = { here: 'here', country: `in ${where}`, all: 'in all countries' }[g.where];
  let y = 0; let pic = '';
  if (g.spin.share != null) { const of = (v) => (g.spin.share >= 50 ? v : 100 - v); pic += head(15, `Wickets to ${g.spin.share >= 50 ? 'spin' : 'pace'}`, `${of(g.spin.share)}% ${spot}`) + share(42, of(g.spin.share), { usual: g.spin.all == null ? null : { v: of(g.spin.all), word: `all Tests ${of(g.spin.all)}%` } }); y = 97; }
  const order = g.host ? [g.host, visitor] : [d.team1, d.team2];
  order.forEach((s) => {
    if (!g.records[s].n && !visitor) return;
    pic += record(y + 15, s === g.host ? `${word(s)} at home` : `${word(s)} in ${where}`, g.records[s], colour(s)); y += g.records[s].n ? 66 : 28;
    if (s === g.host && g.last_ten) { pic += lately(y + 6, `${word(s)}’s last ten`, g.last_ten, colour(s)); y += 26; }
  });
  const top = pic && { id: 'expect', part: 'expect', what: 'What usually happens', title: [wickets, away].filter(Boolean).join('; '), svg: svg(`0 0 380 ${y}`, pic, [wickets, away].join('. ')), sample: g.where === 'here' ? `${plural(g.games, 'Test')} here and ${g.there} in ${where}, ${years}` : `${plural(g.where === 'country' ? g.there : g.games, 'Test')} ${spot}, ${years}` };
  const sides = g.batting.length > 0 && { id: 'sides', part: 'sides', title: `Who bats better in ${where}?`, keys, note: 'runs a wicket', sample: `Tests in ${where}, ${years}`,
    svg: lanes(g.batting.map((q) => ({ n: `v ${q.kind}`, a: q.a, b: q.b })), { format: (v) => v.toFixed(0), label: g.batting.map((q) => `v ${q.kind}: ${names[0]} ${q.a}, ${names[1]} ${q.b}`).join('; ') }) };
  const inn = g.innings.length > 0 && { id: 'innings', part: 'ground', title: 'What do sides make?', keys: g.where === 'here' ? [{ name: 'the middle half', mark: 'past' }] : [{ name: `the middle half ${spot}`, mark: 'past' }, ...(g.here ? [{ name: `the ${g.here} at ${place(d.venue)}`, mark: 'bar' }] : [])],
    note: 'runs, by innings', sample: `${plural(g.games, 'Test')} ${spot}, ${years}`, about: { what: 'The bar is the middle half, the thin line the middle eight in ten. Fourth innings are short partly because a win ends them.' },
    svg: inningsBands(g.innings, g.innings.map((i) => `innings ${i.innings}: ${i.lo} to ${i.hi}`).join('; ')) };
  const rows = (k) => g.players[k].map((p) => ({ n: p.name, sub: p.detail, v: k === 'bowl' ? 1 / p.value : p.value, c: colour(p.side) }));
  const draw = (k) => g.players[k].length > 1 && { name: k === 'bowl' ? 'Bowling' : 'Batting', note: k === 'bowl' ? 'average, 10+ wickets' : 'average, out 10+ times',
    svg: bars(rows(k), { format: (v) => (k === 'bowl' ? 1 / v : v).toFixed(1), label: g.players[k].map((p) => `${p.name} ${p.value}`).join(', ') }) }; // the better average has the longer bar
  const views = (g.spin.share >= 50 ? ['bowl', 'bat'] : ['bat', 'bowl']).map(draw).filter(Boolean);
  const players = views.length > 0 && { id: 'players', part: 'players', title: `Who does well in ${where}?`, keys, sample: `Tests in ${where}, last ten years`, views };
  const day = dayCard(d, today); const lead = today?.soon ? [standCard(stand), day, top] : [top, day]; // a match that is on, or about to be, opens on its day
  return [...lead, sides, inn, players, met(d, names, keys, 'Tests in all countries since 2018'), meetings(d, names)];
};

const whiteBall = (d, names, keys) => {
  const g = d.ground; const odi = d.format === 'ODI'; const years = span(d.window); const game = odi ? 'ODI' : d.scope === 'all' ? 'T20' : d.league ? `${d.league} game` : 'T20I'; const many = odi ? 'ODIs' : d.league || 'T20Is';
  const spot = { here: 'here', country: `in ${the(g.country)}`, sides: 'in these sides’ games', all: d.league ? `in the ${d.league}` : `in all ${many}` }[g.where]; const wide = g.where !== 'here'; const ground = place(d.venue);
  const say = strength(d.stronger, names); const range = g.totals && `${r5(g.totals.lo)} to ${r5(g.totals.hi)} batting first${d.scope === 'all' ? ' in all T20s here' : ''}`; const title = [range, say].filter(Boolean).join(', '); const sample = `${plural(g.games, game)} ${spot}, ${years}`;
  let y = 0; let pic = '';
  if (g.totals) { pic += head(15, 'First innings', `middle ${g.totals.mid}`) + spread(54, g.totals, { dots: g.dots, usual: g.usual && { v: g.usual.mid, word: `all ${many} ${g.usual.mid}` } }); y = g.usual ? (g.dots.length ? 116 : 105) : g.dots.length ? 90 : 78; }
  if (g.chases && g.chases.n >= 5) {
    const u = g.usual?.chases; const p = u && Math.round(100 * u.won / u.n);
    pic += head(y + 15, 'Chasing', `${g.chases.won} of ${g.chases.n} won`) + share(y + 38, 100 * g.chases.won / g.chases.n, { range: g.chases.range, usual: u && { v: p, word: `all ${many} ${p}%` } }); y += u ? 85 : 60;
  }
  if (d.stronger != null) { pic += head(y + 15, 'The sides') + steps(y + 34, d.stronger, names); y += 66; }
  const why = d.stronger == null ? '' : d.league ? ' The sides are never more than slightly apart in a league, where ratings have not picked winners.' : ' The sides are judged on their ratings.';
  const top = pic && { id: 'expect', part: 'expect', what: 'What usually happens', title: title ? title[0].toUpperCase() + title.slice(1) : 'What to expect', svg: svg(`0 0 380 ${y}`, pic, `${title}. Chasing sides won ${g.chases?.won ?? 0} of ${g.chases?.n ?? 0}`), sample,
    keys: g.totals && [{ name: `middle half ${spot}`, mark: 'past' }, ...(g.dots.length ? [{ name: `the ${g.dots.length} at ${ground}`, mark: 'ink' }] : [])], note: g.scoring ? `in ${g.scoring} scoring` : '',
    about: g.totals && { what: `The bar is the middle half of first innings, the thin line the middle eight in ten.${g.scoring ? ` Earlier seasons are moved up or down to ${g.scoring} scoring.` : ''}${g.short ? ` ${g.short === 1 ? 'One first innings cut short is' : `${g.short} first innings cut short are`} left out.` : ''}${why}` } };
  const paint = (x, m) => x.replace(/var\(--(good|bad|a|b)\)/g, (all, k) => (m[k] ? `var(--${m[k]})` : all)); // the ground page's drawings, in this page's colours
  const enough = g.points.length >= 8 && { id: 'enough', part: 'ground', title: `What has been enough${wide ? ` ${spot}` : ''}?`, sample: g.points.length === 150 ? `latest 150 of ${sample}` : sample, points: g.points, note: 'first innings, as scored',
    keys: g.points.some((p) => !p.recent) ? [{ name: 'the last two seasons', mark: 'past' }, { name: 'before', mark: 'past old' }] : undefined, svg: paint(DRAWN.totals_scatter({ points: g.points }).svg, { good: 'r2', bad: 'r2' }) };
  const views = [g.kinds.length > 0 && { name: 'Pace or spin', keys: [{ name: 'Pace', mark: 'ink' }, { name: 'Spin', mark: 'spin' }], svg: paint(DRAWN.pace_spin({ rows: g.kinds }).svg, { a: 'ink', b: 'r4' }) },
    g.phases.length > 0 && { name: 'By phase', keys: undefined, svg: paint(DRAWN.phase_diverging({ rows: g.phases, comparison: odi ? 'ODI' : d.league || 'T20I' }).svg, { good: 'r2', bad: 'r2' }) }].filter(Boolean);
  const plays = views.length > 0 && { id: 'plays', part: 'ground', title: `How does it play${wide ? ` ${spot}` : ''}?`, sample, note: 'runs an over', views };
  const row = (q) => ({ n: PHASE[q.phase], a: q.a, b: q.b }); const S = d.sides?.rows || [];
  const sides = S.length > 0 && { id: 'sides', part: 'sides', title: 'Where is each side stronger?', keys, note: 'runs above average, 100 balls', sample: d.sides.years.replace(/^ODI /, 'ODIs ').replace(/^T20I /, 'T20Is '),
    svg: lanes([{ head: 'Batting' }, ...S.filter((q) => q.group === 'bat').map(row), { head: 'Bowling' }, ...S.filter((q) => q.group === 'bowl').map(row)], { format: (v) => sign(v), zero: 0, label: S.map((q) => `${q.group} ${q.phase}: ${names[0]} ${q.a}, ${names[1]} ${q.b}`).join('; ') }) };
  const l = d.likely; const day = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }); const L = l && [d.team1, d.team2].map((t) => l.sides[t]);
  const xi = l && L.every(Boolean) && { id: 'xi', part: 'players', title: l.kind === 'squad' ? 'Most used in the squads' : 'Who might play?', keys, note: 'in batting order', men: L.map((s) => s.players),
    sample: l.kind === 'squad' ? 'by IPL games, last two seasons' : L[0].date === L[1].date ? `last XIs, ${day(L[0].date)}` : `last XIs, ${day(L[0].date)} and ${day(L[1].date)}` };
  return [top, enough, plays, sides, meetings(d, names), met(d, names, keys, `all ${odi ? 'ODIs' : 'T20s'} since 2018, 30+ balls`), xi];
};

/** live, for a Test: {today: dayOf(fixture), stand: the position card after stumps}. */
export const previewCards = (d, live) => {
  const names = sidesOf(d); const keys = [{ name: names[0], mark: 'p1' }, { name: names[1], mark: 'p2' }];
  const cards = (d.format === 'TEST' ? redBall : whiteBall)(d, names, keys, live).filter(Boolean);
  const order = d.format === 'TEST' ? cards : cards.sort((a, b) => PARTS.findIndex((p) => p[0] === a.part) - PARTS.findIndex((p) => p[0] === b.part));
  return order.map((c) => ({ claim: c.title, note: '', ...c }));
};
