import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  MAX_NEW_PER_DAY,
  REVIEWS_PER_DAY_CHOICES,
  fetchDecks,
  updateDeckLimits,
  type Deck,
  type DeckLimits,
} from "../auth/api";

type RowStatus = "idle" | "saving" | "saved" | "error";

function sameLimits(a: DeckLimits, b: DeckLimits): boolean {
  return (
    a.reviews_per_day === b.reviews_per_day &&
    a.new_min_per_day === b.new_min_per_day &&
    a.new_per_day === b.new_per_day
  );
}

/** Client-side check mirroring DeckLimitsSerializer; null when valid. */
function limitsError(l: DeckLimits): "minOverMax" | "minOverReviews" | "range" | null {
  const ok = (n: number) => Number.isInteger(n) && n >= 0 && n <= MAX_NEW_PER_DAY;
  if (!ok(l.new_min_per_day) || !ok(l.new_per_day)) return "range";
  if (l.new_min_per_day > l.new_per_day) return "minOverMax";
  if (l.new_min_per_day > l.reviews_per_day) return "minOverReviews";
  return null;
}

/** One deck's daily limits: the review round size plus the new-card min/max. */
function DeckLimitsRow({ deck, onSaved }: { deck: Deck; onSaved: (d: Deck) => void }) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState<DeckLimits>(deck.limits);
  const [status, setStatus] = useState<RowStatus>("idle");
  const depth = deck.full_name.split("::").length - 1;
  const dirty = !sameLimits(draft, deck.limits);
  const error = limitsError(draft);

  useEffect(() => setDraft(deck.limits), [deck.limits]);

  function set<K extends keyof DeckLimits>(key: K, raw: string) {
    const n = raw === "" ? NaN : Number(raw);
    setDraft((d) => ({ ...d, [key]: n }));
    setStatus("idle");
  }

  async function save() {
    if (error || !dirty) return;
    setStatus("saving");
    try {
      onSaved(await updateDeckLimits(deck.id, draft));
      setStatus("saved");
    } catch {
      setStatus("error");
    }
  }

  const id = `deck-${deck.id}`;
  return (
    <li className="limits__row" style={{ ["--depth" as string]: depth }}>
      <div className="limits__deck">
        <span className="limits__name">{deck.name}</span>
        {depth > 0 && <span className="limits__path">{deck.full_name.split("::").slice(0, -1).join(" › ")}</span>}
      </div>

      <div className="limits__fields">
        <label className="limits__field" htmlFor={`${id}-reviews`}>
          <span className="limits__label">{t("settings.reviewsPerDay")}</span>
          <select
            id={`${id}-reviews`}
            className="input input--sm"
            value={draft.reviews_per_day}
            onChange={(e) => set("reviews_per_day", e.target.value)}
          >
            {REVIEWS_PER_DAY_CHOICES.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>

        <label className="limits__field" htmlFor={`${id}-min`}>
          <span className="limits__label">{t("settings.newMin")}</span>
          <input
            id={`${id}-min`}
            className="input input--sm"
            type="number"
            inputMode="numeric"
            min={0}
            max={MAX_NEW_PER_DAY}
            value={Number.isNaN(draft.new_min_per_day) ? "" : draft.new_min_per_day}
            onChange={(e) => set("new_min_per_day", e.target.value)}
            aria-invalid={error === "minOverMax" || error === "minOverReviews" || undefined}
          />
        </label>

        <label className="limits__field" htmlFor={`${id}-max`}>
          <span className="limits__label">{t("settings.newMax")}</span>
          <input
            id={`${id}-max`}
            className="input input--sm"
            type="number"
            inputMode="numeric"
            min={0}
            max={MAX_NEW_PER_DAY}
            value={Number.isNaN(draft.new_per_day) ? "" : draft.new_per_day}
            onChange={(e) => set("new_per_day", e.target.value)}
            aria-invalid={error === "minOverMax" || undefined}
          />
        </label>

        <button
          className={`btn btn--primary btn--sm limits__save${dirty ? "" : " limits__save--idle"}`}
          onClick={save}
          disabled={!dirty || !!error || status === "saving"}
        >
          {status === "saving" ? t("settings.saving") : t("common.save")}
        </button>
      </div>

      {(error || status === "saved" || status === "error") && (
        <p className={`limits__msg${error || status === "error" ? " limits__msg--error" : ""}`} role="status">
          {error
            ? t(`settings.error.${error}`, { max: MAX_NEW_PER_DAY })
            : status === "error"
              ? t("settings.saveFailed")
              : t("settings.saved")}
        </p>
      )}
    </li>
  );
}

/** Settings: per-deck daily study limits. */
export default function Settings() {
  const { t } = useTranslation();
  const [decks, setDecks] = useState<Deck[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchDecks()
      .then((ds) => !cancelled && setDecks(ds.filter((d) => d.is_owner)))
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : t("common.error")))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (loading) return <div className="panel">{t("common.loading")}</div>;
  if (error) return <div className="panel panel--error">{error}</div>;

  return (
    <div className="settings">
      <h1>{t("settings.title")}</h1>

      <section className="settings__section">
        <h2>{t("settings.dailyLimitsTitle")}</h2>
        <ul className="settings__help">
          <li>{t("settings.help.reviews")}</li>
          <li>{t("settings.help.newMax")}</li>
          <li>{t("settings.help.newMin")}</li>
          <li>{t("settings.help.subdecks")}</li>
        </ul>

        {decks.length === 0 ? (
          <p className="field__hint">{t("settings.noDecks")}</p>
        ) : (
          <ul className="limits">
            {decks.map((d) => (
              <DeckLimitsRow
                key={d.id}
                deck={d}
                onSaved={(saved) => setDecks((ds) => ds.map((x) => (x.id === saved.id ? { ...x, ...saved } : x)))}
              />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
