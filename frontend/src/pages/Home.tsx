import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  fetchActivity,
  fetchCustomReviews,
  fetchDecks,
  fetchLanguageLimits,
  fetchReelsUnseenCount,
  updateDeck,
  type CustomReviewSummary,
  type Deck,
  type LanguageLimitRow,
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
 * cards at all gets it as the whole top of the page. Learn, Reels, Podcasts
 * and Study Buddy are the doorways underneath. */
export default function Home() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [decks, setDecks] = useState<Deck[] | null>(null);
  const [activity, setActivity] = useState<ReviewActivity | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [newReels, setNewReels] = useState(0);
  // Custom review rounds left half-way, so they can be picked up again.
  // What is left today per language: one budget for all the decks in it.
  const [languages, setLanguages] = useState<LanguageLimitRow[] | null>(null);
  const [rounds, setRounds] = useState<CustomReviewSummary[]>([]);

  useEffect(() => {
    fetchDecks()
      .then(setDecks)
      .catch((err) => setError(err instanceof Error ? err.message : t("common.error")));
    fetchLanguageLimits()
      .then(setLanguages)
      .catch(() => {});
    fetchActivity()
      .then(setActivity)
      .catch(() => {});
    // Only a badge: the tile is a doorway either way.
    fetchReelsUnseenCount()
      .then((r) => setNewReels(r.count))
      .catch(() => {});
    fetchCustomReviews({ status: "active", limit: 3 })
      .then(setRounds)
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // New and due cards come from the languages, not the decks: decks of one
  // language share its daily limits, so adding up theirs would count cards twice.
  // Cards being learned have no limit; a parent deck's count already includes its
  // sub-decks, so only top-level decks are added up.
  const remaining =
    decks &&
    languages &&
    languages.reduce((sum, l) => sum + l.today.new + l.today.due, 0) +
      decks.filter((d) => d.parent === null).reduce((sum, d) => sum + d.counts.learning, 0);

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

      <ExploreTiles newReels={newReels} />

      <StudyBuddyCard />
    </div>
  );
}
