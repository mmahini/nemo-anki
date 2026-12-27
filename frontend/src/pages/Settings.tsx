import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import AnalyticsChoice from "../components/AnalyticsChoice";
import { IMPRINT_URL } from "../lib/privacyPolicy";
import {
  MAX_NEW_PER_DAY,
  REVIEWS_PER_DAY_CHOICES,
  clearLanguageLimits,
  fetchDecks,
  fetchLanguageLimits,
  updateDeckLimits,
  updateLanguageLimits,
  type Deck,
  type DeckLimits,
  type LanguageLimitRow,
} from "../auth/api";
import PageHead from "../components/PageHead";

type RowStatus = "idle" | "saving" | "saved" | "error";

/** Starting values when a language limit is switched on (the deck defaults). */
const DEFAULT_LIMITS: DeckLimits = { reviews_per_day: 200, new_min_per_day: 0, new_per_day: 20 };

function sameLimits(a: DeckLimits | null, b: DeckLimits | null): boolean {
  if (a === null || b === null) return a === b;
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

/** Display name for a language code in the UI language ("de" → "آلمانی"). */
function languageName(code: string, uiLang: string): string {
  try {
    return new Intl.DisplayNames([uiLang], { type: "language" }).of(code) ?? code;
  } catch {
    return code;
  }
}

/** The three limit controls + Save, shared by deck and language rows.
 * `draft` null means "no limit" (language rows only): the fields are hidden. */
function LimitsEditor({
  id,
  draft,
  setDraft,
  dirty,
  status,
  onSave,
}: {
  id: string;
  draft: DeckLimits | null;
  setDraft: (d: DeckLimits) => void;
  dirty: boolean;
  status: RowStatus;
  onSave: () => void;
}) {
  const { t } = useTranslation();
  const error = draft ? limitsError(draft) : null;

  function set(key: keyof DeckLimits, raw: string) {
    if (!draft) return;
    setDraft({ ...draft, [key]: raw === "" ? NaN : Number(raw) });
  }

  const save = (
    <button
      className={`btn btn--primary btn--sm limits__save${dirty ? "" : " limits__save--idle"}`}
      onClick={onSave}
      disabled={!dirty || !!error || status === "saving"}
    >
      {status === "saving" ? t("settings.saving") : t("common.save")}
    </button>
  );

  return (
    <>
      {draft ? (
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

          {save}
        </div>
      ) : (
        dirty && <div className="limits__fields limits__fields--off">{save}</div>
      )}

      {(error || status === "saved" || status === "error") && (
        <p className={`limits__msg${error || status === "error" ? " limits__msg--error" : ""}`} role="status">
          {error
            ? t(`settings.error.${error}`, { max: MAX_NEW_PER_DAY })
            : status === "error"
              ? t("settings.saveFailed")
              : t("settings.saved")}
        </p>
      )}
    </>
  );
}

/** One deck's daily limits: the review round size plus the new-card min/max. */
function DeckLimitsRow({ deck, onSaved }: { deck: Deck; onSaved: (d: Deck) => void }) {
  const [draft, setDraft] = useState<DeckLimits>(deck.limits);
  const [status, setStatus] = useState<RowStatus>("idle");
  const depth = deck.full_name.split("::").length - 1;

  useEffect(() => setDraft(deck.limits), [deck.limits]);

  async function save() {
    setStatus("saving");
    try {
      onSaved(await updateDeckLimits(deck.id, draft));
      setStatus("saved");
    } catch {
      setStatus("error");
    }
  }

  return (
    <li className="limits__row" style={{ ["--depth" as string]: depth }}>
      <div className="limits__deck">
        <span className="limits__name">{deck.name}</span>
        {depth > 0 && <span className="limits__path">{deck.full_name.split("::").slice(0, -1).join(" › ")}</span>}
      </div>
      <LimitsEditor
        id={`deck-${deck.id}`}
        draft={draft}
        setDraft={(d) => {
          setDraft(d);
          setStatus("idle");
        }}
        dirty={!sameLimits(draft, deck.limits)}
        status={status}
        onSave={save}
      />
    </li>
  );
}

/** One front language's shared limits, or "no limit". */
function LanguageLimitsRow({ row, onSaved }: { row: LanguageLimitRow; onSaved: (r: LanguageLimitRow) => void }) {
  const { t, i18n } = useTranslation();
  const [draft, setDraft] = useState<DeckLimits | null>(row.limits);
  const [status, setStatus] = useState<RowStatus>("idle");

  useEffect(() => setDraft(row.limits), [row.limits]);

  async function save() {
    setStatus("saving");
    try {
      if (draft) {
        const res = await updateLanguageLimits(row.language, draft);
        onSaved({ ...row, limits: res.limits });
      } else {
        await clearLanguageLimits(row.language);
        onSaved({ ...row, limits: null });
      }
      setStatus("saved");
    } catch {
      setStatus("error");
    }
  }

  const id = `lang-${row.language}`;
  return (
    <li className="limits__row">
      <div className="limits__deck limits__deck--lang">
        <span className="limits__name">
          {languageName(row.language, i18n.language)}
          <span className="limits__count">{t("settings.cardCount", { count: row.card_count })}</span>
        </span>
        <label className="limits__toggle" htmlFor={`${id}-on`}>
          <input
            id={`${id}-on`}
            type="checkbox"
            checked={draft !== null}
            onChange={(e) => {
              setDraft(e.target.checked ? row.limits ?? DEFAULT_LIMITS : null);
              setStatus("idle");
            }}
          />
          <span>{draft ? t("settings.languageLimited") : t("settings.noLimit")}</span>
        </label>
      </div>
      <LimitsEditor
        id={id}
        draft={draft}
        setDraft={(d) => {
          setDraft(d);
          setStatus("idle");
        }}
        dirty={!sameLimits(draft, row.limits)}
        status={status}
        onSave={save}
      />
    </li>
  );
}

/** Settings: daily study limits per language and per deck, and privacy. */
export default function Settings() {
  const { t } = useTranslation();
  const [decks, setDecks] = useState<Deck[]>([]);
  const [languages, setLanguages] = useState<LanguageLimitRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([fetchDecks(), fetchLanguageLimits()])
      .then(([ds, ls]) => {
        if (cancelled) return;
        setDecks(ds.filter((d) => d.is_owner || d.view_only));
        setLanguages(ls);
      })
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : t("common.error")))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (loading || error) {
    return (
      <div className="settings">
        <PageHead title={t("settings.title")} />
        <div className={`panel${error ? " panel--error" : ""}`}>{error ?? t("common.loading")}</div>
      </div>
    );
  }

  return (
    <div className="settings">
      <PageHead title={t("settings.title")} />

      {languages.length > 0 && (
        <section className="settings__section">
          <h2>{t("settings.languageLimitsTitle")}</h2>
          <ul className="settings__help">
            <li>{t("settings.help.language")}</li>
            <li>{t("settings.help.languageStricter")}</li>
          </ul>
          <ul className="limits">
            {languages.map((row) => (
              <LanguageLimitsRow
                key={row.language}
                row={row}
                onSaved={(saved) =>
                  setLanguages((ls) => ls.map((x) => (x.language === saved.language ? saved : x)))
                }
              />
            ))}
          </ul>
        </section>
      )}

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

      <section className="settings__section" id="privacy">
        <h2>{t("privacy.title")}</h2>
        <AnalyticsChoice />
        <p className="settings__links">
          <Link to="/privacy">{t("privacy.link")}</Link>
          <a href={IMPRINT_URL}>{t("privacy.imprint")}</a>
        </p>
      </section>
    </div>
  );
}
