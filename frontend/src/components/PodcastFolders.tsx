import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import type { TFunction } from "i18next";

import type { PodcastEpisode, PodcastFolderCard, PodcastSourceCard } from "../auth/api";

/** The folder and feed endpoints answer with a code; anything else is shown as it came. */
export function podcastErrorText(err: unknown, t: TFunction): string {
  const message = err instanceof Error ? err.message : "";
  return t(`podcasts.feedErrors.${message}`, { defaultValue: message || t("common.error") });
}

/** Private or public; for a folder someone shared with you, that. */
export function FolderBadge({ folder }: { folder: PodcastFolderCard }) {
  const { t } = useTranslation();
  if (folder.shared_with_me) return <span className="podfolder__badge">👥 {t("podcasts.sharedWithYou")}</span>;
  return folder.is_public ? (
    <span className="podfolder__badge podfolder__badge--public">🌐 {t("podcasts.public")}</span>
  ) : (
    <span className="podfolder__badge">🔒 {t("podcasts.private")}</span>
  );
}

export function PodcastFolders({ folders }: { folders: PodcastFolderCard[] }) {
  const { t } = useTranslation();
  if (folders.length === 0) return null;
  return (
    <section className="podfolders" aria-label={t("podcasts.folders")}>
      {folders.map((f) => (
        <Link key={f.slug} className="podfolder" to={`/app/podcasts/folders/${f.slug}`}>
          <span className="podfolder__icon" aria-hidden>🎧</span>
          <span className="podfolder__main">
            <span className="podfolder__name"><bdi>{f.name}</bdi></span>
            {f.podcasts.length > 0 && (
              <span className="podfolder__meta"><bdi>{f.podcasts.map((p) => p.title).join(" · ")}</bdi></span>
            )}
            <span className="podfolder__meta">
              {t("podcasts.episodeCount", { count: f.episode_count })}
              {f.listened_count > 0 && (
                <> · {t("podcasts.listenedOf", { done: f.listened_count, count: f.episode_count })}</>
              )}
            </span>
          </span>
          <FolderBadge folder={f} />
        </Link>
      ))}
    </section>
  );
}

/** Library sources, as cards like the folders. Access is asked for on the source's page. */
export function PodcastSources({ sources, episodes }: { sources: PodcastSourceCard[]; episodes: PodcastEpisode[] }) {
  const { t } = useTranslation();
  if (sources.length === 0) return null;
  return (
    <section className="podfolders" aria-label={t("podcasts.title")}>
      {sources.map((s) => {
        const listened = episodes.filter((e) => e.source === s.slug && e.listened).length;
        return (
          <Link key={s.slug} className="podfolder" to={`/app/podcasts/sources/${s.slug}`}>
            <span className="podfolder__icon" aria-hidden>🎧</span>
            <span className="podfolder__main">
              <span className="podfolder__name"><bdi>{s.name}</bdi></span>
              {s.series.length > 0 && (
                <span className="podfolder__meta"><bdi>{s.series.map((x) => x.title).join(" · ")}</bdi></span>
              )}
              <span className="podfolder__meta">
                {t("podcasts.episodeCount", { count: s.episode_count })}
                {s.levels.length > 0 && <> · <bdi>{s.levels.join(" · ")}</bdi></>}
                {listened > 0 && <> · {t("podcasts.listenedOf", { done: listened, count: s.episode_count })}</>}
              </span>
            </span>
            {s.access_state !== "granted" && (
              <span className="podfolder__badge">
                {s.access_state === "pending" ? t("podcasts.pendingShort") : `🔒 ${t("podcasts.needsAccess")}`}
              </span>
            )}
          </Link>
        );
      })}
    </section>
  );
}
