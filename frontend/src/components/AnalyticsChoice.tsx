import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { cdpConfigured } from "../lib/cdp-pixel";
import { useAnalyticsConsent } from "../lib/consent";
import type { PolicyLang } from "../lib/privacyPolicy";

/** The switch for changing the usage-analytics answer (Settings and /privacy).
 * `lang` overrides the interface language, for the policy's own language link. */
export default function AnalyticsChoice({ lang }: { lang?: PolicyLang }) {
  const { t: tUi, i18n } = useTranslation();
  const t = lang ? i18n.getFixedT(lang) : tUi;
  const { answerAnalytics } = useAuth();
  const consent = useAnalyticsConsent();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  if (!cdpConfigured) return null;

  async function change(granted: boolean) {
    setBusy(true);
    setFailed(false);
    try {
      await answerAnalytics(granted);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="consentswitch">
      <label className="consentswitch__label">
        <input
          type="checkbox"
          checked={consent === true}
          disabled={busy}
          onChange={(e) => void change(e.target.checked)}
        />
        <span>{t("consent.switch")}</span>
      </label>
      <p className="field__hint">{t("consent.switchHint")}</p>
      {failed && (
        <p className="limits__msg limits__msg--error" role="alert">
          {t("settings.saveFailed")}
        </p>
      )}
    </div>
  );
}
