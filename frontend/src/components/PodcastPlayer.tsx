import { useEffect, useState, type RefObject } from "react";
import { useTranslation } from "react-i18next";

const RATES = [0.75, 0.9, 1, 1.25];

function clock(s: number) {
  if (!Number.isFinite(s) || s < 0) s = 0;
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${String(sec).padStart(2, "0")}`;
}

/**
 * Controls for the episode's <audio> (which has no native controls). On wide
 * screens it is a card that sticks to the top while the transcript scrolls; on
 * phones it is a bar fixed to the bottom edge, in thumb reach, like a podcast
 * app. Its own state (time, playing) lives here, so the 4×/s time updates
 * re-render only the bar and never the transcript.
 */
export default function PodcastPlayer({
  audio,
  rate,
  onRate,
  follow,
  onFollow,
  title,
  series,
}: {
  audio: RefObject<HTMLAudioElement>;
  rate: number;
  onRate: (r: number) => void;
  follow: boolean;
  /** Left out when there is no transcript to follow. */
  onFollow?: () => void;
  title: string;
  series: string;
}) {
  const { t } = useTranslation();
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [scrub, setScrub] = useState<number | null>(null);
  const [waiting, setWaiting] = useState(false);

  useEffect(() => {
    const a = audio.current;
    if (!a) return;
    const sync = () => {
      setPlaying(!a.paused);
      setTime(a.currentTime);
      if (Number.isFinite(a.duration)) setDuration(a.duration);
    };
    const onWait = () => setWaiting(true);
    const onReady = () => setWaiting(false);
    const evs = ["play", "pause", "timeupdate", "loadedmetadata", "durationchange", "seeked", "ended"];
    evs.forEach((e) => a.addEventListener(e, sync));
    a.addEventListener("waiting", onWait);
    a.addEventListener("playing", onReady);
    a.addEventListener("canplay", onReady);
    sync();
    return () => {
      evs.forEach((e) => a.removeEventListener(e, sync));
      a.removeEventListener("waiting", onWait);
      a.removeEventListener("playing", onReady);
      a.removeEventListener("canplay", onReady);
    };
  }, [audio]);

  const skip = (by: number) => {
    const a = audio.current;
    if (!a) return;
    a.currentTime = Math.min(Math.max(0, a.currentTime + by), a.duration || Infinity);
  };

  const toggle = () => {
    const a = audio.current;
    if (!a) return;
    if (a.paused) a.play().catch(() => {});
    else a.pause();
  };

  // Lock-screen / headphone controls on phones.
  useEffect(() => {
    if (!("mediaSession" in navigator)) return;
    const ms = navigator.mediaSession;
    try {
      ms.metadata = new MediaMetadata({ title, artist: series, album: "Nemo · Podcasts" });
      ms.setActionHandler("seekbackward", () => skip(-10));
      ms.setActionHandler("seekforward", () => skip(10));
    } catch {
      /* older browsers: no media session actions */
    }
    return () => {
      try {
        ms.setActionHandler("seekbackward", null);
        ms.setActionHandler("seekforward", null);
        ms.metadata = null;
      } catch {
        /* ignore */
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [title, series]);

  const shown = scrub ?? time;
  const pct = duration ? (shown / duration) * 100 : 0;
  const nextRate = RATES[(RATES.indexOf(rate) + 1) % RATES.length] ?? 1;

  return (
    <div className="podplayer" role="region" aria-label={t("podcasts.player")}>
      <div className="podplayer__seek">
        <span className="podplayer__time">{clock(shown)}</span>
        <input
          type="range"
          className="podplayer__range"
          min={0}
          max={duration || 0}
          step={0.1}
          value={shown}
          style={{ ["--pct" as string]: `${pct}%` }}
          aria-label={t("podcasts.seek")}
          onChange={(e) => setScrub(Number(e.target.value))}
          onPointerUp={() => {
            const a = audio.current;
            if (a && scrub !== null) a.currentTime = scrub;
            setScrub(null);
          }}
          onKeyUp={() => {
            const a = audio.current;
            if (a && scrub !== null) a.currentTime = scrub;
            setScrub(null);
          }}
          onBlur={() => setScrub(null)}
        />
        <span className="podplayer__time">{clock(duration)}</span>
      </div>

      <div className="podplayer__controls">
        <button
          type="button"
          className="podplayer__chip"
          onClick={() => onRate(nextRate)}
          aria-label={`${t("podcasts.speed")}: ${rate}×`}
        >
          {rate}×
        </button>

        <div className="podplayer__main">
          <button type="button" className="podplayer__icon" onClick={() => skip(-5)} aria-label={t("podcasts.back5")}>
            <SkipIcon back />
            <span>5</span>
          </button>
          <button
            type="button"
            className={`podplayer__play${waiting && playing ? " podplayer__play--busy" : ""}`}
            onClick={toggle}
            aria-label={playing ? t("podcasts.pause") : t("podcasts.play")}
          >
            {playing ? (
              <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
                <rect x="6" y="5" width="4" height="14" rx="1.2" fill="currentColor" />
                <rect x="14" y="5" width="4" height="14" rx="1.2" fill="currentColor" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
                <path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5Z" fill="currentColor" />
              </svg>
            )}
          </button>
          <button type="button" className="podplayer__icon" onClick={() => skip(10)} aria-label={t("podcasts.fwd10")}>
            <SkipIcon />
            <span>10</span>
          </button>
        </div>

        {onFollow ? (
          <button
            type="button"
            className={`podplayer__chip${follow ? " podplayer__chip--on" : ""}`}
            onClick={onFollow}
            aria-pressed={follow}
            title={follow ? t("podcasts.following") : t("podcasts.follow")}
            aria-label={t("podcasts.follow")}
          >
            <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
              <path d="M3 5h14M3 10h9M3 15h11" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" fill="none" />
            </svg>
            <span className="podplayer__chiplabel">{follow ? t("podcasts.following") : t("podcasts.follow")}</span>
          </button>
        ) : (
          <span aria-hidden />
        )}
      </div>
    </div>
  );
}

function SkipIcon({ back }: { back?: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="24"
      height="24"
      aria-hidden="true"
      style={back ? undefined : { transform: "scaleX(-1)" }}
    >
      <path
        d="M12 5a7 7 0 1 1-6.6 4.7"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
      />
      <path d="M4.2 4.5v5h5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
