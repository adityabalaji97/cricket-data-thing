import React, { useState } from 'react';
import { Box, Button } from '@mui/material';
import { colors } from '../../theme/hindsightDark';
import { CLOCKS, clockWords, isLive, liveLength } from '../../utils/fantasyDraft';
import { Heading, Problem, Tap, Text, mainButton } from './fantasyUi';

// A draft league before its draft (FANTASY_PLAN.md F10): who has come, and the clock, which whoever runs the league sets.

const line = `1px solid ${colors.border}`;

const DraftLobby = ({ league, onStart }) => {
  const [clock, setClock] = useState(60);
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const { draft, table } = league;
  const n = table.length;
  const size = draft.sizes[n];
  const start = async () => {
    if (!sure) { setSure(true); return; }
    setBusy(true);
    setProblem('');
    try { await onStart(clock); } catch (e) { setProblem(e.message); setBusy(false); setSure(false); }
  };
  return (
    <>
      <Box component="ul" sx={{ listStyle: 'none', p: 0, m: 0, mt: 2 }}>
        {table.map((r) => (
          <Box component="li" key={r.member} sx={{ display: 'flex', justifyContent: 'space-between', gap: 2, alignItems: 'center', minHeight: 48, borderTop: line }}>
            <Box sx={{ fontSize: 16, fontWeight: 600, minWidth: 0, overflowWrap: 'anywhere', color: r.you ? colors.accent : colors.textHi }}>{r.team_name}</Box>
            {r.runs && <Box sx={{ flex: 'none', fontSize: 14, color: colors.textLo }}>{r.you ? 'You run the league' : 'Runs the league'}</Box>}
          </Box>
        ))}
      </Box>
      {n > 1 && <Text>You’ll take turns picking{size ? `, ${size} players each` : ''}. Nobody else can have a player once he’s picked. The order is drawn at random and turns round each time.</Text>}
      {league.runs && n > 1 && (
        <Box sx={{ mt: 3 }}>
          <Heading>How long does each pick get?</Heading>
          {[['live', 'Everyone at once'], ['slow', 'Over days']].map(([kind, label]) => (
            <Box key={kind} sx={{ mt: 1.5 }}>
              <Box id={`clock-${kind}`} sx={{ fontSize: 15, color: colors.textLo }}>{label}</Box>
              <Box role="radiogroup" aria-labelledby={`clock-${kind}`} sx={{ display: 'flex', gap: 3 }}>
                {CLOCKS.filter((c) => c[2] === kind).map(([s, words]) => (
                  <Tap key={s} role="radio" aria-checked={clock === s} onClick={() => { setClock(s); setSure(false); setProblem(''); }}
                    sx={{ minHeight: 48, fontSize: 16, fontWeight: 600, color: clock === s ? colors.textHi : colors.textMed, borderBottom: `2px solid ${clock === s ? colors.accent : 'transparent'}` }}>{words}</Tap>
                ))}
              </Box>
            </Box>
          ))}
          <Text>{isLive(clock) ? `Everyone needs to be here. It takes ${liveLength(clock, size * n)}.` : 'People pick when it suits them. The clock stops from midnight to 8 am in India.'} If someone’s {clockWords(clock)} {clock === 60 || clock === 3600 ? 'runs' : 'run'} out, we pick from their wishlist.</Text>
          {sure && <Text>Is everyone here who’s coming? Nobody can join once it starts.</Text>}
          <Problem>{problem}</Problem>
          <Button disabled={busy} onClick={start} sx={{ ...mainButton, mt: 2 }}>{sure ? 'Yes, start now' : 'Start the draft'}</Button>
        </Box>
      )}
    </>
  );
};

export default DraftLobby;
