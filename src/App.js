import React, { useEffect } from 'react';
import {
  Container,
  Box,
  Typography,
  useMediaQuery,
  useTheme,
} from '@mui/material';
import { BrowserRouter as Router, Routes, Route, Link, useLocation, Navigate } from 'react-router-dom';
import HomePage from './components/home/HomePage';
import SiteBar, { hasBothLooks } from './components/nav/SiteBar';
import { MOBILE_NAV_HEIGHT } from './components/nav/navMetrics';
import { MensT20Scope, useFormat } from './context/FormatContext';
import { pageViewKey, trackPageView } from './utils/analytics';
import lazyWithRetry from './utils/lazyWithRetry';
import ChunkErrorBoundary from './components/ui/ChunkErrorBoundary';

// Landing plan L6: every page but the home page loads when visited, so the first visit downloads the home page and
// the app shell, not the whole site (the main bundle was 976 kB gzipped). The home page stays in the main bundle: it
// is the most-visited first page and has a static first screen in public/index.html.
const PlayerPage = lazyWithRetry(() => import('./components/pages/PlayerPage'));
const TeamPage = lazyWithRetry(() => import('./components/pages/TeamPage'));
const IntlXIPage = lazyWithRetry(() => import('./components/pages/IntlXIPage'));
const LineupLabPage = lazyWithRetry(() => import('./components/pages/LineupLabPage'));
const VenuePage = lazyWithRetry(() => import('./components/pages/VenuePage'));
const QueryPage = lazyWithRetry(() => import('./components/query2/QueryPage'));
const ComparePage = lazyWithRetry(() => import('./components/pages/ComparePage'));
const MatchupsPage = lazyWithRetry(() => import('./components/pages/MatchupsPage'));
const GamesPage = lazyWithRetry(() => import('./components/pages/GamesPage'));
const ConnectPage = lazyWithRetry(() => import('./components/pages/ConnectPage'));
const PreviewPage = lazyWithRetry(() => import('./components/pages/PreviewPage'));
const FieldingPage = lazyWithRetry(() => import('./components/pages/FieldingPage'));
const VenuesPage = lazyWithRetry(() => import('./components/pages/VenuesPage'));
const IPLPredictions = lazyWithRetry(() => import('./components/IPLPredictions'));
const WrappedPage = lazyWithRetry(() => import('./components/wrapped/WrappedPage'));
const GoogleSearchLanding = lazyWithRetry(() => import('./components/search/GoogleSearchLanding'));
const GuessInningsGame = lazyWithRetry(() => import('./components/games/GuessInningsGame'));
const PlayerJourneysGame = lazyWithRetry(() => import('./components/games/PlayerJourneysGame'));
const CallItGame = lazyWithRetry(() => import('./components/games/CallItGame'));
const HigherLowerGame = lazyWithRetry(() => import('./components/games/HigherLowerGame'));
const SeasonDraftGame = lazyWithRetry(() => import('./components/games/SeasonDraftGame'));
const AuctionPage = lazyWithRetry(() => import('./components/pages/AuctionPage'));
const CreditsPage = lazyWithRetry(() => import('./components/CreditsPage'));
const AccountPage = lazyWithRetry(() => import('./components/account/AccountPage'));
const PickPage = lazyWithRetry(() => import('./components/fantasy/PickPage'));
const FantasyHome = lazyWithRetry(() => import('./components/fantasy/FantasyHome'));
const CaptainPage = lazyWithRetry(() => import('./components/fantasy/CaptainPage'));
const ScoresPage = lazyWithRetry(() => import('./components/fantasy/ScoresPage'));
const LeaguePage = lazyWithRetry(() => import('./components/fantasy/LeaguePage'));
const DraftPage = lazyWithRetry(() => import('./components/fantasy/DraftPage'));
const LineupPage = lazyWithRetry(() => import('./components/fantasy/LineupPage'));
const SwapPage = lazyWithRetry(() => import('./components/fantasy/SwapPage'));
const JoinPage = lazyWithRetry(() => import('./components/fantasy/JoinPage'));
const PrivacyPage = lazyWithRetry(() => import('./components/account/PrivacyPage'));
const FantasyPlanner = lazyWithRetry(() => import('./components/FantasyPlanner'));
const MatchPage = lazyWithRetry(() => import('./components/pages/MatchPage'));

// While a page's code loads: an empty screen of the page background, a full viewport tall, so the footer doesn't
// flash up under the header and then drop away when the page arrives.
const RouteFallback = () => <Box aria-busy="true" sx={{ minHeight: '100vh' }} />;

// Admin queue: loaded only when visited, so it adds nothing to the public bundle.
const AdminPage = lazyWithRetry(() => import('./components/admin/AdminPage'));
const IgSlide = lazyWithRetry(() => import('./components/ig/IgSlide'));
const IgLinks = lazyWithRetry(() => import('./components/ig/IgLinks'));
const IgReel = lazyWithRetry(() => import('./components/ig/reel/IgReel'));
const NotesList = lazyWithRetry(() => import('./components/notes/NotesList'));
const NotePage = lazyWithRetry(() => import('./components/notes/NotePage'));
const ScorecardList = lazyWithRetry(() => import('./components/pages/ScorecardList'));
const GraphicPage = lazyWithRetry(() => import('./components/GraphicPage'));
const GraphicsLanding = lazyWithRetry(() => import('./components/GraphicsLanding'));
const AdminNotes = lazyWithRetry(() => import('./components/notes/AdminNotes'));
const AdminStorylines = lazyWithRetry(() => import('./components/admin/AdminStorylines'));

// Redirect /bowler?name=X&autoload=true to /player?name=X&tab=bowling&autoload=true
const BowlerRedirect = () => {
  const location = useLocation();
  const searchParams = new URLSearchParams(location.search);
  searchParams.set('tab', 'bowling');
  return <Navigate to={`/player?${searchParams.toString()}`} replace />;
};

// A renamed route: the old path's links (with their query) land on the new one.
const KeepQueryRedirect = ({ to }) => {
  const { search } = useLocation();
  return <Navigate to={`${to}${search}`} replace />;
};

// Room under a page's last row for the phone's fixed bar.
const BarSpacer = () => <Box sx={{ display: { md: 'none' }, height: `calc(${MOBILE_NAV_HEIGHT + 12}px + env(safe-area-inset-bottom, 0px))` }} />;

const AppContent = () => {
  const location = useLocation();
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('sm'));
  const { active: activeFormat, selectFormat } = useFormat();

  // One page_view per route change (query-string changes on the same page count too: a
  // new player or scorecard is a new view).
  // (pageViewKey: on 19-0 the query changes with every pick, which isn't a new view.)
  const pageKey = pageViewKey(location);
  useEffect(() => {
    trackPageView();
  }, [pageKey]);

  // In-app links carry ?fmt= so the destination opens in the right format (a Home fixture card
  // opens an ODI preview in ODI; a preview's Explore link opens the query builder in the same
  // format). FormatProvider sits outside the router and only reads ?fmt= on first page load, so
  // apply it here whenever navigation brings a different one.
  const urlFormatSlug = new URLSearchParams(location.search).get('fmt');
  useEffect(() => {
    if (urlFormatSlug && activeFormat?.slug && urlFormatSlug !== activeFormat.slug) {
      selectFormat(urlFormatSlug);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [urlFormatSlug]);


  
  // Helper function to get query parameters from URL
  const getQueryParam = (param) => {
    const searchParams = new URLSearchParams(location.search);
    return searchParams.get(param);
  };
  
  const isQueryRoute = location.pathname === '/query';
  // A ground with no teams is the venue page (TEAM_VENUE_PLAN.md G2); two teams make it the match preview.
  const venueOnly = location.pathname === '/venue' && Boolean(getQueryParam('venue'))
    && !getQueryParam('team1') && !getQueryParam('team2');

  // Wrapped is a full-screen story with its own chrome.
  const bars = !location.pathname.startsWith('/wrapped');

  // Instagram slides (src/components/ig/IgSlide.jsx): the slide alone, no site chrome, for the renderer to screenshot.
  if (location.pathname.startsWith('/ig/')) {
    return (
      <React.Suspense fallback={null}>
        <Routes>
          {/* Motion Reels (src/components/ig/reel): before /ig/:carouselId/:n so "reel" is not read as a slide number. */}
          <Route path="/ig/reel" element={<IgReel />} />
          <Route path="/ig/:carouselId/reel" element={<IgReel />} />
          <Route path="/ig/:carouselId/:n" element={<IgSlide />} />
        </Routes>
      </React.Suspense>
    );
  }

  if (location.pathname === '/') return <><SiteBar /><HomePage /><BarSpacer /></>;

  return (
    <>
    {bars && <SiteBar />}
    <Container
      maxWidth={isQueryRoute ? false : "xl"}
      sx={{
        px: { xs: isQueryRoute ? 0 : 1, sm: isQueryRoute ? 0 : 2, md: isQueryRoute ? 0 : 3 },
        minHeight: isQueryRoute ? '100vh' : 'auto',
        pt: hasBothLooks(location.pathname) ? { xs: 0, md: 1 } : { xs: 1.5, md: 3 },
      }}
    >
      <ChunkErrorBoundary resetKey={location.pathname}>
      <React.Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/player" element={<PlayerPage />} />
        <Route path="/bowler" element={<BowlerRedirect />} />
        {/* The menu overhaul (5 Nov 2026): retired pages redirect to what replaced them. */}
        <Route path="/comparison" element={<Navigate to="/compare" replace />} />
        <Route path="/matchups" element={<MatchupsPage />} />
        <Route path="/compare" element={<ComparePage />} />
        <Route path="/games" element={<GamesPage />} />
        <Route path="/auction" element={<AuctionPage />} />
        <Route path="/connect" element={<ConnectPage />} />
        <Route path="/fielding" element={<FieldingPage />} />
        <Route path="/venues" element={<VenuesPage />} />
        <Route path="/query" element={<QueryPage isMobile={isMobile} />} />
        <Route path="/team" element={<TeamPage />} />
        <Route path="/pick-xi" element={<IntlXIPage />} />
        <Route path="/team-builder" element={<LineupLabPage />} />
        <Route path="/team-comparison" element={<Navigate to="/team" replace />} />
        <Route path="/doppelgangers" element={<Navigate to="/player" replace />} />
        <Route path="/ipl-predictions" element={<MensT20Scope><IPLPredictions /></MensT20Scope>} />
        <Route path="/rankings" element={<Navigate to="/player" replace />} />
        <Route path="/games/guess-innings" element={<MensT20Scope><GuessInningsGame isMobile={isMobile} /></MensT20Scope>} />
        <Route path="/games/player-journeys" element={<MensT20Scope><PlayerJourneysGame /></MensT20Scope>} />
        <Route path="/games/call-it" element={<MensT20Scope><CallItGame /></MensT20Scope>} />
        <Route path="/games/higher-lower" element={<MensT20Scope><HigherLowerGame /></MensT20Scope>} />
        <Route path="/games/19-0" element={<SeasonDraftGame key="IPL" league="IPL" />} />
        <Route path="/games/15-0" element={<SeasonDraftGame key="BBL" league="BBL" />} />
        <Route path="/games/season-draft" element={<KeepQueryRedirect to="/games/19-0" />} />
        <Route path="/wrapped/2025" element={<WrappedPage />} />
        <Route path="/search" element={<GoogleSearchLanding />} />
        <Route path="/credits" element={<CreditsPage />} />
        <Route path="/account" element={<AccountPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/fantasy" element={<FantasyHome />} />
        <Route path="/fantasy/pick" element={<PickPage />} />
        <Route path="/fantasy/scores" element={<ScoresPage />} />
        <Route path="/fantasy/league/:id/team/:member" element={<ScoresPage />} />
        <Route path="/fantasy/captain" element={<CaptainPage />} />
        <Route path="/fantasy/league/:id" element={<LeaguePage />} />
        <Route path="/fantasy/league/:id/draft" element={<DraftPage />} />
        <Route path="/fantasy/league/:id/lineup" element={<LineupPage />} />
        <Route path="/fantasy/league/:id/captain" element={<CaptainPage />} />
        <Route path="/fantasy/league/:id/swaps" element={<SwapPage />} />
        <Route path="/fantasy/join/:code" element={<JoinPage />} />
        <Route path="/fantasy-planner" element={<MensT20Scope><FantasyPlanner isMobile={isMobile} /></MensT20Scope>} />
        <Route path="/scorecard/:matchId" element={<MatchPage />} />
        <Route path="/scorecards" element={<ScorecardList />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="/admin/notes" element={<AdminNotes />} />
        <Route path="/admin/storylines" element={<AdminStorylines />} />
        <Route path="/notes" element={<NotesList />} />
        <Route path="/notes/:slug" element={<NotePage />} />
        <Route path="/g/:id" element={<GraphicPage />} />
        <Route path="/links" element={<IgLinks />} />
        <Route path="/graphics" element={<GraphicsLanding />} />
        <Route path="/venue" element={venueOnly ? <VenuePage /> : <PreviewPage />} />
      </Routes>
      </React.Suspense>
      </ChunkErrorBoundary>
      {!location.pathname.startsWith('/wrapped') && (
        <Box
          sx={{
            mt: 4,
            mb: 3,
            pt: 2,
            borderTop: '1px solid',
            borderColor: 'divider',
            textAlign: 'center',
          }}
        >
          <Typography
            component={Link}
            to="/credits"
            variant="body2"
            sx={{
              color: 'text.secondary',
              textDecoration: 'none',
              display: 'inline-flex',
              alignItems: 'center',
              minHeight: 32,
              '&:hover': {
                color: 'primary.main',
              },
            }}
          >
            Credits & Acknowledgements
          </Typography>
        </Box>
      )}
      {bars && <BarSpacer />}
    </Container>
    </>
  );
};

const App = () => {
  return (
    <Router>
      <AppContent />
    </Router>
  );
};

export default App;
