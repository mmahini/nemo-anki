import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  deleteCustomSession,
  fetchCustomReviews,
  fetchDecks,
  type CustomReviewSummary,
  type Deck,
} from "../auth/api";
import CustomReviewRounds from "../components/CustomReviewRounds";

/**
 * Practice → Custom review: every custom review round in one place —
 * unfinished ones to continue, finished ones as history — and a deck picker
 * to start a new one (which opens that deck's setup screen).
 */
export default function CustomReviews() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [active, setActive] = useState<CustomReviewSummary[] | null>(null);
  const [finished, setFinished] = useState<CustomReviewSummary[]>([]);
  const [decks, setDecks] = useState<Deck[]>([]);
  const [deckId, setDeckId] = useState<number | "">("");

  useEffect(() => {
    fetchCustomReviews({ status: "active", limit: 100 })
      .then(setActive)
      .catch(() => setActive([]));
    fetchCustomReviews({ status: "finished", limit: 30 }).then(setFinished).catch(() => {});
    fetchDecks()
      .then((ds) => {
        const sorted = [...ds].sort((a, b) => a.full_name.localeCompare(b.full_name));
        setDecks(sorted);
        // Preselect the deck of the latest round, else the first deck.
        setDeckId((cur) => cur || sorted[0]?.id || "");
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    const latest = active?.[0] ?? finished[0];
    if (latest) setDeckId(latest.deck);
  }, [active, finished]);

  async function discard(r: CustomReviewSummary) {
    if (!window.confirm(t("customReview.discardConfirm"))) return;
    setActive((rs) => rs && rs.filter((x) => x.id !== r.id));
    await deleteCustomSession(r.id).catch(() => {});
  }

  return (
    <div className="practice creviews">
      <Link className="practice__back" to="/app/practice">{t("practice.backBtn")}</Link>
      <h1>{t("customReview.title")}</h1>
      <p className="practice__sub">{t("customReview.note")}</p>

      <section className="creviews__new">
        <h2 className="practicemenu__title">{t("customReview.startNew")}</h2>
        {decks.length === 0 ? (
          <p className="creview__hint">{t("customReview.noDecks")}</p>
        ) : (
          <div className="creviews__pick">
            <select
              className="input"
              value={deckId}
              aria-label={t("customReview.pickDeck")}
              onChange={(e) => setDeckId(e.target.value ? Number(e.target.value) : "")}
            >
              {decks.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.full_name.split("::").join(" › ")}
                </option>
              ))}
            </select>
            <button
              className="btn btn--primary"
              disabled={!deckId}
              onClick={() => navigate(`/app/study/${deckId}/custom`)}
            >
              {t("customReview.chooseCards")}
            </button>
          </div>
        )}
      </section>

      <section>
        <h2 className="practicemenu__title">{t("customReview.unfinished")}</h2>
        {active === null ? (
          <div className="panel">{t("common.loading")}</div>
        ) : active.length === 0 ? (
          <p className="creview__hint">{t("customReview.noneUnfinished")}</p>
        ) : (
          <CustomReviewRounds rounds={active} onDiscard={discard} />
        )}
      </section>

      {finished.length > 0 && (
        <section>
          <h2 className="practicemenu__title">{t("customReview.history")}</h2>
          <CustomReviewRounds rounds={finished} />
        </section>
      )}
    </div>
  );
}
