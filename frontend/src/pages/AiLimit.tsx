import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { sendSupportMessage } from "../auth/api";
import { useSubscription } from "../subscription/SubscriptionContext";
import PageHead from "../components/PageHead";

const USES = ["cards", "writing", "speaking", "placement", "reels"] as const;

/** How much AI the user has left today, what counts, and a request for more.
 * The request is an ordinary support message, so the reply arrives in the same
 * conversation, which is where the user lands after sending it. */
export default function AiLimit() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { sub } = useSubscription();
  const [note, setNote] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!sub) {
    return (
      <div className="ailimit">
        <PageHead title={t("aiLimit.title")} />
        <p>{t("common.loading")}</p>
      </div>
    );
  }
  const { ai_used: used, ai_limit: limit } = sub;

  async function send() {
    setSending(true);
    setError(null);
    try {
      await sendSupportMessage(
        [t("aiLimit.message", { used, limit }), note.trim()].filter(Boolean).join("\n\n"),
      );
      navigate("/app/support");
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.error"));
      setSending(false);
    }
  }

  return (
    <div className="ailimit">
      <PageHead title={t("aiLimit.title")} />
      <p className="ailimit__intro">{t("aiLimit.intro")}</p>

      <div className="panel">
        <strong>
          {limit == null ? t("aiLimit.unlimited", { used }) : t("aiLimit.today", { used, limit })}
        </strong>
        {limit != null && (
          <>
            <progress className="ailimit__bar" max={limit} value={Math.min(used, limit)} aria-label={t("aiLimit.title")} />
            <p className="ailimit__note">
              {t("aiLimit.resets")}
              {/* The first week and invite gifts come with a higher limit that ends. */}
              {sub.state !== "expired" && ` ${t("aiLimit.higherFor", { days: sub.days_left })}`}
            </p>
          </>
        )}
      </div>

      <h2>{t("aiLimit.usesTitle")}</h2>
      <ul className="ailimit__uses">
        {USES.map((k) => (
          <li key={k}>{t(`aiLimit.uses.${k}`)}</li>
        ))}
      </ul>
      <p className="ailimit__note">{t("aiLimit.freeRest")}</p>

      {limit != null && (
        <form
          className="panel ailimit__ask"
          onSubmit={(e) => {
            e.preventDefault();
            send();
          }}
        >
          <h2>{t("aiLimit.askTitle")}</h2>
          <label htmlFor="ailimit-note">{t("aiLimit.askLabel")}</label>
          <textarea
            id="ailimit-note"
            className="import__textarea"
            rows={3}
            maxLength={1000}
            dir="auto"
            placeholder={t("aiLimit.askPlaceholder")}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          {error && <p className="auth__error">{error}</p>}
          <button type="submit" className="btn btn--primary btn--lg" disabled={sending}>
            {sending ? t("aiLimit.sending") : t("aiLimit.send")}
          </button>
          <p className="ailimit__note">
            {t("aiLimit.askHint")} <Link to="/app/support">{t("aiLimit.openSupport")}</Link>
          </p>
        </form>
      )}
    </div>
  );
}
