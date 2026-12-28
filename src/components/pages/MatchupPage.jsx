import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Autocomplete, createFilterOptions } from '@mui/material';
import { Link } from 'react-router-dom';
import Card, { LookSwitch } from '../look/Card';
import { call, matchupCards } from '../look/matchupCards';
import ShareSheet from '../look/ShareSheet';
import { useLook } from '../look/useLook';
import '../look/look.css';
import ShareButton from '../ui/ShareButton';
import { playerHref } from '../common/PlayerLink';
import { FORMAT_WORDS, WITH_TESTS, usePageData } from '../pageKit/pageKit';

// Batter v bowler (/compare?tab=matchup&bat=…&bowl=…&format=…), in the new look: every ball between them from GET /matchup,
// a short question and a picture a card.

export const matchupQuery = (bat, bowl, fmt = 'T20') => `/query?batters=${encodeURIComponent(bat)}&bowlers=${encodeURIComponent(bowl)}&group_by=line&group_by=length${{ ODI: '&fmt=mens-odi', TEST: '&fmt=mens-test' }[fmt] || ''}`;

const some = createFilterOptions({ limit: 60 });
const TRY = [['Virat Kohli', 'Jasprit Bumrah', 'T20'], ['Steven Smith', 'Stuart Broad', 'TEST'], ['Virat Kohli', 'Adam Zampa', 'ODI']];

const Who = ({ label, value, onChange, options, look }) => (
  <Autocomplete options={options} filterOptions={some} value={value || null} onChange={(_, v) => onChange(v || '')} autoHighlight
    slotProps={{ paper: { className: 'hs hs-list', 'data-look': look } }}
    renderInput={(params) => (
      <div ref={params.InputProps.ref}>
        <label htmlFor={params.id}>{label}</label>
        <div className="hs-box2">
          <input {...params.inputProps} id={params.id} placeholder="Type a name" />
          {value && <button type="button" className="hs-clear" aria-label={`Clear ${label.toLowerCase()}`} onClick={() => onChange('')}>×</button>}
        </div>
      </div>
    )} />
);

const MatchupPage = ({ bat, bowl, fmt, setParams, players }) => {
  const [look, flip] = useLook();
  const [sharing, setSharing] = useState(null);
  const stop = useCallback(() => setSharing(null), []);
  const both = Boolean(bat && bowl);
  const { status, data } = usePageData(both ? '/matchup' : null, `batter=${encodeURIComponent(bat || '')}&bowler=${encodeURIComponent(bowl || '')}&format=${fmt}`);
  const cards = useMemo(() => (both && data ? matchupCards(data) : []), [both, data]);
  useEffect(() => { document.title = both ? `${call(bat)} v ${call(bowl)} · Hindsight` : 'Batter v bowler · Hindsight'; }, [both, bat, bowl]);
  const word = `${FORMAT_WORDS[fmt]}s`;

  return (
    <div className="hs" data-look={look}>
      <div className="hs-page">
        <div className="hs-top">
          <h1>{both ? `${call(bat)} v ${call(bowl)}` : 'Batter v bowler'}</h1>
          <div>
            <LookSwitch look={look} flip={flip} />
            {both && <ShareButton variant="icon" kind="matchup" title={`${call(bat)} v ${call(bowl)} on Hindsight`} sx={{ color: 'var(--ink) !important', width: 44, height: 44, display: 'grid !important', placeItems: 'center' }} />}
          </div>
        </div>
        <div className="hs-ask">
          every ball in{' '}
          <select className="hs-word" aria-label="Format" value={fmt} onChange={(e) => setParams({ format: e.target.value === 'T20' ? '' : e.target.value })}>
            {WITH_TESTS.map((f) => <option key={f} value={f}>{FORMAT_WORDS[f]}s</option>)}
          </select>
          {status === 'ready' && both && ` since ${data.since}`}
        </div>
        <div className="hs-who">
          <Who label="Batter" value={bat} onChange={(v) => setParams({ bat: v })} options={players} look={look} />
          <Who label="Bowler" value={bowl} onChange={(v) => setParams({ bowl: v })} options={players} look={look} />
        </div>

        {!both && (
          <div className="hs-acts">
            {TRY.map(([b, w, f]) => <button key={b + w + f} type="button" className="hs-btn" onClick={() => setParams({ bat: b, bowl: w, format: f === 'T20' ? '' : f })}>{call(b)} v {call(w)}</button>)}
          </div>
        )}
        {both && (status === 'loading' || status === 'building') && <div className="hs-grid" aria-busy="true">{[0, 1, 2].map((i) => <div key={i} className="hs-wait" />)}</div>}
        {both && status === 'empty' && (
          <div className="hs-msg">
            <p>They haven’t met in {word} in the data.</p>
            <div className="hs-acts">{WITH_TESTS.filter((f) => f !== fmt).map((f) => <button key={f} type="button" className="hs-btn" onClick={() => setParams({ format: f === 'T20' ? '' : f })}>{FORMAT_WORDS[f]}s</button>)}</div>
          </div>
        )}
        {both && status === 'error' && <p className="hs-msg">This couldn’t load just now. Try again shortly.</p>}
        {both && status === 'ready' && <div className="hs-grid">{cards.map((c) => <Card key={`${bat}${bowl}${fmt}${c.id}`} card={c} onShare={setSharing} />)}</div>}

        <div className="hs-acts">
          {both && <Link className="hs-btn" to={matchupQuery(bat, bowl, fmt)}>Ask more about them</Link>}
          {both && [bat, bowl].map((n) => <Link key={n} className="hs-btn" to={playerHref(n, { fmt })}>{call(n)}’s page</Link>)}
          <Link className="hs-btn" to="/compare">Compare two players</Link>
        </div>
        <div className="hs-credit">Data: Himanish Ganjoo &amp; TechRadar, Cricsheet{fmt === 'T20' && <><br />Metrics: Himanish Ganjoo’s T20 Primer</>}</div>
      </div>
      {sharing && <ShareSheet card={sharing} name={`${call(bat)} v ${call(bowl)}, ${word}`} look={look} kind="matchup_card" link={window.location.href.split('#')[0]} onClose={stop} />}
    </div>
  );
};

export default MatchupPage;
