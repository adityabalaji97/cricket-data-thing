import React from 'react';
import { createPortal } from 'react-dom';
import Card from './Card';
import { useSheet } from './useSheet';

/** One card over the page, with whatever belongs under it: who could fill a role an IPL side is short in, a Test's session or a player's match. */
const FitSheet = ({ card, look, onShare, onClose, children }) => {
  const { sheet, close } = useSheet(onClose);
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label={card.title}>
      <div className="hs-sheet hs-fit" ref={sheet}>
        <button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button>
        <Card card={card} onShare={onShare} />
        {children}
      </div>
    </div>, document.body);
};

export default FitSheet;
