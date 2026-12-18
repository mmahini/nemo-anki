import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  countCustomReview,
  deleteCustomSession,
  fetchCustomReviews,
  fetchDecks,
  startCustomReview,
  type CustomReviewFilters,
  type CustomReviewSummary,
  type Deck,
} from "../auth/api";
import CustomReviewRounds from "../components/CustomReviewRounds";

/**
 * Custom review setup: go through a filtered set of a deck's cards — every
 * noun, every verb, the cards not due for a month or more… — exactly like a
 * study session, but as extra practice. No card's schedule changes and the
 * daily limits, streak and stats ignore it; the answers are only logged.
 *
 * Starting saves the round on the server and opens it
 * (pages/CustomReviewSession.tsx), so it can be left and resumed. This
 * screen also lists the deck's unfinished rounds and its history.
 */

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
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [active, setActive] = useState<CustomReviewSummary[]>([]);
  const [finished, setFinished] = useState<CustomReviewSummary[]>([]);

  const back = useCallback(() => navigate(`/app/decks/${id}`), [navigate, id]);

  useEffect(() => {
    fetchDecks()
      .then((ds) => setDeck(ds.find((d) => d.id === id) ?? null))
      .catch(() => {});
    fetchCustomReviews({ deck: id, status: "active" }).then(setActive).catch(() => {});
    fetchCustomReviews({ deck: id, status: "finished", limit: 10 }).then(setFinished).catch(() => {});
  }, [id]);

  // Live "N cards match" while the filters change (debounced).
  useEffect(() => {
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
  }, [id, filters]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") back();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [back]);

  const set = (patch: Partial<CustomReviewFilters>) => setFilters((f) => ({ ...f, ...patch }));

  async function start() {
    setStarting(true);
    setError(null);
    try {
      const round = await startCustomReview(id, filters);
      navigate(`/app/custom-review/${round.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
      setStarting(false);
    }
  }

  async function discard(r: CustomReviewSummary) {
    if (!window.confirm(t("customReview.discardConfirm"))) return;
    setActive((rs) => rs.filter((x) => x.id !== r.id));
    await deleteCustomSession(r.id).catch(() => {});
  }

  const startCount = matching == null ? null : filters.limit == null ? Math.min(matching, 500) : Math.min(matching, filters.limit);

  return (
    <div className="study">
      <header className="study__bar">
        <button className="btn btn--ghost btn--sm" onClick={back}>{t("customReview.backBtn")}</button>
        <span className="creview__badge">{t("customReview.badge")}</span>
        <span />
      </header>

      {error && <div className="panel panel--error">{error}</div>}

        <div className="creview">
          <h1 className="creview__title">{t("customReview.title")}</h1>
          {deck && <p className="creview__deck">{deck.full_name}</p>}
          <p className="creview__note">{t("customReview.note")}</p>

          {active.length > 0 && (
            <section className="creview__group">
              <h2>{t("customReview.unfinishedHere")}</h2>
              <CustomReviewRounds rounds={active} showDeck={false} onDiscard={discard} />
            </section>
          )}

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

          {finished.length > 0 && (
            <section className="creview__group">
              <h2>{t("customReview.historyHere")}</h2>
              <CustomReviewRounds rounds={finished} showDeck={false} />
            </section>
          )}

          <div className="creview__start">
            <span className="creview__count">
              {matching == null ? "…" : t("customReview.matching", { count: matching })}
            </span>
            <button className="btn btn--primary btn--lg" disabled={!startCount || starting} onClick={start}>
              {starting ? t("study.loading") : t("customReview.start", { count: startCount ?? 0 })}
            </button>
          </div>
        </div>
    </div>
  );
}
