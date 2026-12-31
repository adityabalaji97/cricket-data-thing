import { useEffect, useSyncExternalStore } from 'react';

const KEY = 'hs-look';
const FONTS = 'https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@700&family=Instrument+Sans:wght@400;500;600&family=Big+Shoulders+Display:wght@800&display=swap';
const BACK = { book: '#e9efec', night: '#07171c' }; // --bg in look.css

export const readLook = () => {
  try { return window.localStorage.getItem(KEY) === 'book' ? 'book' : 'night'; } catch { return 'night'; }
};

export const loadLookFonts = () => {
  if (document.getElementById('hs-fonts')) return;
  document.head.appendChild(Object.assign(document.createElement('link'), { id: 'hs-fonts', rel: 'stylesheet', href: FONTS }));
};

export const lookColour = (look) => BACK[look];

// One look for the whole screen: the switch is in the top bar and the pages follow it.
let current = null; const ears = new Set();
const now = () => { if (!current) current = readLook(); return current; };
const listen = (f) => { ears.add(f); return () => ears.delete(f); };
export const flipLook = () => {
  current = now() === 'night' ? 'book' : 'night';
  try { window.localStorage.setItem(KEY, current); } catch { /* private window: the switch still works for this visit */ }
  ears.forEach((f) => f());
};
export const useLookNow = () => useSyncExternalStore(listen, now);

/**
 * Scorebook ('book', light) or Floodlit ('night', dark), kept on this device. Dark until someone switches, because some
 * pages are still dark only; once every page has both looks this can follow the phone's own setting.
 */
export const useLook = () => {
  const look = useLookNow();
  useEffect(loadLookFonts, []);
  // The page colour runs to the edges of the screen, and goes back when the page is left.
  useEffect(() => {
    const was = [document.documentElement.style.backgroundColor, document.body.style.backgroundColor];
    document.documentElement.style.backgroundColor = BACK[look]; document.body.style.backgroundColor = BACK[look];
    document.body.dataset.hs = look; document.documentElement.classList.remove('look', 'book'); // index.html's first paint
    return () => { delete document.body.dataset.hs; [document.documentElement.style.backgroundColor, document.body.style.backgroundColor] = was; };
  }, [look]);
  return [look];
};
