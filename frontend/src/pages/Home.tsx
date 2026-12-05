import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  fetchActivity,
  fetchBooks,
  fetchDecks,
  fetchReelsUnseenCount,
  fetchSharedBooks,
  type Deck,
  type ReviewActivity,
} from "../auth/api";
import { useAuth } from "../auth/AuthContext";
import ContinueDecks from "../components/ContinueDecks";
import StreakBar from "../components/StreakBar";
import StudyBuddyCard from "../components/StudyBuddyCard";

/** Home is for getting back into a session fast: a small streak strip beside
 * the greeting, then the decks studied most recently with a Continue button
 * each. Everything else — Reels, Import, Books, Study Buddy — is a compact
 * doorway underneath. */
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Deck.counts on a parent deck already rolls up its descendants (see
  // deck_counts() in the backend), so only top-level decks give the true total.
  const remaining =
    decks &&
    decks
      .filter((d) => d.parent === null)
      .reduce((sum, d) => sum + d.counts.new + d.counts.learning + d.counts.due, 0);

  const firstName = user?.display_name?.trim().split(/\s+/)[0] ?? "";

  return (
    <div className="home">
      <div className="home__top">
        <h1 className="home__greeting">
          {firstName ? t("home.greeting", { name: firstName }) : t("home.greetingNoName")}
        </h1>
        {decks !== null && decks.length > 0 && (
          <StreakBar activity={activity} remaining={remaining} />
        )}
      </div>

      {error ? (
        <div className="panel panel--error">{error}</div>
      ) : decks === null ? (
        <div className="panel">{t("common.loading")}</div>
      ) : decks.length === 0 ? (
        <div className="panel decks__empty">
          <h2>{t("home.noDecksTitle")}</h2>
          <p>{t("home.noDecksHint")}</p>
          <Link className="btn btn--primary" to="/app/decks">
            {t("home.goDecksBtn")}
          </Link>
        </div>
      ) : (
        <ContinueDecks decks={decks} />
      )}

      <nav className="home__shortcuts" aria-label={t("home.shortcutsAria")}>
        <Link
          className="homechip"
          to="/app/reels"
          title={newReels > 0 ? t("home.reelsBodyNew") : t("home.reelsBody")}
        >
          <span aria-hidden>🎬</span>
          {t("home.reelsTitle")}
          {newReels > 0 && (
            <span className="homechip__badge">
              {t("home.reelsNew", { count: Math.min(newReels, 99) })}
            </span>
          )}
        </Link>
        <Link className="homechip" to="/app/import" title={t("home.importBody")}>
          <span aria-hidden>↓</span>
          {t("home.importTitle")}
        </Link>
        {hasBooks && (
          <Link className="homechip" to="/app/books" title={t("home.booksBody")}>
            <span aria-hidden>📖</span>
            {t("home.booksTitle")}
          </Link>
        )}
      </nav>

      <StudyBuddyCard />
    </div>
  );
}
