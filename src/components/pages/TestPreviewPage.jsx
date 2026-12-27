import React, { useEffect, useMemo, useState } from 'react';
import { Box } from '@mui/material';
import { useLocation } from 'react-router-dom';
import axios from 'axios';
import config from '../../config';
import { colors } from '../../theme/hindsightDark';
import useIsMobile from '../../hooks/useIsMobile';
import { fetchTestDay } from '../../data/iplSchedule';
import { getPreviewStartDate } from '../../utils/dateDefaults';
import StoryGrid from '../story/StoryGrid';
import StoryPreview from '../story/StoryPreview';
import { toStoryChapters } from '../story/visuals';

/**
 * A Test preview: /venue?venue=…&team1=…&team2=…&fmt=mens-test. The same story cards as the other formats' previews
 * (GET /match-preview/…/cards), asking Test questions (services/preview_cards/red_ball.py). No classic page: that one is
 * built on two innings. Opened from a fixture (matchId), it starts with the match itself: how it stands and what the next
 * day is usually like (GET /fixtures/{id}/test-day). Those cards change daily, so they aren't part of the saved story. Closing the story on a phone leaves the cards in a list.
 */
const TestPreviewPage = () => {
  const { search } = useLocation();
  const { isMobile } = useIsMobile();
  const [venue, team1, team2, matchId] = useMemo(() => {
    const q = new URLSearchParams(search);
    return ['venue', 'team1', 'team2', 'matchId'].map((k) => q.get(k));
  }, [search]);
  const [state, setState] = useState({ status: 'loading', data: null });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setState({ status: 'loading', data: null });
    // Both together: cards added later would move the story under the reader.
    const day = matchId ? fetchTestDay(matchId) : Promise.resolve(null);
    axios.get(`${config.API_URL}/match-preview/${[venue, team1, team2].map(encodeURIComponent).join('/')}/cards`,
      { params: { format: 'TEST', start_date: getPreviewStartDate('TEST'), include_international: true, top_teams: 20 } })
      .then(async (r) => {
        const today = await day;
        if (!cancelled) setState({ status: 'ready', data: r.data, today });
      })
      .catch(() => { if (!cancelled) setState({ status: 'error', data: null }); });
    return () => { cancelled = true; };
  }, [venue, team1, team2, matchId, attempt]);

  useEffect(() => { document.title = `${team1} v ${team2} Test preview · Hindsight`; }, [team1, team2]);
  const chapters = useMemo(() => [
    ...toStoryChapters(state.today?.expect && { chapters: [{ id: 'today', title: `Day ${state.today.expect.day}`, cards: state.today.expect.cards }] }, { isMobile }),
    ...toStoryChapters(state.data, { isMobile }),
  ], [state.data, state.today, isMobile]);
  const note = (text, retry = false) => (
    <Box sx={{ py: 6, px: 2, textAlign: 'center', color: colors.textLo }}>
      {text}{retry && <> <Box component="button" type="button" onClick={() => setAttempt((n) => n + 1)} sx={{ all: 'unset', cursor: 'pointer', color: colors.accent }}>Try again</Box></>}
    </Box>
  );
  if (state.status === 'error') return note("This preview couldn't load just now.", true);
  return (
    <Box sx={{ my: { xs: 1.5, md: 3 }, px: { xs: 1, md: 0 } }}>
      <StoryPreview chapters={chapters} loading={state.status === 'loading'} fixtureLabel={`${team1} v ${team2} · ${(venue || '').split(',')[0]}`}
        classicPage={chapters.length ? <StoryGrid chapters={chapters} onOpen={() => {}} /> : note("We don't have enough Tests between these sides or at this ground for a preview.")} />
    </Box>
  );
};

export default TestPreviewPage;
