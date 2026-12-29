import React from 'react';
import { createPortal } from 'react-dom';
import Card from './Card';
import { useSheet } from './useSheet';

/** Who could fill one role an IPL side is short in (GET /team-squad, fits): the card teamCards.js draws for it, over the page. */
const FitSheet = ({ card, look, onShare, onClose }) => {
  const { sheet, close } = useSheet(onClose);
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label={card.title}>
      <div className="hs-sheet hs-fit" ref={sheet}>
        <button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button>
        <Card card={card} onShare={onShare} />
      </div>
    </div>, document.body);
};

export default FitSheet;
