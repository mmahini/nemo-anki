import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import type { Deck } from "../auth/api";

const MAX_RECENT = 4;

function studyable(d: Deck): number {
  return d.counts.new + d.counts.learning + d.counts.due;
}

/**
 * The decks studied most recently, newest first — but never two that overlap.
 * Studying a deck studies its whole subtree, so a deck and its parent (or any
 * ancestor) are the same cards twice: once one of them is listed, anything
 * above or below it in the tree is skipped. Someone who presses Study on a
 * parent deck every day sees that parent, not its lessons.
 */
function recentDecks(decks: Deck[]): Deck[] {
  const parentOf = new Map(decks.map((d) => [d.id, d.parent]));
  const isAncestor = (a: number, of: number) => {
    for (let p = parentOf.get(of) ?? null; p !== null; p = parentOf.get(p) ?? null) {
      if (p === a) return true;
    }
    return false;
  };
  const shown: Deck[] = [];
  const studied = decks
    .filter((d) => d.last_studied_at)
    .sort((a, b) => (a.last_studied_at! < b.last_studied_at! ? 1 : -1));
  for (const d of studied) {
    if (shown.length === MAX_RECENT) break;
    if (!shown.some((s) => isAncestor(s.id, d.id) || isAncestor(d.id, s.id))) shown.push(d);
  }
  return shown;
}

/**
 * Home's main block: the decks the user studied most recently, each one tap
 * from its study session. `last_studied_at` is stamped on the deck a session
 * was opened on, so this is the set they're actually working through rather
 * than the whole tree. Someone who hasn't studied yet gets their top-level
 * decks with cards waiting instead.
 */
export default function ContinueDecks({ decks }: { decks: Deck[] }) {
  const { t } = useTranslation();

  const recent = recentDecks(decks);
  // Deck.counts on a parent already rolls up its subtree, so top-level decks
  // are the non-overlapping set to offer a newcomer.
  const list = recent.length
    ? recent
    : decks.filter((d) => d.parent === null && studyable(d) > 0).slice(0, MAX_RECENT);
  // The one filled button on the page: the first deck that still has cards.
  const lead = list.find((d) => studyable(d) > 0);

  return (
    <section className="continue">
      <div className="continue__head">
        <h2 className="continue__title">
          {recent.length ? t("home.continueTitle") : t("home.startTitle")}
        </h2>
        <Link className="continue__all" to="/app/decks">
          {t("home.allDecks")}
        </Link>
      </div>

      {list.length === 0 ? (
        <p className="continue__empty">{t("dashboard.heroDoneTitle")}</p>
      ) : (
        <ul className="continue__list">
          {list.map((d) => {
            const left = studyable(d);
            const path = d.full_name.split("::").slice(0, -1).join(" › ");
            return (
              <li key={d.id}>
                <Link
                  className={`contdeck${d === lead ? " contdeck--lead" : ""}`}
                  to={left > 0 ? `/app/study/${d.id}` : `/app/decks/${d.id}`}
                >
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
                  </span>
                  {left > 0 && (
                    <span className={`btn ${d === lead ? "btn--primary" : "btn--ghost btn--sm"} contdeck__cta`}>
                      {recent.length ? t("home.continueBtn") : t("home.startBtn")}
                    </span>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
