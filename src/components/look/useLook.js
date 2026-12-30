import { useCallback, useEffect, useState } from 'react';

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

/**
 * Scorebook ('book', light) or Floodlit ('night', dark), kept on this device. Dark until someone switches, because the
 * pages around it are still dark; once every page has both looks this can follow the phone's own setting.
 */
export const useLook = () => {
  const [look, setLook] = useState(readLook);
  const flip = useCallback(() => {
    setLook((was) => {
      const now = was === 'night' ? 'book' : 'night';
      try { window.localStorage.setItem(KEY, now); } catch { /* private window: the switch still works for this visit */ }
      return now;
    });
  }, []);
  useEffect(loadLookFonts, []);
  // The page colour runs to the edges of the screen, and goes back when the page is left.
  useEffect(() => {
    const was = [document.documentElement.style.backgroundColor, document.body.style.backgroundColor];
    document.documentElement.style.backgroundColor = BACK[look]; document.body.style.backgroundColor = BACK[look];
    document.body.dataset.hs = look;
    return () => { delete document.body.dataset.hs; [document.documentElement.style.backgroundColor, document.body.style.backgroundColor] = was; };
  }, [look]);
  return [look, flip];
};
