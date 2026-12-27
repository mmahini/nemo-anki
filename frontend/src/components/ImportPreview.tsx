import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import type { DraftCard } from "../auth/api";
import { isReversible } from "../lib/cardTypes";
import CardEditor from "./CardEditor";
import { CardBack, CardFront } from "./CardFace";

type Props = {
  drafts: DraftCard[];
  backLanguage: string;
  onChange: (i: number, next: DraftCard) => void;
  onRemove: (i: number) => void;
};

/** Flip through freshly generated draft cards one at a time — exactly as
 * they'll look when studied — before they're added to the deck. Each card can
 * be flipped, edited in place or dropped. */
export default function ImportPreview({ drafts, backLanguage, onChange, onRemove }: Props) {
  const { t } = useTranslation();
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [editing, setEditing] = useState(false);
  const [seen, setSeen] = useState<Set<number>>(() => new Set([0]));

  const count = drafts.length;
  const i = Math.min(index, Math.max(count - 1, 0));
  const card = drafts[i];

  function go(next: number) {
    if (next < 0 || next >= count) return;
    setIndex(next);
    setFlipped(false);
    setEditing(false);
    setSeen((s) => new Set(s).add(next));
  }

  function remove() {
    onRemove(i);
    setFlipped(false);
    setEditing(false);
    // Indices shift down after a removal; keep "seen" pointing at the same cards.
    setSeen((s) => new Set([...s].filter((n) => n !== i).map((n) => (n > i ? n - 1 : n))));
    if (i >= count - 1) setIndex(Math.max(0, i - 1));
  }

  // Space flips, arrows move (mirrored in RTL so "next" is always forward).
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const el = e.target as HTMLElement | null;
      if (editing || (el && el.closest("input, textarea, select, [contenteditable=true]"))) return;
      const rtl = document.documentElement.dir === "rtl";
      if (e.key === " ") {
        e.preventDefault();
        setFlipped((f) => !f);
      } else if (e.key === "ArrowRight") {
        go(rtl ? i - 1 : i + 1);
      } else if (e.key === "ArrowLeft") {
        go(rtl ? i + 1 : i - 1);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!card) return <div className="panel">{t("import.previewEmpty")}</div>;

  return (
    <div className="ipreview">
      <div className="ipreview__progress">
        <span className="ipreview__counter">{t("import.previewCounter", { n: i + 1, total: count })}</span>
        <span className="ipreview__seen">{t("import.previewSeen", { n: seen.size, total: count })}</span>
      </div>
      <div className="ipreview__dots" aria-hidden>
        {drafts.map((_, n) => (
          <button
            key={n}
            type="button"
            tabIndex={-1}
            className={`ipreview__dot ${n === i ? "is-current" : seen.has(n) ? "is-seen" : ""}`}
            onClick={() => go(n)}
          />
        ))}
      </div>

      <div
        className={`reviewcard ipreview__card ${flipped ? "is-flipped" : ""}`}
        onClick={(e) => {
          // Speak / mic buttons inside the face shouldn't flip the card.
          if ((e.target as HTMLElement).closest("button, a, input")) return;
          setFlipped((f) => !f);
        }}
        title={t("import.previewFlip")}
      >
        <span className="ipreview__type">
          {t(`deckCards.type.${card.card_type}`)}
          {isReversible(card.card_type) && <span className="ipreview__rev"> · ⇄ {t("import.previewReverse")}</span>}
        </span>
        <CardFront card={card} />
        {flipped ? (
          <>
            <hr className="reviewcard__rule" />
            <CardBack card={card} />
          </>
        ) : (
          <span className="ipreview__tap">{t("import.previewTapToFlip")}</span>
        )}
      </div>

      <div className="ipreview__nav">
        <button className="btn btn--ghost" disabled={i === 0} onClick={() => go(i - 1)}>
          {t("import.previewPrev")}
        </button>
        <button className="btn btn--ghost" onClick={() => setFlipped((f) => !f)}>
          {flipped ? t("import.previewShowFront") : t("study.showAnswer")} <kbd>{t("review.spaceKey")}</kbd>
        </button>
        <button className="btn btn--ghost" disabled={i >= count - 1} onClick={() => go(i + 1)}>
          {t("import.previewNext")}
        </button>
      </div>
      <div className="ipreview__tools">
        <button className={`btn btn--sm ${editing ? "btn--primary" : "btn--ghost"}`} onClick={() => setEditing((v) => !v)}>
          {editing ? t("import.previewDoneEditing") : t("import.previewEdit")}
        </button>
        <button className="btn btn--ghost btn--sm ipreview__del" onClick={remove}>
          {t("import.previewRemove")}
        </button>
      </div>

      {editing && (
        <div className="ipreview__editor">
          <CardEditor value={card} onChange={(next) => onChange(i, next)} compact backLanguage={backLanguage} />
        </div>
      )}
    </div>
  );
}
