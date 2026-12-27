import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import type { PodcastEpisode } from "../auth/api";
import { uiLanguage } from "../i18n";
import { formatDuration, levelLabel } from "../lib/podcasts";

/**
 * One episode in a list. `inCourse` is for a folder's podcast, where the order
 * matters: the row shows the episode's number instead of its series, date and level.
 */
export default function PodcastRow({ episode: e, inCourse }: { episode: PodcastEpisode; inCourse?: boolean }) {
  const { t, i18n } = useTranslation();
  const dateFmt = new Intl.DateTimeFormat(uiLanguage(i18n.language).locale, {
    day: "numeric",
    month: "short",
  });
  const pct = e.duration_seconds ? Math.min(100, (e.position / e.duration_seconds) * 100) : 0;
  return (
    <li>
      <Link
        className={`podrow ${e.listened ? "podrow--done" : ""}`}
        to={`/app/podcasts/${e.id}`}
        aria-label={e.listened ? `${e.title} (${t("podcasts.listened")})` : undefined}
      >
        <span className={`podrow__status ${e.listened ? "podrow__status--done" : ""}`} aria-hidden>
          {e.listened ? "✓" : inCourse ? e.number : "▶"}
        </span>
        <span className="podrow__main">
          <span className="podrow__title" lang="de"><bdi>{e.title}</bdi></span>
          <span className="podrow__meta">
            {!inCourse && <><span lang="de">{e.series_title}</span>{" · "}</>}
            {formatDuration(e.duration_seconds)}
            {!inCourse && e.published_at && <> · {dateFmt.format(new Date(e.published_at))}</>}
          </span>
          {!e.listened && pct > 2 && (
            <span className="podrow__progress" aria-label={t("podcasts.inProgress")}>
              <span style={{ width: `${pct}%` }} />
            </span>
          )}
        </span>
        {!inCourse && e.level && <span className="podrow__level">{levelLabel(e.level)}</span>}
      </Link>
    </li>
  );
}
