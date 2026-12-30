import { INK, clamp, esc, svg, text } from './kit';

/** The player page's own drawings (playerCards.js decides what goes in them). Same rules as kit.js: strings, no state, colours as CSS variables. */

const f1 = (v) => v.toFixed(1); const mid = 'text-anchor="middle"'; const end = 'text-anchor="end"';

/** A player among their peers: better is right and up. me: {x, y, ex, ey, name}, peers: [[x, y]], words: {right, up}; hollow: too few balls to be sure. */
export const cloud = (me, peers, words, { hollow, label, flipX, flipY } = {}) => {
  const W = 380; const T = 26; const B = 262; const q = (list, p) => { const s = [...list].sort((a, b) => a - b); return s[Math.floor((s.length - 1) * p)]; };
  const xs = peers.map((p) => p[0]); const ys = peers.map((p) => p[1]);
  const range = (list, v, flip) => { let lo = Math.min(q(list, 0.03), v); let hi = Math.max(q(list, 0.97), v); const pad = (hi - lo) * 0.07; lo -= pad; hi += pad; return flip ? [hi, lo] : [lo, hi]; };
  const [x0, x1] = range(xs, me.x, flipX); const [y0, y1] = range(ys, me.y, flipY);
  const X = (v) => clamp(8 + (v - x0) / (x1 - x0) * (W - 16), 5, W - 5); const Y = (v) => clamp(B - 6 - (v - y0) / (y1 - y0) * (B - T - 12), T + 3, B - 3);
  const mx = X(q(xs, 0.5)); const my = Y(q(ys, 0.5)); const show = words.show || ((v) => v.toFixed(0)); const cx = X(me.x); const cy = Y(me.y); const left = cx > 250; const up = cy > T + 40;
  return svg(`0 0 ${W} 284`, `<rect y="${T}" width="${W}" height="${B - T}" rx="6" fill="var(--field)"/><line x1="${f1(mx)}" x2="${f1(mx)}" y1="${T}" y2="${B}" stroke="var(--ring)" stroke-dasharray="3 4"/><line x1="0" x2="${W}" y1="${f1(my)}" y2="${f1(my)}" stroke="var(--ring)" stroke-dasharray="3 4"/>`
    + peers.map(([x, y]) => `<circle cx="${f1(X(x))}" cy="${f1(Y(y))}" r="3.2" fill="var(--lo)" opacity=".5"/>`).join('')
    + `<path d="M${f1(X(me.x - me.ex))} ${f1(cy)}H${f1(X(me.x + me.ex))}M${f1(cx)} ${f1(Y(me.y - me.ey))}V${f1(Y(me.y + me.ey))}" stroke="var(--r2)" stroke-width="3" stroke-linecap="round" opacity=".55"/>`
    + `<circle cx="${f1(cx)}" cy="${f1(cy)}" r="9" fill="var(--${hollow ? 'field' : 'r2'})" stroke="var(--${hollow ? 'r2' : 'card'})" stroke-width="${hollow ? 3 : 2}"/>`
    + `<text x="${f1(cx + (left ? -14 : 14))}" y="${f1(cy + (up ? -12 : 24))}" font-size="17" font-weight="600" ${left ? end : ''} style="fill:var(--ink);paint-order:stroke;stroke:var(--field);stroke-width:5px">${esc(me.name)}</text>`
    + text(0, 16, `${words.up} ↑`) + text(W, 280, `${words.right} →`, end) + text(f1(clamp(mx, 60, W - 60)), cy < (T + B) / 2 ? B - 7 : T + 14, `middle ${show(q(xs, 0.5), 'x')}`, `${mid} style="paint-order:stroke;stroke:var(--field);stroke-width:4px"`, 14.2) + text(4, f1(my - 5), `middle ${show(q(ys, 0.5), 'y')}`, 'style="paint-order:stroke;stroke:var(--field);stroke-width:4px"', 14.2), label);
};

/** One player against the usual, a row each, better to the right: a dot with how far luck could move it, and a tick for everyone. rows: [{n, sub, v, e, mid, t, few}]; low: less is better. */
export const stand = (rows, { low, label, usual } = {}) => {
  const all = rows.flatMap((r) => [r.v, r.mid, ...(r.e && !r.few ? [r.v - r.e, r.v + r.e] : [])]).filter((v) => v != null); let lo = Math.min(...all); let hi = Math.max(...all); const pad = (hi - lo) * 0.1 || 1; lo -= pad; hi += pad;
  const X = (v) => { const k = clamp((v - lo) / (hi - lo), 0, 1); // a band that runs on is cut square at the edge
    return 128 + (low ? 1 - k : k) * 192; };
  return svg(`0 0 380 ${rows.length * 44}`, rows.map((r, i) => {
    const y = i * 44 + 22; const a = X(r.v - (r.e || 0)); const b = X(r.v + (r.e || 0));
    return text(0, y - 1, r.n, INK, 14.5) + (r.sub ? text(0, y + 15, r.sub, '', 14.2) : '') + `<line x1="128" x2="320" y1="${y}" y2="${y}" stroke="var(--line)" stroke-width="2"/>`
      + (r.e ? `<rect x="${f1(Math.min(a, b))}" width="${f1(Math.abs(b - a))}" y="${y - 5}" height="10" rx="5" fill="var(--r2)" opacity=".28"/>` : '')
      + (r.mid == null ? '' : `<line x1="${f1(X(r.mid))}" x2="${f1(X(r.mid))}" y1="${y - 11}" y2="${y + 11}" stroke="var(--ink)" stroke-width="2.4"/>`)
      + `<circle cx="${f1(X(r.v))}" cy="${y}" r="7" fill="var(--${r.few ? 'card' : 'r2'})" stroke="var(--${r.few ? 'r2' : 'card'})" stroke-width="${r.few ? 2.6 : 2}"/>` + text(380, y + 5, r.t, `${end} ${INK}`, 15);
  }).join(''), label);
};

/** The last few games, oldest first: a column each, coloured by whether they helped the side win. rows: [{top, v, h, tone}]. */
export const lately = (rows, label) => {
  const w = 380 / rows.length; const max = Math.max(...rows.map((r) => r.h), 1);
  return svg('0 0 380 156', `<line x1="0" x2="380" y1="122" y2="122" stroke="var(--ring)"/>${rows.map((r, i) => {
    const x = i * w + w / 2; const h = Math.max(3, r.h / max * 92); const c = r.tone == null ? 'r2' : r.tone > 0.01 ? 'good' : r.tone < -0.01 ? 'bad' : 'lo';
    return `<rect x="${f1(x - 15)}" width="30" y="${f1(122 - h)}" height="${f1(h)}" rx="3" fill="var(--${c})"/>${text(f1(x), f1(115 - h), r.top, `${mid} ${INK}`, 14.5)}${text(f1(x), 139, r.v, mid, 14.2)}${text(f1(x), 154, r.under, mid, 14.2)}`;
  }).join('')}`, label);
};
