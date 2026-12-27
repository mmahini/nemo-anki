import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  createDeckLink,
  disableDeckLink,
  fetchDeckLink,
  shareDeck,
  unshareDeck,
  type Deck,
  type DeckLink,
} from "../auth/api";
import { deckLinkUrl } from "../lib/deckLink";
import Modal from "./Modal";

/** Copy text, also where the async clipboard isn't allowed (http, webviews). */
async function copyText(text: string, field: HTMLInputElement | null): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    if (!field) return false;
    field.focus();
    field.select();
    try {
      return document.execCommand("copy");
    } catch {
      return false;
    }
  }
}

/**
 * Sharing a deck: a sheet on phones, a dialog on desktop (see Modal).
 *
 * The link is the main thing: whoever opens it gets the deck view-only and
 * follows the owner's changes. Below it, folded away, is the older way of
 * giving one person an independent copy by e-mail.
 */
export default function ShareDeck({
  deck,
  onClose,
  onChanged,
}: {
  deck: Deck;
  onClose: () => void;
  /** The deck's e-mail shares changed. */
  onChanged?: (deck: Deck) => void;
}) {
  const { t } = useTranslation();
  const [link, setLink] = useState<DeckLink | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);

  const [emails, setEmails] = useState(deck.shared_with);
  const [email, setEmail] = useState("");
  const [sending, setSending] = useState(false);
  const [emailError, setEmailError] = useState<string | null>(null);

  const message = (err: unknown) => (err instanceof Error ? err.message : t("common.error"));

  // The first time, opening the sheet is what makes the link. One the owner
  // turned off stays off until they turn it on again.
  useEffect(() => {
    let stale = false;
    fetchDeckLink(deck.id)
      .then((l) => (l.token || l.turned_off ? l : createDeckLink(deck.id)))
      .then((l) => !stale && setLink(l))
      .catch((err) => !stale && setError(message(err)));
    return () => {
      stale = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deck.id]);

  useEffect(() => {
    if (!copied) return;
    const id = setTimeout(() => setCopied(false), 3000);
    return () => clearTimeout(id);
  }, [copied]);

  const url = link?.token ? deckLinkUrl(link.token) : "";

  async function copy() {
    setError(null);
    if (await copyText(url, field.current)) setCopied(true);
    else setError(t("deckShare.copyFailed"));
  }

  async function change(run: (id: number) => Promise<DeckLink>) {
    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      setLink(await run(deck.id));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  function turnOff() {
    if (window.confirm(t("deckShare.confirmOff"))) change(disableDeckLink);
  }

  async function sendCopy() {
    if (!email.trim() || sending) return;
    setSending(true);
    setEmailError(null);
    try {
      const updated = await shareDeck(deck.id, email.trim());
      setEmails(updated.shared_with);
      setEmail("");
      onChanged?.(updated);
    } catch (err) {
      setEmailError(message(err));
    } finally {
      setSending(false);
    }
  }

  async function removeEmail(who: string) {
    try {
      const updated = await unshareDeck(deck.id, who);
      setEmails(updated.shared_with);
      onChanged?.(updated);
    } catch (err) {
      setEmailError(message(err));
    }
  }

  return (
    <Modal title={t("decks.shareTitle", { name: deck.name })} onClose={onClose}>
      <div className="decklink">
        {link?.turned_off ? (
          <>
            <p className="decklink__lede">{t("deckShare.offLede")}</p>
            <button className="btn btn--primary decklink__copy" disabled={busy} onClick={() => change(createDeckLink)}>
              {t("deckShare.turnOn")}
            </button>
          </>
        ) : (
          <>
            <p className="decklink__lede">{t("deckShare.lede")}</p>
            <div className="decklink__row">
              <input
                ref={field}
                className="input decklink__url"
                dir="ltr"
                readOnly
                value={url}
                placeholder={error ? "" : t("common.loading")}
                aria-label={t("deckShare.linkLabel")}
                onFocus={(e) => e.currentTarget.select()}
              />
              <button
                className={`btn btn--primary decklink__copy${copied ? " is-done" : ""}`}
                disabled={!url || busy}
                onClick={copy}
              >
                {copied ? t("deckShare.copiedBtn") : t("deckShare.copyBtn")}
              </button>
            </div>
          </>
        )}
        <p className="decklink__status" role="status">
          {copied && <span className="decklink__ok">✓ {t("deckShare.copied")}</span>}
        </p>
        {error && <p className="auth__error">{error}</p>}

        {link && (
          <div className="decklink__foot">
            <span>{t("deckShare.viewers", { count: link.viewers })}</span>
            {url && "share" in navigator && (
              <button className="decklink__text" onClick={() => navigator.share({ title: deck.name, url }).catch(() => {})}>
                {t("deckShare.sendVia")}
              </button>
            )}
            {url && (
              <button className="decklink__text decklink__text--off" disabled={busy} onClick={turnOff}>
                {t("deckShare.turnOff")}
              </button>
            )}
          </div>
        )}
      </div>

      <details className="decklink__copyby">
        <summary>{t("deckShare.copyByEmail")}</summary>
        <div className="sharepanel">
          <p className="field__hint">{t("decks.shareHint")}</p>
          <div className="sharepanel__add">
            <input
              className="input"
              type="email"
              placeholder={t("decks.shareEmailPlaceholder")}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && sendCopy()}
            />
            <button className="btn btn--ghost" disabled={!email.trim() || sending} onClick={sendCopy}>
              {sending ? t("decks.sharing") : t("decks.shareBtn")}
            </button>
          </div>
          {emailError && <p className="auth__error">{emailError}</p>}
          {emails.length > 0 && (
            <ul className="sharepanel__list">
              {emails.map((who) => (
                <li key={who}>
                  <span>{who}</span>
                  <button className="btn btn--ghost btn--sm" onClick={() => removeEmail(who)}>
                    {t("decks.removeBtn")}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </details>
    </Modal>
  );
}
