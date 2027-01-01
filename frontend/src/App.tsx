import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { cdpPage, initCdpPixel } from "./lib/cdp-pixel";
import { withoutShareToken } from "./lib/shareLink";
import { useAnalyticsConsent } from "./lib/consent";
import { captureReferralCode } from "./lib/referral";
import { AuthProvider } from "./auth/AuthContext";
import LandingPage from "./components/LandingPage";
import ProtectedRoute from "./pages/ProtectedRoute";
import SignIn from "./pages/SignIn";
import Verify from "./pages/Verify";
import JoinShared from "./pages/JoinShared";
import Welcome from "./pages/Welcome";
import AppShell from "./pages/AppShell";
import Home from "./pages/Home";
import Decks from "./pages/Decks";
import Stats from "./pages/Stats";
import DeckCards from "./pages/DeckCards";
import AddCard from "./pages/AddCard";
import ImportPage from "./pages/Import";
import Books from "./pages/Books";
import BookPage from "./pages/BookPage";
import Library from "./pages/Library";
import LibraryBook from "./pages/LibraryBook";
import Study from "./pages/Study";
import StudyCard from "./pages/StudyCard";
import CustomReview from "./pages/CustomReview";
import CustomReviewSession from "./pages/CustomReviewSession";
import CustomReviews from "./pages/CustomReviews";
import PlacementTest from "./pages/PlacementTest";
import PlacementTestRun from "./pages/PlacementTestRun";
import Practice from "./pages/Practice";
import Support from "./pages/Support";
import AiLimit from "./pages/AiLimit";
import Classroom from "./pages/Classroom";
import Reels from "./pages/Reels";
import Podcasts from "./pages/Podcasts";
import PodcastEpisode from "./pages/PodcastEpisode";
import PodcastFolder from "./pages/PodcastFolder";
import PodcastSource from "./pages/PodcastSource";
import Settings from "./pages/Settings";
import Learn from "./pages/Learn";
import UserActivity from "./pages/UserActivity";
import Topic from "./pages/Topic";
import Privacy from "./pages/Privacy";
import BackendStatus from "./components/BackendStatus";
import UpdateToast from "./components/UpdateToast";
import SpeechHelp from "./components/SpeechHelp";
import ConsentBanner from "./components/ConsentBanner";

// Emit a Wiser CDP pageview on every route change (no-op unless the pixel is configured).
function CdpRouteTracker() {
  const location = useLocation();
  // A page view goes out as soon as the visitor agrees, not only on the next
  // route change.
  const consent = useAnalyticsConsent();
  // Start engagement-time tracking + the page_leave beacon once (CDP-9.1).
  useEffect(() => {
    initCdpPixel();
  }, []);
  useEffect(() => {
    if (consent) cdpPage({ path: withoutShareToken(location.pathname) });
  }, [location.pathname, consent]);
  return null;
}

export default function App() {
  // Stash an invite link's ?ref= code before any routing; it's redeemed at
  // verify-otp (see lib/referral.ts).
  useEffect(() => {
    captureReferralCode();
  }, []);

  return (
    <AuthProvider>
      <BrowserRouter>
        <CdpRouteTracker />
        <BackendStatus />
        <UpdateToast />
        <SpeechHelp />
        <ConsentBanner />
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/auth/sign-in" element={<SignIn />} />
          <Route path="/auth/verify" element={<Verify />} />
          {/* A deck share link; works signed in or out. */}
          <Route path="/d/:token" element={<JoinShared kind="deck" />} />
          <Route path="/p/:token" element={<JoinShared kind="folder" />} />
          <Route element={<ProtectedRoute />}>
            {/* First-run walkthrough: full-screen, no nav — there's nothing to
                navigate to until it's done. */}
            <Route path="/welcome" element={<Welcome />} />
            {/* Study runs full-screen, outside the shell chrome. */}
            <Route path="/app/study/:deckId" element={<Study />} />
            <Route path="/app/study/card/:cardId" element={<StudyCard />} />
            <Route path="/app/study/:deckId/custom" element={<CustomReview />} />
            <Route path="/app/custom-review/:sessionId" element={<CustomReviewSession />} />
            {/* The quiz itself is full-screen too; its setup page lives in the
                shell as a main page (see PlacementTest). */}
            <Route path="/app/placement-test/run" element={<PlacementTestRun />} />
            <Route element={<AppShell />}>
              <Route path="/app" element={<Home />} />
              <Route path="/app/placement-test" element={<PlacementTest />} />
              <Route path="/app/decks" element={<Decks />} />
              <Route path="/app/stats" element={<Stats />} />
              <Route path="/app/users" element={<UserActivity />} />
              <Route path="/app/settings" element={<Settings />} />
              <Route path="/app/decks/:deckId" element={<DeckCards />} />
              <Route path="/app/decks/:deckId/add" element={<AddCard />} />
              <Route path="/app/books" element={<Books />} />
              <Route path="/app/books/:bookId" element={<BookPage />} />
              <Route path="/app/library" element={<Library />} />
              <Route path="/app/library/:bookId" element={<LibraryBook />} />
              <Route path="/app/import" element={<ImportPage />} />
              <Route path="/app/practice" element={<Practice />} />
              <Route path="/app/practice/:tab" element={<Practice />} />
              <Route path="/app/custom-reviews" element={<CustomReviews />} />
              {/* Writing and Conversation merged into Practice. Keep the old
                  paths working — they're bookmarked, and an installed PWA can
                  hold a stale link for a while. */}
              <Route path="/app/write" element={<Navigate to="/app/practice/write" replace />} />
              <Route
                path="/app/conversation"
                element={<Navigate to="/app/practice/speak" replace />}
              />
              <Route path="/app/support" element={<Support />} />
              <Route path="/app/ai-limit" element={<AiLimit />} />
              {/* The old purchase page. */}
              <Route path="/app/subscribe" element={<Navigate to="/app/ai-limit" replace />} />
              <Route path="/app/classroom" element={<Classroom />} />
              <Route path="/app/reels" element={<Reels />} />
              <Route path="/app/podcasts" element={<Podcasts />} />
              <Route path="/app/podcasts/folders/:slug" element={<PodcastFolder />} />
              <Route path="/app/podcasts/sources/:slug" element={<PodcastSource />} />
              <Route path="/app/podcasts/:episodeId" element={<PodcastEpisode />} />
              <Route path="/app/learn" element={<Learn />} />
              <Route path="/app/learn/:language/:slug" element={<Topic />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
