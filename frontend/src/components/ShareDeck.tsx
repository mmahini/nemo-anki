import { useState } from "react";
import { useTranslation } from "react-i18next";

import { deckLink, shareDeck, unshareDeck, type Deck } from "../auth/api";
import Modal from "./Modal";
import ShareLink from "./ShareLink";

/**
 * Sharing a deck: a sheet on phones, a dialog on desktop (see Modal).
 *
 * The link is the main thing: whoever opens it gets the deck view-only and
 * follows the owner's changes, and the owner sees who that is. Below it, folded away, is the older way of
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
  const [emails, setEmails] = useState(deck.shared_with);
  const [email, setEmail] = useState("");
  const [sending, setSending] = useState(false);
  const [emailError, setEmailError] = useState<string | null>(null);

  const message = (err: unknown) => (err instanceof Error ? err.message : t("common.error"));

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
      <ShareLink kind="deck" name={deck.name} request={(method) => deckLink(deck.id, method)} />

      <details className="decklink__copyby">
        <summary>{t("decks.copyByEmail")}</summary>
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
