import { useState } from "react";
import { useTranslation } from "react-i18next";

import { reportPodcast } from "../auth/api";
import Modal from "./Modal";

/**
 * "Report / request removal": a rights holder (or anyone) tells us about a
 * problem with a source or one episode. Lands in the admins' Telegram group
 * with the episode id and title, and in the admin's Podcast reports list.
 */
export default function PodcastReport({
  source,
  episode,
  label,
}: {
  source: string;
  episode?: { id: number; title: string };
  label?: string;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);

  async function send() {
    setState("sending");
    setError(null);
    try {
      await reportPodcast({ source, episode: episode?.id, message: message.trim() });
      setState("sent");
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
      setState("idle");
    }
  }

  return (
    <>
      <button type="button" className="podreport__link" onClick={() => setOpen(true)}>
        {label ?? t("podcasts.report")}
      </button>
      {open && (
        <Modal
          title={t("podcasts.reportTitle")}
          onClose={() => setOpen(false)}
          labelledBy="podreport-title"
          footer={
            state === "sent" ? (
              <button className="btn btn--primary btn--sm" onClick={() => setOpen(false)}>{t("common.close")}</button>
            ) : (
              <>
                <button className="btn btn--ghost btn--sm" onClick={() => setOpen(false)}>{t("common.cancel")}</button>
                <button className="btn btn--primary btn--sm" onClick={send} disabled={state === "sending"}>
                  {state === "sending" ? t("common.saving") : t("podcasts.reportSend")}
                </button>
              </>
            )
          }
        >
          {state === "sent" ? (
            <p>{t("podcasts.reportThanks")}</p>
          ) : (
            <div className="podreport">
              {episode && <p className="podreport__what" lang="de">{episode.title}</p>}
              <p className="podreport__help">{t("podcasts.reportHelp")}</p>
              <textarea
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                rows={4}
                maxLength={2000}
                placeholder={t("podcasts.reportPlaceholder")}
                dir="auto"
              />
              {error && <p className="pod-error">{error}</p>}
            </div>
          )}
        </Modal>
      )}
    </>
  );
}
