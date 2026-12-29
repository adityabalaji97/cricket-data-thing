const WIDTH = 1080;

/** The share card (a .hs-sc element) as a PNG, 1080 wide: the chart without its words, then every word in the page's own fonts. */
export const cardPng = async (card) => {
  await (document.fonts?.ready || Promise.resolve());
  const R = card.getBoundingClientRect(); const k = WIDTH / R.width; const css = getComputedStyle(card);
  const canvas = document.createElement('canvas'); canvas.width = WIDTH; canvas.height = Math.round(R.height * k);
  const g = canvas.getContext('2d'); g.fillStyle = css.backgroundColor; g.fillRect(0, 0, canvas.width, canvas.height);
  const at = (x, y) => [(x - R.left) * k, (y - R.top) * k];

  const art = card.querySelector('svg'); const box = art.getBoundingClientRect(); const copy = art.cloneNode(true);
  copy.querySelectorAll('text,.hs-go').forEach((t) => t.remove()); // the arrows that open a row are for the page only
  copy.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); copy.setAttribute('width', box.width * k); copy.setAttribute('height', box.height * k);
  const source = new XMLSerializer().serializeToString(copy).replace(/var\((--[\w-]+)\)/g, (_, v) => css.getPropertyValue(v).trim());
  const image = new Image();
  await new Promise((ok, fail) => { image.onload = ok; image.onerror = fail; image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(source)}`; });
  g.drawImage(image, ...at(box.left, box.top), box.width * k, box.height * k);

  art.querySelectorAll('text').forEach((t) => {
    const m = t.getScreenCTM(); const walk = document.createTreeWalker(t, NodeFilter.SHOW_TEXT); let from = 0;
    while (walk.nextNode()) {
      const node = walk.currentNode; if (!node.data) continue;
      const st = getComputedStyle(node.parentElement); const lone = t.childNodes.length === 1 ? st.textAnchor : 'start'; const last = from + node.data.length - 1;
      // Placed by its own anchor: a canvas has no fixed-width figures, so the text can come out narrower than on the page.
      const a = t.getStartPositionOfChar(from); const z = t.getEndPositionOfChar(last); const p = { x: lone === 'end' ? z.x : lone === 'middle' ? (a.x + z.x) / 2 : a.x, y: a.y }; from = last + 1;
      g.font = `${st.fontWeight} ${parseFloat(st.fontSize) * m.a * k}px ${st.fontFamily}`; g.textBaseline = 'alphabetic'; g.textAlign = { end: 'right', middle: 'center' }[lone] || 'left';
      const [x, y] = at(p.x * m.a + m.e, p.y * m.d + m.f);
      if (st.stroke !== 'none' && parseFloat(st.strokeWidth)) { g.strokeStyle = st.stroke; g.lineWidth = parseFloat(st.strokeWidth) * m.a * k; g.lineJoin = 'round'; g.strokeText(node.data, x, y); }
      g.fillStyle = st.fill; g.fillText(node.data, x, y);
    }
  });

  // The words around the chart, line by line where the browser broke them.
  const walk = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const node = walk.currentNode; const el = node.parentElement;
    if (!node.data.trim() || el.closest('svg')) continue;
    const st = getComputedStyle(el); const size = parseFloat(st.fontSize) * k; const range = document.createRange();
    g.font = `${st.fontWeight} ${size}px ${st.fontFamily}`; g.fillStyle = st.color; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
    let line = ''; let first = null;
    const flush = () => {
      if (!line.trim()) return;
      const box2 = g.measureText(line); const [x, y] = at(first.left, first.top + first.height / 2);
      g.fillText(line.trimEnd(), x, y + (box2.fontBoundingBoxAscent - box2.fontBoundingBoxDescent) / 2);
    };
    for (let i = 0; i < node.data.length; i += 1) {
      range.setStart(node, i); range.setEnd(node, i + 1); const b = range.getBoundingClientRect();
      if (!b.width) continue;
      if (!first || Math.abs(b.top - first.top) > 4) { flush(); line = ''; first = b; }
      line += node.data[i];
    }
    flush();
  }
  card.querySelectorAll('.hs-keys span').forEach((s) => { // the coloured spots are drawn by CSS
    const b = s.getBoundingClientRect(); const dot = getComputedStyle(s, '::before'); const r = parseFloat(dot.width) / 2; const h = parseFloat(dot.height) / 2;
    const [x, y] = at(b.left + r, b.top + b.height / 2); g.beginPath(); g.fillStyle = dot.backgroundColor;
    if (h > r) g.rect(x - r * k, y - h * k, 2 * r * k, 2 * h * k); else g.arc(x, y, r * k, 0, 7);
    g.fill();
  });
  return new Promise((ok) => { canvas.toBlob(ok, 'image/png'); });
};
