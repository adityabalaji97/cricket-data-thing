import React, { useLayoutEffect, useRef } from 'react';

/** Cards of different heights without holes: each keeps its own height and goes to the shortest column, in order. One column is plain flow. */
const Stack = ({ children }) => {
  const box = useRef(null);
  useLayoutEffect(() => {
    const el = box.current; if (!el || typeof ResizeObserver === 'undefined') return undefined;
    const lay = () => {
      [...el.children].forEach((k) => Object.assign(k.style, { gridArea: '', marginTop: '' })); // a card's old column would count as one
      const tops = getComputedStyle(el).gridTemplateColumns.split(' ').map(() => 0);
      [...el.children].map((k) => [k, k.offsetHeight]).forEach(([k, h]) => {
        if (tops.length < 2) return;
        const c = tops.findIndex((t) => t <= Math.min(...tops) + 8);
        Object.assign(k.style, { gridArea: `1 / ${c + 1}`, marginTop: `${tops[c]}px` }); tops[c] += h + 12;
      });
    };
    lay(); const watch = new ResizeObserver(lay); watch.observe(el); [...el.children].forEach((k) => watch.observe(k));
    return () => watch.disconnect();
  });
  return <div className="hs-grid hs-stack" ref={box}>{children}</div>;
};

export default Stack;
