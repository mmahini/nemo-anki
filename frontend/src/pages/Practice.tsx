import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { fetchDecks, writingBooks, type Deck, type WritingBook } from "../auth/api";
import ContinueDecks from "../components/ContinueDecks";
import { LANGS } from "./practice/languages";
import ReadPanel from "./practice/ReadPanel";
import SpeakPanel from "./practice/SpeakPanel";
import WritePanel from "./practice/WritePanel";
import { BOOKS_ENABLED } from "../lib/features";
import { languageName } from "../lib/languages";

const TABS = ["write", "speak", "read"] as const;
type Tab = (typeof TABS)[number];
const TAB_ICON: Record<Tab, string> = { write: "✎", speak: "🎙", read: "📖" };

/* Menu-only entries: they open their own pages, not a tab here. Podcasts lead
   the list, right under the decks. */
const MENU_FIRST = [{ key: "podcasts", icon: "🎧", to: "/app/podcasts" }] as const;
const MENU_EXTRAS = [
  { key: "custom", icon: "🎯", to: "/app/custom-reviews" },
  { key: "quiz", icon: "🎓", to: "/app/placement-test" },
] as const;

const LANG_KEY = "nemo-anki.practice.lang";

function storedLang(): string {
  try {
    const saved = localStorage.getItem(LANG_KEY);
    if (saved && LANGS.some((l) => l.code === saved)) return saved;
  } catch {
    /* private mode / storage disabled */
  }
  return LANGS[0].code;
}

/**
 * Writing, speaking and reading aloud, in one place.
 *
 * They were three separate destinations, but they're the same activity —
 * producing the language rather than reviewing it — and they all need the same
 * two things: a target language and (optionally) a book to draw material from.
 * Merging them means you pick those once, and the nav loses an item.
 *
 * The tab lives in the URL (`/app/practice/speak`) so back/forward work and a
 * link points at the tab you meant. With no tab (`/app/practice`) you get the
 * menu instead — see PracticeMenu.
 */
export default function Practice() {
  const { tab: tabParam } = useParams<{ tab: string }>();
  return tabParam === undefined ? <PracticeMenu /> : <PracticeTabs tabParam={tabParam} />;
}

/**
 * The Practice landing page. Reviewing decks is the core of the app, so the
 * user's bookmarked decks — the same list Home shows — come first, each one
 * tap from its study session. Podcasts, then Write / Speak / Read aloud, sit
 * underneath as smaller doorways.
 */
function PracticeMenu() {
  const { t } = useTranslation();
  const [decks, setDecks] = useState<Deck[] | null>(null);

  useEffect(() => {
    // Best-effort: without the decks the page is still a working menu.
    fetchDecks()
      .then(setDecks)
      .catch(() => setDecks([]));
  }, []);

  return (
    <div className="practice practicemenu">
      <h1>{t("practice.title")}</h1>

      {decks === null ? (
        <div className="panel">{t("common.loading")}</div>
      ) : (
        decks.length > 0 && <ContinueDecks decks={decks} />
      )}

      <section className="practicemenu__more">
        <h2 className="practicemenu__title">{t("practice.moreTitle")}</h2>
        <div className="practicemenu__modes">
          {[
            ...MENU_FIRST,
            ...TABS.map((key) => ({ key, icon: TAB_ICON[key], to: `/app/practice/${key}` })),
            ...MENU_EXTRAS,
          ].map(({ key, icon, to }) => (
            <Link key={key} className="practicemode" to={to}>
              <span className="practicemode__icon" aria-hidden>{icon}</span>
              <span className="practicemode__text">
                <span className="practicemode__name">{t(`practice.tab_${key}`)}</span>
                <span className="practicemode__sub">{t(`practice.sub_${key}`)}</span>
              </span>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}

function PracticeTabs({ tabParam }: { tabParam: string }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const tab: Tab = TABS.includes(tabParam as Tab) ? (tabParam as Tab) : "write";

  const [language, setLanguage] = useState(storedLang);
  const [books, setBooks] = useState<WritingBook[]>([]);
  const [booksLoading, setBooksLoading] = useState(BOOKS_ENABLED);
  const tablist = useRef<HTMLDivElement>(null);

  // Fetched once here rather than per tab — Write and Read both want the list.
  useEffect(() => {
    if (!BOOKS_ENABLED) return;
    writingBooks()
      .then(setBooks)
      .catch(() => {})
      .finally(() => setBooksLoading(false));
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(LANG_KEY, language);
    } catch {
      /* ignore */
    }
  }, [language]);

  // Normalise a bad tab segment so the URL always names the visible tab.
  useEffect(() => {
    if (tabParam !== tab) navigate(`/app/practice/${tab}`, { replace: true });
  }, [tabParam, tab, navigate]);

  /** Arrow keys move between tabs, as a tablist is expected to. */
  function onTabKey(e: React.KeyboardEvent) {
    const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!delta) return;
    e.preventDefault();
    const next = TABS[(TABS.indexOf(tab) + delta + TABS.length) % TABS.length];
    navigate(`/app/practice/${next}`);
    // Move focus with the selection, so the next arrow press continues from here.
    tablist.current?.querySelector<HTMLButtonElement>(`[data-tab="${next}"]`)?.focus();
  }

  return (
    <div className="practice">
      <div className="practice__head">
        <div>
          <Link className="practice__back" to="/app/practice">
            {t("practice.backBtn")}
          </Link>
          <h1>{t(`practice.tab_${tab}`)}</h1>
          <p className="practice__sub">{t(`practice.sub_${tab}`)}</p>
        </div>
        <label className="inlinefield practice__lang">
          <span>{t("practice.languageLabel")}</span>
          <select
            className="input input--sm"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
          >
            {LANGS.map((l) => (
              <option key={l.code} value={l.code}>{languageName(l.code, i18n.language)}</option>
            ))}
          </select>
        </label>
      </div>

      <div
        className="segmented practice__tabs"
        role="tablist"
        aria-label={t("practice.title")}
        ref={tablist}
        onKeyDown={onTabKey}
      >
        {TABS.map((key) => (
          <button
            key={key}
            data-tab={key}
            role="tab"
            id={`practice-tab-${key}`}
            aria-selected={tab === key}
            aria-controls="practice-panel"
            tabIndex={tab === key ? 0 : -1}
            className={`segmented__btn ${tab === key ? "segmented__btn--on" : ""}`}
            onClick={() => navigate(`/app/practice/${key}`)}
          >
            <span className="segmented__icon" aria-hidden>{TAB_ICON[key]}</span>
            {t(`practice.tab_${key}`)}
          </button>
        ))}
      </div>

      <div id="practice-panel" role="tabpanel" aria-labelledby={`practice-tab-${tab}`}>
        {/* Keyed by language so a tab switch keeps its state, but changing the
            target language starts that tab clean. */}
        {tab === "write" && (
          <WritePanel key={language} language={language} books={books} booksLoading={booksLoading} />
        )}
        {tab === "speak" && <SpeakPanel language={language} />}
        {tab === "read" && <ReadPanel language={language} books={books} />}
      </div>
    </div>
  );
}
