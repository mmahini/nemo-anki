import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import type { DraftCard, NounGender } from "../auth/api";
import { emptyDraft } from "./CardEditor";
import { CardBack, CardFront } from "./CardFace";
import Modal from "./Modal";

const SEEN_KEY = "nemo-anki.importGuideSeen";
const keyFor = (userId: number | undefined) => `${SEEN_KEY}.${userId ?? "anon"}`;

export function importGuideSeen(userId: number | undefined): boolean {
  try {
    return localStorage.getItem(keyFor(userId)) === "1";
  } catch {
    return true; // storage blocked: don't open it on every visit
  }
}

export function markImportGuideSeen(userId: number | undefined): void {
  try {
    localStorage.setItem(keyFor(userId), "1");
  } catch {
    /* storage unavailable */
  }
}

const nouns = (...pairs: [string, NounGender["gender"]][]): NounGender[] =>
  pairs.map(([noun, gender]) => ({ noun, gender }));

type Step = {
  key: "words" | "synonyms" | "hints" | "forms" | "perfekt" | "connector";
  /** What to type, and the card it becomes ("meaning" etc. come translated). */
  sample: string;
  card: (say: (key: string) => string) => Partial<DraftCard>;
};

const STEPS: Step[] = [
  {
    key: "words",
    sample: "der Tisch, -e",
    card: (say) => ({
      front: "Tisch", article: "der", plural: "die Tische", back: say("meaning"),
      example: "Der Tisch ist groß.",
    }),
  },
  {
    key: "synonyms",
    sample: "anfangen = beginnen = starten",
    card: (say) => ({ card_type: "verb", front: "anfangen", synonyms: ["beginnen", "starten"], back: say("meaning") }),
  },
  {
    key: "hints",
    sample: "Ich komme zu dir. (zu + Person)",
    card: (say) => ({
      card_type: "sentence", front: "Ich komme zu dir.", back: say("meaning"),
      grammar_hints: [{ pattern: "zu + Person", explanation: say("rule") }],
    }),
  },
  {
    key: "forms",
    sample: "-- Genitiv für Nomen\ndie Tür der Klasse\ndie Tür des Hauses\n--",
    card: (say) => ({
      card_type: "grammar", front: "Genitiv für Nomen", back: say("rule"),
      table: {
        kind: "forms",
        headers: [],
        rows: [
          ["die Tür der Klasse", say("meaning"), "die → der"],
          ["die Tür des Hauses", say("meaning2"), "das → des"],
        ],
        genders: [nouns(["Tür", "die"], ["Klasse", "die"]), nouns(["Tür", "die"], ["Hauses", "das"])],
      },
    }),
  },
  {
    key: "perfekt",
    sample: "kaufen — habe…gekauft",
    card: (say) => ({
      card_type: "perfekt", front: "kaufen", back: "habe … gekauft", notes: say("meaning"),
      example: "Ich habe gestern Brot gekauft.",
    }),
  },
  {
    key: "connector",
    sample: "Ich bin müde. Deshalb gehe ich früh schlafen. (deshalb = Position 1, Verb gehe = Position 2)",
    card: (say) => ({
      card_type: "connector", front: "Ich bin müde. Deshalb gehe ich früh schlafen.", back: say("meaning"),
      word_order: {
        group: "pos1", connector: "deshalb", verb: "gehe",
        clause1: "Ich bin müde.", clause2: "Ich gehe früh schlafen.", join: "deshalb",
      },
    }),
  },
];

/** What the import text can do, one feature at a time: what to write, and the
 * card it turns into. "Try it" puts the example into the text box. */
export default function ImportGuide({ onClose, onTry }: { onClose: () => void; onTry: (sample: string) => void }) {
  const { t } = useTranslation();
  const [index, setIndex] = useState(0);
  const top = useRef<HTMLDivElement>(null);
  const step = STEPS[index];
  const last = index === STEPS.length - 1;
  const say = (key: string) => t(`importGuide.${step.key}.${key}`);
  const card: DraftCard = { ...emptyDraft("de"), ...step.card(say) };

  useEffect(() => {
    top.current?.parentElement?.scrollTo({ top: 0 });
  }, [index]);

  return (
    <Modal
      title={t("importGuide.title")}
      labelledBy="import-guide-title"
      onClose={onClose}
      footer={
        <>
          <button className="btn btn--ghost" disabled={index === 0} onClick={() => setIndex(index - 1)}>
            {t("import.previewPrev")}
          </button>
          <button className="btn btn--primary iguide__next" onClick={() => (last ? onClose() : setIndex(index + 1))}>
            {last ? t("importGuide.done") : t("import.previewNext")}
          </button>
        </>
      }
    >
      <div className="iguide" ref={top}>
        <div className="iguide__dots">
          {STEPS.map((s, i) => (
            <button
              key={s.key}
              type="button"
              className={`iguide__dot ${i === index ? "is-current" : ""}`}
              aria-label={t(`importGuide.${s.key}.title`)}
              aria-current={i === index ? "step" : undefined}
              onClick={() => setIndex(i)}
            />
          ))}
        </div>
        <div aria-live="polite">
          <h3 className="iguide__heading">{say("title")}</h3>
          <p className="iguide__text">{say("text")}</p>
        </div>
        <div className="iguide__label">
          {t("importGuide.youWrite")}
          <button type="button" className="btn btn--ghost btn--sm" onClick={() => onTry(step.sample)}>
            {t("importGuide.try")}
          </button>
        </div>
        <pre className="iguide__sample" dir="ltr">{step.sample}</pre>
        <div className="iguide__label">{t("importGuide.youGet")}</div>
        <div className="iguide__card" key={step.key}>
          <CardFront card={card} />
          <hr className="reviewcard__rule" />
          <CardBack card={card} />
        </div>
      </div>
    </Modal>
  );
}
