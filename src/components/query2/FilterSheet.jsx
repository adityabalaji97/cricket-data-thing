import React, { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { Autocomplete, createFilterOptions } from '@mui/material';
import { useSheet } from '../look/useSheet';
import { CATCH_MAP, CONDITION_FORMATS, COUNTRIES, GROUP_WORDS, KIND_WORDS, LENGTH_WORDS, LINE_WORDS, STYLE_WORDS, ZONE_WORDS, cleanDates, conditionValue, countriesOf, datePresetOf, datePresets, fieldersOf, isCatchMap, phaseOf, queryChips, seriesIn, valueWords, withCondition, withCountries, withFielders, withPhase } from './qbWords';

// Every filter the query builder has, a row each in five plain groups with what it is set to, and a search. A row opens
// its control in place; "Show results" applies them all and runs the query.

const multi = (key, label, optionsKey, words) => ({ key, label, type: 'multi', optionsKey, words });
const GROUPS = [
  ['Who', [multi('batters', 'Batters', 'batters'), multi('bowlers', 'Bowlers', 'bowlers'), { key: 'fielder', label: 'Fielders', type: 'fielder' },
    multi('batting_teams', 'Batting team', 'batting_teams'), multi('bowling_teams', 'Bowling team', 'bowling_teams'),
    { key: 'batting_order', label: 'Batting position', type: 'condition',
      choices: [['', 'Any'], ['openers', 'Openers'], ['3-4', '3 or 4'], ['5-7', '5 to 7'], ['8-11', '8 to 11']],
      help: 'The order batters came in, that innings.' },
    { key: 'opponent_strength', label: 'Opponent strength', type: 'condition',
      choices: [['', 'Any'], ['stronger side', 'Stronger'], ['even side', 'Even'], ['weaker side', 'Weaker']],
      help: 'By our ratings going into the match: 50 or more points above or below the player’s side.' }]],
  ['Where and when', [{ key: 'dates', label: 'Dates', type: 'dates' }, { key: 'venue', label: 'Venue', type: 'single', optionsKey: 'venues' }, { key: 'country', label: 'Country', type: 'country' },
    multi('leagues', 'Competitions', 'competitions'),
    { key: 'home_away', label: 'Home or away', type: 'condition', choices: [['', 'Any'], ['home', 'Home'], ['away', 'Away'], ['neutral', 'Neutral']],
      help: 'For the batter’s or bowler’s side. In a league, home is where a side plays most of that season’s games.' },
    { key: 'series', label: 'Tournament', type: 'condition', choices: 'series', help: 'Every edition we have.' },
    { key: 'day_or_night', label: 'Day or night', type: 'choice', formats: ['ODI'], choices: [['', 'Either'], ['day', 'Day'], ['night', 'Night']] },
    { key: 'in_sena', label: 'In SENA', type: 'condition', choices: [['', 'Anywhere'], ['in SENA', 'In SENA'], ['outside SENA', 'Outside SENA']],
      help: 'Internationals played in South Africa, England, New Zealand or Australia.' },
    { key: 'against_sena', label: 'Against SENA', type: 'condition', choices: [['', 'Any side'], ['v SENA', 'v SENA'], ['v others', 'v other sides']],
      help: 'Internationals against South Africa, England, New Zealand or Australia.' },
    { key: 'include_international', label: 'Internationals', type: 'toggle' }]],
  ['Match situation', [{ key: 'overs', label: 'Phase', type: 'phase', formats: ['T20', 'ODI'],
    choices: [['', 'Any'], ['powerplay', 'Powerplay'], ['middle', 'Middle overs'], ['death', 'Death overs']] },
    { key: 'innings', label: 'Innings', type: 'choice', choices: [['', 'Either'], ['1', '1st'], ['2', '2nd']],
    testChoices: [['', 'Any'], ['1', '1st'], ['2', '2nd'], ['3', '3rd'], ['4', '4th']] },
    { key: 'wickets_down_bucket', label: 'Wickets down', type: 'condition',
      choices: [['', 'Any'], ['0-1', '0-1'], ['2-3', '2-3'], ['4-5', '4-5'], ['6-9', '6 or more']],
      help: 'Wickets the batting side had lost before the ball.' },
    { key: 'required_rate', label: 'Required rate', type: 'condition',
      choices: [['', 'Any'], ['under 4', 'Under 4'], ['4-5.9', '4-6'], ['6-7.9', '6-8'], ['8-9.9', '8-10'], ['10-11.9', '10-12'], ['12+', '12 or more']],
      help: 'Runs an over needed in a chase, before the ball.' },
    { key: 'lead', label: 'Lead or deficit', type: 'condition', formats: ['TEST'],
      choices: [['', 'Any'], ['behind by 100+', '100+ behind'], ['behind by 1-99', '1-99 behind'], ['level to 149 ahead', '0-149 ahead'], ['150-299 ahead', '150-299 ahead'], ['300+ ahead', '300+ ahead']],
      help: 'How the batting side stood in the match, from the second innings on.' },
    { key: 'test_day', label: 'Day', type: 'condition', formats: ['TEST'],
      choices: [['', 'Any'], ['1', '1'], ['2', '2'], ['3', '3'], ['4', '4'], ['5', '5']],
      help: 'Some older Tests have no reliable days and are left out.' },
    { key: 'test_session', label: 'Session', type: 'condition', formats: ['TEST'],
      choices: [['', 'Any'], ['1', 'First'], ['2', 'Second'], ['3', 'Last']],
      help: 'Some older Tests have no reliable sessions and are left out.' },
    { key: 'is_chase', label: 'Chasing', type: 'choice', choices: [['', 'Either'], ['true', 'Chasing'], ['false', 'Setting']] },
    multi('match_outcome', 'Result', 'match_outcome_options', (v) => ({ win: 'Won', loss: 'Lost', tie: 'Tied', no_result: 'No result', draw: 'Drew' }[v] || v)),
    multi('toss_decision', 'Toss', 'toss_decision_options', (v) => `Chose to ${v}`)]],
  ['The ball', [{ key: 'test_phase', label: 'New or old ball', type: 'condition', formats: ['TEST'],
    choices: [['', 'Any'], ['new_ball', 'New ball'], ['old_ball', 'Old ball'], ['second_new_ball', 'Second new ball']],
    help: 'New ball: overs 1-20. Second new ball: overs 81-100. Old ball: the rest.' },
    { key: 'ball_colour', label: 'Pink ball', type: 'condition', formats: ['TEST'],
      choices: [['', 'Either'], ['pink ball', 'Pink ball'], ['red ball', 'Red ball']],
      help: 'Pink-ball Tests are the day-night ones.' },
    multi('bowl_kind', 'Pace or spin', 'bowl_kind_options', (v) => KIND_WORDS[v] || v),
    multi('bowl_style', 'Bowling type', 'bowl_style_options', (v) => STYLE_WORDS[v] || v),
    multi('line', 'Line', 'line_options', (v) => LINE_WORDS[v] || v), multi('length', 'Length', 'length_options', (v) => LENGTH_WORDS[v] || v),
    multi('shot_family', 'Shot', 'shot_family_options'), { key: 'control', label: 'Control', type: 'choice', choices: [['', 'All balls'], ['1', 'In control'], ['0', 'False shots']] },
    multi('wagon_zone', 'Scoring zone', 'wagon_zone_all', (v) => ZONE_WORDS[v] || `Zone ${v}`),
    { key: 'bat_hand', label: 'Batting hand', type: 'choice', choices: [['', 'Both'], ['RHB', 'Right'], ['LHB', 'Left']] },
    multi('dismissal', 'How out', 'dismissal_all', (v) => ({ caught: 'Caught', bowled: 'Bowled', 'leg before wicket': 'LBW', 'run out': 'Run out', stumped: 'Stumped', 'hit wicket': 'Hit wicket' }[v] || v)),
    multi('crease_combo', 'Batting pair', 'crease_combo_all', (v) => valueWords('crease_combo', v))]],
  ['Show', [{ key: 'catch_map', label: 'Catch map', type: 'catchmap' }, { key: 'group_by', label: 'Split by', type: 'groupby' }, { key: 'min_balls', label: 'Minimum balls', type: 'number' }]],
];
export const GROUPABLE = ['year', 'season', 'phase', 'bowl_kind', 'bowl_style', 'line', 'length', 'wagon_zone', 'shot', 'venue', 'country', 'batter', 'bowler',
  'batting_team', 'bowling_team', 'competition', 'innings', 'bat_hand', 'dismissal', 'partnership', 'match_id',
  'home_away', 'in_sena', 'against_sena', 'opponent_strength', 'series', 'wickets_down_bucket', 'required_rate', 'lead', 'test_day', 'test_session', 'ball_colour',
  'crease_combo', 'batting_position', 'fielder'];
// Lists the API doesn't send.
const FIXED = { wagon_zone_all: [1, 2, 3, 4, 5, 6, 7, 8], dismissal_all: ['caught', 'bowled', 'leg before wicket', 'run out', 'stumped', 'hit wicket'],
  crease_combo_all: ['RHB_RHB', 'LHB_RHB', 'LHB_LHB'] };

const Choice = ({ choices, value, onChange }) => (
  <div className="hs-chips wrap">
    {choices.map(([v, l]) => <button key={v} type="button" className="hs-btn" aria-pressed={value !== undefined && String(value ?? '') === v} onClick={() => onChange(v)}>{l}</button>)}
  </div>
);
const near = createFilterOptions({ limit: 40, ignoreAccents: true }); // thousands of players: a screenful is plenty
/** A search over a long list; the list opens outside the sheet, so it carries the look itself. */
const Pick = ({ many = true, label, options, value, words = (v) => String(v), onChange, look }) => (
  <Autocomplete multiple={many} options={options} value={value} getOptionLabel={(v) => words(v)} onChange={(_, v) => onChange(v)} filterOptions={near} filterSelectedOptions noOptionsText="Nothing by that name"
    slotProps={{ paper: { className: 'hs hs-list', 'data-look': look }, popper: { sx: { zIndex: 1500 } } }}
    renderTags={(list, props) => list.map((v, i) => { const { key, onDelete } = props({ index: i }); return <span key={key} className="hs-chip"><span>{words(v)}</span><button type="button" aria-label={`Remove ${words(v)}`} onClick={onDelete}>×</button></span>; })}
    renderInput={(p) => <div ref={p.InputProps.ref} className="hs-picker">{p.InputProps.startAdornment}<input {...p.inputProps} aria-label={label} placeholder={value?.length ? '' : label} /></div>} />
);

// Presets first, and the date fields only under "Pick dates": tapping a phone's date field sets today (Q7).
const Dates = ({ draft, set }) => {
  const preset = datePresetOf(draft);
  const [picking, setPicking] = useState(preset === 'custom');
  const choices = [...datePresets().map(([l]) => [l, l]), ['custom', 'Pick dates']];
  const pick = (v) => {
    if (v === 'custom') { setPicking(true); return; }
    setPicking(false);
    set({ start_date: datePresets().find(([l]) => l === v)[1], end_date: null });
  };
  return (
    <>
      <Choice choices={choices} value={picking ? 'custom' : preset} onChange={pick} />
      {picking && <div className="hs-pick">{[['start_date', 'From'], ['end_date', 'To']].map(([k, l]) => <label key={k}>{l}<input type="date" value={draft[k] || ''} onChange={(e) => set({ [k]: e.target.value || null })} /></label>)}</div>}
    </>
  );
};

const Control = ({ fmt, item, draft, set, options, groupBy, setGroupBy, look }) => {
  const opts = (FIXED[item.optionsKey] || options?.[item.optionsKey] || []).filter((v) => v !== '-' && v !== '').sort((a, b) => /unknown/i.test(a) - /unknown/i.test(b));
  const words = item.words || ((v) => (item.key === 'shot_family' ? options?.shot_family_definitions?.[v]?.label || v : String(v))); const any = `Any ${item.label.toLowerCase()}`;
  if (item.type === 'multi' && opts.length && opts.length <= 9) return (
    <div className="hs-chips wrap">{opts.map((v) => { const on = (draft[item.key] || []).map(String).includes(String(v)); return <button key={v} type="button" className="hs-btn" aria-pressed={on} onClick={() => set({ [item.key]: on ? draft[item.key].filter((x) => String(x) !== String(v)) : [...(draft[item.key] || []), v] })}>{words(v)}</button>; })}</div>);
  if (item.type === 'multi') return <Pick look={look} label={any} options={opts} value={draft[item.key] || []} words={words} onChange={(v) => set({ [item.key]: v })} />;
  if (item.type === 'single') return <Pick look={look} many={false} label={any} options={opts} value={draft[item.key] || null} onChange={(v) => set({ [item.key]: v })} />;
  if (item.type === 'dates') return <Dates draft={draft} set={set} />;
  if (item.type === 'toggle') return <Choice choices={[['false', 'Leagues only'], ['true', 'Include internationals']]} value={String(Boolean(draft.include_international))} onChange={(v) => set({ include_international: v === 'true' })} />;
  if (item.type === 'choice') return <Choice choices={(['TEST', 'ALL'].includes(fmt) && item.testChoices) || item.choices} value={draft[item.key]} onChange={(v) => set({ [item.key]: v === '' ? null : v })} />;
  if (item.type === 'fielder') return <><Pick look={look} label="Any fielder" options={options?.fielders || []} value={fieldersOf(draft)} onChange={(v) => set(withFielders(draft, v))} /><p>Who took the catch. About four matches in five name the fielder.</p></>;
  if (item.type === 'country') return <Pick look={look} label="Anywhere" options={COUNTRIES} value={countriesOf(draft)} onChange={(v) => set(withCountries(draft, v))} />;
  if (item.type === 'catchmap') return <Choice choices={[['', 'Off'], ['on', 'Draw every catch']]} value={isCatchMap(groupBy) ? 'on' : ''} onChange={(v) => { setGroupBy(v ? CATCH_MAP : []); set({ dismissal: v ? ['caught'] : [] }); }} />;
  if (item.type === 'phase') return <Choice choices={item.choices} value={phaseOf(draft, fmt) ?? undefined} onChange={(v) => set(withPhase(draft, fmt, v))} />;
  if (item.type === 'condition') return <><Choice choices={item.choices === 'series' ? [['', 'Any'], ...seriesIn(fmt).map((v) => [v, v])] : item.choices} value={conditionValue(draft, item.key)} onChange={(v) => set(withCondition(draft, item.key, v))} /><p>{item.help}</p></>;
  if (item.type === 'number') return <input className="hs-find" type="number" inputMode="numeric" min="0" aria-label={item.label} value={draft.min_balls || ''} placeholder="e.g. 60" onChange={(e) => set({ min_balls: e.target.value ? Number(e.target.value) : null })} />;
  return <Pick look={look} label="No split: one total" options={GROUPABLE.filter((v) => (CONDITION_FORMATS[v] || [fmt]).includes(fmt))} value={isCatchMap(groupBy) ? [] : groupBy} words={(v) => GROUP_WORDS[v] || v} onChange={setGroupBy} />;
};

const FilterSheet = ({ fmt, onClose, filters, groupBy, options, focus, onApply, look }) => {
  const [draft, setDraft] = useState(filters); const [gb, setGb] = useState(groupBy); const [openKey, setOpenKey] = useState(focus || null); const [search, setSearch] = useState(''); const { sheet, close } = useSheet(onClose);
  useEffect(() => { if (focus) sheet.current?.querySelector('[aria-expanded=true]')?.scrollIntoView?.({ block: 'center' }); }, [focus, sheet]);
  const set = (patch) => setDraft((d) => ({ ...d, ...patch }));
  const groups = useMemo(() => {
    const s = search.trim().toLowerCase(); const shown = GROUPS.map(([g, items]) => [g, items.filter((i) => (i.formats || CONDITION_FORMATS[i.key] || [fmt]).includes(fmt))]);
    // By a filter's name, or by anything it can be set to: "yorker" finds Length.
    const can = (i) => [i.label, ...(Array.isArray(i.choices) ? i.choices.map((c) => c[1]) : []), ...(['batters', 'bowlers', 'venues'].includes(i.optionsKey) ? [] : (FIXED[i.optionsKey] || options?.[i.optionsKey] || []).map((v) => (i.words ? i.words(v) : String(v)))), ...(i.key === 'series' ? seriesIn(fmt) : []), ...(i.key === 'country' ? COUNTRIES : []), ...(i.key === 'group_by' ? GROUPABLE.map((v) => GROUP_WORDS[v] || v) : [])].join(' ').toLowerCase().includes(s);
    return s ? shown.map(([g, items]) => [g, items.filter((i) => can(i) || g.toLowerCase().includes(s))]).filter(([, items]) => items.length) : shown;
  }, [search, fmt, options]);
  const chips = queryChips(draft, gb);
  /** What a filter is set to, in words. */
  const now = (i) => chips.filter((c) => c.key === i.key || (i.key === 'catch_map' && isCatchMap(gb) && c.key === 'group_by')).filter((c) => !(i.key === 'group_by' && isCatchMap(gb))).map((c) => c.label).join(', ');
  const [first] = useState(() => GROUPS.flatMap(([, items]) => items).filter((i) => now(i))); // what was set when the sheet opened, so nothing moves while it is used
  return createPortal(
    <div className="hs hs-over" data-look={look} role="dialog" aria-modal="true" aria-label="Filters">
      <div className="hs-sheet hs-slot hs-filters" ref={sheet}>
        <div className="hs-head"><h2>Filters</h2><button type="button" className="hs-x" aria-label="Close" ref={close} onClick={onClose}>×</button></div>
        <input className="hs-find" type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Find a filter: yorker, chasing" aria-label="Find a filter" />
        {[...(search.trim() || !first.length ? [] : [[`Set (${first.length})`, first]]), ...groups.map(([g, items]) => [g, search.trim() ? items : items.filter((i) => !first.includes(i))]).filter(([, items]) => items.length)].map(([g, items]) => (
          <section key={g}><h3>{g}</h3>
            {items.map((i) => { const on = openKey === i.key; const said = now(i); return (
              <div key={i.key}>
                <button type="button" className="hs-row" aria-expanded={on} onClick={() => setOpenKey(on ? null : i.key)}><span>{i.label}</span><small className={said ? 'set' : ''}>{said || 'any'}</small></button>
                {on && <div className="hs-control"><Control fmt={fmt} item={i} draft={draft} set={set} options={options} groupBy={gb} setGroupBy={setGb} look={look} /></div>}
              </div>); })}
          </section>
        ))}
        {!groups.length && <p>No filter by that name.</p>}
        <div className="hs-apply"><button type="button" className="hs-btn" onClick={() => { setDraft(Object.fromEntries(Object.entries(draft).map(([k, v]) => [k, k in KEEP ? KEEP[k] : Array.isArray(v) ? [] : null]))); setGb([]); }}>Clear all</button><button type="button" className="hs-btn on" onClick={() => { onApply(cleanDates(draft), gb); onClose(); }}>Show results</button></div>
      </div>
    </div>, document.body);
};
const KEEP = { limit: 1000, offset: 0, include_international: false, show_summary_rows: false, query_mode: 'delivery' };

export default FilterSheet;
