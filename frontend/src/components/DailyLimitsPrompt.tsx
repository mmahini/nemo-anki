import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { fetchLanguageLimits, updateMe } from "../auth/api";
import { limitsByLanguage, saveLanguageLimits, type LimitsByLanguage } from "../lib/dailyLimits";
import LanguageLimitsPicker from "./LanguageLimitsPicker";
import Modal from "./Modal";

/** Asks people who were here before onboarding did how much they want to study a
 * day, in each of their languages. Once: closing it counts as an answer too, and
 * keeps what they have. */
export default function DailyLimitsPrompt({ onSaved }: { onSaved: () => void }) {
  const { t } = useTranslation();
  const { user, refreshUser } = useAuth();
  const { pathname } = useLocation();
  const [languages, setLanguages] = useState<string[]>([]);
  const [value, setValue] = useState<LimitsByLanguage>({});
  const [done, setDone] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(false);

  // `=== false`: a backend that doesn't know the field yet leaves it out.
  const ask = !!user?.onboarded && user.daily_limits_asked === false && !done;

  useEffect(() => {
    if (!ask) return;
    // If this fails, they are asked the next time the app opens.
    fetchLanguageLimits()
      .then((rows) => {
        setValue(limitsByLanguage(rows));
        setLanguages(rows.map((r) => r.language));
      })
      .catch(() => {});
  }, [ask]);

  // No language yet: nothing to ask about. Settings has the limits on the page.
  if (!ask || languages.length === 0 || /^\/app\/settings\/?$/.test(pathname)) return null;

  function dismiss() {
    setDone(true);
    updateMe({ daily_limits_asked: true }).then(refreshUser).catch(() => {});
  }

  async function save() {
    setSaving(true);
    setError(false);
    try {
      await saveLanguageLimits(languages, value);
      setDone(true);
      refreshUser().catch(() => {});
      onSaved();
    } catch {
      setError(true);
      setSaving(false);
    }
  }

  return (
    <Modal
      title={t("dailyLimits.title")}
      onClose={dismiss}
      footer={
        <>
          <button className="btn btn--ghost" onClick={dismiss} disabled={saving}>
            {t("dailyLimits.notNow")}
          </button>
          <button className="btn btn--primary" onClick={save} disabled={saving}>
            {t(saving ? "settings.saving" : "common.save")}
          </button>
        </>
      }
    >
      <p className="dailypick__lede">{t("dailyLimits.lede")}</p>
      <LanguageLimitsPicker
        languages={languages}
        value={value}
        onChange={(language, limits) => setValue((v) => ({ ...v, [language]: limits }))}
      />
      {error && <p className="auth__error" role="alert">{t("settings.saveFailed")}</p>}
    </Modal>
  );
}
