import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import { telegramConnect, telegramDisconnect, telegramStatus } from "../auth/api";

const POLL_INTERVAL_MS = 2000;
const POLL_MAX_ATTEMPTS = 60; // ~2 minutes

function IconTelegram() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path
        fill="currentColor"
        d="M20.7 4.1 3.3 10.8c-1 .4-1 1.7.1 2l4.3 1.4 1.7 5.1c.3.8 1.3 1 1.9.4l2.4-2.3 4.4 3.2c.7.5 1.7.1 1.9-.8l2.9-13.9c.2-1.2-.9-2.2-2.2-1.8ZM9.4 13.7l8.3-6.2-6.7 7.3-.3 2.7-1.3-3.8Z"
      />
    </svg>
  );
}

/** Settings: linking the Telegram bot. Pressing Start in the bot is what links
 * the account, so after opening Telegram we wait for that to come through. */
export default function TelegramConnect() {
  const { t } = useTranslation();
  const { user, refreshUser } = useAuth();
  const [busy, setBusy] = useState(false);
  // The link to the bot, while we wait for Start.
  const [link, setLink] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const connected = !!user?.telegram_connected;

  // refreshUser is a new function on every render; the wait must not restart.
  const refresh = useRef(refreshUser);
  refresh.current = refreshUser;

  useEffect(() => {
    if (!link) return;
    let attempts = 0;
    const timer = setInterval(async () => {
      attempts += 1;
      const done = await telegramStatus().then((s) => s.connected, () => false); // a failed try is just retried
      if (done) {
        clearInterval(timer);
        await refresh.current().catch(() => {});
        setLink(null);
      } else if (attempts >= POLL_MAX_ATTEMPTS) {
        clearInterval(timer);
        setLink(null);
        setError("telegram.timeout");
      }
    }, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [link]);

  async function connect() {
    setError(null);
    setBusy(true);
    try {
      const { deep_link } = await telegramConnect();
      setLink(deep_link);
      // Phones often block this, as it comes after a request: the link that is
      // shown while waiting does the same.
      window.open(deep_link, "_blank");
    } catch {
      setError("studyReminder.telegramUnavailable");
    } finally {
      setBusy(false);
    }
  }

  async function disconnect() {
    if (!window.confirm(t("studyReminder.confirmDisconnectTelegram"))) return;
    setError(null);
    setBusy(true);
    try {
      // Only unlinks the chat: a reminder set to Telegram stays set to it, and
      // the reminder section says that it needs connecting again.
      await telegramDisconnect();
      await refreshUser();
    } catch {
      setError("telegram.disconnectFailed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="settings__section tgcard" id="telegram">
      <div className="tgcard__head">
        <span className="tgcard__icon"><IconTelegram /></span>
        <div className="tgcard__titles">
          <h2>{t("studyReminder.channelTelegram")}</h2>
          <p>{t("telegram.lede")}</p>
        </div>
        {connected && <span className="tgcard__status">✓ {t("telegram.connected")}</span>}
      </div>

      <ul className="tgcard__features">
        <li><span aria-hidden>📝</span> {t("telegram.featCards")}</li>
        <li><span aria-hidden>🎤</span> {t("telegram.featVoice")}</li>
        <li><span aria-hidden>⏰</span> {t("telegram.featReminder")}</li>
      </ul>

      {connected ? (
        <button type="button" className="btn btn--ghost btn--sm tgcard__disconnect" onClick={disconnect} disabled={busy}>
          {t(busy ? "studyReminder.disconnectingTelegram" : "telegram.disconnect")}
        </button>
      ) : link ? (
        <div className="tgcard__wait" role="status">
          <p><span className="tgcard__pulse" aria-hidden /> {t("studyReminder.waitingForTelegram")}</p>
          <div className="tgcard__actions">
            <a className="btn tgcard__btn" href={link} target="_blank" rel="noreferrer">{t("telegram.open")}</a>
            <button type="button" className="btn btn--ghost" onClick={() => setLink(null)}>{t("common.cancel")}</button>
          </div>
        </div>
      ) : (
        <button type="button" className="btn tgcard__btn" onClick={connect} disabled={busy}>
          {t("studyReminder.connectTelegram")}
        </button>
      )}
      {error && <p className="limits__msg limits__msg--error" role="alert">{t(error)}</p>}
    </section>
  );
}
