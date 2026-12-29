import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { track } from '../../utils/analytics';
import { cardPng } from './picture';
import { useSheet } from './useSheet';

/** One card as a picture to post: the phone's share sheet where it takes images, otherwise a download, otherwise the picture to hold. */
const ShareSheet = ({ card, name, look, link, onClose, kind = 'venue_card' }) => {
  const [wide, setWide] = useState(false);
  const [say, setSay] = useState(null);
  const [made, setMade] = useState(null);
  const { sheet, close } = useSheet(onClose);

  const send = async () => {
    track('share', { kind, card: card.id });
    setSay('Making it…');
    try {
      const blob = await cardPng(sheet.current.querySelector('.hs-sc'));
      const file = new File([blob], `hindsight-${card.id}.png`, { type: 'image/png' });
      if (navigator.canShare?.({ files: [file] })) {
        try { await navigator.share({ files: [file], text: link }); setSay(null); return; } catch (e) { if (e?.name === 'AbortError') { setSay(null); return; } }
      }
      const url = URL.createObjectURL(blob); setMade(url);
      const a = Object.assign(document.createElement('a'), { href: url, download: file.name }); a.click(); setSay('Saved');
    } catch { setSay('That didn’t work'); }
    setTimeout(() => setSay(null), 1800);
  };
  useEffect(() => () => { if (made) URL.revokeObjectURL(made); }, [made]);

  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label={`Share: ${card.title}`}>
      <div className="hs-sheet" ref={sheet}>
        <button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button>
        {made ? <img className="hs-made" src={made} alt={card.claim} /> : (
          <div className={`hs-box${wide ? ' wide' : ''}`}>
            <div className="hs-sc">
              <i>{name}</i>
              <h2>{card.claim}</h2>
              {card.score && <div className="hs-score"><b>{card.score[0]}</b><span>{card.score[1]}</span></div>}
              <div className="hs-pic" dangerouslySetInnerHTML={{ __html: card.svg }} />
              {card.keys ? <div className="hs-keys">{card.keys.map((w) => <span key={w.name || w} className={w.mark}>{w.name || w}</span>)}<em>{card.note}</em></div> : <p>{card.note}</p>}
              <footer><b>hindsightcricket.com</b><span>{card.sample}<br />Data: Ganjoo &amp; TechRadar, Cricsheet</span></footer>
            </div>
          </div>
        )}
        {made && <p className="hs-hold">Or press and hold the picture</p>}
        <div className="hs-acts">
          <button type="button" className="hs-btn on" onClick={send}>{say || 'Share'}</button>
          {[['Tall', false], ['Wide', true]].map(([w, v]) => (
            <button key={w} type="button" className="hs-btn" aria-pressed={wide === v} onClick={() => { setMade(null); setWide(v); }}>{w}</button>
          ))}
        </div>
      </div>
    </div>, document.body);
};

export default ShareSheet;
