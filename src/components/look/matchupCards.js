import { LENGTHS, LINES, shadeAverage, shadeRate, bars, columns, figures, lines, num, ordinal, pitch, sign, wheel } from './kit';
import { LUCK, byYear, edge, map, outsRows, rankPic, rankRows, shotCard, thinned, typeBars, usual } from './matchupDraw';
import { call } from './names';

/** The Matchups page's cards, from GET /matchup-page: one question and one picture a card, the same shape as groundCards.js. Blue (good) is the batting side, red (bad) the bowling side. */
export const TYPE = { pace: 'pace', spin: 'spin', rap: 'right-arm pace', lap: 'left-arm pace', off: 'off spin', leg: 'leg spin', sla: 'left-arm orthodox', lws: 'left-arm wrist spin' };
export const BALL = { SHORT: 'short balls', SHORT_OF_A_GOOD_LENGTH: 'back-of-a-length balls', GOOD_LENGTH: 'good-length balls', FULL: 'full balls', YORKER: 'yorkers', FULL_TOSS: 'full tosses' };
export const HANDS = { RHB: 'right-handers', LHB: 'left-handers' };
const ADJ = { SHORT: 'short', SHORT_OF_A_GOOD_LENGTH: 'back-of-a-length', GOOD_LENGTH: 'good-length', FULL: 'full', YORKER: 'yorker', FULL_TOSS: 'full-toss' };
const PEOPLE = { Australia: 'Australians', India: 'Indians', 'New Zealand': 'New Zealanders', 'Sri Lanka': 'Sri Lankans', Pakistan: 'Pakistanis', 'South Africa': 'South Africans', Bangladesh: 'Bangladeshis', Zimbabwe: 'Zimbabweans', Afghanistan: 'Afghans' };
export const cap = (s) => s[0].toUpperCase() + s.slice(1);

/** What each side is called. d: the page's data, or the asked-for sides before it arrives; full: the whole name of a player. */
export const batName = (d, full) => (d.bat ? (full ? d.bat : call(d.bat)) : d.bat_hand ? `${d.bat_team ? `${d.bat_short || d.bat_team} ` : ''}${HANDS[d.bat_hand]}` : d.bat_short || d.bat_team || 'everyone');
export const bowlName = (d, full) => (d.bowl ? (full ? d.bowl : call(d.bowl)) : d.bowl_type ? `${d.bowl_team ? `${d.bowl_short || d.bowl_team} ` : ''}${TYPE[d.bowl_type]}` : d.bowl_short || d.bowl_team || 'everyone');
/** A competition in a sentence: "the IPL", "T20Is". */
export const comp = (league) => (/^T20Is?$/.test(league) ? 'T20Is' : `the ${league}`);

const shotsOf = (s) => s?.match(/.{5}/g)?.map((q) => [parseInt(q.slice(0, 2), 36), parseInt(q.slice(2, 4), 36), Number(q[4])]);
const least = (test) => (test ? 15 : 6); // a Test average needs more balls to mean something; the licence keeps out anything under six
const OVERS = { pairs: 'Pairs', batters: 'Batters', bowlers: 'Bowlers' };

/** go: called with the change to the sides when a row is touched, e.g. {bat, bowl}. */
export const matchupCards = (d, go = () => {}) => {
  const { o } = d; const test = d.format === 'TEST'; const t20 = d.format === 'T20'; const one = Boolean(d.bat); const cards = [];
  const bat = batName(d); const bowl = bowlName(d); const all = bowl === 'everyone'; const s = one || bat === 'everyone' ? 's' : '';
  const thing = d.length ? (all ? BALL[d.length] : `${ADJ[d.length]} ${bowl}`) : all ? 'all bowling' : bowl; const here = d.country ? ` in ${d.country}` : '';
  const who = d.squads && !(d.bat && d.bowl) ? `${one ? bat : `Today’s ${bat}`} v ${d.bowl ? bowl : `today’s ${bowl}`}` : `${cap(bat)} v ${thing}`;
  const years = `${d.since}${d.until === d.since ? '' : `–${String(d.until).slice(2)}`}`; const sample = `${num(o.b)} balls, ${years}`;
  const cb = /^(everyone|anywhere|RHB|LHB)$/.test(d.bl) ? 'bad' : 'lo';
  const aName = { everyone: `${bat} v everyone`, anywhere: `${bat}, everywhere`, everything: `${bat} v all bowling`, 'every ball': `${bat}, every ball` }[d.al] || `${bat} v ${d.al}`;
  const bName = { field: `everyone v ${thing}`, fieldRHB: `right-handers v ${thing}`, fieldLHB: `left-handers v ${thing}`, mates: PEOPLE[d.bat_team] ? `other ${PEOPLE[d.bat_team]}` : `other ${d.bat_short || d.bat_team} batters`,
    everyone: `${bowl} v everyone`, anywhere: `${bowl}, everywhere`, RHB: `${bowl} v right-handers`, LHB: `${bowl} v left-handers`, 'all pace': 'everyone v pace', 'all spin': 'everyone v spin', all: 'everyone' }[d.bl];
  const add = (k) => { if (k.svg) cards.push({ sample, claim: k.title, ...k }); };
  const enough = !d.thin && o.b >= (test ? 60 : 30); const rated = o.im != null && o.wpa != null;

  // T20s lead with what it was worth, the other formats with the rate that matters there.
  const av = [o.av == null ? '–' : o.av.toFixed(1), 'average']; const sr = [Math.round(o.sr), 'strike rate']; const plain = [[num(o.r), 'runs'], [num(o.b), 'balls'], [num(o.w), 'out']];
  const rates = test ? [av, [o.bw == null ? '–' : Math.round(o.bw), 'balls per out'], sr] : [sr, av, [o.bw == null ? '–' : Math.round(o.bw), 'balls per out']];
  const worth = [[sign(o.im), 'Impact'], [sign(o.raa), 'RAA'], [sign(o.waa, 1), 'WAA'], [sign(o.wpa, 1), 'wins added']]; const book = [plain[0], plain[1], sr, plain[2]];
  const against = (short) => { // the headline of the shared picture: his figure, and what it is read against
    const [k, name, f] = test ? ['av', 'average', (v) => v.toFixed(1)] : ['sr', 'strike rate', (v) => Math.round(v)]; const q = d.b?.[k] != null ? [d.b[k], bName] : d.a?.[k] != null ? [d.a[k], aName] : null;
    if (short) return o[k] == null || !q ? '' : `${cap(name)} ${f(o[k])}; ${q[1]}: ${f(q[0])}`; return !enough || o[k] == null || !q ? who : `${who}: ${name} ${f(o[k])}. ${cap(q[1])}: ${f(q[0])}`;
  };
  const extras = [`${num(o.f)} ${o.f === 1 ? 'four' : 'fours'}, ${num(o.s)} ${o.s === 1 ? 'six' : 'sixes'}`, d.ro && o.w ? 'run-outs count' : d.bowl ? '' : 'run-outs not counted', d.rated_from && rated ? `Impact from ${d.rated_from}` : ''];
  add({ id: 'matchup', what: enough ? against(true) : '', title: 'What it adds up to', claim: against(), svg: figures(!enough ? plain : rated ? worth : rates, !enough ? [] : rated ? book : plain, who), note: enough ? extras.filter(Boolean).join('; ') : 'too few to judge',
    about: rated && enough ? { what: 'From the batting side, against an average batter in the same state of the game: RAA is the extra runs, WAA the wickets saved, and Impact, in runs, counts what both were worth to the total.' } : null });
  if (!enough) return cards.map((k) => ({ ...k, who }));

  if (d.field?.rows.length > 11) {
    const R = rankRows(d.field, d.format); const place = (k) => R.find((q) => q[0].startsWith(k)); const hands = HANDS[d.hand]; const pair = R && (t20 ? [place('RAA'), place('WAA')] : [place('Strike'), place('Balls')]);
    const views = [{ name: 'Map', svg: map(d.field, d.format, bat), note: `the ${d.field.n} ${hands} with ${num(d.field.floor)}+ balls${here}` }, ...(R ? [{ name: 'Ranks', svg: rankPic(R), note: 'first on the right; band: how far luck could move it' }] : [])];
    add({ id: 'field', title: `Among ${hands} v ${thing}`, claim: pair ? `${bat} v ${thing}: ${ordinal(pair[0][2])} of ${pair[0][3]} for scoring, ${ordinal(pair[1][2])} for lasting` : `${bat} among ${hands} v ${thing}`, ...views[0], views, start: 0,
      about: { what: `Those who have faced most of it. ${t20 ? 'Across: runs above average per 100 balls (RAA). Up: wickets saved per 100 balls (WAA).' : 'Across: strike rate. Up: balls for each time out.'} Dashed: the middle batter. The lines through ${bat} are how far luck could move these figures (95%).${R ? '' : ` ${bat} has faced less of it than they have, so has no rank.`}` } });
  }

  // Who has the edge: T20s by Impact with its range, the other formats by outs against the outs his average expects.
  const E = d.edge || {}; const sure = (r, hard) => (t20 ? Math.abs(r.v) > r.e * (hard ? 2.8 / 1.96 : 1) : r.p < (hard ? 0.005 : LUCK)); // a headline needs more than a bold bar
  const V = ['pairs', 'batters', 'bowlers'].filter((k) => E[k]).map((k) => {
    const pairs = k === 'pairs'; const total = E[k].n; const least2 = { T20: 18, ODI: 30, TEST: 30 }[d.format];
    const tag = (r) => { const w = `${call(r.bat)} v ${call(r.bowl)}`; return w.length > 24 ? `${w.slice(0, 23)}…` : w; };
    const R = E[k].rows.map((r) => ({ ...r, n: pairs ? tag(r) : r.bat || r.bowl, sub: t20 ? `${r.r} off ${num(r.b)}, ${r.w} out` : `${num(r.r)} off ${num(r.b)}`, t: t20 ? sign(r.v) : `out ${r.w}, expected ${r.x.toFixed(1)}` }));
    const between = (n, word) => ({ mid: `${num(n)} ${word} ${k}` }); const draw = t20 ? edge : outsRows; const half = R.filter((r) => r.v > 0).length; const at = Math.min(Math.max(half, R.length - 7), 7);
    const rows = total > R.length ? [...R.slice(0, at), between(total - R.length, 'other'), ...R.slice(at)] : R;
    const clear = R.filter((r) => sure(r, true)).sort((q, r) => (t20 ? Math.abs(r.v) / r.e - Math.abs(q.v) / q.e : q.p - r.p)); const top = clear.find((r) => r.v > 0); const low = clear.find((r) => r.v < 0);
    const four = (lead, list) => [...new Set([lead, ...list].filter(Boolean))].slice(0, 4).sort((q, r) => R.indexOf(q) - R.indexOf(r));
    const few = R.length > 8 ? [...four(top, R.slice(0, 4)), between(total - 8, 'other'), ...four(low, R.slice(-4).reverse())] : R; // what fits a shared picture, the headline's rows always among them
    const says = (r, up) => (pairs ? (up ? `${call(r.bat)} is on top of ${call(r.bowl)}` : `${call(r.bowl)} has ${call(r.bat)}’s number`) : `${r.n} ${up === (k === 'batters') ? 'is on top' : 'struggles'}`);
    const claim = [top && says(top, true), low && says(low, false)].filter(Boolean).join('; ');
    return { name: OVERS[k], svg: draw(rows), pic: draw(few), claim: claim || (R.some((r) => sure(r)) ? 'Who has the edge?' : 'Nobody clearly ahead'), note: `${t20 ? 'Impact' : 'times out'}; faded: could be luck${pairs ? `; ${least2}+ balls` : ''}`,
      hits: { from: 0, to: 1, items: rows.map((r) => (r.mid ? { label: r.mid } : { label: r.n, onClick: () => go({ ...(r.bat ? { bat: r.bat } : {}), ...(r.bowl ? { bowl: r.bowl } : {}) }) })) } };
  });
  if (V.length) add({ id: 'edge', title: one ? `Who troubles ${bat}?` : 'Who has the edge?', ...V[0], views: V.length > 1 ? V : undefined, start: 0, keys: [{ name: 'batter ahead', mark: 'good' }, { name: 'bowler ahead', mark: 'bad' }],
    about: { what: `${t20 ? 'Impact, in runs, from the batter’s side. The thin line is how far luck could move it (95%).' : `“Expected” is how often he would have been out making those runs at his usual average${here}. Right: out less often than that. Faded: luck alone would do it more than one time in 40.`} Touch a row to open it.` } });

  const keys = [...(d.a ? [{ name: aName, mark: 'good' }] : []), ...(d.b ? [{ name: bName, mark: cb }] : []), { name: who.length > 26 ? 'this matchup' : who, mark: 'bar' }];
  if (d.a || d.b) add({ id: 'usual', title: 'Against the usual', claim: `${who}, against the usual`, svg: usual(d, cb), keys, note: `over the same years${d.ro ? '; run-outs count' : ''}` });

  if (d.types) {
    const AT = Object.keys({ pace: 0, rap: 0, lap: 0, spin: 0, off: 0, leg: 0, sla: 0, lws: 0 }); const rows = [...d.types].sort((p, q) => AT.indexOf(p[0]) - AT.indexOf(q[0])).map(([t, b, r, w, v]) => ({ t, b, r, w, v, n: cap(TYPE[t]) }));
    const set = (t) => !['pace', 'spin'].includes(t) && rows.some((r) => r.t === (['rap', 'lap'].includes(t) ? 'pace' : 'spin')); const outs = (r) => (r.w ? `${num(r.w)} out` : 'never out'); const rate = (r) => 100 * (r.v || 0) / r.b;
    const drawn = t20 ? edge(rows.map((r) => ({ n: r.n, in: set(r.t), sub: `${num(r.b)} balls, ${outs(r)}`, v: rate(r), e: 196 * (d.sdi || 2.2) / Math.sqrt(r.b), t: sign(rate(r), 1) })))
      : typeBars(rows.map((r) => ({ n: r.n, in: set(r.t), sub: test ? `${num(r.b)} balls` : `${num(r.b)} balls, ${outs(r)}`, v: test ? (r.w < 5 ? null : r.r / r.w) : 100 * r.r / r.b, few: `${r.r} runs, ${r.w} out`, sure: test ? r.w >= 20 : r.b >= 200 })), (v) => (test ? v.toFixed(1) : Math.round(v)));
    add({ id: 'types', title: 'By type of bowling', claim: `${cap(bat)}, by type of bowling`, svg: drawn, hits: { from: 0, to: 1, items: rows.map((r) => ({ label: r.n, onClick: () => go({ bowl_type: r.t }) })) }, note: `${t20 ? 'Impact per 100 balls' : test ? 'average' : 'strike rate'}; faded: could be luck`,
      about: { what: t20 ? 'The thin line is how far luck could move it (95%). Touch a row to open it.' : test ? 'Faded under 20 outs; no average under five. Touch a row to open it.' : 'Faded under 200 balls. Touch a row to open it.' } });
  }

  const Y = d.years.map(([year, balls, runs, wickets]) => ({ year, balls, runs, wickets }));
  if (Y.length > 1) {
    if (one && Math.max(...Y.map((q) => q.wickets)) <= 6 && o.b < 1500) add({ id: 'years', title: 'Year by year', svg: byYear(Y), note: 'runs; below: balls; crosses: out' });
    else {
      const Q = Y.filter((q) => (test ? q.wickets > 1 : q.balls >= 30)).slice(-13);
      if (Q.length > 1) add({ id: 'years', title: 'Year by year', svg: columns(Q.map((q) => ({ n: q.year, v: test ? q.runs / q.wickets : 100 * q.runs / q.balls, sure: test ? q.wickets >= 10 : q.balls >= 120 })), { format: (v) => Math.round(v), label: 'Year by year' }), note: `${test ? 'average' : 'strike rate'}; faded: under ${test ? '10 out' : '120 balls'}${test && d.ro ? '; run-outs not counted' : ''}` });
    }
  }

  // Where the runs go: areas first for a side, lines first for one batter with few enough shots. Coloured against everyone's.
  const flipped = d.hand ? '' : '; left-handers flipped'; const zones = d.zones || []; const catches = d.cat || []; const views = [];
  const most = Object.fromEntries((d.ground?.z || []).map(([z, b, r]) => [z, 100 * r / b])); const wedges = Array.from({ length: 8 }, () => ({ size: 0, tone: 0 }));
  zones.forEach(([z, b, r]) => { wedges[8 - z] = { size: r, tone: most[z] == null ? 0 : shadeRate(100 * r / b, most[z], b, test ? 25 : 45) }; });
  if (zones.length > 3) views.push({ name: 'Areas', svg: wheel(wedges, `Runs by area, and ${catches.length} catches`, { hand: d.hand, total: zones.reduce((t, z) => t + z[2], 0), catches, scale: ['slower than most', 'faster'] }), note: `size: runs; pale: small or unsure${flipped}` });
  const shots = shotsOf(d.shots); if (shots) views.push({ name: 'Lines', svg: thinned(lines(shots, catches, `${shots.length} scoring shots`, d.hand), shots), note: `${d.big ? 'fours and sixes' : 'one line per scoring shot'}${flipped}` });
  if (views.length) {
    if (one && d.ns <= 250) views.reverse();
    add({ id: 'scoring', title: `Where ${bat} score${s}`, claim: `Where ${bat} score${s} off ${thing}`, ...views[0], views: views.length > 1 ? views : undefined, start: 0,
      about: { what: `${d.hand ? '' : `Left-handers (${d.lh}% of the balls) are flipped, so off is one side for everyone. `}${d.caught > catches.length ? `${num(d.caught)} catches are left out. ` : ''}Areas need six balls.` } });
  }

  const cells = {}; (d.cells || []).forEach(([l, e, b, r, w]) => { cells[`${LINES.indexOf(l)},${LENGTHS.indexOf(e)}`] = { b, r, w }; }); const par = {}; const min = least(test);
  (d.ground?.c || []).forEach(([l, e, b, r, w]) => { if (!test || w >= 5) par[`${LINES.indexOf(l)},${LENGTHS.indexOf(e)}`] = test ? r / w : 100 * r / b; });
  if (!d.length && Object.values(cells).some((q) => q.b >= min)) {
    const aim = d.bowl_type ? `Where ${thing} lands` : all ? 'Where they bowl' : `Where ${bowl} bowl${d.bowl ? 's' : ''}`; const never = test && Object.values(cells).some((q) => q.b >= min && !q.w) ? '; *: never out' : '';
    add({ id: 'pitch', title: aim, claim: `${aim} to ${bat}`, sample: d.tag < 0.9 * o.b ? `${num(d.tag)} balls with a pitch, ${years}` : sample, note: `${test ? 'average' : 'strike rate'}; below: balls${never}${flipped}`,
      about: { what: `Squares with ${min} balls or more. Blue: better than ${d.hand ? HANDS[d.hand] : 'batters'} manage off the same square${here}, in the same format and years; red: worse; grey: too little to say. A cross is a time out.` },
      svg: pitch((l, e) => {
        const q = cells[`${l},${e}`]; if (!q || q.b < min) return null; const v = test ? (q.w ? q.r / q.w : null) : 100 * q.r / q.b; const sub = num(q.b); const p = par[`${l},${e}`];
        return v == null ? { v: `${q.r}*`, sub, tone: 0 } : { v: Math.round(v), sub, outs: q.w, tone: p == null ? 0 : test ? (p > 0 && v > 0 ? shadeAverage(v, p, q.w) : 0) : shadeRate(v, p, q.b, 55) };
      }, { hand: d.hand, scale: ['below most', 'above'], label: Object.entries(cells).filter(([, q]) => q.b >= min).map(([k, q]) => `${LENGTHS[k.split(',')[1]]} ${LINES[k.split(',')[0]]}: ${q.r} off ${q.b}, ${q.w} out`).join('; ').toLowerCase().replace(/_/g, ' ').replace(/offstump/g, 'off stump') }) });
  }
  if (d.mix?.rows.some((r) => r.share != null)) add({ id: 'shots', title: `The shots ${bat} play${s}`, claim: `The shots ${bat} play${s} to ${thing}`, svg: shotCard(d.mix, cb), keys, note: `share of balls${d.mix.rows.some((r) => r.wickets && r.wickets <= 5) ? '; crosses: out' : ''}`, sample: d.mix.balls < 0.9 * o.b ? `${num(d.mix.balls)} balls with a shot, ${years}` : sample });
  if (d.outs?.reduce((t, q) => t + q[1], 0) > 1) add({ id: 'outs', title: `How ${bat} get${s} out`, svg: bars(d.outs.slice(0, 6).map(([k, v]) => ({ n: k, v, c: k === 'Run out' ? 'lo' : 'bad' })), { label: d.outs.map(([k, v]) => `${k} ${v}`).join(', ') }), note: 'times out' });
  return cards.map((k) => ({ ...k, who, score: ['matchup', 'field', 'edge'].includes(k.id) || (k.keys || []).length > 2 ? null : [`${num(o.r)} off ${num(o.b)}`, `${num(o.w)} out`] }));
};
