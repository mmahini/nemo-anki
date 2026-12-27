import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  fetchPodcasts,
  requestPodcastAccess,
  type PodcastEpisode,
  type PodcastSourceCard,
} from "../auth/api";
import PodcastReport from "../components/PodcastReport";
import PodcastRow from "../components/PodcastRow";

type Tab = "new" | "listened";
const LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"];

/**
 * One library source (e.g. a Telegram channel): its credit and notice, and its
 * episodes once the user has access, which for most sources means asking and
 * being approved by an admin.
 */
export default function PodcastSource() {
  const { slug = "" } = useParams();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [episodes, setEpisodes] = useState<PodcastEpisode[]>([]);
  const [source, setSource] = useState<PodcastSourceCard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("new");
  const [level, setLevel] = useState<string>(() => localStorage.getItem("podcasts.level") || "");
  const [seriesFilter, setSeriesFilter] = useState<string>("");

  useEffect(() => {
    fetchPodcasts()
      .then((r) => {
        setSource(r.sources.find((s) => s.slug === slug) ?? null);
        setEpisodes(r.episodes.filter((e) => e.source === slug));
      })
      .catch((err) => setError(err instanceof Error ? err.message : t("common.error")))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug]);

  useEffect(() => {
    localStorage.setItem("podcasts.level", level);
  }, [level]);

  const levelsPresent = useMemo(() => {
    const set = new Set(episodes.flatMap((e) => e.level.split("-")));
    return LEVELS.filter((l) => set.has(l));
  }, [episodes]);
  // The remembered level may not exist in this source; then it would hide everything.
  const activeLevel = levelsPresent.includes(level) ? level : "";

  const allSeries = useMemo(() => {
    const seen = new Set(episodes.map((e) => e.series));
    return (source?.series ?? []).filter((s) => seen.has(s.slug));
  }, [source, episodes]);

  const filtered = episodes.filter(
    (e) =>
      (!activeLevel || e.level.split("-").includes(activeLevel)) &&
      (!seriesFilter || e.series === seriesFilter),
  );
  const toListen = filtered.filter((e) => !e.listened);
  const listened = filtered
    .filter((e) => e.listened)
    .sort((a, b) => (b.listened_at ?? "").localeCompare(a.listened_at ?? ""));
  const shown = tab === "new" ? toListen : listened;

  return (
    <div className="podcasts">
      <div className="podcasts__head">
        <button className="btn btn--ghost btn--sm" onClick={() => navigate("/app/podcasts")}>
          {t("podcasts.backToLibrary")}
        </button>
        {source && <h1><bdi>{source.name}</bdi></h1>}
      </div>

      {error && <p className="pod-error">{error}</p>}
      {loading && <p className="pod-muted">{t("common.loading")}</p>}
      {!loading && !error && !source && <p className="podcasts__empty">{t("podcasts.folderMissing")}</p>}

      {source && (
        <SourceCard source={source} onState={(access_state) => setSource({ ...source, access_state })} />
      )}

      {episodes.length > 0 && (
        <>
          <div className="segmented" role="tablist">
            <button
              className={`segmented__btn ${tab === "new" ? "segmented__btn--on" : ""}`}
              aria-pressed={tab === "new"}
              onClick={() => setTab("new")}
            >
              {t("podcasts.tabNew")} <span className="podcasts__count">{toListen.length}</span>
            </button>
            <button
              className={`segmented__btn ${tab === "listened" ? "segmented__btn--on" : ""}`}
              aria-pressed={tab === "listened"}
              onClick={() => setTab("listened")}
            >
              <span className="podcasts__tick" aria-hidden>✓</span> {t("podcasts.tabListened")}{" "}
              <span className="podcasts__count">{listened.length}</span>
            </button>
          </div>

          <div className="podcasts__filters">
            <div className="podchips" role="group" aria-label={t("podcasts.levelFilter")}>
              <button className={`podchip ${activeLevel === "" ? "podchip--on" : ""}`} onClick={() => setLevel("")}>
                {t("podcasts.allLevels")}
              </button>
              {levelsPresent.map((l) => (
                <button key={l} className={`podchip ${activeLevel === l ? "podchip--on" : ""}`} onClick={() => setLevel(l)}>
                  {l}
                </button>
              ))}
            </div>
            {allSeries.length > 1 && (
              <select
                className="podcasts__series"
                value={seriesFilter}
                onChange={(e) => setSeriesFilter(e.target.value)}
                aria-label={t("podcasts.seriesFilter")}
              >
                <option value="">{t("podcasts.allSeries")}</option>
                {allSeries.map((s) => (
                  <option key={s.slug} value={s.slug}>{s.title}</option>
                ))}
              </select>
            )}
          </div>

          {shown.length === 0 && (
            <p className="podcasts__empty">{tab === "new" ? t("podcasts.emptyNew") : t("podcasts.emptyListened")}</p>
          )}

          <ul className="podlist">
            {shown.map((e) => (
              <PodcastRow key={e.id} episode={e} />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function SourceCard({
  source,
  onState,
}: {
  source: PodcastSourceCard;
  onState: (s: PodcastSourceCard["access_state"]) => void;
}) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const names = { name: source.name, handle: source.handle };

  async function ask() {
    setBusy(true);
    setError(null);
    try {
      const r = await requestPodcastAccess(source.slug);
      onState(r.status === "approved" ? "granted" : r.status);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="podsource" aria-labelledby={`src-${source.slug}`}>
      <div className="podsource__head">
        <h2 id={`src-${source.slug}`}>{t("podcasts.fromSource", names)}</h2>
        <span className="podsource__meta">
          {t("podcasts.episodeCount", { count: source.episode_count })}
          {source.levels.length > 0 && <> · {source.levels.join(" · ")}</>}
        </span>
      </div>
      {source.series.length > 0 && (
        <p className="podsource__series" lang="de">
          {source.series.map((s) => s.title).join(" · ")}
        </p>
      )}

      <div className="podsource__access">
        {source.access_state === "granted" ? (
          <span className="podsource__granted">✓ {t("podcasts.accessGranted")}</span>
        ) : source.access_state === "pending" ? (
          <span className="podsource__pending">{t("podcasts.accessPending")}</span>
        ) : source.access_state === "rejected" || source.access_state === "revoked" ? (
          <span className="podsource__denied">{t("podcasts.accessDenied")}</span>
        ) : (
          <>
            <button className="btn btn--primary btn--sm" onClick={ask} disabled={busy}>
              {busy ? t("common.saving") : t("podcasts.requestAccess")}
            </button>
            <span className="podsource__why">{t("podcasts.requestWhy")}</span>
          </>
        )}
        {error && <p className="pod-error">{error}</p>}
      </div>

      <p className="podsource__notice">{t("podcasts.notice", names)}</p>
      <div className="podsource__links">
        {source.url && (
          <a href={source.url} target="_blank" rel="noreferrer noopener">
            {t("podcasts.openChannel", names)}
          </a>
        )}
        <PodcastReport source={source.slug} />
      </div>
    </section>
  );
}
