import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { fetchDailyLimits, updateDailyLimits, updateMe, type DailyLimits } from "../auth/api";
import DailyLimitsPicker from "./DailyLimitsPicker";
import Modal from "./Modal";

/** Asks people who were here before onboarding did how much they want to study a
 * day. Once: closing it counts as an answer too, and keeps what they have. */
export default function DailyLimitsPrompt({ onSaved }: { onSaved: () => void }) {
  const { t } = useTranslation();
  const { user, refreshUser } = useAuth();
  const { pathname } = useLocation();
  const [value, setValue] = useState<DailyLimits | null>(null);
  const [done, setDone] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(false);

  // `=== false`: a backend that doesn't know the field yet leaves it out.
  const ask = !!user?.onboarded && user.daily_limits_asked === false && !done;

  useEffect(() => {
    // If this fails, they are asked the next time the app opens.
    if (ask) fetchDailyLimits().then(setValue).catch(() => {});
  }, [ask]);

  // Settings has the same question on the page.
  if (!ask || !value || /^\/app\/settings\/?$/.test(pathname)) return null;

  function dismiss() {
    setDone(true);
    updateMe({ daily_limits_asked: true }).then(refreshUser).catch(() => {});
  }

  async function save() {
    if (!value) return;
    setSaving(true);
    setError(false);
    try {
      await updateDailyLimits(value);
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
      <DailyLimitsPicker value={value} onChange={setValue} />
      {error && <p className="auth__error" role="alert">{t("settings.saveFailed")}</p>}
    </Modal>
  );
}
