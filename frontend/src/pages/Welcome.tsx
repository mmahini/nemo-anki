import { useEffect, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { fetchLanguageLimits, updateMe } from "../auth/api";
import { applyLanguage, UI_LANGUAGES, uiLanguage, type UiLanguage } from "../i18n";
import LanguageLimitsPicker from "../components/LanguageLimitsPicker";
import LanguagePicker from "../components/LanguagePicker";
import { limitsByLanguage, saveLanguageLimits, type LimitsByLanguage } from "../lib/dailyLimits";
import { pendingSharePath } from "../lib/shareLink";
import { hasReferralGift } from "../lib/referral";
import { BOOKS_ENABLED } from "../lib/features";

/** Nemo — the guide. Rendered in a circle, which is also what keeps the source
 * image's corner watermark out of frame. */
function Nemo({ size = 108 }: { size?: number }) {
  return (
    <img
      className="nemo"
      src="/nemo-character.webp"
      width={size}
      height={size}
      alt=""
      /* Decorative: every step's meaning is carried by its text. */
      aria-hidden
    />
  );
}

/** One thing the app does, listed on the tour step. */
function Feature({ icon, title, body }: { icon: string; title: string; body: string }) {
  return (
    <li className="wfeature">
      <span className="wfeature__icon" aria-hidden>{icon}</span>
      <div>
        <strong className="wfeature__title">{title}</strong>
        <span className="wfeature__body">{body}</span>
      </div>
    </li>
  );
}

/**
 * First-run walkthrough. The order matters: language comes first, so every
 * following step is already in the language the user picked, then the name, then
 * the concepts they need before the deck list makes any sense (a deck, a card,
 * what grading does) and finally what else is here.
 *
 * Reachable at /welcome forever, so the account menu can replay it.
 */
export default function Welcome() {
  const { t, i18n } = useTranslation();
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();

  const [step, setStep] = useState(0);
  // They arrived through a friend's invite link and got the Basic month —
  // announced here, at the very start, so the reward feels like a welcome.
  const [referralGift] = useState(hasReferralGift);
  const [name, setName] = useState(user?.display_name ?? "");
  const [lang, setLang] = useState<UiLanguage>(uiLanguage(user?.ui_language).code);
  // Which languages they want to learn, and which they already read. The second
  // starts with English, and pickLanguage adds the interface language: someone
  // reading the app in Persian almost certainly understands Persian. Both are
  // shown for confirmation.
  const [learning, setLearning] = useState<string[]>(user?.learning_languages ?? []);
  const [known, setKnown] = useState<string[]>(
    user?.known_languages?.length ? user.known_languages : ["en"],
  );
  // How much to study a day in each language they're learning. What they have
  // now, when they replay this; our suggestion until then. `limitsPicked`: they
  // chose something here.
  const [limits, setLimits] = useState<LimitsByLanguage>({});
  const [limitsPicked, setLimitsPicked] = useState(false);
  useEffect(() => {
    if (user?.daily_limits_asked) {
      fetchLanguageLimits().then((rows) => setLimits(limitsByLanguage(rows))).catch(() => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /** Apply the language immediately so the very next step is already in it; the
   * server write can lag behind without the UI waiting on it. */
  function pickLanguage(code: UiLanguage) {
    setLang(code);
    applyLanguage(code).catch(() => {});
    updateMe({ ui_language: code }).catch(() => {});
    // They've just told us they read this language; pre-tick it rather than
    // making them say it twice.
    setKnown((prev) => (prev.includes(code) ? prev : [...prev, code]));
    setStep(1);
  }

  async function finish() {
    setSaving(true);
    setError(null);
    try {
      if (limitsPicked || !user?.daily_limits_asked) {
        // Never worth being stuck here for: if it fails, the app asks again.
        await saveLanguageLimits(learning, limits).catch(() => {});
      }
      await updateMe({
        display_name: name.trim(),
        ui_language: lang,
        learning_languages: learning,
        known_languages: known,
        onboarded: true,
      });
      await refreshUser();
      navigate(pendingSharePath() ?? "/app", { replace: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.error"));
      setSaving(false);
    }
  }

  const firstName = name.trim().split(/\s+/)[0];

  // Step 0 is in the browser's language when we have it, else in English. Each
  // choice is in its own language, so anyone can find theirs.
  const steps: ReactNode[] = [
    <div className="wstep wstep--lang" key="lang">
      <Nemo size={132} />
      <h1 className="wstep__title">{t("welcome.hello")}</h1>
      <p className="wstep__lede">{t("welcome.appLanguage")}</p>
      <div className="wlangs">
        {UI_LANGUAGES.map((l) => (
          <button
            key={l.code}
            className={`wlang${l.code === i18n.language ? " wlang--on" : ""}`}
            aria-pressed={l.code === i18n.language}
            onClick={() => pickLanguage(l.code)}
            dir={l.dir}
            lang={l.code}
          >
            <span className="wlang__name">{l.name}</span>
          </button>
        ))}
      </div>
    </div>,

    <div className="wstep" key="name">
      <Nemo />
      <h1 className="wstep__title">{t("welcome.nameTitle")}</h1>
      <p className="wstep__lede">{t("welcome.nameLede")}</p>
      <input
        className="input wname"
        autoFocus
        maxLength={40}
        value={name}
        placeholder={t("welcome.namePlaceholder")}
        onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && name.trim() && setStep(2)}
      />
    </div>,

    <div className="wstep wstep--langs" key="langs">
      <Nemo />
      <h1 className="wstep__title">
        {firstName
          ? t("welcome.langsTitleNamed", { name: firstName })
          : t("welcome.langsTitle")}
      </h1>
      <p className="wstep__lede">{t("welcome.langsLede")}</p>
      <LanguagePicker
        learning={learning}
        known={known}
        onChange={(next) => {
          setLearning(next.learning);
          setKnown(next.known);
        }}
      />
      <p className="wstep__note">{t("welcome.langsNote")}</p>
    </div>,

    <div className="wstep" key="decks">
      <Nemo />
      <h1 className="wstep__title">
        {firstName ? t("welcome.decksTitleNamed", { name: firstName }) : t("welcome.decksTitle")}
      </h1>
      <p className="wstep__lede">{t("welcome.decksLede")}</p>
      <div className="wdemo">
        <div className="wdemo__deck">
          <span className="wdemo__deckname">🇩🇪 {t("common.german")}</span>
          <span className="wdemo__deckmeta">{t("welcome.demoDeckMeta")}</span>
        </div>
        <div className="wdemo__card">
          <span className="wdemo__cardface">der Tisch</span>
          <span className="wdemo__carddiv" aria-hidden />
          <span className="wdemo__cardback">{t("welcome.demoCardBack")}</span>
        </div>
      </div>
      <p className="wstep__note">{t("welcome.decksNote")}</p>
    </div>,

    <div className="wstep" key="review">
      <Nemo />
      <h1 className="wstep__title">{t("welcome.reviewTitle")}</h1>
      <p className="wstep__lede">{t("welcome.reviewLede")}</p>
      <div className="wgrades">
        <span className="wgrade wgrade--again">{t("study.again")}</span>
        <span className="wgrade wgrade--hard">{t("study.hard")}</span>
        <span className="wgrade wgrade--good">{t("study.good")}</span>
        <span className="wgrade wgrade--easy">{t("study.easy")}</span>
      </div>
      <p className="wstep__note">{t("welcome.reviewNote")}</p>
    </div>,

    // Limits belong to a language, so without one there is nothing to ask.
    ...(learning.length > 0
      ? [
          <div className="wstep" key="limits">
            <Nemo />
            <h1 className="wstep__title">{t("dailyLimits.title")}</h1>
            <p className="wstep__lede">{t("dailyLimits.lede")}</p>
            <LanguageLimitsPicker
              languages={learning}
              value={limits}
              onChange={(language, next) => {
                setLimits((all) => ({ ...all, [language]: next }));
                setLimitsPicked(true);
              }}
            />
          </div>,
        ]
      : []),

    <div className="wstep" key="reels">
      <Nemo />
      <h1 className="wstep__title">{t("welcome.reelsTitle")}</h1>
      <p className="wstep__lede">{t("welcome.reelsLede")}</p>
      {/* A miniature reel, so the word means something before the tab does. */}
      <div className="wreel" aria-hidden>
        <span className="wreel__play">▶</span>
        <div className="wreel__meta">
          <span className="wreel__source">@easytodeutsch</span>
          <span className="wreel__caption">{t("welcome.reelsDemoCaption")}</span>
        </div>
      </div>
      <p className="wstep__note">{t("welcome.reelsNote")}</p>
    </div>,

    <div className="wstep" key="tour">
      <Nemo />
      <h1 className="wstep__title">{t("welcome.tourTitle")}</h1>
      <p className="wstep__lede">{t("welcome.tourLede")}</p>
      <ul className="wfeatures">
        <Feature icon="↓" title={t("welcome.featImportTitle")} body={t("welcome.featImportBody")} />
        {BOOKS_ENABLED && (
          <Feature icon="📖" title={t("welcome.featBooksTitle")} body={t("welcome.featBooksBody")} />
        )}
        <Feature icon="🎙" title={t("welcome.featPracticeTitle")} body={t("welcome.featPracticeBody")} />
        <Feature icon="📊" title={t("welcome.featStatsTitle")} body={t("welcome.featStatsBody")} />
      </ul>
    </div>,
  ];

  const last = step === steps.length - 1;

  return (
    <main className="welcome">
      <div className="welcome__card">
        {referralGift && (
          <div className="wgift" role="status">
            <span>🎁 {t("welcome.referralGift")}</span>
          </div>
        )}

        {/* The language step has its own buttons, so it shows no chrome. */}
        {step > 0 && (
          <div className="wprogress" role="progressbar" aria-valuenow={step + 1} aria-valuemin={1} aria-valuemax={steps.length}>
            {steps.map((_, i) => (
              <span key={i} className={`wprogress__dot ${i <= step ? "is-done" : ""}`} />
            ))}
          </div>
        )}

        {steps[step]}

        {error && <p className="auth__error">{error}</p>}

        {step > 0 && (
          <div className="welcome__actions">
            <button className="btn btn--ghost" onClick={() => setStep(step - 1)} disabled={saving}>
              {t("welcome.back")}
            </button>
            {last ? (
              <button className="btn btn--primary btn--lg" onClick={finish} disabled={saving}>
                {saving ? t("welcome.saving") : t("welcome.start")}
              </button>
            ) : (
              <button
                className="btn btn--primary btn--lg"
                onClick={() => setStep(step + 1)}
                /* The name is the one thing we actually ask for — don't move on
                   without it, rather than silently storing an empty name. */
                disabled={step === 1 && !name.trim()}
              >
                {t("welcome.next")}
              </button>
            )}
          </div>
        )}
      </div>
    </main>
  );
}
