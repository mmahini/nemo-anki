import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { fetchPodcasts } from "../auth/api";
import { NewPodcastFolder, PodcastFolders, PodcastSources } from "../components/PodcastFolders";

/**
 * The podcast library: one card per collection, whether a library source or a
 * folder (your own, shared with you, or public). Episodes are listed inside.
 */
export default function Podcasts() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [library, setLibrary] = useState<Awaited<ReturnType<typeof fetchPodcasts>> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchPodcasts()
      .then(setLibrary)
      .catch((err) => setError(err instanceof Error ? err.message : t("common.error")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="podcasts">
      <div className="podcasts__head">
        <button className="btn btn--ghost btn--sm" onClick={() => navigate("/app")}>
          {t("podcasts.back")}
        </button>
        <h1>{t("podcasts.title")}</h1>
        <p className="podcasts__lede">{t("podcasts.lede")}</p>
      </div>

      {error && <p className="pod-error">{error}</p>}
      {!library && !error && <p className="pod-muted">{t("common.loading")}</p>}

      {library && (
        <>
          <PodcastFolders folders={library.folders} />
          <PodcastSources sources={library.sources} episodes={library.episodes} />
          {library.sources.length + library.folders.length === 0 && (
            <p className="podcasts__empty">{t("podcasts.noSources")}</p>
          )}
          <NewPodcastFolder />
        </>
      )}
    </div>
  );
}
