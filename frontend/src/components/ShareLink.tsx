import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import type { ShareLinkMethod, ShareLinkState } from "../auth/api";
import { shareUrl, type ShareKind } from "../lib/shareLink";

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
 * Copy a link that may still be on its way. Call it straight from the click:
 * Safari refuses a copy that only starts once the server has answered.
 */
async function copyWhenReady(link: Promise<string>): Promise<boolean> {
  try {
    const blob = link.then((text) => new Blob([text], { type: "text/plain" }));
    await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
    return true;
  } catch {
    try {
      await navigator.clipboard.writeText(await link);
      return true;
    } catch {
      return false;
    }
  }
}

/**
 * The owner's side of a share link: copy it, and see who has joined. Shown inside a Modal, for decks and podcast folders alike.
 *
 * Whichever link it shows is copied right away, and it says so. Where the browser
 * won't allow that, it says nothing and there is still the button.
 *
 * A folder has two links, without and with the episodes' text. It asks which one
 * to share, starting at "without" every time.
 */
export default function ShareLink({
  kind,
  request,
  onRemove,
  onTranscript,
  onPeople,
}: {
  kind: ShareKind;
  request: (method: ShareLinkMethod) => Promise<ShareLinkState>;
  /** Take someone out again, where that is possible. */
  onRemove?: (email: string) => Promise<ShareLinkState>;
  /** Folders: change whether someone who joined gets the episodes' text. */
  onTranscript?: (email: string, value: boolean) => Promise<ShareLinkState>;
  onPeople?: (count: number) => void;
}) {
  const { t } = useTranslation();
  const [link, setLink] = useState<ShareLinkState | null>(null);
  const [withText, setWithText] = useState(false);
  const [busy, setBusy] = useState(false);
  // The link that was copied last: the tick belongs to that one only.
  const [copiedUrl, setCopiedUrl] = useState("");
  // The button says so for a moment, then offers to copy again.
  const [justCopied, setJustCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);

  const message = (err: unknown) => (err instanceof Error ? err.message : t("common.error"));

  function show(state: ShareLinkState) {
    setLink(state);
    onPeople?.(state.people.length);
  }

  function urlOf(state: ShareLinkState | null, text: boolean): string {
    const token = text ? state?.transcript_token : state?.token;
    return token ? shareUrl(kind, token) : "";
  }

  function markCopied(copied: string) {
    setCopiedUrl(copied);
    setJustCopied(true);
  }

  /** Copy the link in `state` as soon as it is there. */
  function autoCopy(state: Promise<ShareLinkState>, isStale = () => false) {
    const ready = state.then((l) => {
      const found = urlOf(l, withText);
      if (!found) throw new Error("no link");
      return found;
    });
    copyWhenReady(ready).then(async (ok) => {
      if (ok && !isStale()) markCopied(await ready);
    });
  }

  // The first time, opening the sheet is what makes the link. One that was
  // turned off (an older version could) stays off until the owner makes a new one.
  useEffect(() => {
    let stale = false;
    const state = request("GET").then((l) => (l.token || l.turned_off ? l : request("POST")));
    autoCopy(state, () => stale);
    state
      .then((l) => !stale && show(l))
      .catch((err) => !stale && setError(message(err)));
    return () => {
      stale = true;
    };
    // The caller mounts this once per shared thing.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!justCopied) return;
    const id = setTimeout(() => setJustCopied(false), 3000);
    return () => clearTimeout(id);
  }, [justCopied]);

  const url = urlOf(link, withText);
  const copied = !!url && copiedUrl === url;

  async function copy() {
    setError(null);
    if (await copyText(url, field.current)) markCopied(url);
    else setError(t("shareLink.copyFailed"));
  }

  function choose(value: boolean) {
    setWithText(value);
    const chosen = urlOf(link, value);
    if (chosen) copyWhenReady(Promise.resolve(chosen)).then((ok) => ok && markCopied(chosen));
  }

  async function run(action: () => Promise<ShareLinkState>) {
    setBusy(true);
    setError(null);
    try {
      show(await action());
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  function turnOn() {
    const state = request("POST");
    autoCopy(state);
    run(() => state);
  }

  function remove(email: string) {
    const warning = t(url ? "shareLink.confirmRemoveLinkOn" : "shareLink.confirmRemove", { who: email });
    if (onRemove && window.confirm(warning)) run(() => onRemove(email));
  }

  function setTranscript(email: string, value: boolean) {
    // They may still have the link that gives the text, as with removing someone.
    if (!value && url && !window.confirm(t("shareLink.confirmNoTranscript", { who: email }))) return;
    if (onTranscript) run(() => onTranscript(email, value));
  }

  return (
    <div className="decklink">
      {link?.turned_off ? (
        <>
          <p className="decklink__lede">{t(`shareLink.${kind}Off`)}</p>
          <button className="btn btn--primary decklink__copy" disabled={busy} onClick={turnOn}>
            {t("shareLink.turnOn")}
          </button>
        </>
      ) : (
        <>
          <p className="decklink__lede">{t(`shareLink.${kind}Lede`)}</p>
          {onTranscript && (
            <fieldset className="podshare__choice">
              <legend>{t("podcasts.shareTranscriptQuestion")}</legend>
              {[false, true].map((value) => (
                <label key={String(value)}>
                  <input
                    type="radio"
                    name="share-transcript"
                    checked={withText === value}
                    onChange={() => choose(value)}
                  />
                  {t(value ? "podcasts.withTranscript" : "podcasts.withoutTranscript")}
                </label>
              ))}
              <p className="podform__help">{t(withText ? "shareLink.withTranscript" : "shareLink.withoutTranscript")}</p>
            </fieldset>
          )}
          <div className="decklink__row">
            <input
              ref={field}
              className="input decklink__url"
              dir="ltr"
              readOnly
              value={url}
              placeholder={error ? "" : t("common.loading")}
              aria-label={t("shareLink.linkLabel")}
              onFocus={(e) => e.currentTarget.select()}
            />
            <button
              className={`btn btn--primary decklink__copy${copied && justCopied ? " is-done" : ""}`}
              disabled={!url || busy}
              onClick={copy}
            >
              {copied && justCopied ? t("shareLink.copiedBtn") : t("shareLink.copyBtn")}
            </button>
          </div>
        </>
      )}
      <p className="decklink__status" role="status">
        {copied && <span className="decklink__ok">✅ {t("shareLink.copied")}</span>}
      </p>
      {error && <p className="auth__error">{error}</p>}

      {link && (
        <section className="sharepeople" aria-label={t("shareLink.people")}>
          <h3>
            {t("shareLink.people")} <span className="podcasts__count">{link.people.length}</span>
          </h3>
          {link.people.length === 0 ? (
            <p>{t("shareLink.nobody")}</p>
          ) : (
            <ul>
              {link.people.map((p) => (
                <li key={p.email}>
                  <span className="sharepeople__face" aria-hidden>{(p.name || p.email)[0].toUpperCase()}</span>
                  <span className="sharepeople__who">
                    {p.name && <bdi>{p.name}</bdi>}
                    <bdi className="sharepeople__mail">{p.email}</bdi>
                  </span>
                  {onTranscript && (
                    <select
                      className="podshare__select"
                      value={p.transcript ? "with" : "without"}
                      disabled={busy}
                      onChange={(e) => setTranscript(p.email, e.target.value === "with")}
                      aria-label={`${t("podcasts.shareTranscriptQuestion")} ${p.email}`}
                    >
                      <option value="without">{t("podcasts.withoutTranscript")}</option>
                      <option value="with">{t("podcasts.withTranscript")}</option>
                    </select>
                  )}
                  {onRemove && (
                    <button
                      className="decklink__text decklink__text--off"
                      disabled={busy}
                      onClick={() => remove(p.email)}
                      aria-label={`${t("shareLink.remove")}: ${p.email}`}
                    >
                      {t("shareLink.remove")}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="sharepeople__note">{t("shareLink.onlyYou")}</p>
        </section>
      )}
    </div>
  );
}
