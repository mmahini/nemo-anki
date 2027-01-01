import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import AnalyticsChoice from "../components/AnalyticsChoice";
import StudyReminder from "../components/StudyReminder";
import TelegramConnect from "../components/TelegramConnect";
import { limitLanguageName } from "../lib/languages";
import { IMPRINT_URL } from "../lib/privacyPolicy";
import {
  MAX_NEW_PER_DAY,
  REVIEWS_PER_DAY_CHOICES,
  fetchLanguageLimits,
  updateLanguageLimits,
  type LanguageLimitRow,
  type StudyLimits,
} from "../auth/api";
import PageHead from "../components/PageHead";

/** The row a `?language=` link points at. */
const TARGET_ID = "limits-target";

type RowStatus = "idle" | "saving" | "saved" | "error";

function sameLimits(a: StudyLimits, b: StudyLimits): boolean {
  return (
    a.reviews_per_day === b.reviews_per_day &&
    a.new_min_per_day === b.new_min_per_day &&
    a.new_per_day === b.new_per_day
  );
}

/** Client-side check mirroring LanguageLimitSerializer; null when valid. */
function limitsError(l: StudyLimits): "minOverMax" | "minOverReviews" | "range" | null {
  const ok = (n: number) => Number.isInteger(n) && n >= 0 && n <= MAX_NEW_PER_DAY;
  if (!ok(l.new_min_per_day) || !ok(l.new_per_day)) return "range";
  if (l.new_min_per_day > l.new_per_day) return "minOverMax";
  if (l.new_min_per_day > l.reviews_per_day) return "minOverReviews";
  return null;
}

/** The three limit controls + Save. */
function LimitsEditor({
  id,
  draft,
  setDraft,
  dirty,
  status,
  onSave,
}: {
  id: string;
  draft: StudyLimits;
  setDraft: (d: StudyLimits) => void;
  dirty: boolean;
  status: RowStatus;
  onSave: () => void;
}) {
  const { t } = useTranslation();
  const error = limitsError(draft);

  function set(key: keyof StudyLimits, raw: string) {
    setDraft({ ...draft, [key]: raw === "" ? NaN : Number(raw) });
  }

  return (
    <>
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
          onClick={onSave}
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
    </>
  );
}

/** One language's daily limits. */
function LanguageLimitsRow({
  row,
  target,
  onSaved,
}: {
  row: LanguageLimitRow;
  target: boolean;
  onSaved: (language: string, limits: StudyLimits) => void;
}) {
  const { t, i18n } = useTranslation();
  const [draft, setDraft] = useState<StudyLimits>(row.limits);
  const [status, setStatus] = useState<RowStatus>("idle");

  useEffect(() => setDraft(row.limits), [row.limits]);

  async function save() {
    setStatus("saving");
    try {
      const saved = await updateLanguageLimits(row.language, draft);
      onSaved(saved.language, saved.limits);
      setStatus("saved");
    } catch {
      setStatus("error");
    }
  }

  return (
    <li id={target ? TARGET_ID : undefined} className={`limits__row${target ? " limits__row--target" : ""}`}>
      <span className="limits__name">
        {limitLanguageName(row.language, i18n.language, t)}
        <span className="limits__count">{t("settings.cardCount", { count: row.card_count })}</span>
      </span>
      <LimitsEditor
        id={`lang-${row.language}`}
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

/** Settings: how much to study a day in each language, Telegram, the daily
 * reminder, and privacy.
 * `?language=<code>` (from a deck's page) goes to that language's limits. */
export default function Settings() {
  const { t } = useTranslation();
  const [languages, setLanguages] = useState<LanguageLimitRow[]>([]);
  const [params] = useSearchParams();
  const wanted = params.get("language");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchLanguageLimits()
      .then((ls) => !cancelled && setLanguages(ls))
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : t("common.error")))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!loading && wanted) document.getElementById(TARGET_ID)?.scrollIntoView({ block: "center" });
  }, [loading, wanted]);

  return (
    <div className="settings">
      <PageHead title={t("settings.title")} />

      <section className="settings__section">
        <h2>{t("settings.languageLimitsTitle")}</h2>
        <ul className="settings__help">
          <li>{t("settings.help.language")}</li>
          <li>{t("settings.help.reviews")}</li>
          <li>{t("settings.help.newMax")}</li>
          <li>{t("settings.help.newMin")}</li>
        </ul>

        {loading || error ? (
          <p className={error ? "limits__msg limits__msg--error" : "field__hint"}>{error ?? t("common.loading")}</p>
        ) : languages.length === 0 ? (
          <p className="field__hint">{t("settings.noLanguages")}</p>
        ) : (
          <ul className="limits">
            {languages.map((row) => (
              <LanguageLimitsRow
                key={row.language}
                row={row}
                target={row.language === wanted}
                onSaved={(language, limits) =>
                  setLanguages((ls) => ls.map((x) => (x.language === language ? { ...x, limits } : x)))
                }
              />
            ))}
          </ul>
        )}
      </section>

      <TelegramConnect />
      <StudyReminder />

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
