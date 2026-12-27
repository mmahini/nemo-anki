import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import type { ReviewActivity as Activity } from "../auth/api";
import { uiLanguage } from "../i18n";
import { level } from "./ReviewActivity";

const DAYS = 14;

/** Placeholder days (all empty) so the bar holds its shape before the activity
 * request lands instead of popping in and pushing the deck list down. */
function emptyDays(): Activity["days"] {
  const today = new Date();
  return Array.from({ length: DAYS }, (_, i) => {
    const d = new Date(today);
    d.setDate(today.getDate() - (DAYS - 1 - i));
    const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    return { date: iso, count: 0, seconds: 0 };
  });
}

/**
 * Home's progress strip: the streak as a row of the last two weeks, oldest on
 * the left. A studied day is green — deeper the more cards were reviewed — and
 * a missed one grey, and a missed day that a streak freeze bridged is ice blue.
 * Deliberately small: it sits beside the greeting so the
 * decks to continue are the first thing on the page. Forced LTR like the Stats
 * heatmap, so "today" is always the right-most cell.
 */
export default function StreakBar({
  activity,
  remaining,
}: {
  activity: Activity | null;
  /** Cards still queued for today across all decks; null while decks load. */
  remaining: number | null;
}) {
  const { t, i18n } = useTranslation();
  const days = activity ? activity.days.slice(-DAYS) : emptyDays();
  const weekday = new Intl.DateTimeFormat(uiLanguage(i18n.language).locale, { weekday: "narrow" });
  const streak = activity?.streak ?? 0;
  const done = activity?.today.count ?? 0;
  const frozen = new Set(activity?.frozen_days ?? []);
  // Yesterday was frozen and nothing yet today: one more missed day resets it.
  const yesterday = days.length > 1 ? days[days.length - 2].date : "";
  const atRisk = streak > 0 && done === 0 && frozen.has(yesterday);

  return (
    <Link className="streakbar" to="/app/stats" title={t("activity.viewStats")}>
      <span className="streakbar__head">
        <span className="streakbar__streak">
          {streak > 0 ? (
            <>
              🔥 {t("activity.streakDays", { count: streak })}
            </>
          ) : (
            t("activity.startToday")
          )}
        </span>
        {activity && remaining !== null && (
          <span className="streakbar__today">
            {t("dashboard.goalCount", { done, goal: done + remaining })}
          </span>
        )}
      </span>
      {(activity?.custom?.today ?? 0) > 0 && (
        <span className="streakbar__custom" title={t("activity.customHint")}>
          🎯 {t("activity.customToday", { count: activity!.custom!.today })}
        </span>
      )}
      {atRisk && <span className="streakbar__freeze">❄️ {t("activity.frozenWarn")}</span>}
      <span className="streakbar__days" dir="ltr" role="img" aria-label={t("activity.heatmapAria")}>
        {days.map((d, i) => (
          <span
            key={d.date}
            className={`streakbar__day${i === days.length - 1 ? " streakbar__day--today" : ""}`}
            title={frozen.has(d.date) ? t("activity.frozenDay", { date: d.date }) : t("home.dayTitle", { date: d.date, count: d.count })}
          >
            <span className="streakbar__cell" data-level={level(d.count)} data-frozen={frozen.has(d.date) || undefined}>
              {frozen.has(d.date) ? "❄" : null}
            </span>
            <span className="streakbar__dow">{weekday.format(new Date(d.date + "T00:00:00"))}</span>
          </span>
        ))}
      </span>
    </Link>
  );
}
