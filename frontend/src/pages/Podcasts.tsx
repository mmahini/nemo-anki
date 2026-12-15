import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { fetchPodcasts, type PodcastEpisode, type PodcastSeriesInfo } from "../auth/api";

type Tab = "new" | "listened";
const LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"];

export function formatDuration(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function levelLabel(level: string): string {
  return level.replace("-", "–");
}

/** The podcast library: episodes to listen to, and the ones already finished. */
export default function Podcasts() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const [episodes, setEpisodes] = useState<PodcastEpisode[] | null>(null);
  const [series, setSeries] = useState<PodcastSeriesInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("new");
  const [level, setLevel] = useState<string>(() => localStorage.getItem("podcasts.level") || "");
  const [seriesFilter, setSeriesFilter] = useState<string>("");

  useEffect(() => {
    fetchPodcasts()
      .then((r) => {
        setEpisodes(r.episodes);
        setSeries(r.series);
      })
      .catch((err) => setError(err instanceof Error ? err.message : t("common.error")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    localStorage.setItem("podcasts.level", level);
  }, [level]);

  const levelsPresent = useMemo(() => {
    const set = new Set<string>();
    (episodes ?? []).forEach((e) => e.level.split("-").forEach((l) => set.add(l)));
    return LEVELS.filter((l) => set.has(l));
  }, [episodes]);

  const filtered = useMemo(
    () =>
      (episodes ?? []).filter(
        (e) =>
          (!level || e.level.split("-").includes(level)) &&
          (!seriesFilter || e.series === seriesFilter),
      ),
    [episodes, level, seriesFilter],
  );
  const toListen = filtered.filter((e) => !e.listened);
  const listened = filtered
    .filter((e) => e.listened)
    .sort((a, b) => (b.listened_at ?? "").localeCompare(a.listened_at ?? ""));
  const shown = tab === "new" ? toListen : listened;

  const dateFmt = new Intl.DateTimeFormat(i18n.language === "fa" ? "fa-IR" : "en-GB", {
    day: "numeric",
    month: "short",
  });

  return (
    <div className="podcasts">
      <div className="podcasts__head">
        <button className="btn btn--ghost btn--sm" onClick={() => navigate("/app")}>
          {t("podcasts.back")}
        </button>
        <h1>{t("podcasts.title")}</h1>
        <p className="podcasts__lede">{t("podcasts.lede")}</p>
      </div>

      <div className="segmented" role="tablist">
        <button
          className={`segmented__btn ${tab === "new" ? "segmented__btn--on" : ""}`}
          aria-pressed={tab === "new"}
          onClick={() => setTab("new")}
        >
          {t("podcasts.tabNew")} {episodes && <span className="podcasts__count">{toListen.length}</span>}
        </button>
        <button
          className={`segmented__btn ${tab === "listened" ? "segmented__btn--on" : ""}`}
          aria-pressed={tab === "listened"}
          onClick={() => setTab("listened")}
        >
          <span className="podcasts__tick" aria-hidden>✓</span> {t("podcasts.tabListened")}{" "}
          {episodes && <span className="podcasts__count">{listened.length}</span>}
        </button>
      </div>

      <div className="podcasts__filters">
        <div className="podchips" role="group" aria-label={t("podcasts.levelFilter")}>
          <button className={`podchip ${level === "" ? "podchip--on" : ""}`} onClick={() => setLevel("")}>
            {t("podcasts.allLevels")}
          </button>
          {levelsPresent.map((l) => (
            <button key={l} className={`podchip ${level === l ? "podchip--on" : ""}`} onClick={() => setLevel(l)}>
              {l}
            </button>
          ))}
        </div>
        {series.length > 1 && (
          <select
            className="podcasts__series"
            value={seriesFilter}
            onChange={(e) => setSeriesFilter(e.target.value)}
            aria-label={t("podcasts.seriesFilter")}
          >
            <option value="">{t("podcasts.allSeries")}</option>
            {series.map((s) => (
              <option key={s.slug} value={s.slug}>{s.title}</option>
            ))}
          </select>
        )}
      </div>

      {error && <p className="pod-error">{error}</p>}
      {!episodes && !error && <p className="pod-muted">{t("common.loading")}</p>}
      {episodes && shown.length === 0 && (
        <p className="podcasts__empty">{tab === "new" ? t("podcasts.emptyNew") : t("podcasts.emptyListened")}</p>
      )}

      <ul className="podlist">
        {shown.map((e) => {
          const pct = e.duration_seconds ? Math.min(100, (e.position / e.duration_seconds) * 100) : 0;
          return (
            <li key={e.id}>
              <Link className={`podrow ${e.listened ? "podrow--done" : ""}`} to={`/app/podcasts/${e.id}`}>
                <span className={`podrow__status ${e.listened ? "podrow__status--done" : ""}`} aria-hidden>
                  {e.listened ? "✓" : "▶"}
                </span>
                <span className="podrow__main">
                  <span className="podrow__title" lang="de">{e.title}</span>
                  <span className="podrow__meta">
                    <span lang="de">{e.series_title}</span>
                    {" · "}
                    {formatDuration(e.duration_seconds)}
                    {e.published_at && <> · {dateFmt.format(new Date(e.published_at))}</>}
                  </span>
                  {!e.listened && pct > 2 && (
                    <span className="podrow__progress" aria-label={t("podcasts.inProgress")}>
                      <span style={{ width: `${pct}%` }} />
                    </span>
                  )}
                </span>
                <span className="podrow__level">{levelLabel(e.level)}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
