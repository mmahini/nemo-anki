import { useEffect, useState, type RefObject } from "react";
import { useTranslation } from "react-i18next";

/**
 * The episode as a video, in YouTube's own player. Nothing is loaded from YouTube
 * until the user asks for it. The publisher's German subtitles start switched on,
 * where there are any. Only one of video and audio plays: starting the
 * video pauses the audio, starting the audio closes the video.
 */
export default function PodcastVideo({
  id,
  title,
  audio,
}: {
  id: string;
  title: string;
  audio: RefObject<HTMLAudioElement>;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const a = audio.current;
    if (!a) return;
    const close = () => setOpen(false);
    a.addEventListener("play", close);
    return () => a.removeEventListener("play", close);
  }, [audio]);

  if (open) {
    return (
      <div className="podvideo">
        <iframe
          src={`https://www.youtube-nocookie.com/embed/${id}?autoplay=1&playsinline=1&rel=0&cc_load_policy=1&cc_lang_pref=de`}
          title={title}
          allow="autoplay; encrypted-media; fullscreen; picture-in-picture"
          allowFullScreen
          // YouTube refuses to play without knowing which site embeds it.
          referrerPolicy="strict-origin-when-cross-origin"
        />
      </div>
    );
  }
  return (
    <button
      type="button"
      className="podvideo"
      onClick={() => {
        audio.current?.pause();
        setOpen(true);
      }}
    >
      <span className="podvideo__play" aria-hidden>
        <svg viewBox="0 0 24 24" width="30" height="30">
          <path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5Z" fill="currentColor" />
        </svg>
      </span>
      <span className="podvideo__label">{t("podcasts.playVideo")}</span>
      <span className="podvideo__from">{t("podcasts.videoFrom")}</span>
    </button>
  );
}
