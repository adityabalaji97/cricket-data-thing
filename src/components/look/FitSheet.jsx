import React from 'react';
import { createPortal } from 'react-dom';
import Card from './Card';
import { useSheet } from './useSheet';

/** A card or a few over the page, with whatever belongs under it: who could fill a role an IPL side is short in, a Test's session or a player's match. */
const FitSheet = ({ card, cards = [card], look, onShare, onClose, children }) => {
  const { sheet, close } = useSheet(onClose);
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label={cards[0].title}>
      <div className="hs-sheet hs-fit" ref={sheet}>
        <button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button>
        {cards.map((c) => <Card key={c.id} card={c} onShare={onShare} />)}
        {children}
      </div>
    </div>, document.body);
};

export default FitSheet;
