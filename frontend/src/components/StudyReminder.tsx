import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { updateMe } from "../auth/api";
import { subscribeToPush } from "../lib/pushNotifications";

type Channel = "push" | "telegram";

/** Settings: the daily study reminder — when, and where it arrives. */
export default function StudyReminder() {
  const { t } = useTranslation();
  const { user, refreshUser } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const channel: Channel = user?.study_reminder_channel ?? "push";
  const connected = !!user?.telegram_connected;

  async function save(change: Parameters<typeof updateMe>[0], needsPush: boolean) {
    setError(null);
    if (needsPush) {
      try {
        await subscribeToPush();
      } catch (err) {
        const denied = err instanceof Error && err.message === "permission-denied";
        setError(denied ? "studyReminder.permissionDenied" : "studyReminder.unsupported");
        return;
      }
    }
    try {
      await updateMe(change);
      refreshUser().catch(() => {});
    } catch {
      setError("studyReminder.saveFailed");
    }
  }

  function pickTime(value: string) {
    // "" (cleared) or "HH:MM"
    if (!value) return save({ study_reminder_time: null }, false);
    const study_reminder_timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    return save({ study_reminder_time: `${value}:00`, study_reminder_timezone }, channel === "push");
  }

  function pickChannel(next: Channel) {
    if (next === channel) return;
    return save({ study_reminder_channel: next }, next === "push" && !!user?.study_reminder_time);
  }

  return (
    <section className="settings__section" id="reminder">
      <h2>{t("studyReminder.label")}</h2>
      <p className="settings__lede">{t("studyReminder.hint")}</p>
      <div className="reminder">
        <input
          type="time"
          className="input"
          aria-label={t("studyReminder.label")}
          value={user?.study_reminder_time?.slice(0, 5) ?? ""}
          onChange={(e) => void pickTime(e.target.value)}
        />
        <div className="reminder__channels">
          {(["push", "telegram"] as const).map((c) => (
            <button
              key={c}
              type="button"
              className={`langchip${c === channel ? " langchip--on" : ""}`}
              aria-pressed={c === channel}
              disabled={c === "telegram" && !connected}
              onClick={() => void pickChannel(c)}
            >
              {t(c === "push" ? "studyReminder.channelPush" : "studyReminder.channelTelegram")}
            </button>
          ))}
        </div>
      </div>
      {!connected && <p className="field__hint">{t("telegram.connectFirst")}</p>}
      {error && <p className="limits__msg limits__msg--error" role="alert">{t(error)}</p>}
    </section>
  );
}
