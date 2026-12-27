import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import type { Deck } from "../auth/api";

function IconPlus() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden>
      <path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}

/** A fanned stack of cards with a plus on the front one. */
function CardStack() {
  return (
    <svg className="addcta__art" viewBox="0 0 64 64" fill="none" aria-hidden>
      <rect x="21" y="9" width="30" height="40" rx="6" transform="rotate(14 36 29)" fill="currentColor" opacity=".28" />
      <rect x="17" y="10" width="30" height="40" rx="6" transform="rotate(4 32 30)" fill="currentColor" opacity=".5" />
      <rect x="12" y="13" width="30" height="40" rx="6" transform="rotate(-7 27 33)" fill="currentColor" />
      <path className="addcta__artplus" d="M27 26v14M20 33h14" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );
}

/** Where "write one by hand" goes: the deck studied last, else the first one. */
function manualDeck(decks: Deck[]): Deck | undefined {
  return decks.filter((d) => !d.view_only).sort((a, b) =>
    (b.last_studied_at ?? "").localeCompare(a.last_studied_at ?? ""),
  )[0];
}

/**
 * Home's way to add cards. Import is the main road; writing a single card by
 * hand stays one tap away.
 *
 * - `hero`: the user has no cards, so this is the one thing to do on the page.
 * - `lead`: nothing left to study today, so it carries the page's filled button.
 * - `quiet`: cards are waiting; it sits below them with a softer button.
 */
export default function AddCardsCta({
  decks,
  variant,
}: {
  decks: Deck[];
  variant: "hero" | "lead" | "quiet";
}) {
  const { t } = useTranslation();
  const hero = variant === "hero";
  const deck = manualDeck(decks);

  return (
    <section className={`addcta addcta--${variant}`} aria-labelledby="addcta-title">
      <CardStack />
      <div className="addcta__text">
        <h2 className="addcta__title" id="addcta-title">
          {t(hero ? "home.addFirstTitle" : "home.addTitle")}
        </h2>
        <p className="addcta__body">{t(hero ? "home.addFirstBody" : "home.addBody")}</p>
      </div>
      <div className="addcta__actions">
        <Link className={`btn addcta__btn${hero ? " btn--lg" : ""}`} to="/app/import">
          <IconPlus />
          {t("home.addBtn")}
        </Link>
        <Link className="addcta__manual" to={deck ? `/app/decks/${deck.id}/add` : "/app/decks"}>
          {deck ? t("home.addManual", { deck: deck.name }) : t("home.addManualNoDeck")}
        </Link>
      </div>
    </section>
  );
}
