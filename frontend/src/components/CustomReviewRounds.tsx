import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { TFunction } from "i18next";

import type { CustomReviewSummary } from "../auth/api";
import { uiLanguage } from "../i18n";

/** One line saying what a round covered: "Nouns, Verbs · 1 month+ away". */
export function describeFilters(f: CustomReviewSummary["filters"], t: TFunction): string {
  const sep = t("customReview.listSep");
  const parts: string[] = [];
  parts.push(
    f.types?.length
      ? f.types.map((x) => t(`customReview.type.${x}`)).join(sep)
      : t("customReview.allTypes"),
  );
  if (f.states?.length) parts.push(f.states.map((x) => t(`customReview.state.${x}`)).join(sep));
  if (f.due_after != null) parts.push(t(`customReview.due.${f.due_after}`, { defaultValue: `${f.due_after}d+` }));
  if (f.lapsed) parts.push(t("customReview.lapsedShort"));
  if (f.direction) parts.push(t(`customReview.dir.${f.direction}`));
  return parts.join(" · ");
}

function shortDate(iso: string, lang: string): string {
  return new Intl.DateTimeFormat(uiLanguage(lang).locale, { month: "short", day: "numeric" }).format(new Date(iso));
}

/**
 * A list of custom review rounds — unfinished ones with a Continue button,
 * finished ones with how they went. Used on Home (unfinished only), the
 * Practice → Custom review page, the setup screen and a round's summary.
 */
export default function CustomReviewRounds({
  rounds,
  showDeck = true,
  onDiscard,
}: {
  rounds: CustomReviewSummary[];
  /** Off where every round is from the same deck (that deck's own pages). */
  showDeck?: boolean;
  /** Offered on unfinished rounds where given. */
  onDiscard?: (r: CustomReviewSummary) => void;
}) {
  const { t, i18n } = useTranslation();

  return (
    <ul className="crounds">
      {rounds.map((r) => {
        const done = r.finished_at !== null;
        const progress = r.total ? Math.round(((r.total - r.remaining) / r.total) * 100) : 0;
        return (
          <li key={r.id} className={`cround${done ? " cround--done" : ""}`}>
            <Link className="cround__main" to={`/app/custom-review/${r.id}`}>
              <span className="cround__text">
                {showDeck && <span className="cround__deck">{r.deck_name}</span>}
                <span className="cround__filters">
                  {r.retry_of ? `↻ ${t("customReview.retryRound")} · ` : ""}
                  {describeFilters(r.filters, t)}
                </span>
                <span className="cround__meta">
                  {done
                    ? t("customReview.roundDone", {
                        date: shortDate(r.finished_at!, i18n.language),
                        knew: r.knew,
                        total: r.total,
                      })
                    : t("customReview.roundProgress", {
                        date: shortDate(r.updated_at, i18n.language),
                        done: r.total - r.remaining,
                        total: r.total,
                      })}
                </span>
                {!done && (
                  <span className="cround__bar" aria-hidden>
                    <span style={{ width: `${progress}%` }} />
                  </span>
                )}
              </span>
              <span className={`btn btn--sm ${done ? "btn--ghost" : "btn--primary"} cround__cta`}>
                {done ? t("customReview.view") : t("customReview.continue")}
              </span>
            </Link>
            {!done && onDiscard && (
              <button
                type="button"
                className="cround__discard"
                title={t("customReview.discard")}
                aria-label={t("customReview.discard")}
                onClick={() => onDiscard(r)}
              >
                ×
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
