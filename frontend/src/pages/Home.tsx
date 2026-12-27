import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  fetchActivity,
  fetchCustomReviews,
  fetchBooks,
  fetchPodcastSummary,
  fetchDecks,
  fetchReelsUnseenCount,
  fetchSharedBooks,
  updateDeck,
  type CustomReviewSummary,
  type Deck,
  type ReviewActivity,
} from "../auth/api";
import { useAuth } from "../auth/AuthContext";
import AddCardsCta from "../components/AddCardsCta";
import ContinueDecks from "../components/ContinueDecks";
import CustomReviewRounds from "../components/CustomReviewRounds";
import ExploreTiles from "../components/ExploreTiles";
import StreakBar from "../components/StreakBar";
import StudyBuddyCard from "../components/StudyBuddyCard";

/** Home is for getting back into a session fast: a small streak strip beside
 * the greeting, then the user's bookmarked decks with a Continue button each.
 * Adding cards comes next, louder the less there is to study: someone with no
 * cards at all gets it as the whole top of the page. Reels, Podcasts, Books
 * and Study Buddy are doorways underneath. */
export default function Home() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [decks, setDecks] = useState<Deck[] | null>(null);
  const [activity, setActivity] = useState<ReviewActivity | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [newReels, setNewReels] = useState(0);
  // Books is a doorway most users never need — it only earns a slot once they
  // actually have a book (their own or shared with them).
  const [hasBooks, setHasBooks] = useState(false);
  // Podcasts: the doorway shows whenever there's a source card to see (most
  // need an access request first); the badge counts unheard episodes.
  // Custom review rounds left half-way, so they can be picked up again.
  const [rounds, setRounds] = useState<CustomReviewSummary[]>([]);
  const [podcasts, setPodcasts] = useState<{ sources: number; episodes: number; listened: number } | null>(null);

  useEffect(() => {
    fetchDecks()
      .then(setDecks)
      .catch((err) => setError(err instanceof Error ? err.message : t("common.error")));
    fetchActivity()
      .then(setActivity)
      .catch(() => {});
    // Best-effort badge; the chip is a doorway either way.
    fetchReelsUnseenCount()
      .then((r) => setNewReels(r.count))
      .catch(() => {});
    Promise.all([fetchBooks().catch(() => []), fetchSharedBooks().catch(() => [])])
      .then(([own, shared]) => setHasBooks(own.length > 0 || shared.length > 0))
      .catch(() => {});
    fetchPodcastSummary()
      .then(setPodcasts)
      .catch(() => {});
    fetchCustomReviews({ status: "active", limit: 3 })
      .then(setRounds)
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Deck.counts on a parent deck already rolls up its descendants (see
  // deck_counts() in the backend), so only top-level decks give the true total.
  const remaining =
    decks &&
    decks
      .filter((d) => d.parent === null)
      .reduce((sum, d) => sum + d.counts.new + d.counts.learning + d.counts.due, 0);

  // An account can have decks and still have nothing to study (a fresh one gets
  // an empty deck), so what counts as "new here" is cards, not decks.
  const noCards = decks !== null && decks.every((d) => d.card_count === 0);

  // Taking a deck off Home: drop it from the list straight away, and put it
  // back if the server didn't take the change.
  function onUnbookmark(deck: Deck) {
    const mark = (bookmarked: boolean) =>
      setDecks((ds) => ds && ds.map((d) => (d.id === deck.id ? { ...d, bookmarked } : d)));
    mark(false);
    setError(null);
    updateDeck(deck.id, { bookmarked: false }).catch((err) => {
      mark(true);
      setError(err instanceof Error ? err.message : t("common.error"));
    });
  }

  const firstName = user?.display_name?.trim().split(/\s+/)[0] ?? "";

  return (
    <div className="home">
      <div className="home__top">
        <h1 className="home__greeting">
          {firstName ? t("home.greeting", { name: firstName }) : t("home.greetingNoName")}
        </h1>
        {decks !== null && !noCards && (
          <StreakBar activity={activity} remaining={remaining} />
        )}
      </div>

      {error && <div className="panel panel--error">{error}</div>}
      {decks === null ? (
        error ? null : (
          <div className="panel">{t("common.loading")}</div>
        )
      ) : noCards ? (
        <AddCardsCta decks={decks} variant="hero" />
      ) : (
        <ContinueDecks decks={decks} onUnbookmark={onUnbookmark} />
      )}

      {rounds.length > 0 && (
        <section className="continue">
          <div className="continue__head">
            <h2 className="continue__title">🎯 {t("customReview.unfinished")}</h2>
            <Link className="continue__all" to="/app/custom-reviews">
              {t("customReview.seeAll")}
            </Link>
          </div>
          <CustomReviewRounds rounds={rounds} />
        </section>
      )}

      {/* Still offered when the decks didn't load: Import doesn't need them. */}
      {!noCards && (decks !== null || error) && (
        <AddCardsCta decks={decks ?? []} variant={remaining === 0 ? "lead" : "quiet"} />
      )}

      <ExploreTiles newReels={newReels} podcasts={podcasts} hasBooks={hasBooks} />

      <StudyBuddyCard />
    </div>
  );
}
