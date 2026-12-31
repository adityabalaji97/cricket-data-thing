import { INK, clamp, num, ordinal, outs, sign, svg, text } from './kit';
import { call } from './names';

/** The Matchups page's own drawings (matchupCards.js decides what goes in them). Same rules as kit.js: strings, no state, colours as CSS variables. */
const f1 = (v) => v.toFixed(1);
export const LUCK = 0.025; // bold only when luck alone would do it less often than this
const FROM = 118; const TO = 366;
/** One line a row, every number on its own marker: the white bar is this matchup, a dot each for what the two sides are used to. `cb`: the second dot's colour.
    rows: [{name, o, a, b, X, f, under, sub, crosses}]; under: they meet it less than this, so the bar is hollow. */
const tracks = (rows, cb, label) => {
  const H = 56;
  return svg(`0 0 380 ${rows.length * H}`, rows.map(({ name, o, a, b, X, f, under, sub, crosses }, i) => {
    const y = i * H; const near = a != null && b != null && Math.abs(X(a) - X(b)) < 11 ? 4.5 : 0;
    const dot = (v, c) => (v == null ? '' : `<circle cx="${f1(X(v))}" cy="${y + 28 + (c === 'good' ? -near : near)}" r="${near ? 5 : 6.5}" fill="var(--${c})" stroke="var(--card)" stroke-width="2"/>`);
    const low = [[a, 'good'], [b, cb]].filter((q) => q[0] != null).map(([v, c]) => [X(v), v, c]).sort((p, q) => p[0] - q[0]);
    if (low.length > 1) { const push = Math.max(0, 40 - (low[1][0] - low[0][0])) / 2; low[0][0] -= push; low[1][0] += push; }
    const at = X(o ?? under); const ink = (c) => (c === 'lo' ? 'lo' : `${c}-t`);
    return text(0, y + (sub ? 26 : 33), name, INK, 14.5) + (sub ? text(0, y + 43, sub, '', 13.9) : '') + (crosses ? outs(76 + Math.min(crosses, 4) * 4.5, y + 38.5, crosses, 36) : '') + text(f1(Math.min(at, 362)), y + 14, o == null ? `<${f(Math.ceil(under))}` : f(o), `text-anchor="middle" ${INK}`, 16)
      + `<line x1="${FROM}" x2="${TO}" y1="${y + 28}" y2="${y + 28}" stroke="var(--line)" stroke-width="2"/>${dot(a, 'good')}${dot(b, cb)}`
      + (o == null ? `<rect x="${f1(at - 3)}" y="${y + 18.5}" width="6" height="19" rx="3" fill="var(--card)" stroke="var(--ink)" stroke-width="1.8"/>` : `<path d="M${f1(at)} ${y + 20}v16" stroke="var(--ink)" stroke-width="4" stroke-linecap="round"/>`)
      + low.map(([x, v, c]) => text(f1(x), y + 49, f(v), `text-anchor="middle" font-weight="600" style="fill:var(--${ink(c)})"`)).join('');
  }).join(''), label);
};
const MEASURES = [['av', 'Average', 1, '', 16], ['sr', 'Strike rate', 0, '', 30], ['dot', 'Dots', 0, '%', 14], ['bd', 'Boundaries', 0, '%', 10], ['fs', 'False shots', 0, '%', 12], ['bw', 'Balls per out', 0, '', 14]];
export const usual = (n, cb) => tracks(MEASURES.filter(([k]) => n.o[k] != null && [n.a, n.b].every((q) => !q || q[k] != null)).map(([k, name, dp, unit, span]) => {
  const V = [n.o[k], n.a?.[k], n.b?.[k]].filter((v) => v != null); const wide = Math.max(...V) - Math.min(...V); const extra = Math.max(0, span - wide) / 2; const lo = Math.min(...V) - extra; const hi = Math.max(...V) + extra; const pad = (hi - lo) * 0.08;
  return { name, o: n.o[k], a: n.a?.[k], b: n.b?.[k], f: (v) => v.toFixed(dp) + unit, X: (v) => FROM + (v - lo + pad) / (hi - lo + 2 * pad) * (TO - FROM) };
}), cb, 'Against the usual');

const SHOT = { PULL_HOOK: 'Pull, hook', CUT: 'Cut', DRIVE: 'Drive', FLICK_GLANCE: 'Flick, glance', SWEEP: 'Sweep', REVERSE: 'Reverse', RAMP_SCOOP: 'Ramp, scoop', SLOG: 'Slog', WORK_PUSH: 'Push, dab', DEFENCE: 'Defence', LEAVE: 'Leave' };
export const shotCard = (mix, cb) => {
  const gap = (r) => (r.share == null ? mix.under / 2 : r.share); const far = (r) => Math.abs(gap(r) - r.batter) + Math.abs(gap(r) - r.bowler);
  const rows = mix.rows.filter((r) => r.share != null || r.more.some(Boolean)).sort((p, q) => q.more.filter(Boolean).length - p.more.filter(Boolean).length || far(q) - far(p)).slice(0, 7);
  const max = Math.max(...rows.flatMap((r) => [r.share || 0, r.batter, r.bowler, r.share == null ? mix.under : 0])); const X = (v) => FROM + 8 + v / max * (TO - FROM - 16);
  return tracks(rows.map((r) => ({ name: SHOT[r.shot], o: r.share, a: r.batter, b: r.bowler, under: mix.under, sub: r.runs == null ? '' : r.runs > 999 ? `${num(r.runs)} runs` : `${r.runs} off ${r.balls}`, crosses: r.wickets > 5 ? 0 : r.wickets, X, f: (v) => `${Math.round(v)}%` })), cb, 'Shots');
};
export const byYear = (years) => {
  const all = []; const gapsIn = years[years.length - 1].year - years[0].year + 1 - years.length; if (gapsIn > 3) all.push(...years); else for (let y = years[0].year; y <= years[years.length - 1].year; y += 1) all.push(years.find((q) => q.year === y) || { year: y, runs: 0, balls: 0, wickets: 0 });
  const max = Math.max(...all.map((y) => y.runs), 1); const most = Math.max(...all.map((y) => y.wickets)); const w = 372 / all.length; const step = Math.min(13, 60 / Math.max(1, most)); const many = all.length > 9;
  return svg('0 0 380 206', `<line x1="4" x2="376" y1="166" y2="166" stroke="var(--ring)"/>${all.map((y, i) => {
    const x = 4 + i * w + w / 2; const h = y.balls ? Math.max(2, y.runs / max * 82) : 0; const bw = Math.min(34, w - 5);
    let s = !y.balls ? text(f1(x), 160, '–', 'text-anchor="middle"') : `<rect x="${f1(x - bw / 2)}" width="${f1(bw)}" y="${f1(166 - h)}" height="${f1(h)}" rx="3" fill="var(--good)"/>${text(f1(x), f1(161 - h), y.runs, `text-anchor="middle" ${INK}`, many ? 13 : 14)}`;
    for (let k = 0; k < y.wickets; k += 1) s += `<path d="M${f1(x - 4)} ${f1(138 - h - k * step)}l8 8m0 -8l-8 8" stroke="var(--ink)" stroke-width="2.2" stroke-linecap="round"/>`;
    return s + (many && i % 2 ? '' : text(f1(x), 184, `’${String(y.year).slice(2)}`, 'text-anchor="middle"', 13.9)) + (y.balls ? text(f1(x), 201, y.balls, 'text-anchor="middle"', 13.9) : '');
  }).join('')}`, 'Year by year');
};

/** Who comes out ahead: right (blue) is the batter's, left (red) the bowler's; the thin line is how far luck could move it, and a bar it crosses is faded.
    rows: [{n, sub, v, e, t}], or {mid} for the ones left out between the two ends. */
const EH = 48; const go = (y) => `<path class="hs-go" d="M370 ${y - 5}l5 5l-5 5" fill="none" stroke="var(--med)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;
export const edge = (rows) => {
  const R = rows.filter((r) => !r.mid); const M = Math.max(...R.map((r) => Math.abs(r.v)), 0.1); const c = 262; const k = 52 / M; let y = 0;
  const body = rows.map((r) => {
    if (r.mid) { const s = `<line x2="380" y1="${y + 24}" y2="${y + 24}" stroke="var(--line)" stroke-dasharray="3 4"/>${text(0, y + 28, r.mid, 'style="paint-order:stroke;stroke:var(--card);stroke-width:10px"', 13.9)}`; y += EH; return s; }
    const w = Math.abs(r.v) * k; const up = r.v >= 0; const sure = !r.e || Math.abs(r.v) > r.e; const end = c + (up ? w + 6 : -w - 6); const top = y; y += EH;
    const lo = clamp(c + (r.v - r.e) * k, 176, 352); const hi = clamp(c + (r.v + r.e) * k, 176, 352);
    const x0 = r.in ? 16 : 0; return text(x0, top + 20, r.n, INK, 14.5) + text(x0, top + 37, r.sub, '', 13.9) + `<rect x="${f1(up ? c : c - w)}" y="${top + 9}" width="${f1(Math.max(2, w))}" height="14" rx="3" fill="var(--${up ? 'good' : 'bad'})" opacity="${sure ? 1 : 0.38}"/>${r.e ? `<path d="M${f1(lo)} ${top + 34}H${f1(hi)}" stroke="var(--${sure ? 'ink' : 'lo'})" stroke-width="${sure ? 2 : 1.5}" stroke-linecap="round"/><circle cx="${f1(c + r.v * k)}" cy="${top + 34}" r="3" fill="var(--${sure ? 'ink' : 'lo'})"/>` : ''}${text(f1(end), top + 21, r.t, `text-anchor="${up ? 'start' : 'end'}" ${INK}`, 14)}${r.open === null ? '' : go(top + 24)}`;
  }).join('');
  return svg(`0 0 380 ${y}`, `<line x1="${c}" x2="${c}" y1="0" y2="${y}" stroke="var(--ring)" stroke-width="1.5"/>${body}`, R.map((r) => `${r.n} ${r.t}`).join(', '));
};
/** Tests: times out against the times his average would expect for those runs. Right (blue) is fewer than expected, left (red) more. */
export const outsRows = (rows) => {
  const M = Math.max(...rows.filter((r) => !r.mid).map((r) => Math.abs(r.v)), 1); const c = 272; const k = 74 / M;
  return svg(`0 0 380 ${rows.length * EH}`, rows.map((r, i) => {
    const y = i * EH; if (r.mid) return `<line x2="380" y1="${y + 24}" y2="${y + 24}" stroke="var(--line)" stroke-dasharray="3 4"/>${text(0, y + 28, r.mid, 'style="paint-order:stroke;stroke:var(--card);stroke-width:10px"', 13.9)}`;
    const sure = r.p < LUCK; const up = r.v >= 0; const w = Math.max(2, Math.abs(r.v) * k);
    return text(0, y + 20, r.n, INK, 14.5) + text(0, y + 37, r.sub, '', 13.9) + `<line x1="${c}" x2="${c}" y1="${y + 22}" y2="${y + 40}" stroke="var(--ring)" stroke-width="1.5"/><rect x="${f1(up ? c : c - w)}" y="${y + 25}" width="${f1(w)}" height="12" rx="3" fill="var(--${up ? 'good' : 'bad'})" opacity="${sure ? 1 : 0.38}"/>${text(c, y + 17, r.t, `text-anchor="middle" ${sure ? 'font-weight="600"' : ''} style="fill:var(--${sure ? 'ink' : 'med'});paint-order:stroke;stroke:var(--card);stroke-width:6px"`, 13.5)}${go(y + 30)}`;
  }).join(''), rows.filter((r) => !r.mid).map((r) => `${r.n}: ${r.t}`).join('; '));
};
/** Bars by type, the ones under pace and spin set in; under five outs there is no average to draw, under twenty it is faded. */
export const typeBars = (rows, fmt) => { const max = Math.max(...rows.map((r) => r.v || 0), 1); return svg(`0 0 380 ${rows.length * 46}`, rows.map((r, i) => { const y = i * 46; const x = r.in ? 18 : 0;
  return `<text x="${x}" y="${y + 17}" font-size="${r.in ? 14 : 15}" ${INK}>${r.n}<tspan dx="7" font-size="12.5" font-weight="400" style="fill:var(--med)">${r.sub}</tspan></text>${text(364, y + 17, r.v == null ? r.few : fmt(r.v), `text-anchor="end" ${r.v == null ? '' : INK}`, r.v == null ? 13 : 15)}${go(y + 17)}${r.v == null ? '' : `<rect x="${x}" y="${y + 24}" width="${f1(Math.max(2, r.v / max * (364 - x)))}" height="9" rx="3" fill="var(--a)" opacity="${r.sure ? 1 : 0.4}"/>`}`; }).join(''), rows.map((r) => r.n).join(', ')); };

/** Everyone who has faced it: scoring across, lasting up. The cross is how far his own figures could be luck. */
export const map = (field, fmt, name) => {
  const t = fmt === 'T20'; const R = field.rows; const most = Math.max(...R.filter((q) => q.bw).map((q) => q.bw));
  const x = (q) => (t ? q.raa : q.sr); const y = (q) => (t ? q.waa : Math.log(q.bw || most * 1.15)); const him = R.find((q) => q.me);
  const xs = R.map(x); const ys = R.map(y); const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const X = (v) => 16 + (v - x0) / ((x1 - x0) || 1) * 344; const Y = (v) => 264 - (v - y0) / ((y1 - y0) || 1) * 232;
  const twice = {}; R.forEach((q) => { const l = call(q.n); twice[l] = (twice[l] || 0) + 1; }); const say = (q) => (twice[call(q.n)] > 1 && !call(q.n).includes(' ') ? `${q.n[0]} ${call(q.n)}` : call(q.n));
  const boxes = R.map((q) => [X(x(q)) - 6, Y(y(q)) - 6, X(x(q)) + 6, Y(y(q)) + 6]); const clear = (b) => b[0] >= 0 && b[2] <= 380 && b[1] >= 2 && b[3] <= 278 && !boxes.some((o) => o[0] < b[2] && o[2] > b[0] && o[1] < b[3] && o[3] > b[1]);
  const mid = (a) => { const s = [...a].sort((p, q) => p - q); return s[Math.floor(s.length / 2)]; }; const [mx, my] = [mid(xs), mid(ys)];
  const far = (q) => ((x(q) - mx) / (x1 - x0)) ** 2 + ((y(q) - my) / (y1 - y0)) ** 2;
  const label = (q, big) => {
    const g = big ? 14 : 10; const w = (big ? name : say(q)).length * (big ? 8.6 : 6.9); const [px, py] = [X(x(q)), Y(y(q))];
    for (const [tx, ty, s] of [[px + g, py + 5, 0], [px - g - w, py + 5, 0], [px - w / 2, py - g - 1, 0], [px - w / 2, py + g + 11, 0]]) { const b = [tx, ty - 11, tx + w, ty + 3]; if (clear(b) || (big && s === 0 && b[0] >= 0 && b[2] <= 380 && tx === px + g)) { boxes.push(b); return text(f1(tx), f1(ty), big ? name : say(q), big ? 'font-weight="600" style="fill:var(--ink);paint-order:stroke;stroke:var(--card);stroke-width:5px"' : '', big ? 16 : 13); } }
    return '';
  };
  const hx = 196 * ((t ? him.sda : him.sd) || 1.75) / Math.sqrt(him.b); const spanY = t ? [him.waa - 196 * Math.sqrt(him.w + 0.5) / him.b, him.waa + 196 * Math.sqrt(him.w + 0.5) / him.b] : him.w ? [Math.log(him.bw) - 1.96 / Math.sqrt(him.w), Math.log(him.bw) + 1.96 / Math.sqrt(him.w)] : null;
  const cx = (v) => clamp(X(v), 4, 376); const cy = (v) => clamp(Y(v), 6, 276);
  const cross = `<line x1="${f1(cx(x(him) - hx))}" x2="${f1(cx(x(him) + hx))}" y1="${f1(Y(y(him)))}" y2="${f1(Y(y(him)))}" stroke="var(--accent)" stroke-width="2" opacity=".6"/>${spanY ? `<line x1="${f1(X(x(him)))}" x2="${f1(X(x(him)))}" y1="${f1(cy(spanY[0]))}" y2="${f1(cy(spanY[1]))}" stroke="var(--accent)" stroke-width="2" opacity=".6"/>` : ''}`;
  const vx = t ? sign(mx, 0) : Math.round(mx); const vy = t ? sign(my, 1) : `out 1 in ${Math.round(Math.exp(my))}`; const side = X(x(him)) < 150 ? 1 : 0; boxes.push([X(mx) - 4, 0, X(mx) + 78, 18], [side ? 264 : 0, Y(my) - 18, side ? 380 : 116, Y(my) - 2], [X(x(him)) - 12, Y(y(him)) - 12, X(x(him)) + 12, Y(y(him)) + 12]);
  const mids = text(f1(X(mx) + 4), 14, `middle: ${vx}`, '', 13.9) + text(side ? 376 : 4, f1(Y(my) - 5), `middle: ${vy}`, `text-anchor="${side ? 'end' : 'start'}" style="paint-order:stroke;stroke:var(--card);stroke-width:9px"`, 13.9);
  const own = label(him, true); const others = [...R].filter((q) => q !== him).sort((p, q) => far(q) - far(p)).slice(0, 12).map((q) => label(q)).join('') + mids;
  return svg('0 0 380 306', `<line x1="${f1(X(mx))}" x2="${f1(X(mx))}" y1="8" y2="278" stroke="var(--line)" stroke-dasharray="3 4"/><line x1="4" x2="376" y1="${f1(Y(my))}" y2="${f1(Y(my))}" stroke="var(--line)" stroke-dasharray="3 4"/>${R.filter((q) => q !== him).map((q) => `<circle cx="${f1(X(x(q)))}" cy="${f1(Y(y(q)))}" r="4.5" fill="var(--lo)" opacity=".6"/>`).join('')}${cross}${others}<circle cx="${f1(X(x(him)))}" cy="${f1(Y(y(him)))}" r="8" fill="var(--accent)" stroke="var(--card)" stroke-width="2"/>${own}${text(376, 300, 'scores faster →', 'text-anchor="end"')}${text(4, 300, '↑ lasts longer')}`, `${name} among ${R.length}`);
};
export const rankRows = (field, fmt) => {
  const T = field.rows.filter((q) => q.top); const him = T.find((q) => q.me); if (!him) return null; const t = fmt === 'T20';
  const M = t ? [['Impact per 100 balls', 'im', (v) => sign(v, 1)], ['RAA per 100 balls', 'raa', (v) => sign(v, 1)], ['WAA per 100 balls', 'waa', (v) => sign(v, 1)], ['Strike rate', 'sr', (v) => Math.round(v)], ['Average', 'av', (v) => v.toFixed(1)]]
    : [...(fmt === 'TEST' ? [] : [['Strike rate', 'sr', (v) => Math.round(v)]]), ['Average', 'av', (v) => v.toFixed(1)], ['Balls per dismissal', 'bw', (v) => Math.round(v)], ...(fmt === 'TEST' ? [['Strike rate', 'sr', (v) => Math.round(v)]] : [])];
  const val = (q, k) => (q[k] == null ? Infinity : q[k]); const r = him.w ? 1.96 / Math.sqrt(him.w) : 0; const n = Math.sqrt(him.b);
  const span = { sr: 196 * (him.sd || 1.75) / n, raa: 196 * (him.sda || 1.75) / n, im: 196 * (him.sdi || 2.2) / n, waa: 196 * Math.sqrt(him.w + 0.5) / him.b, av: (him.av || 0) * r, bw: (him.bw || 0) * r };
  const at = (k, v) => 1 + T.filter((q) => q !== him && val(q, k) > v).length;
  return M.map(([nm, k, f]) => [nm, him[k] == null ? 'never out' : f(him[k]), at(k, val(him, k)), T.length, him[k] == null ? null : [at(k, him[k] + span[k]), at(k, him[k] - span[k])]]);
};
export const rankPic = (rows) => svg(`0 0 380 ${rows.length * 50 - 8}`, rows.map(([n, v, r, of, band], i) => { const y = i * 50; const X = (k) => 8 + (of - k) / Math.max(1, of - 1) * 364; return text(0, y + 15, n, INK, 15) + text(380, y + 15, `${v}, ${ordinal(r)} of ${of}`, 'text-anchor="end"') + `<line x1="8" x2="372" y1="${y + 30}" y2="${y + 30}" stroke="var(--line)" stroke-width="6" stroke-linecap="round"/>${band ? `<line x1="${f1(X(band[1]))}" x2="${f1(X(band[0]))}" y1="${y + 30}" y2="${y + 30}" stroke="var(--accent)" stroke-width="6" stroke-linecap="round" opacity=".4"/>` : ''}<circle cx="${f1(X(r))}" cy="${y + 30}" r="8" fill="var(--accent)" stroke="var(--card)" stroke-width="2"/>`; }).join(''), rows.map((r) => `${r[0]} ${r[2]} of ${r[3]}`).join(', '));

/** Hundreds of boundaries make a solid disc: thinner, fainter lines, so the busy directions are the strong ones. */
export const thinned = (s, shots) => [[4, shots.filter((q) => q[2] >= 4 && q[2] < 6).length, 140], [6, shots.filter((q) => q[2] >= 6).length, 90]].reduce((t, [k, n, most]) => (n <= most ? t : t.replace(new RegExp(`(stroke="var\\(--r${k}\\)" stroke-width=")[\\d.]+(" stroke-opacity=")1`), `$1${n > 400 ? 1 : 1.3}$2${Math.max(0.1, most / n).toFixed(2)}`)), s);
