import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import type { Deck } from "../auth/api";

const MAX_STARTERS = 4;

function studyable(d: Deck): number {
  return d.counts.new + d.counts.learning + d.counts.due;
}

/** Most recently studied first; bookmarked-but-never-studied decks after, by name. */
function byRecency(a: Deck, b: Deck): number {
  if (a.last_studied_at && b.last_studied_at) return a.last_studied_at < b.last_studied_at ? 1 : -1;
  if (a.last_studied_at || b.last_studied_at) return a.last_studied_at ? -1 : 1;
  return a.full_name.localeCompare(b.full_name);
}

/**
 * Home's main block: the user's bookmarked decks. A row opens the deck, as on
 * the decks page; its button goes straight to studying. The system bookmarks the decks a user studies (see
 * apps/decks/bookmarks.py); they can add more from a deck's ⋯ menu, and take
 * one off right here with the bookmark button — it then stays off. Someone who
 * hasn't studied anything yet gets their top-level decks with cards waiting
 * instead.
 */
export default function ContinueDecks({
  decks,
  onUnbookmark,
}: {
  decks: Deck[];
  /** Home passes this to let the user take a deck off the list; where it's
   * left out (Practice) the rows are just doorways. */
  onUnbookmark?: (deck: Deck) => void;
}) {
  const { t } = useTranslation();

  const bookmarked = decks.filter((d) => d.bookmarked).sort(byRecency);
  // Newcomer: nothing bookmarked because nothing was ever studied. Deck.counts
  // on a parent already rolls up its subtree, so top-level decks are the
  // non-overlapping set to offer.
  const newcomer = bookmarked.length === 0 && !decks.some((d) => d.last_studied_at);
  const list = newcomer
    ? decks.filter((d) => d.parent === null && studyable(d) > 0).slice(0, MAX_STARTERS)
    : bookmarked;
  // The one filled button on the page: the first deck that still has cards.
  const lead = list.find((d) => studyable(d) > 0);

  return (
    <section className="continue">
      <div className="continue__head">
        <h2 className="continue__title">
          {newcomer ? t("home.startTitle") : t("home.continueTitle")}
        </h2>
        <Link className="continue__all" to="/app/decks">
          {t("home.allDecks")}
        </Link>
      </div>

      {list.length === 0 ? (
        <p className="continue__empty">
          {newcomer ? t("dashboard.heroDoneTitle") : t("home.noBookmarks")}
        </p>
      ) : (
        <ul className="continue__list">
          {list.map((d) => {
            const left = studyable(d);
            const path = d.full_name.split("::").slice(0, -1).join(" › ");
            return (
              <li key={d.id} className={`contdeck${d === lead ? " contdeck--lead" : ""}`}>
                <Link className="contdeck__main" to={`/app/decks/${d.id}`}>
                  <span className="contdeck__text">
                    {path && <span className="contdeck__path">{path}</span>}
                    <span className="contdeck__name">{d.name}</span>
                    <span className="contdeck__counts">
                      {left > 0
                        ? t("dashboard.studySub", {
                            new: d.counts.new,
                            learning: d.counts.learning,
                            due: d.counts.due,
                          })
                        : t("home.doneToday")}
                    </span>
                    {d.counts.unseen > 0 && (
                      <span className="contdeck__unseen">
                        {t("home.unseen", { count: d.counts.unseen })}
                      </span>
                    )}
                  </span>
                </Link>
                {left > 0 && (
                  <Link
                    className={`btn ${d === lead ? "btn--primary" : "btn--ghost btn--sm"} contdeck__cta`}
                    to={`/app/study/${d.id}`}
                  >
                    {newcomer ? t("home.startBtn") : t("home.continueBtn")}
                  </Link>
                )}
                {d.bookmarked && onUnbookmark && (
                  <button
                    type="button"
                    className="contdeck__unmark"
                    title={t("home.removeBookmark", { name: d.name })}
                    aria-label={t("home.removeBookmark", { name: d.name })}
                    onClick={() => onUnbookmark(d)}
                  >
                    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden>
                      <path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4.5L5 21V4a1 1 0 0 1 1-1z" fill="currentColor" />
                    </svg>
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
