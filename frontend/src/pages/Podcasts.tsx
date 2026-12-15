import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  fetchPodcasts,
  requestPodcastAccess,
  type PodcastEpisode,
  type PodcastSourceCard,
} from "../auth/api";
import PodcastReport from "../components/PodcastReport";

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

/**
 * The podcast library. Each source (e.g. a Telegram channel) is a card with its
 * credit and notice; its episodes appear once the user has access, which for
 * most sources means asking and being approved by an admin.
 */
export default function Podcasts() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const [episodes, setEpisodes] = useState<PodcastEpisode[] | null>(null);
  const [sources, setSources] = useState<PodcastSourceCard[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("new");
  const [level, setLevel] = useState<string>(() => localStorage.getItem("podcasts.level") || "");
  const [seriesFilter, setSeriesFilter] = useState<string>("");

  useEffect(() => {
    fetchPodcasts()
      .then((r) => {
        setEpisodes(r.episodes);
        setSources(r.sources);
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

  const allSeries = useMemo(() => {
    const seen = new Set((episodes ?? []).map((e) => e.series));
    return sources.flatMap((s) => s.series).filter((s) => seen.has(s.slug));
  }, [sources, episodes]);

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
  const hasEpisodes = (episodes ?? []).length > 0;

  const dateFmt = new Intl.DateTimeFormat(i18n.language === "fa" ? "fa-IR" : "en-GB", {
    day: "numeric",
    month: "short",
  });

  function setState(slug: string, access_state: PodcastSourceCard["access_state"]) {
    setSources((list) => list.map((s) => (s.slug === slug ? { ...s, access_state } : s)));
  }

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
      {!episodes && !error && <p className="pod-muted">{t("common.loading")}</p>}

      {sources.map((s) => (
        <SourceCard key={s.slug} source={s} onState={(st) => setState(s.slug, st)} />
      ))}

      {episodes && sources.length === 0 && !error && <p className="podcasts__empty">{t("podcasts.noSources")}</p>}

      {hasEpisodes && (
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
              <button className={`podchip ${level === "" ? "podchip--on" : ""}`} onClick={() => setLevel("")}>
                {t("podcasts.allLevels")}
              </button>
              {levelsPresent.map((l) => (
                <button key={l} className={`podchip ${level === l ? "podchip--on" : ""}`} onClick={() => setLevel(l)}>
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
            {shown.map((e) => {
              const pct = e.duration_seconds ? Math.min(100, (e.position / e.duration_seconds) * 100) : 0;
              return (
                <li key={e.id}>
                  <Link
                    className={`podrow ${e.listened ? "podrow--done" : ""}`}
                    to={`/app/podcasts/${e.id}`}
                    aria-label={e.listened ? `${e.title} (${t("podcasts.listened")})` : undefined}
                  >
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
