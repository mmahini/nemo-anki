import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  answerCustomReview,
  countCustomReview,
  fetchCustomReview,
  fetchDecks,
  undoCustomReview,
  type Card,
  type CustomReviewFilters,
  type Deck,
} from "../auth/api";
import { CardBack, CardFront } from "../components/CardFace";
import CardEditModal from "../components/CardEditModal";
import { promptSpeech } from "../lib/cardSpeech";
import { speak } from "../lib/tts";

/**
 * Custom review: go through a filtered set of a deck's cards — every noun,
 * every verb, the cards not due for a month or more… — exactly like a study
 * session, but as extra practice. No card's schedule changes and the daily
 * limits, streak and stats ignore it; the answers are only logged as activity.
 *
 * Three phases on one route: setup (filters + live count) → session → summary.
 */

type Rating = 1 | 2 | 3 | 4;
type Phase = "setup" | "session" | "done";

const RATING_KEYS: { rating: Rating; key: string; cls: string }[] = [
  { rating: 1, key: "study.again", cls: "grade grade--again" },
  { rating: 2, key: "study.hard", cls: "grade grade--hard" },
  { rating: 3, key: "study.good", cls: "grade grade--good" },
  { rating: 4, key: "study.easy", cls: "grade grade--easy" },
];

const TYPE_OPTIONS = [
  "noun", "verb", "adjective", "adverb", "preposition", "vocab",
  "perfekt", "sentence", "connector", "grammar",
];
const STATE_OPTIONS = ["new", "learning", "review", "suspended"];
const DUE_OPTIONS: (number | null)[] = [null, 7, 30, 90, 180];
const LIMIT_OPTIONS: (number | null)[] = [20, 50, 100, null];

const DEFAULT_FILTERS: CustomReviewFilters = {
  types: [],
  states: [],
  dueAfter: null,
  lapsed: false,
  direction: "",
  order: "random",
  limit: 50,
};

/** One-tap starting points for the common asks. */
const PRESETS: { key: string; filters: Partial<CustomReviewFilters> }[] = [
  { key: "whole", filters: { limit: null, order: "deck" } },
  { key: "longAgo", filters: { dueAfter: 30, states: [] } },
  { key: "forgotten", filters: { lapsed: true, order: "hardest" } },
];

const storageKey = (deckId: number) => `customReview:${deckId}`;

function loadFilters(deckId: number): CustomReviewFilters {
  try {
    const raw = localStorage.getItem(storageKey(deckId));
    if (raw) return { ...DEFAULT_FILTERS, ...JSON.parse(raw) };
  } catch {
    /* ignore a corrupt entry */
  }
  return DEFAULT_FILTERS;
}

function toggle(list: string[], v: string): string[] {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}

export default function CustomReview() {
  const { deckId } = useParams();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const id = Number(deckId);

  const [deck, setDeck] = useState<Deck | null>(null);
  const [filters, setFilters] = useState<CustomReviewFilters>(() => loadFilters(id));
  const [matching, setMatching] = useState<number | null>(null);
  const [phase, setPhase] = useState<Phase>("setup");
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  // Session state.
  const [queue, setQueue] = useState<Card[]>([]);
  const [flipped, setFlipped] = useState(false);
  const [editing, setEditing] = useState(false);
  const [total, setTotal] = useState(0);
  /** Every answer this session, newest last — for undo and the summary. */
  const [history, setHistory] = useState<{ card: Card; rating: Rating }[]>([]);
  const pending = useRef<Promise<unknown>>(Promise.resolve());
  const shownAt = useRef<number>(Date.now());
  const current = queue[0];

  const back = useCallback(() => navigate(`/app/decks/${id}`), [navigate, id]);

  useEffect(() => {
    fetchDecks()
      .then((ds) => setDeck(ds.find((d) => d.id === id) ?? null))
      .catch(() => {});
  }, [id]);

  // Live "N cards match" while the filters change (debounced).
  useEffect(() => {
    if (phase !== "setup") return;
    localStorage.setItem(storageKey(id), JSON.stringify(filters));
    let alive = true;
    const timer = setTimeout(() => {
      countCustomReview(id, filters)
        .then((r) => alive && setMatching(r.total))
        .catch(() => alive && setMatching(null));
    }, 200);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [id, filters, phase]);

  const set = (patch: Partial<CustomReviewFilters>) => setFilters((f) => ({ ...f, ...patch }));

  function begin(cards: Card[]) {
    setQueue(cards);
    setTotal(cards.length);
    setHistory([]);
    setFlipped(false);
    setPhase(cards.length ? "session" : "setup");
  }

  async function start() {
    setStarting(true);
    setError(null);
    try {
      const res = await fetchCustomReview(id, filters);
      begin(res.cards);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setStarting(false);
    }
  }

  useEffect(() => {
    shownAt.current = Date.now();
  }, [current?.id, flipped]);

  useEffect(() => {
    if (phase !== "session" || !current) return;
    const s = promptSpeech(current);
    if (s) speak(s.text, s.lang, { auto: true });
  }, [current?.id, phase]);

  const grade = useCallback(
    (rating: Rating) => {
      if (!current) return;
      const card = current;
      const elapsed = Date.now() - shownAt.current;
      setFlipped(false);
      setHistory((h) => [...h, { card, rating }]);
      // "Again" sends the card to the back of this session so it comes round
      // once more; anything else is done with it for now.
      setQueue((q) => {
        const rest = q.slice(1);
        return rating === 1 ? [...rest, card] : rest;
      });
      pending.current = pending.current
        .then(() => answerCustomReview(card.id, rating, elapsed))
        .catch(() => {
          /* practice only — a lost log line isn't worth interrupting for */
        });
    },
    [current],
  );

  const undo = useCallback(async () => {
    const last = history[history.length - 1];
    if (!last) return;
    setHistory((h) => h.slice(0, -1));
    setQueue((q) => {
      // An "Again" sent the card to the back; take that copy out first.
      let rest = q;
      if (last.rating === 1) {
        const i = q.map((c) => c.id).lastIndexOf(last.card.id);
        if (i >= 0) rest = [...q.slice(0, i), ...q.slice(i + 1)];
      }
      return [last.card, ...rest];
    });
    setFlipped(false);
    setPhase("session");
    await pending.current;
    undoCustomReview().catch(() => {});
  }, [history]);

  useEffect(() => {
    if (phase === "session" && queue.length === 0 && total > 0) setPhase("done");
  }, [phase, queue.length, total]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (editing || phase === "setup") return;
      if (e.key === "Escape") return void back();
      if (e.key === "u" || e.key === "U") return void undo();
      if (phase !== "session" || !current) return;
      if (e.key === "e" || e.key === "E") return void setEditing(true);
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
  }, [phase, current, flipped, grade, undo, back, editing]);

  // Summary: each card's *first* answer this session.
  const summary = useMemo(() => {
    const first = new Map<number, Rating>();
    for (const h of history) if (!first.has(h.card.id)) first.set(h.card.id, h.rating);
    const missed = history.filter((h, i) => h.rating === 1 && history.findIndex((x) => x.card.id === h.card.id) === i);
    return {
      cards: first.size,
      answers: history.length,
      knew: [...first.values()].filter((r) => r > 1).length,
      missed: missed.map((h) => h.card),
    };
  }, [history]);

  const startCount = matching == null ? null : filters.limit == null ? Math.min(matching, 500) : Math.min(matching, filters.limit);
  const remaining = new Set(queue.map((c) => c.id)).size;

  return (
    <div className="study">
      <header className="study__bar">
        <button className="btn btn--ghost btn--sm" onClick={back}>{t("customReview.backBtn")}</button>
        {phase === "session" ? (
          <span className="study__progress">
            {/* ltr: in Persian "1 / 2" would otherwise read as "2 / 1". */}
            <span className="count count--due" dir="ltr" title={t("customReview.remaining")}>
              {remaining} / {total}
            </span>
          </span>
        ) : (
          <span className="creview__badge">{t("customReview.badge")}</span>
        )}
        {phase === "setup" ? (
          <span />
        ) : (
          <button className="btn btn--ghost btn--sm" onClick={undo} disabled={!history.length}>
            {t("study.undo")}
          </button>
        )}
      </header>

      {error && <div className="panel panel--error">{error}</div>}

      {phase === "setup" && (
        <div className="creview">
          <h1 className="creview__title">{t("customReview.title")}</h1>
          {deck && <p className="creview__deck">{deck.full_name}</p>}
          <p className="creview__note">{t("customReview.note")}</p>

          <div className="creview__presets">
            {PRESETS.map((p) => (
              <button
                key={p.key}
                className="btn btn--ghost btn--sm"
                onClick={() => setFilters({ ...DEFAULT_FILTERS, ...p.filters })}
              >
                {t(`customReview.preset.${p.key}`)}
              </button>
            ))}
          </div>

          <section className="creview__group">
            <h2>{t("customReview.types")}</h2>
            <div className="creview__chips">
              <button
                className={`creview__chip ${filters.types.length === 0 ? "is-on" : ""}`}
                aria-pressed={filters.types.length === 0}
                onClick={() => set({ types: [] })}
              >
                {t("customReview.all")}
              </button>
              {TYPE_OPTIONS.map((v) => (
                <button
                  key={v}
                  className={`creview__chip ${filters.types.includes(v) ? "is-on" : ""}`}
                  aria-pressed={filters.types.includes(v)}
                  onClick={() => set({ types: toggle(filters.types, v) })}
                >
                  {t(`customReview.type.${v}`)}
                </button>
              ))}
            </div>
          </section>

          <section className="creview__group">
            <h2>{t("customReview.states")}</h2>
            <div className="creview__chips">
              <button
                className={`creview__chip ${filters.states.length === 0 ? "is-on" : ""}`}
                aria-pressed={filters.states.length === 0}
                onClick={() => set({ states: [] })}
              >
                {t("customReview.allStates")}
              </button>
              {STATE_OPTIONS.map((v) => (
                <button
                  key={v}
                  className={`creview__chip ${filters.states.includes(v) ? "is-on" : ""}`}
                  aria-pressed={filters.states.includes(v)}
                  onClick={() => set({ states: toggle(filters.states, v) })}
                >
                  {t(`customReview.state.${v}`)}
                </button>
              ))}
            </div>
          </section>

          <section className="creview__group">
            <h2>{t("customReview.nextReview")}</h2>
            <div className="segmented segmented--sm">
              {DUE_OPTIONS.map((d) => (
                <button
                  key={String(d)}
                  className={`segmented__btn ${filters.dueAfter === d ? "segmented__btn--on" : ""}`}
                  onClick={() => set({ dueAfter: d })}
                >
                  {t(`customReview.due.${d ?? "any"}`)}
                </button>
              ))}
            </div>
            {filters.dueAfter != null && <p className="creview__hint">{t("customReview.dueHint")}</p>}
          </section>

          <section className="creview__group">
            <label className="creview__check">
              <input type="checkbox" checked={filters.lapsed} onChange={(e) => set({ lapsed: e.target.checked })} />
              {t("customReview.lapsed")}
            </label>
          </section>

          <section className="creview__group">
            <h2>{t("customReview.direction")}</h2>
            <div className="segmented segmented--sm">
              {(["", "forward", "reverse"] as const).map((d) => (
                <button
                  key={d || "both"}
                  className={`segmented__btn ${filters.direction === d ? "segmented__btn--on" : ""}`}
                  onClick={() => set({ direction: d })}
                >
                  {t(`customReview.dir.${d || "both"}`)}
                </button>
              ))}
            </div>
          </section>

          <section className="creview__group creview__row">
            <div>
              <h2>{t("customReview.order")}</h2>
              <div className="segmented segmented--sm">
                {(["random", "deck", "hardest"] as const).map((o) => (
                  <button
                    key={o}
                    className={`segmented__btn ${filters.order === o ? "segmented__btn--on" : ""}`}
                    onClick={() => set({ order: o })}
                  >
                    {t(`customReview.orders.${o}`)}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <h2>{t("customReview.limit")}</h2>
              <div className="segmented segmented--sm">
                {LIMIT_OPTIONS.map((l) => (
                  <button
                    key={String(l)}
                    className={`segmented__btn ${filters.limit === l ? "segmented__btn--on" : ""}`}
                    onClick={() => set({ limit: l })}
                  >
                    {l ?? t("customReview.all")}
                  </button>
                ))}
              </div>
            </div>
          </section>

          <div className="creview__start">
            <span className="creview__count">
              {matching == null ? "…" : t("customReview.matching", { count: matching })}
            </span>
            <button className="btn btn--primary btn--lg" disabled={!startCount || starting} onClick={start}>
              {starting ? t("study.loading") : t("customReview.start", { count: startCount ?? 0 })}
            </button>
          </div>
        </div>
      )}

      {phase === "session" && current && (
        <div className="study__stage">
          <div className="cardtools">
            <button className="cardtools__btn" title={t("review.editCard")} onClick={() => setEditing(true)}>✎</button>
          </div>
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
                  <button key={m.rating} className={m.cls} onClick={() => grade(m.rating)}>
                    <span className="grade__label">{t(m.key)}</span>
                    <kbd>{m.rating}</kbd>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {phase === "done" && (
        <div className="study__done">
          <div className="study__done-emoji">🎯</div>
          <h2>{t("customReview.doneTitle")}</h2>
          <p>{t("customReview.doneSummary", { cards: summary.cards, knew: summary.knew })}</p>
          <p className="creview__hint">{t("customReview.doneNote")}</p>
          <div className="creview__doneactions">
            {summary.missed.length > 0 && (
              <button className="btn btn--primary" onClick={() => begin(summary.missed)}>
                {t("customReview.againMissed", { count: summary.missed.length })}
              </button>
            )}
            <button className="btn btn--ghost" onClick={() => setPhase("setup")}>{t("customReview.newRound")}</button>
            <button className="btn btn--ghost" onClick={back}>{t("customReview.backToDeck")}</button>
          </div>
        </div>
      )}

      {editing && current && (
        <CardEditModal
          card={current}
          onClose={() => setEditing(false)}
          onDeleted={() => {
            setFlipped(false);
            setQueue((q) => q.filter((c) => c.id !== current.id && c.reverse_of !== current.id));
            setTotal((n) => Math.max(0, n - 1));
          }}
          onSaved={(u) => setQueue((q) => q.map((c) => (c.id === u.id ? { ...c, ...u } : c)))}
        />
      )}
    </div>
  );
}
