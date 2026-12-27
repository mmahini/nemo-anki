import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  answerCustomSession,
  fetchCustomReviewSession,
  fetchCustomReviews,
  retryCustomSession,
  undoCustomSession,
  type Card,
  type CustomReviewSummary,
} from "../auth/api";
import { CardBack, CardFront } from "../components/CardFace";
import CardEditModal from "../components/CardEditModal";
import CustomReviewRounds, { describeFilters } from "../components/CustomReviewRounds";
import { promptSpeech } from "../lib/cardSpeech";
import { speak } from "../lib/tts";

type Rating = 1 | 2 | 3 | 4;

const RATING_KEYS: { rating: Rating; key: string; cls: string }[] = [
  { rating: 1, key: "study.again", cls: "grade grade--again" },
  { rating: 2, key: "study.hard", cls: "grade grade--hard" },
  { rating: 3, key: "study.good", cls: "grade grade--good" },
  { rating: 4, key: "study.easy", cls: "grade grade--easy" },
];

/**
 * One saved custom review round (started from pages/CustomReview.tsx).
 *
 * The round lives on the server — which cards are left, in what order, and
 * how each went the first time — and every answer moves it on there. So
 * closing the app or wandering off mid-round loses nothing: opening the round
 * again (Home, Practice → Custom review, the deck's setup screen) picks up at
 * the next card. A finished round shows its summary, then the deck's earlier
 * rounds underneath.
 *
 * Practice only: the cards' own schedules never change.
 */
export default function CustomReviewSession() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const id = Number(sessionId);

  const [round, setRound] = useState<CustomReviewSummary | null>(null);
  const [queue, setQueue] = useState<Card[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [flipped, setFlipped] = useState(false);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<CustomReviewSummary[]>([]);
  // Answers go out in the background, chained so they land in order; undo,
  // reloads and the summary wait for the chain first.
  const pending = useRef<Promise<unknown>>(Promise.resolve());
  const [inFlight, setInFlight] = useState(0);
  const shownAt = useRef<number>(Date.now());
  const current = queue[0];

  const load = useCallback(async () => {
    const d = await fetchCustomReviewSession(id);
    const byId = new Map(d.cards.map((c) => [c.id, c]));
    setRound(d);
    setQueue(d.queue.map((cid) => byId.get(cid)).filter((c): c is Card => !!c));
    setFlipped(false);
  }, [id]);

  useEffect(() => {
    setLoading(true);
    setError(null);
    load()
      .catch((err) => setError(err instanceof Error ? err.message : t("common.error")))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);

  const deckId = round?.deck;
  const back = useCallback(
    () => navigate(deckId ? `/app/decks/${deckId}` : "/app/custom-reviews"),
    [navigate, deckId],
  );

  useEffect(() => {
    shownAt.current = Date.now();
  }, [current?.id, flipped]);

  useEffect(() => {
    if (!current) return;
    const s = promptSpeech(current);
    if (s) speak(s.text, s.lang, { auto: true });
  }, [current?.id]);

  const grade = useCallback(
    (rating: Rating) => {
      if (!current || busy) return;
      const card = current;
      const elapsed = Date.now() - shownAt.current;
      // Move on at once, the same way the server will: "Again" goes to the back.
      setFlipped(false);
      setQueue((q) => (rating === 1 ? [...q.slice(1), card] : q.slice(1)));
      setInFlight((n) => n + 1);
      pending.current = pending.current
        .then(() => answerCustomSession(id, card.id, rating, elapsed))
        .then((summary) => setRound((r) => (r ? { ...r, ...summary } : summary)))
        .catch(async () => {
          // Out of step with the server (another tab, a lost answer): take
          // its word for where the round is.
          await load().catch(() => {});
        })
        .finally(() => setInFlight((n) => n - 1));
    },
    [current, busy, id, load],
  );

  const undo = useCallback(async () => {
    if (busy || !round || round.answers === 0) return;
    setBusy(true);
    try {
      await pending.current;
      await undoCustomSession(id);
      await load();
    } catch {
      /* nothing to undo */
    } finally {
      setBusy(false);
    }
  }, [busy, round, id, load]);

  const finished = !loading && !current && inFlight === 0 && round !== null;

  // On the summary: the deck's earlier finished rounds.
  useEffect(() => {
    if (!finished || !round) return;
    fetchCustomReviews({ deck: round.deck, status: "finished", limit: 11 })
      .then((rs) => setHistory(rs.filter((r) => r.id !== round.id).slice(0, 10)))
      .catch(() => {});
  }, [finished, round?.id, round?.deck]);

  async function retry() {
    if (!round || busy) return;
    setBusy(true);
    try {
      const next = await retryCustomSession(round.id);
      navigate(`/app/custom-review/${next.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (editing) return;
      if (e.key === "Escape") return void back();
      if (e.key === "u" || e.key === "U") return void undo();
      if (!current) return;
      if (e.key === "e" || e.key === "E") return void (!current?.view_only && setEditing(true));
      if (!flipped) {
        if (e.key === " " || e.key === "Enter") {
          e.preventDefault();
          setFlipped(true);
        }
        return;
      }
      if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        grade(3);
      } else if (["1", "2", "3", "4"].includes(e.key)) {
        grade(Number(e.key) as Rating);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [current, flipped, grade, undo, back, editing]);

  if (loading) return <div className="study"><div className="panel">{t("study.loading")}</div></div>;

  const remaining = new Set(queue.map((c) => c.id)).size;

  return (
    <div className="study">
      <header className="study__bar">
        <button className="btn btn--ghost btn--sm" onClick={back}>{t("customReview.backBtn")}</button>
        {current ? (
          <span className="study__progress">
            {/* ltr: in Persian "1 / 2" would otherwise read as "2 / 1". */}
            <span className="count count--due" dir="ltr" title={t("customReview.remaining")}>
              {remaining} / {round?.total ?? 0}
            </span>
          </span>
        ) : (
          <span className="creview__badge">{t("customReview.badge")}</span>
        )}
        <button className="btn btn--ghost btn--sm" onClick={undo} disabled={busy || !round?.answers}>
          {t("study.undo")}
        </button>
      </header>

      {error && <div className="panel panel--error">{error}</div>}

      {!round ? null : current ? (
        <div className="study__stage">
          {!current.view_only && (
            <div className="cardtools">
              <button className="cardtools__btn" title={t("review.editCard")} onClick={() => setEditing(true)}>✎</button>
            </div>
          )}
          <div className={`reviewcard ${flipped ? "is-flipped" : ""}`}>
            <CardFront card={current} />
            {flipped && <hr className="reviewcard__rule" />}
            {flipped && <CardBack card={current} />}
          </div>
          <div className="reviewbar">
            {!flipped ? (
              <button className="btn btn--primary btn--lg study__show" onClick={() => setFlipped(true)}>
                {t("study.showAnswer")} <kbd>{t("review.spaceKey")}</kbd>
              </button>
            ) : (
              <div className="grades">
                {RATING_KEYS.map((m) => (
                  <button key={m.rating} className={m.cls} disabled={busy} onClick={() => grade(m.rating)}>
                    <span className="grade__label">{t(m.key)}</span>
                    <kbd>{m.rating}</kbd>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : !finished ? (
        <div className="panel">{t("study.loading")}</div>
      ) : (
        <div className="creview creview--done">
          <div className="study__done">
            <div className="study__done-emoji">🎯</div>
            <h2>{t("customReview.doneTitle")}</h2>
            <p className="creview__deck">{round.deck_name} · {describeFilters(round.filters, t)}</p>
            <p>{t("customReview.doneSummary", { cards: round.answered, knew: round.knew })}</p>
            <p className="creview__hint">{t("customReview.doneNote")}</p>
            <div className="creview__doneactions">
              {round.missed > 0 && (
                <button className="btn btn--primary" disabled={busy} onClick={retry}>
                  {t("customReview.againMissed", { count: round.missed })}
                </button>
              )}
              <Link className="btn btn--ghost" to={`/app/study/${round.deck}/custom`}>{t("customReview.newRound")}</Link>
              <button className="btn btn--ghost" onClick={back}>{t("customReview.backToDeck")}</button>
            </div>
          </div>

          {history.length > 0 && (
            <section className="creview__group">
              <h2>{t("customReview.historyHere")}</h2>
              <CustomReviewRounds rounds={history} showDeck={false} />
            </section>
          )}
        </div>
      )}

      {editing && current && (
        <CardEditModal
          card={current}
          onClose={() => setEditing(false)}
          onDeleted={() => {
            // The server drops a deleted card from the round on the next load.
            setFlipped(false);
            setQueue((q) => q.filter((c) => c.id !== current.id && c.reverse_of !== current.id));
          }}
          onSaved={(u) => setQueue((q) => q.map((c) => (c.id === u.id ? { ...c, ...u } : c)))}
        />
      )}
    </div>
  );
}
