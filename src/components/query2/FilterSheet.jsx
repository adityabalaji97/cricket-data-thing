import React, { useEffect, useMemo, useState } from 'react';
import { Autocomplete, Box, Drawer, TextField } from '@mui/material';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import { colors, fonts } from '../../theme/hindsightDark';
import { CATCH_MAP, CONDITION_FORMATS, COUNTRIES, GROUP_WORDS, KIND_WORDS, LENGTH_WORDS, LINE_WORDS, ZONE_WORDS, cleanDates, conditionValue, countriesOf, datePresetOf, datePresets, fieldersOf, isCatchMap, phaseOf, seriesIn, valueWords, withCondition, withCountries, withFielders, withPhase } from './qbWords';

// "Add filter" (QUERY_BUILDER_PLAN.md Q3): every filter the query builder has, in five plain groups, with a search
// box. Tapping a filter opens its control in place; "Show results" applies them all and runs the query.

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
    multi('bowl_style', 'Bowling type', 'bowl_style_options'),
    multi('line', 'Line', 'line_options', (v) => LINE_WORDS[v] || v), multi('length', 'Length', 'length_options', (v) => LENGTH_WORDS[v] || v),
    multi('shot_family', 'Shot', 'shot_family_options'), { key: 'control', label: 'Control', type: 'choice', choices: [['', 'All balls'], ['1', 'In control'], ['0', 'False shots']] },
    multi('wagon_zone', 'Scoring zone', 'wagon_zone_all', (v) => ZONE_WORDS[v] || `Zone ${v}`),
    { key: 'bat_hand', label: 'Batting hand', type: 'choice', choices: [['', 'Both'], ['RHB', 'Right'], ['LHB', 'Left']] },
    multi('dismissal', 'How out', 'dismissal_all', (v) => ({ caught: 'Caught', bowled: 'Bowled', 'leg before wicket': 'LBW', 'run out': 'Run out', stumped: 'Stumped', 'hit wicket': 'Hit wicket' }[v] || v)),
    multi('crease_combo', 'Batting pair', 'crease_combo_all', (v) => valueWords('crease_combo', v))]],
  ['Show', [{ key: 'catch_map', label: 'Catch map', type: 'catchmap' }, { key: 'group_by', label: 'Group by', type: 'groupby' }, { key: 'min_balls', label: 'Minimum balls', type: 'number' }]],
];
const GROUPABLE = ['year', 'season', 'phase', 'bowl_kind', 'bowl_style', 'line', 'length', 'wagon_zone', 'shot', 'venue', 'country', 'batter', 'bowler',
  'batting_team', 'bowling_team', 'competition', 'innings', 'bat_hand', 'dismissal', 'partnership', 'match_id',
  'home_away', 'in_sena', 'against_sena', 'opponent_strength', 'series', 'wickets_down_bucket', 'required_rate', 'lead', 'test_day', 'test_session', 'ball_colour',
  'crease_combo', 'batting_position', 'fielder'];
// Lists the API doesn't send.
const FIXED = { wagon_zone_all: [1, 2, 3, 4, 5, 6, 7, 8], dismissal_all: ['caught', 'bowled', 'leg before wicket', 'run out', 'stumped', 'hit wicket'],
  crease_combo_all: ['RHB_RHB', 'LHB_RHB', 'LHB_LHB'] };

const Choice = ({ choices, value, onChange }) => (
  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
    {choices.map(([v, l]) => {
      const on = value !== undefined && String(value ?? '') === v;
      return (
        <Box key={v} component="button" type="button" onClick={() => onChange(v)}
          sx={{ all: 'unset', cursor: 'pointer', border: `1px solid ${on ? colors.accent : colors.borderStrong}`, color: on ? colors.accent : colors.textMed,
            borderRadius: '999px', px: 1.5, py: 0.5, fontSize: 13.5, '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>{l}</Box>
      );
    })}
  </Box>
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
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
      <Choice choices={choices} value={picking ? 'custom' : preset} onChange={pick} />
      {picking && (
        <Box sx={{ display: 'flex', gap: 1 }}>
          {[['start_date', 'From'], ['end_date', 'To']].map(([k, l]) => (
            <TextField key={k} type="date" size="small" label={l} InputLabelProps={{ shrink: true }} value={draft[k] || ''}
              onChange={(e) => set({ [k]: e.target.value || null })} sx={{ flex: 1 }} />
          ))}
        </Box>
      )}
    </Box>
  );
};

const Control = ({ fmt, item, draft, set, options, groupBy, setGroupBy }) => {
  const opts = FIXED[item.optionsKey] || (options?.[item.optionsKey] || []).filter((v) => v !== '-' && v !== '');
  const words = item.words || ((v) => (item.key === 'shot_family' ? options?.shot_family_definitions?.[v]?.label || v : String(v)));
  if (item.type === 'multi') {
    return (
      <Autocomplete multiple size="small" options={opts} value={draft[item.key] || []} getOptionLabel={(v) => words(v)}
        onChange={(_, v) => set({ [item.key]: v })} renderInput={(p) => <TextField {...p} placeholder={`Any ${item.label.toLowerCase()}`} />} />
    );
  }
  if (item.type === 'single') {
    return (
      <Autocomplete size="small" options={opts} value={draft[item.key] || null} onChange={(_, v) => set({ [item.key]: v })}
        renderInput={(p) => <TextField {...p} placeholder={`Any ${item.label.toLowerCase()}`} />} />
    );
  }
  if (item.type === 'dates') return <Dates draft={draft} set={set} />;
  if (item.type === 'toggle') {
    return <Choice choices={[['false', 'Leagues only'], ['true', 'Include internationals']]} value={String(Boolean(draft.include_international))}
      onChange={(v) => set({ include_international: v === 'true' })} />;
  }
  if (item.type === 'choice') {
    return <Choice choices={(['TEST', 'ALL'].includes(fmt) && item.testChoices) || item.choices} value={draft[item.key]} onChange={(v) => set({ [item.key]: v === '' ? null : v })} />;
  }
  if (item.type === 'fielder') {
    return (
      <>
        <Autocomplete multiple size="small" options={options?.fielders || []} value={fieldersOf(draft)} onChange={(_, v) => set(withFielders(draft, v))}
          renderInput={(p) => <TextField {...p} placeholder="Any fielder" />} />
        <Box sx={{ fontSize: 12.5, color: colors.textLo, mt: 0.5 }}>Who took the catch. About four matches in five name the fielder.</Box>
      </>
    );
  }
  if (item.type === 'country') {
    return <Autocomplete multiple size="small" options={COUNTRIES} value={countriesOf(draft)} onChange={(_, v) => set(withCountries(draft, v))}
      renderInput={(p) => <TextField {...p} placeholder="Anywhere" />} />;
  }
  if (item.type === 'catchmap') {
    const on = isCatchMap(groupBy);
    return (
      <>
        <Choice choices={[['', 'Off'], ['on', 'Draw every catch']]} value={on ? 'on' : ''}
          onChange={(v) => { setGroupBy(v ? CATCH_MAP : []); set({ dismissal: v ? ['caught'] : [] }); }} />
        <Box sx={{ fontSize: 12.5, color: colors.textLo, mt: 0.75 }}>Where the catches were taken, under all the filters above.</Box>
      </>
    );
  }
  if (item.type === 'phase') return <Choice choices={item.choices} value={phaseOf(draft, fmt) ?? undefined} onChange={(v) => set(withPhase(draft, fmt, v))} />;
  if (item.type === 'condition') {
    return (
      <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75 }}>
        <Choice choices={item.choices === 'series' ? [['', 'Any'], ...seriesIn(fmt).map((v) => [v, v])] : item.choices} value={conditionValue(draft, item.key)} onChange={(v) => set(withCondition(draft, item.key, v))} />
        <Box sx={{ fontSize: 12.5, color: colors.textLo }}>{item.help}</Box>
      </Box>
    );
  }
  if (item.type === 'number') {
    return <TextField type="number" size="small" value={draft.min_balls || ''} placeholder="e.g. 60" onChange={(e) => set({ min_balls: e.target.value ? Number(e.target.value) : null })} />;
  }
  return (
    <Autocomplete multiple size="small" options={GROUPABLE.filter((v) => (CONDITION_FORMATS[v] || [fmt]).includes(fmt))} value={isCatchMap(groupBy) ? [] : groupBy} getOptionLabel={(v) => GROUP_WORDS[v] || v}
      onChange={(_, v) => setGroupBy(v)} renderInput={(p) => <TextField {...p} placeholder="No grouping: one total" />} />
  );
};

const FilterSheet = ({ fmt, open, onClose, filters, groupBy, options, focus, onApply }) => {
  const [draft, setDraft] = useState(filters);
  const [gb, setGb] = useState(groupBy);
  const [openKey, setOpenKey] = useState(null);
  const [search, setSearch] = useState('');
  useEffect(() => {
    if (open) { setDraft(filters); setGb(groupBy); setOpenKey(focus || null); setSearch(''); }
  }, [open, filters, groupBy, focus]);
  const set = (patch) => setDraft((d) => ({ ...d, ...patch }));
  const groups = useMemo(() => {
    const s = search.trim().toLowerCase();
    const shown = GROUPS.map(([g, items]) => [g, items.filter((i) => (i.formats || CONDITION_FORMATS[i.key] || [fmt]).includes(fmt))]);
    if (!s) return shown;
    return shown.map(([g, items]) => [g, items.filter((i) => `${i.label} ${g}`.toLowerCase().includes(s))]).filter(([, items]) => items.length);
  }, [search, fmt]);
  const isSet = (i) => {
    if (i.key === 'dates') return Boolean(draft.start_date || draft.end_date);
    if (i.key === 'group_by') return gb.length > 0 && !isCatchMap(gb);
    if (i.type === 'fielder') return fieldersOf(draft).length > 0;
    if (i.type === 'country') return countriesOf(draft).length > 0;
    if (i.type === 'catchmap') return isCatchMap(gb);
    if (i.type === 'phase') return draft.over_min != null || draft.over_max != null;
    if (i.type === 'condition') return conditionValue(draft, i.key) != null;
    const v = draft[i.key];
    return Array.isArray(v) ? v.length > 0 : v != null && v !== '' && v !== false;
  };

  return (
    <Drawer anchor="bottom" open={open} onClose={onClose}
      PaperProps={{ sx: { bgcolor: colors.surface2, color: colors.textHi, borderTopLeftRadius: 20, borderTopRightRadius: 20, maxWidth: 560, mx: 'auto',
        maxHeight: '88vh', px: 2, pt: 1.25, pb: 'calc(14px + env(safe-area-inset-bottom, 0px))' } }}>
      <Box sx={{ width: 40, height: 4, borderRadius: 2, bgcolor: colors.borderStrong, alignSelf: 'center', mb: 1.25 }} />
      <Box sx={{ fontFamily: fonts.display, fontWeight: 700, fontSize: 20, mb: 1 }}>Filters</Box>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, border: `1px solid ${colors.borderStrong}`, borderRadius: '12px', px: 1.25, py: 0.75, mb: 1 }}>
        <SearchRoundedIcon fontSize="small" sx={{ color: colors.textLo }} />
        <Box component="input" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search filters: “yorker”, “chasing”…" aria-label="Search filters"
          sx={{ all: 'unset', flex: 1, fontSize: 14, color: colors.textHi, '&::placeholder': { color: colors.textLo } }} />
      </Box>
      <Box sx={{ overflowY: 'auto', flex: 1, pb: 1 }}>
        {groups.map(([g, items]) => (
          <Box key={g} sx={{ mt: 1.25 }}>
            <Box sx={{ fontFamily: fonts.mono, fontSize: 10.5,   color: colors.textLo, mb: 0.75 }}>{g}</Box>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
              {items.map((i) => (
                <Box key={i.key} component="button" type="button" onClick={() => setOpenKey(openKey === i.key ? null : i.key)}
                  sx={{ all: 'unset', cursor: 'pointer', borderRadius: '999px', px: 1.5, py: 0.5, fontSize: 13.5,
                    border: `1px solid ${openKey === i.key || isSet(i) ? colors.accent : colors.borderStrong}`,
                    color: isSet(i) ? colors.accent : colors.textHi, bgcolor: openKey === i.key ? 'rgba(182,242,74,0.08)' : 'transparent',
                    '&:focus-visible': { outline: `2px solid ${colors.accent}` } }}>
                  {i.label}{isSet(i) ? ' •' : ''}
                </Box>
              ))}
            </Box>
            {items.some((i) => i.key === openKey) && (
              <Box sx={{ mt: 1 }}>
                <Control fmt={fmt} item={items.find((i) => i.key === openKey)} draft={draft} set={set} options={options} groupBy={gb} setGroupBy={setGb} />
              </Box>
            )}
          </Box>
        ))}
      </Box>
      <Box component="button" type="button" onClick={() => { onApply(cleanDates(draft), gb); onClose(); }}
        sx={{ all: 'unset', cursor: 'pointer', textAlign: 'center', bgcolor: colors.accent, color: colors.bg, borderRadius: '999px', py: 1, fontWeight: 700,
          fontSize: 15, mt: 1, '&:focus-visible': { outline: `2px solid ${colors.textHi}`, outlineOffset: 2 } }}>
        Show results
      </Box>
    </Drawer>
  );
};

export default FilterSheet;
