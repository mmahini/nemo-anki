import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { uiLanguage } from "../i18n";
import { linkOrigin } from "../lib/site";
import { asUiLang, findTopic, publicTopicPath, topicUrl, type UiLang } from "../lib/topics";

/**
 * Reader for one Learn topic. The topic is a static HTML page (see
 * lib/topics.ts) shown in a same-origin iframe that's grown to its content
 * height, so the app page scrolls as one piece — no scroll-inside-scroll on a
 * phone, and the mobile browser bar still collapses as you read.
 *
 * It opens in the interface language; the toggle lets someone switch to the
 * other explanation without changing their whole UI.
 */
export default function Topic() {
  const { language = "", slug = "" } = useParams();
  const { t, i18n } = useTranslation();
  const topic = findTopic(language, slug);
  // Follows the interface language (which can land a moment after mount, when
  // the stored user is applied) until the reader picks one with the toggle.
  const [picked, setPicked] = useState<UiLang | null>(null);
  const ui = picked ?? asUiLang(i18n.language);
  // The frame's height lives in React state, never set on the element by
  // hand: a hand-set height gets wiped the next time React re-renders the
  // iframe's style, which left the frame at its 150px default in production
  // (only the title showed). null = not loaded yet.
  const [height, setHeight] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);
  const frame = useRef<HTMLIFrameElement>(null);
  const observer = useRef<ResizeObserver | null>(null);

  useEffect(() => () => observer.current?.disconnect(), []);

  if (!topic) return <Navigate to="/app/learn" replace />;

  function onLoad() {
    const el = frame.current;
    const doc = el?.contentDocument;
    if (!el || !doc) return;
    // The app has no dark theme yet, so pin the page to light to match it,
    // and drop the page's standalone padding (the shell has gutters).
    doc.documentElement.dataset.theme = "light";
    doc.documentElement.classList.add("embedded");
    const fit = () => setHeight(doc.body.scrollHeight);
    observer.current?.disconnect();
    observer.current = new ResizeObserver(fit);
    observer.current.observe(doc.body);
    fit();
  }

  /** Share the public page, so whoever gets the link can read it without an
   * account: the system share sheet where there is one, else copy the link. */
  async function share() {
    if (!topic) return;
    const url = linkOrigin() + publicTopicPath(topic, ui);
    if (navigator.share) {
      try {
        await navigator.share({ title: topic.title[ui], text: topic.summary[ui], url });
        return;
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
      }
    }
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      window.prompt(t("learn.copyPrompt"), url);
    }
  }

  function switchTo(next: UiLang) {
    if (next === ui) return;
    setHeight(null);
    setPicked(next);
    window.scrollTo({ top: 0 });
  }

  return (
    <div className="topic">
      <div className="topic__bar">
        <Link className="practice__back" to="/app/learn">
          {t("learn.backBtn")}
        </Link>
        <div className="topic__tools">
          <button type="button" className="btn btn--ghost btn--sm topic__share" onClick={share}>
            <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden>
              <path
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M12 3v12M7 8l5-5 5 5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"
              />
            </svg>
            {copied ? t("learn.linkCopied") : t("learn.share")}
          </button>
          <div className="segmented segmented--sm" role="group" aria-label={t("learn.readIn")}>
            {(["fa", "en"] as const).map((l) => (
              <button
                key={l}
                type="button"
                className={`segmented__btn ${ui === l ? "segmented__btn--on" : ""}`}
                aria-pressed={ui === l}
                onClick={() => switchTo(l)}
              >
                {uiLanguage(l).name}
              </button>
            ))}
          </div>
        </div>
      </div>

      {height === null && <div className="panel topic__loading">{t("common.loading")}</div>}
      <iframe
        key={ui}
        ref={frame}
        className="topic__frame"
        src={topicUrl(topic, ui)}
        title={topic.title[ui]}
        onLoad={onLoad}
        style={{ height: height ?? 0 }}
      />
    </div>
  );
}
