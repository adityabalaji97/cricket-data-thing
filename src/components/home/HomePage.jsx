import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import config from '../../config';
import { PROMISE, TAGLINE } from '../../brand';
import { track } from '../../utils/analytics';
import AuctionBanner from '../auction/AuctionBanner';
import { Icon } from '../look/Card';
import { place } from '../look/previewCards';
import { chanceLine, comeback, percent, runBars } from '../look/matchRow';
import { ordinal } from '../look/kit';
import { useLook } from '../look/useLook';
import { examplesFor } from './examples';
import { beat, compOf, dayOf, leadOf, previewHref, rangeBar, resultOf, rowSays, whenOf } from './homeWords';
import '../look/look.css';

// The home page: ask, the day's picture, the next matches, the recent games. One call, GET /home-page (services/home_page.py says what
// may lead and why). public/index.html draws the bar and the ask box before the app arrives; keep the two in step.

const AGAIN = 5000;

/** The page's one call; while the server is still building a preview, what there is so far, and it asks again. */
const useHome = () => {
  const [data, setData] = useState(null); const [failed, setFailed] = useState(false); const [turn, setTurn] = useState(0);
  useEffect(() => {
    let gone = false; let timer = null; setFailed(false);
    const load = (n) => fetch(`${config.API_URL}/home-page`).then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d) => { if (gone) return; setData(d); if (d.building && n < 12) timer = setTimeout(() => load(n + 1), AGAIN); else if (d.building) setData({ ...d, building: false }); })
      .catch(() => { if (gone) return; if (n < 2) timer = setTimeout(() => load(n + 1), 2000); else setFailed(true); });
    load(0);
    return () => { gone = true; clearTimeout(timer); };
  }, [turn]);
  return { data, failed, again: () => setTurn((t) => t + 1) };
};

const Ask = () => {
  const navigate = useNavigate(); const [examples] = useState(() => examplesFor());
  // A question typed into index.html's own ask box before the app loaded carries over.
  const [text, setText] = useState(() => { try { return document.querySelector('#shell input')?.value || ''; } catch { return ''; } });
  const ask = (e) => { e.preventDefault(); const t = text.trim(); if (!t) return; track('landing_ask', { source: 'home' }); navigate(`/query?nl=${encodeURIComponent(t)}`); };
  return (
    <section className="ho-hero" aria-label="Ask Hindsight">
      <h1>Cricket, ball by ball. <span>{TAGLINE}.</span></h1>
      <p>{PROMISE}</p>
      <form className="hs-askbox" role="search" onSubmit={ask}>
        <input type="search" enterKeyHint="search" aria-label="Ask a cricket question in plain words" placeholder="Ask about a player or matchup" value={text} onChange={(e) => setText(e.target.value)} />
        <button type="submit" className="ho-go" aria-label="Ask"><Icon d="M4 12h15M13 6l6 6l-6 6" /></button>
      </form>
      <div className="ho-eg">{examples.map((x) => <Link key={x.q} to={x.to} aria-label={x.q} onClick={() => track('landing_example', { source: 'home' })}>{x.say}</Link>)}</div>
    </section>
  );
};

const Lead = ({ lead }) => {
  const c = useMemo(() => leadOf(lead), [lead]);
  return (
    <Link className="hs-card ho-lead" to={c.to} onClick={() => track('landing_open', { what: lead.kind })}>
      <small>{c.over}</small>
      <h2>{c.title}</h2>
      {c.keys && <div className="hs-keys">{c.keys.map((k) => <span key={k.name || k} className={k.mark}>{k.name || k}</span>)}</div>}
      {/* The pictures are our own markup, with everything from the data escaped (kit.js). */}
      {c.svg ? <div className="hs-pic" dangerouslySetInnerHTML={{ __html: c.svg }} /> : c.waiting && <div className="ho-space" aria-busy="true" />}
      {c.svg && <div className="hs-foot"><span>{c.note}</span><span>{c.sample}</span></div>}
      <span className="ho-open">{c.go} ›</span>
    </Link>
  );
};

const Fixture = ({ f }) => (
  <Link to={previewHref(f)} onClick={() => track('landing_open', { what: 'next' })}>
    <small><span>{compOf(f)}, {place(f.venue)}</span><span>{f.is_live ? (f.format === 'TEST' ? `Day ${f.day || 1}${f.stumps ? ', stumps' : ', in play'}` : 'In play') : whenOf(f.start_utc)}</span></small>
    <div className={f.range ? 'ho-two' : ''}><p>{f.team1} v {f.team2}</p>{f.range && <div className="hs-pic" dangerouslySetInnerHTML={{ __html: rangeBar(f.range, f.format === 'ODI') }} />}</div>
    {rowSays(f).map((t) => <p key={t} className="ho-say">{t}</p>)}
  </Link>
);

const Game = ({ m }) => {
  const s = m.innings_scores || []; const nameOf = (i) => (s[i]?.team === m.team1_full ? m.team1 : s[i]?.team === m.team2_full ? m.team2 : s[i]?.team || [m.team1, m.team2][i]); const c = m.target ? null : m.chance;
  const score = (i) => (s[i] ? s[i].line || (s[i].wickets >= 10 ? `${s[i].runs}` : `${s[i].runs}/${s[i].wickets}`) : ''); const won = [0, 1].findIndex((i) => m.winner && nameOf(i) === m.winner);
  const pic = m.target ? '' : c ? chanceLine(c) : s.length ? runBars(s.slice(0, 2), won) : '';
  return (
    <Link to={`/scorecard/${m.match_id}`} onClick={() => track('landing_game', { place: 'row' })}>
      <small><span>{m.competition_display}</span><span>{dayOf(m.date)}</span></small>
      <div className={pic ? 'hs-game-in' : 'hs-game-in bare'}><div>{[0, 1].map((i) => <p key={i} className={won === i ? 'won' : ''}><span>{nameOf(i)}</span><b>{score(i)}</b></p>)}</div>{pic && <div className="hs-pic" dangerouslySetInnerHTML={{ __html: pic }} />}</div>
      <div className="hs-game-say"><span className={comeback(c) ? 'own' : ''}>{resultOf(m)}</span>{comeback(c) && <em>{`from ${percent(c.low)} in the ${ordinal(c.over)} over`}</em>}{m.best && <span className="who">{m.best.name} <b>+{Math.round(100 * m.best.share)}%</b> win chance</span>}</div>
    </Link>
  );
};

const HomePage = () => {
  const [look] = useLook(); const { data, failed, again } = useHome();
  useEffect(() => { document.title = `Hindsight · ${TAGLINE}`; }, []);
  // The connector moved to /connect; old links still arrive as /#connector.
  const navigate = useNavigate(); useEffect(() => { if (window.location.hash === '#connector') navigate('/connect', { replace: true }); }, [navigate]);
  const waiting = !data || (data.building && !data.lead);
  return (
    <div className="hs" data-look={look}>
      <main className="hs-page ho">
        <Ask />
        <AuctionBanner sx={{ mt: 2 }} />
        {failed && !data && <div className="hs-msg"><p>Today’s matches couldn’t load just now.</p><button type="button" className="hs-btn" onClick={again}>Try again</button></div>}
        {!(failed && !data) && (
          <div className="ho-body">
            <div>
              {data?.lead ? <Lead lead={data.lead} /> : waiting && <div className="hs-wait ho-wait" aria-busy="true" />}
              {data?.next.length > 0 && <>
                <div className="ho-sec"><h2>Next matches</h2>{data.next.some((f) => f.range) && <span className="hs-keys"><span className="past">middle half of first innings</span></span>}</div>
                <div className="ho-list">{data.next.map((f) => <Fixture key={f.match_id} f={f} />)}</div>
              </>}
            </div>
            <div>
              <div className="ho-sec"><h2>Recent games</h2><Link to="/scorecards">All scorecards ›</Link></div>
              {!data || (data.building && !data.recent.length) ? <div className="hs-wait ho-wait" aria-busy="true" /> : (
                <div className="ho-list">
                  {data.recent.map((m) => <Game key={m.match_id} m={m} />)}
                  {data.soon.length > 0 && <div className="ho-new"><small><span>Scorecards soon</span></small>{data.soon.map((m) => <p key={m.match_id}><span>{beat(m)}</span><em>{dayOf(m.ended)}</em></p>)}</div>}
                </div>
              )}
            </div>
          </div>
        )}
        <div className="ho-more"><Link to="/games/19-0">Play 19-0 ›</Link><Link to="/connect">Use it in Claude or ChatGPT ›</Link></div>
        <div className="hs-credit">Data: Cricsheet, Himanish Ganjoo &amp; TechRadar. Win chances follow Himanish Ganjoo’s T20 Primer. <Link to="/credits">Credits</Link></div>
      </main>
    </div>
  );
};

export default HomePage;
