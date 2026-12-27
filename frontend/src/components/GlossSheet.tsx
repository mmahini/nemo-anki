import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { readLastDeck, saveLastDeck } from "../lib/lastDeck";
import { useTranslation } from "react-i18next";

import { createCard, fetchDecks, type Article, type CardType, type Deck } from "../auth/api";
import { useAuth } from "../auth/AuthContext";
import Modal from "./Modal";

/** What the reader tapped or selected, with whatever meaning was precomputed for it. */
export type GlossTarget = {
  kind: "word" | "phrase";
  /** Set when a whole sentence was picked with its button. */
  sentenceIndex?: number;
  /** The text as it appears in the transcript. */
  text: string;
  /** Dictionary form ("die Zwiebel", "umrühren") when known. */
  lemma?: string;
  pos?: string;
  meaning?: { fa?: string; en?: string };
  /** The sentence it came from, and that sentence's translation. */
  sentence: string;
  sentenceMeaning?: { fa?: string; en?: string };
  /** Where to anchor the desktop popover. */
  rect?: DOMRect;
  /** Start of the sentence, for "play from here". */
  start?: number | null;
};

const ARTICLES: Article[] = ["der", "die", "das"];

function splitArticle(lemma: string): { article: Article; word: string } {
  const m = lemma.match(/^(der|die|das)\s+(.+)$/i);
  if (m && ARTICLES.includes(m[1].toLowerCase() as Article)) {
    return { article: m[1].toLowerCase() as Article, word: m[2] };
  }
  return { article: "none", word: lemma };
}

function cardTypeFor(pos?: string): CardType {
  switch ((pos || "").toLowerCase()) {
    case "verb":
      return "verb";
    case "adjective":
      return "adjective";
    case "adverb":
      return "adverb";
    case "preposition":
      return "preposition";
    default:
      return "vocab";
  }
}

function useIsPhone() {
  const query = "(max-width: 640px)";
  const [phone, setPhone] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = () => setPhone(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return phone;
}

/**
 * Meaning + "Add to deck" for a tapped word or a selected phrase. A bottom sheet
 * on phones (the shared Modal), a popover next to the word on wider screens.
 * Meanings come precomputed with the episode; when there is none the reader
 * types it, so adding a card never needs a network lookup.
 */
export default function GlossSheet({
  target,
  onClose,
  onPlayFrom,
}: {
  target: GlossTarget;
  onClose: () => void;
  onPlayFrom?: (t: number) => void;
}) {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const phone = useIsPhone();
  // Meanings exist in Persian and English only. Someone who uses the app in
  // another language gets the English one, and the Persian one only if they
  // say they understand Persian.
  const ui = user?.ui_language ?? i18n.language;
  const lang: "fa" | "en" = ui === "fa" ? "fa" : "en";
  const other: "fa" | "en" | null =
    ui === "fa" ? "en" : ui === "en" || user?.known_languages?.includes("fa") ? "fa" : null;

  const primary = target.meaning?.[lang] || (other && target.meaning?.[other]) || "";
  const second = (other && target.meaning?.[other]) || "";
  const sentencePrimary = target.sentenceMeaning?.[lang] || (other && target.sentenceMeaning?.[other]) || "";
  const isWord = target.kind === "word";
  const defaultFront = isWord ? target.lemma || target.text : target.text;
  const defaultBack = isWord ? primary : primary || (target.text === target.sentence ? sentencePrimary : "");

  const [decks, setDecks] = useState<Deck[] | null>(null);
  const [deckId, setDeckId] = useState<number | null>(null);
  const userId = user?.id;
  const [front, setFront] = useState(defaultFront);
  const [back, setBack] = useState(defaultBack);
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setFront(defaultFront);
    setBack(defaultBack);
    setState("idle");
    setError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target]);

  useEffect(() => {
    fetchDecks()
      .then((all) => {
        const own = all.filter((d) => d.is_owner).sort((a, b) => a.full_name.localeCompare(b.full_name));
        setDecks(own);
        const last = readLastDeck(userId);
        const pick = own.find((d) => d.id === last) ?? own.find((d) => d.language === "de") ?? own[0];
        setDeckId(pick?.id ?? null);
      })
      .catch(() => setDecks([]));
  }, [userId]);

  async function add() {
    if (!deckId || !front.trim()) return;
    setState("saving");
    setError(null);
    try {
      const { article, word } = isWord ? splitArticle(front.trim()) : { article: "none" as Article, word: front.trim() };
      await createCard({
        deck: deckId,
        front: word,
        back: back.trim(),
        article,
        card_type: isWord ? cardTypeFor(target.pos) : "sentence",
        language: "de",
        example: isWord ? target.sentence : "",
      });
      saveLastDeck(userId, deckId);
      setState("saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
      setState("idle");
    }
  }

  const body = (
    <div className="gloss">
      {isWord ? (
        <div className="gloss__head">
          <span className="gloss__lemma" lang="de">{target.lemma || target.text}</span>
          {target.lemma && target.lemma !== target.text && (
            <span className="gloss__form" lang="de">{target.text}</span>
          )}
        </div>
      ) : (
        <p className="gloss__phrase" lang="de">{target.text}</p>
      )}
      {primary ? (
        <p className="gloss__meaning" dir={lang === "fa" ? "rtl" : "ltr"} lang={lang}>
          {primary}
          {other && second && second !== primary && (
            <span className="gloss__meaning2" dir={other === "fa" ? "rtl" : "ltr"} lang={other}>
              {second}
            </span>
          )}
        </p>
      ) : (
        !isWord && !sentencePrimary && <p className="gloss__none">{t("podcasts.noMeaning")}</p>
      )}

      {(isWord || target.text !== target.sentence) && (
        <div className="gloss__context">
          <p lang="de">{target.sentence}</p>
          {sentencePrimary && (
            <p className="gloss__context-tr" dir={lang === "fa" ? "rtl" : "ltr"} lang={lang}>
              {sentencePrimary}
            </p>
          )}
        </div>
      )}
      {!isWord && target.text === target.sentence && sentencePrimary && !primary && (
        <p className="gloss__meaning" dir={lang === "fa" ? "rtl" : "ltr"} lang={lang}>{sentencePrimary}</p>
      )}

      {onPlayFrom && target.start != null && (
        <button className="btn btn--ghost btn--sm gloss__play" onClick={() => onPlayFrom(target.start as number)}>
          ▶ {t("podcasts.playSentence")}
        </button>
      )}

      <div className="gloss__card">
        <label className="gloss__field">
          <span>{t("podcasts.cardFront")}</span>
          <input value={front} onChange={(e) => setFront(e.target.value)} lang="de" dir="ltr" />
        </label>
        <label className="gloss__field">
          <span>{t("podcasts.cardBack")}</span>
          <input
            value={back}
            onChange={(e) => setBack(e.target.value)}
            placeholder={t("podcasts.cardBackPlaceholder")}
            dir="auto"
          />
        </label>
        {decks && decks.length === 0 ? (
          <p className="gloss__none">{t("podcasts.noDecks")}</p>
        ) : (
          <div className="gloss__add">
            <select
              value={deckId ?? ""}
              onChange={(e) => {
                const id = Number(e.target.value);
                setDeckId(id);
                if (id) saveLastDeck(userId, id);
              }}
              aria-label={t("podcasts.deck")}
              disabled={!decks}
            >
              {(decks ?? []).map((d) => (
                <option key={d.id} value={d.id}>{d.full_name}</option>
              ))}
            </select>
            <button
              className="btn btn--primary btn--sm"
              onClick={add}
              disabled={!deckId || !front.trim() || state !== "idle"}
            >
              {state === "saved" ? `✓ ${t("podcasts.added")}` : state === "saving" ? t("common.saving") : t("podcasts.addToDeck")}
            </button>
          </div>
        )}
        {error && <p className="pod-error">{error}</p>}
      </div>
    </div>
  );

  if (phone) {
    return (
      <Modal title={isWord ? t("podcasts.wordTitle") : t("podcasts.phraseTitle")} onClose={onClose} labelledBy="gloss-title">
        {body}
      </Modal>
    );
  }
  return <Popover rect={target.rect} onClose={onClose}>{body}</Popover>;
}

function Popover({ rect, onClose, children }: { rect?: DOMRect; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: -9999, left: -9999 });
  const { t } = useTranslation();

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const r = rect ?? new DOMRect(vw / 2, vh / 3, 0, 0);
    let top = r.bottom + 8;
    if (top + h > vh - 8) top = Math.max(8, r.top - h - 8);
    const left = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), vw - w - 8);
    setPos({ top, left });
  }, [rect, children]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    function onDown(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    }
    document.addEventListener("keydown", onKey);
    // Defer so the click that opened us doesn't close us.
    const id = window.setTimeout(() => document.addEventListener("mousedown", onDown), 0);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
      window.clearTimeout(id);
    };
  }, [onClose]);

  return (
    <div className="glosspop" ref={ref} role="dialog" style={{ top: pos.top, left: pos.left }}>
      <button className="glosspop__close" onClick={onClose} aria-label={t("common.close")}>✕</button>
      {children}
    </div>
  );
}
