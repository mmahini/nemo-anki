import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { updateMe } from "../auth/api";
import { applyLanguage, UI_LANGUAGES, uiLanguage, type UiLanguage } from "../i18n";
import { disableSupportPush, enableSupportPush, isSubscribedToPush, pushSupported } from "../push";
import { aiLimitReached, useSubscription } from "../subscription/SubscriptionContext";
import { BOOKS_ENABLED } from "../lib/features";

/** Top-right account menu: AI limit, language and sign-out. Opens as a
 * dropdown on desktop and a bottom sheet on mobile (styled in styles.css). */
export default function UserMenu() {
  const { user, signOut, refreshUser } = useAuth();
  const { sub } = useSubscription();
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  // The open menu is a history entry of its own, so the phone's back button or
  // gesture closes it instead of leaving the page. Links in the menu replace
  // that entry, so going back from their page doesn't reopen it.
  const open = !!(location.state as { userMenu?: boolean } | null)?.userMenu;
  const closing = useRef(false);

  function openMenu() {
    navigate(location, { state: { ...(location.state as object | null), userMenu: true } });
  }

  function closeMenu() {
    // Going back takes a moment; a second tap must not go back twice.
    if (closing.current) return;
    closing.current = true;
    navigate(-1);
  }
  const [languagesOpen, setLanguagesOpen] = useState(false);
  const [savingLanguage, setSavingLanguage] = useState(false);
  const [languageError, setLanguageError] = useState(false);
  const [pushOn, setPushOn] = useState(false);
  const [pushBusy, setPushBusy] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) {
      setLanguagesOpen(false);
      setLanguageError(false);
      return;
    }
    closing.current = false;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") closeMenu();
    }
    document.addEventListener("keydown", onKey);
    // The page behind must not scroll in place of the menu.
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (!user?.is_staff || !pushSupported()) return;
    isSubscribedToPush().then(setPushOn).catch(() => {});
  }, [user?.is_staff]);

  async function toggleSupportPush() {
    if (pushBusy) return;
    setPushBusy(true);
    try {
      if (pushOn) {
        await disableSupportPush();
        setPushOn(false);
      } else {
        await enableSupportPush();
        setPushOn(true);
      }
    } catch (e) {
      window.alert(e instanceof Error ? e.message : t("common.error"));
    } finally {
      setPushBusy(false);
    }
  }

  async function pickLanguage(next: UiLanguage) {
    if (savingLanguage) return;
    const before = i18n.language;
    if (next === before) {
      setLanguagesOpen(false);
      return;
    }
    setSavingLanguage(true);
    setLanguageError(false);
    try {
      await applyLanguage(next);
      await updateMe({ ui_language: next });
      setLanguagesOpen(false);
      await refreshUser().catch(() => {});
    } catch {
      await applyLanguage(before).catch(() => {});
      setLanguageError(true);
    } finally {
      setSavingLanguage(false);
    }
  }

  // Prefer the name they gave during onboarding; fall back to the email.
  const initial = (user?.display_name?.trim()?.[0] || user?.email?.[0] || "?").toUpperCase();

  return (
    <div className="usermenu" ref={ref}>
      <button
        className="usermenu__btn"
        onClick={open ? closeMenu : openMenu}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={user?.email}
      >
        <span className="usermenu__avatar">{initial}</span>
      </button>

      {open && (
        <>
          <div className="usermenu__backdrop" onClick={closeMenu} />
          <div className="usermenu__panel" role="menu">
            <div className="usermenu__head">
              <span className="usermenu__avatar usermenu__avatar--lg">{initial}</span>
              <span className="usermenu__email">{user?.email}</span>
              <button type="button" className="modal__close" onClick={closeMenu} aria-label={t("common.close")}>
                ✕
              </button>
            </div>

            <Link
              to="/app/ai-limit"
              className="usermenu__item usermenu__item--stacked"
              role="menuitem"
              replace
            >
              <span className="usermenu__itemlabel">{t("nav.aiLimit")}</span>
              {sub && (
                <span className={`usermenu__badge${aiLimitReached(sub) ? " usermenu__badge--over" : ""}`}>
                  {sub.ai_limit == null
                    ? t("aiLimit.unlimited", { used: sub.ai_used })
                    : t("aiLimit.today", { used: sub.ai_used, limit: sub.ai_limit })}
                </span>
              )}
            </Link>

            <Link
              to="/app/stats"
              className="usermenu__item"
              role="menuitem"
              replace
            >
              {t("nav.stats")}
            </Link>

            {BOOKS_ENABLED && (
              <Link
                to="/app/books"
                className="usermenu__item"
                role="menuitem"
                replace
              >
                {t("nav.books")}
              </Link>
            )}

            <Link
              to="/app/settings"
              className="usermenu__item"
              role="menuitem"
              replace
            >
              {t("nav.settings")}
            </Link>

            <Link
              to="/welcome"
              className="usermenu__item"
              role="menuitem"
              replace
            >
              {t("nav.howItWorks")}
            </Link>

            <Link
              to="/app/classroom"
              className="usermenu__item"
              role="menuitem"
              replace
            >
              {t("nav.classroom")}
            </Link>

            <Link
              to="/app/support"
              className="usermenu__item"
              role="menuitem"
              replace
            >
              {t("nav.support")}
            </Link>

            {user?.can_view_user_activity && (
              <Link to="/app/users" className="usermenu__item" role="menuitem" replace>
                {t("nav.userActivity")}
              </Link>
            )}

            {user?.is_staff && pushSupported() && (
              <button
                className="usermenu__item"
                role="menuitem"
                onClick={toggleSupportPush}
                disabled={pushBusy}
              >
                <span>{t("nav.supportAlerts")}</span>
                <span className="usermenu__value">
                  {pushOn ? t("nav.supportAlertsOn") : t("nav.supportAlertsOff")}
                </span>
              </button>
            )}

            <button
              className="usermenu__item"
              role="menuitem"
              aria-expanded={languagesOpen}
              onClick={() => setLanguagesOpen((v) => !v)}
            >
              <span>{t("nav.language")}</span>
              <span className="usermenu__value">
                <bdi>{uiLanguage(i18n.language).name}</bdi>
                <span className={`usermenu__chev${languagesOpen ? " usermenu__chev--open" : ""}`} aria-hidden>▾</span>
              </span>
            </button>
            {languagesOpen && (
              <div className="usermenu__langs" role="group" aria-label={t("nav.language")}>
                {UI_LANGUAGES.map((l) => {
                  const on = l.code === i18n.language;
                  return (
                    <button
                      key={l.code}
                      type="button"
                      className={`usermenu__lang${on ? " usermenu__lang--on" : ""}`}
                      role="menuitemradio"
                      aria-checked={on}
                      disabled={savingLanguage}
                      onClick={() => pickLanguage(l.code)}
                    >
                      <span lang={l.code} dir={l.dir}>{l.name}</span>
                      {on && <span aria-hidden>✓</span>}
                    </button>
                  );
                })}
                {languageError && (
                  <p className="usermenu__langerror" role="alert">{t("settings.saveFailed")}</p>
                )}
              </div>
            )}

            <button
              className="usermenu__item usermenu__item--danger"
              role="menuitem"
              onClick={() => {
                signOut();
                navigate("/", { replace: true });
              }}
            >
              {t("nav.signOut")}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
