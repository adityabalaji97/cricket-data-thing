import { useEffect, useRef } from 'react';

/** A sheet over the page: the page behind it stays still, Tab stays inside, Escape closes it, and focus goes back where it came from. */
export const useSheet = (onClose) => {
  const sheet = useRef(null); const close = useRef(null);
  useEffect(() => {
    const from = document.activeElement; const was = document.body.style.overflow; document.body.style.overflow = 'hidden'; close.current.focus();
    const key = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key !== 'Tab') return;
      const stops = [...sheet.current.querySelectorAll('button,a')]; const end = e.shiftKey ? stops[0] : stops[stops.length - 1];
      if (document.activeElement === end) { e.preventDefault(); (e.shiftKey ? stops[stops.length - 1] : stops[0]).focus(); }
    };
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('keydown', key); document.body.style.overflow = was; if (from?.focus) from.focus({ preventScroll: true }); };
  }, [onClose]);
  return { sheet, close };
};
