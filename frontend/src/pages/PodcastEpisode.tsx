import { useCallback, useEffect, useMemo, useRef, useState, type MouseEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  fetchPodcastEpisode,
  podcastMediaUrl,
  savePodcastProgress,
  type PodcastEpisodeDetail,
  type PodcastSentence,
  type PodcastWordGloss,
} from "../auth/api";
import GlossSheet, { type GlossTarget } from "../components/GlossSheet";
import PodcastPlayer from "../components/PodcastPlayer";
import PodcastVideo from "../components/PodcastVideo";
import PodcastReport from "../components/PodcastReport";
import { formatDuration, levelLabel } from "../lib/podcasts";

const SAVE_EVERY = 15; // seconds of playback between progress saves
const FOLLOW_PAUSE_MS = 6000; // after the reader scrolls, stop auto-scrolling this long
const LISTENED_AT = 0.95; // share of the episode that counts as "listened"

type Timed = { start: number; end: number; s: number; el: HTMLElement | null };

/**
 * One episode: the audio, and its transcript underneath that follows along —
 * the word being spoken is highlighted and its sentence kept in view. Tap a word
 * (or select a phrase) for its meaning and an "Add to deck" button.
 *
 * Highlighting runs outside React: a requestAnimationFrame loop flips classes on
 * the word spans directly, so a 10-minute transcript doesn't re-render 60×/s.
 */
export default function PodcastEpisode() {
  const { episodeId } = useParams();
  const id = Number(episodeId);
  const navigate = useNavigate();
  const { t } = useTranslation();

  const [ep, setEp] = useState<PodcastEpisodeDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [listened, setListened] = useState(false);
  const [rate, setRate] = useState(() => Number(localStorage.getItem("podcasts.rate")) || 1);
  const [follow, setFollow] = useState(true);
  const [gloss, setGloss] = useState<GlossTarget | null>(null);

  const audio = useRef<HTMLAudioElement>(null);
  const transcriptRef = useRef<HTMLDivElement>(null);
  const timed = useRef<Timed[]>([]);
  const sentenceEls = useRef<Map<number, HTMLElement>>(new Map());
  const cur = useRef<{ w: number; s: number }>({ w: -1, s: -1 });
  const lastUserScroll = useRef(0);
  const lastSaved = useRef(0);
  const lastRecover = useRef(0);
  // Last position actually played; a reload of the source resets currentTime to 0.
  const lastPos = useRef(0);
  const wantPlay = useRef(false);
  const followRef = useRef(follow);
  followRef.current = follow;

  useEffect(() => {
    setEp(null);
    fetchPodcastEpisode(id)
      .then((e) => {
        setEp(e);
        setListened(e.listened);
      })
      .catch((err) => setError(err instanceof Error ? err.message : t("common.error")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  // Sentence lookup by index, for glosses and selections.
  const sentences = useMemo(() => {
    const map = new Map<number, PodcastSentence>();
    ep?.transcript.blocks?.forEach((b) => b.s.forEach((s) => map.set(s.i, s)));
    return map;
  }, [ep]);

  // Flat list of timed words in reading order; filled by the span refs below.
  const timedIndex = useMemo(() => {
    const idx = new Map<string, number>();
    const list: Timed[] = [];
    ep?.transcript.blocks?.forEach((b) =>
      b.s.forEach((s) =>
        s.w.forEach((w, ti) => {
          if (w.length === 3) {
            idx.set(`${s.i}:${ti}`, list.length);
            list.push({ start: w[1], end: w[2], s: s.i, el: null });
          }
        }),
      ),
    );
    timed.current = list;
    return idx;
  }, [ep]);

  const highlight = useCallback((time: number, scroll: boolean) => {
    const list = timed.current;
    if (!list.length) return;
    // Last word that has started by now.
    let lo = 0;
    let hi = list.length - 1;
    let found = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (list[mid].start <= time) {
        found = mid;
        lo = mid + 1;
      } else hi = mid - 1;
    }
    const prev = cur.current;
    if (found === prev.w) return;
    if (prev.w >= 0) list[prev.w]?.el?.classList.remove("pw--now");
    const word = found >= 0 ? list[found] : null;
    if (word) word.el?.classList.add("pw--now");
    const s = word ? word.s : -1;
    if (s !== prev.s) {
      if (prev.s >= 0) sentenceEls.current.get(prev.s)?.classList.remove("ps--now");
      const sEl = s >= 0 ? sentenceEls.current.get(s) : undefined;
      sEl?.classList.add("ps--now");
      if (
        scroll && sEl && followRef.current &&
        Date.now() - lastUserScroll.current > FOLLOW_PAUSE_MS
      ) {
        sEl.scrollIntoView({ block: "center", behavior: "smooth" });
      }
    }
    cur.current = { w: found, s };
  }, []);

  // rAF loop while playing.
  useEffect(() => {
    const a = audio.current;
    if (!a || !ep) return;
    let raf = 0;
    const tick = () => {
      highlight(a.currentTime, true);
      raf = requestAnimationFrame(tick);
    };
    const onPlay = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(tick);
    };
    const onPause = () => {
      cancelAnimationFrame(raf);
      if (a.readyState > 0) save(a.currentTime);
    };
    const onSeeked = () => highlight(a.currentTime, true);
    const onTime = () => {
      if (a.readyState === 0) return; // source reloading: keep the old spot
      lastPos.current = a.currentTime;
      if (Math.abs(a.currentTime - lastSaved.current) >= SAVE_EVERY) save(a.currentTime);
      if (!listened && a.duration && a.currentTime / a.duration >= LISTENED_AT) markListened(true);
    };
    const onEnded = () => markListened(true);
    // The audio URL redirects to a storage link that lives a few minutes. When
    // it has expired (a seek or a pause long after loading), ask for a fresh
    // one and carry on from the same spot. At most once every 10 s, so a
    // real failure doesn't loop.
    const onError = () => {
      if (Date.now() - lastRecover.current < 10_000) return;
      lastRecover.current = Date.now();
      const at = a.readyState > 0 ? a.currentTime : lastPos.current || lastSaved.current;
      const resume = wantPlay.current;
      fetchPodcastEpisode(ep.id)
        .then((fresh) => {
          const url = podcastMediaUrl(fresh.audio_url);
          if (!url) return;
          a.addEventListener(
            "loadedmetadata",
            () => {
              a.currentTime = at;
              if (resume) a.play().catch(() => {});
            },
            { once: true },
          );
          a.src = url;
          a.load();
        })
        .catch(() => {});
    };
    const onIntent = () => {
      wantPlay.current = !a.paused;
    };
    a.addEventListener("error", onError);
    a.addEventListener("play", onIntent);
    a.addEventListener("pause", onIntent);
    a.addEventListener("play", onPlay);
    a.addEventListener("pause", onPause);
    a.addEventListener("seeked", onSeeked);
    a.addEventListener("timeupdate", onTime);
    a.addEventListener("ended", onEnded);
    return () => {
      cancelAnimationFrame(raf);
      a.removeEventListener("play", onPlay);
      a.removeEventListener("pause", onPause);
      a.removeEventListener("seeked", onSeeked);
      a.removeEventListener("timeupdate", onTime);
      a.removeEventListener("ended", onEnded);
      a.removeEventListener("error", onError);
      a.removeEventListener("play", onIntent);
      a.removeEventListener("pause", onIntent);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ep, listened, highlight]);

  // Resume where the reader left off.
  useEffect(() => {
    const a = audio.current;
    if (!a || !ep) return;
    const resume = () => {
      if (!ep.listened && ep.position > 5 && ep.position < (a.duration || Infinity) - 5) {
        a.currentTime = ep.position;
        highlight(ep.position, true);
      }
    };
    a.addEventListener("loadedmetadata", resume, { once: true });
    return () => a.removeEventListener("loadedmetadata", resume);
  }, [ep, highlight]);

  // Save on leaving the page.
  useEffect(() => {
    return () => {
      const a = audio.current;
      if (a && a.currentTime > 0) save(a.currentTime);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  useEffect(() => {
    if (audio.current) audio.current.playbackRate = rate;
    localStorage.setItem("podcasts.rate", String(rate));
  }, [rate, ep]);

  // The reader scrolling by hand pauses auto-follow for a moment.
  useEffect(() => {
    const mark = () => (lastUserScroll.current = Date.now());
    window.addEventListener("wheel", mark, { passive: true });
    window.addEventListener("touchmove", mark, { passive: true });
    return () => {
      window.removeEventListener("wheel", mark);
      window.removeEventListener("touchmove", mark);
    };
  }, []);

  function save(position: number) {
    lastSaved.current = position;
    savePodcastProgress(id, { position }).catch(() => {});
  }

  function markListened(value: boolean) {
    setListened(value);
    savePodcastProgress(id, { listened: value }).catch(() => setListened(!value));
  }

  // --- tap a word / select a phrase ---------------------------------------

  const glossFor = (s: number, ti: number): PodcastWordGloss | undefined =>
    ep?.glossary.sentences?.[String(s)]?.w?.find((g) => g[0] === ti);

  const sentenceText = (s: PodcastSentence) => s.w.map((w) => w[0]).join(" ");

  function openSentence(si: number, rect: DOMRect) {
    const s = sentences.get(si);
    if (!s) return;
    const sg = ep?.glossary.sentences?.[String(si)];
    const sentenceMeaning = sg ? { fa: sg.fa, en: sg.en } : undefined;
    window.getSelection()?.removeAllRanges();
    setGloss({
      kind: "phrase",
      text: sentenceText(s),
      sentence: sentenceText(s),
      meaning: sentenceMeaning,
      sentenceMeaning,
      rect,
      start: s.a,
      sentenceIndex: si,
    });
  }

  function onTranscriptClick(e: MouseEvent<HTMLDivElement>) {
    const btn = (e.target as HTMLElement).closest<HTMLElement>("[data-sbtn]");
    if (btn) {
      e.preventDefault();
      const si = Number(btn.dataset.sbtn);
      const el = sentenceEls.current.get(si) ?? btn;
      openSentence(si, el.getBoundingClientRect());
      return;
    }
    const sel = window.getSelection();
    if (sel && !sel.isCollapsed && sel.toString().trim().includes(" ")) return; // a phrase: handled below
    const el = (e.target as HTMLElement).closest<HTMLElement>("[data-t]");
    if (!el) return;
    const si = Number(el.dataset.s);
    const ti = Number(el.dataset.t);
    const s = sentences.get(si);
    if (!s) return;
    const g = glossFor(si, ti);
    const sg = ep?.glossary.sentences?.[String(si)];
    setGloss({
      kind: "word",
      text: s.w[ti][0].replace(/^[„“"'»«(–-]+|[.,;:!?…“”"'»«)–-]+$/g, ""),
      lemma: g?.[1],
      pos: g?.[4],
      meaning: g ? { fa: g[2], en: g[3] } : undefined,
      sentence: sentenceText(s),
      sentenceMeaning: sg ? { fa: sg.fa, en: sg.en } : undefined,
      rect: el.getBoundingClientRect(),
      start: s.a,
    });
  }

  // Phrase selection (mouse drag, or long-press on a phone). Debounced, so the
  // sheet opens once the selection settles rather than on every handle move.
  useEffect(() => {
    let timer = 0;
    const onChange = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        const sel = window.getSelection();
        const root = transcriptRef.current;
        if (!sel || sel.isCollapsed || !root || !sel.rangeCount) return;
        const range = sel.getRangeAt(0);
        if (!root.contains(range.commonAncestorContainer)) return;
        const text = sel.toString().replace(/\s+/g, " ").trim();
        if (!text.includes(" ")) return; // single words open with a tap
        const sentOf = (n: Node | null) =>
          Number((n instanceof HTMLElement ? n : n?.parentElement)?.closest<HTMLElement>("[data-sent]")?.dataset.sent);
        const a = sentOf(range.startContainer);
        const b = sentOf(range.endContainer);
        if (Number.isNaN(a) || Number.isNaN(b)) return;
        const ids: number[] = [];
        for (let i = Math.min(a, b); i <= Math.max(a, b); i++) if (sentences.has(i)) ids.push(i);
        const full = ids.map((i) => sentenceText(sentences.get(i)!)).join(" ");
        const tr = (k: "fa" | "en") =>
          ids.map((i) => ep?.glossary.sentences?.[String(i)]?.[k] || "").filter(Boolean).join(" ");
        const sentenceMeaning = { fa: tr("fa"), en: tr("en") };
        const whole = text.replace(/\s+/g, " ") === full.replace(/\s+/g, " ");
        setGloss({
          kind: "phrase",
          text,
          sentence: full,
          meaning: whole ? sentenceMeaning : undefined,
          sentenceMeaning,
          rect: range.getBoundingClientRect(),
          start: sentences.get(ids[0])?.a ?? null,
        });
      }, 600);
    };
    document.addEventListener("selectionchange", onChange);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("selectionchange", onChange);
    };
  }, [sentences, ep]);

  function playFrom(time: number) {
    const a = audio.current;
    if (!a) return;
    a.currentTime = Math.max(0, time - 0.15);
    lastUserScroll.current = 0;
    a.play().catch(() => {});
    setGloss(null);
  }

  if (error) return <div className="podep"><p className="pod-error">{error}</p></div>;
  if (!ep) return <div className="podep"><p className="pod-muted">{t("common.loading")}</p></div>;

  const blocks = ep.transcript.blocks ?? [];
  const library = ep.folder ? `/app/podcasts/folders/${ep.folder.slug}` : `/app/podcasts/sources/${ep.source}`;
  const hasGloss = !!ep.glossary.sentences && Object.keys(ep.glossary.sentences).length > 0;

  return (
    <div className="podep">
      <div className="podep__head">
        <button className="btn btn--ghost btn--sm" onClick={() => navigate(library)}>
          ← <bdi>{ep.folder?.name ?? ep.source_info.name}</bdi>
        </button>
        <div className="podep__meta">
          <span lang="de">{ep.series_title}</span>
          {ep.level && <span className="podrow__level">{levelLabel(ep.level)}</span>}
          <span>{formatDuration(ep.duration_seconds)}</span>
        </div>
        <h1 lang="de"><bdi>{ep.title}</bdi></h1>
        {ep.description && <p className="podep__about" dir="auto">{ep.description}</p>}
        <div className="podep__actions">
          <button
            className={`btn btn--sm ${listened ? "podep__listened" : "btn--ghost"}`}
            onClick={() => markListened(!listened)}
            aria-pressed={listened}
          >
            {listened ? `✓ ${t("podcasts.listened")}` : t("podcasts.markListened")}
          </button>
          {ep.text_url && (
            <a
              className="btn btn--primary btn--sm"
              href={ep.text_url}
              target="_blank"
              rel="noreferrer noopener"
              title={t("podcasts.lessonTextHelp")}
            >
              📄 {t("podcasts.lessonText")} <span aria-hidden>↗</span>
            </a>
          )}
          {ep.pdf_url && (
            <a className="btn btn--ghost btn--sm" href={podcastMediaUrl(ep.pdf_url) ?? undefined} target="_blank" rel="noreferrer">
              {t("podcasts.pdf")}
            </a>
          )}
        </div>
      </div>

      {ep.youtube_id && <PodcastVideo key={ep.youtube_id} id={ep.youtube_id} title={ep.title} audio={audio} />}

      <div className="podcredit">
        <p className="podcredit__line">
          {ep.folder ? (
            t("podcasts.folderCredit", { name: ep.publisher || ep.series_title })
          ) : (
            <>
              {t("podcasts.creditLine", { name: ep.source_info.name, handle: ep.source_info.handle })}
              {ep.publisher && <span className="podcredit__pub" lang="de"> · {ep.publisher}</span>}
            </>
          )}
        </p>
        <div className="podcredit__links">
          {ep.source_post_url && (
            <a href={ep.source_post_url} target="_blank" rel="noreferrer noopener">
              {ep.folder ? t("podcasts.viewPage") : t("podcasts.viewPost")}
            </a>
          )}
          {ep.source_info.url && (
            <a href={ep.source_info.url} target="_blank" rel="noreferrer noopener">
              {t("podcasts.openChannel", { name: ep.source_info.name, handle: ep.source_info.handle })}
            </a>
          )}
          {(!ep.folder || (ep.folder.is_public && !ep.folder.is_owner)) && (
            <PodcastReport source={ep.source_info.slug} episode={{ id: ep.id, title: ep.title }} />
          )}
        </div>
        <p className="podcredit__notice">{ep.folder ? t("podcasts.folderNotice") : t("podcasts.noticeShort")}</p>
      </div>

      {ep.audio_url && (
        <audio ref={audio} src={podcastMediaUrl(ep.audio_url) ?? undefined} preload="metadata" />
      )}
      <PodcastPlayer
        audio={audio}
        rate={rate}
        onRate={setRate}
        follow={follow}
        onFollow={
          blocks.length > 0
            ? () => {
                setFollow((f) => !f);
                lastUserScroll.current = 0;
              }
            : undefined
        }
        title={ep.title}
        series={ep.series_title}
      />

      <p className="podep__hint">
        {ep.text_withheld
          ? t("podcasts.textWithheld")
          : blocks.length > 0
            ? t(hasGloss ? "podcasts.hint" : "podcasts.hintNoGloss")
            : t(ep.text_url ? "podcasts.lessonTextHelp" : "podcasts.noTranscript")}
      </p>

      <div className="podtext" hidden={blocks.length === 0} ref={transcriptRef} onClick={onTranscriptClick} lang="de" dir="ltr">
        {blocks.map((b, bi) =>
          b.k === "h" ? (
            <h2 key={bi} className="podtext__h">
              {b.s.map((s) => (
                <Sentence key={s.i} s={s} timedIndex={timedIndex} timed={timed} sentenceEls={sentenceEls} selected={gloss?.sentenceIndex === s.i} label={t("podcasts.sentenceButton")} />
              ))}
            </h2>
          ) : (
            <p key={bi} className={`podtext__p ${b.sp ? "podtext__p--turn" : ""}`}>
              {b.sp && <span className="podtext__sp">{b.sp}</span>}
              {b.s.map((s) => (
                <Sentence key={s.i} s={s} timedIndex={timedIndex} timed={timed} sentenceEls={sentenceEls} selected={gloss?.sentenceIndex === s.i} label={t("podcasts.sentenceButton")} />
              ))}
            </p>
          ),
        )}
      </div>

      {gloss && <GlossSheet target={gloss} onClose={() => setGloss(null)} onPlayFrom={playFrom} />}
    </div>
  );
}

function Sentence({
  s,
  timedIndex,
  timed,
  sentenceEls,
  selected,
  label,
}: {
  selected: boolean;
  label: string;
  s: PodcastSentence;
  timedIndex: Map<string, number>;
  timed: React.MutableRefObject<Timed[]>;
  sentenceEls: React.MutableRefObject<Map<number, HTMLElement>>;
}) {
  return (
    <span
      className={selected ? "ps ps--sel" : "ps"}
      data-sent={s.i}
      ref={(el) => {
        if (el) sentenceEls.current.set(s.i, el);
      }}
    >
      {s.w.map((w, ti) => {
        const k = timedIndex.get(`${s.i}:${ti}`);
        const direction = w[0].startsWith("(") && w[0].endsWith(")");
        return (
          <span key={ti}>
            <span
              className={`pw${direction ? " pw--dir" : ""}`}
              data-s={s.i}
              data-t={direction ? undefined : ti}
              ref={
                k === undefined
                  ? undefined
                  : (el) => {
                      if (timed.current[k]) timed.current[k].el = el;
                    }
              }
            >
              {w[0]}
            </span>{" "}
          </span>
        );
      })}
      <button type="button" className="ps__btn" data-sbtn={s.i} aria-label={label} title={label}>
        <svg viewBox="0 0 20 20" width="13" height="13" aria-hidden="true">
          <path
            d="M4 4h12a1.5 1.5 0 0 1 1.5 1.5v7A1.5 1.5 0 0 1 16 14h-6l-4 3v-3H4a1.5 1.5 0 0 1-1.5-1.5v-7A1.5 1.5 0 0 1 4 4Z"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinejoin="round"
          />
        </svg>
      </button>{" "}
    </span>
  );
}
