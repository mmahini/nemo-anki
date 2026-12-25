import { Link, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { cdpConfigured } from "../lib/cdp-pixel";
import { useAnalyticsConsent } from "../lib/consent";

/** Full-screen study and quiz pages keep their buttons at the bottom edge, where
 * the banner sits, and /privacy has the switch itself. The banner waits: no
 * answer means nothing is collected anyway. */
const NO_BANNER = /^\/(privacy|welcome|app\/(study|custom-review|placement-test\/run))(\/|$)/;

/** Asks once whether usage analytics may run. The two answers look the same on
 * purpose — neither may be pushed (GDPR). Changed later in Settings or /privacy. */
export default function ConsentBanner() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const { user, isLoading, answerAnalytics } = useAuth();
  const consent = useAnalyticsConsent();

  if (!cdpConfigured || isLoading || consent !== null) return null;
  if (user && user.analytics_consent != null) return null; // about to be applied here
  if (NO_BANNER.test(pathname)) return null;

  return (
    <section className="consent" aria-label={t("consent.title")}>
      <strong className="consent__title">{t("consent.title")}</strong>
      <p className="consent__text">
        {t("consent.text")} <Link to="/privacy">{t("consent.more")}</Link>
      </p>
      <div className="consent__actions">
        <button className="btn btn--ghost" onClick={() => void answerAnalytics(false)}>
          {t("consent.no")}
        </button>
        <button className="btn btn--ghost" onClick={() => void answerAnalytics(true)}>
          {t("consent.yes")}
        </button>
      </div>
    </section>
  );
}
