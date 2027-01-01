import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthContext";
import type { Card, DraftCard, GrammarHint, WordOrder } from "../auth/api";
import { articleClass, articlePillClass, articleLabel } from "../lib/article";
import { separableParts, topicForHint } from "../lib/hintTopics";
import { wordEmoji } from "../lib/wordEmoji";
import { speakableFront, speakablePerfekt } from "../lib/cardSpeech";
import { isWordOrder, leadingConnector, type Slot, wordOrderView } from "../lib/wordOrder";
import CaseTable from "./CaseTable";
import ConjTable from "./ConjTable";
import { FormsBack, FormsFront, isForms } from "./FormsCard";
import GermanText from "./GermanText";
import GrammarTable from "./GrammarTable";
import PronunciationCheck from "./PronunciationCheck";
import SeparableVerb from "./SeparableVerb";
import SpeakButton from "./SpeakButton";
import SynonymWord from "./SynonymWord";

type AnyCard = Card | DraftCard;

/** Size modifier for the big prompt text, by length: a single word stays
 * large, a full sentence steps down so it fits the card in a few lines. */
export function termSize(text: string): string {
  const n = (text || "").trim().length;
  if (n > 110) return "face__term--xl";
  if (n > 60) return "face__term--l";
  if (n > 28) return "face__term--m";
  return "";
}

/** Same idea for the answer line on the back. */
function answerSize(text: string): string {
  const n = (text || "").trim().length;
  if (n > 90) return "face__answer--l";
  if (n > 40) return "face__answer--m";
  return "";
}

function cardDirection(card: AnyCard): "forward" | "reverse" {
  return "direction" in card ? card.direction : "forward";
}

/** The language to read/colour the card in: the card's own, else the deck's,
 * else (when neither is set) the caller-supplied fallback — the user's own
 * first learning language, so TTS never silently falls back to the browser's
 * default voice just because a card/deck never had its language set. */
function cardLang(card: AnyCard, fallback = ""): string {
  return card.language || ("deck_language" in card ? card.deck_language ?? "" : "") || fallback;
}

/** Same-language synonyms of the term, as tappable-to-hear chips under it:
 *  "= beginnen · starten". Shown wherever the term itself is shown. */
function Synonyms({ card, lang }: { card: AnyCard; lang: string }) {
  const { t } = useTranslation();
  const syns = card.synonyms ?? [];
  if (syns.length === 0) return null;
  return (
    <div className="face__synonyms" dir="auto" aria-label={t("cardEditor.synonymsLabel")}>
      <span className="face__synsign" title={t("cardEditor.synonymsLabel")}>=</span>
      {syns.map((s) => (
        <span key={s} className="face__syn">
          <SynonymWord text={s} />
          <SpeakButton text={s} lang={lang} small title={t("cardEditor.hearWord")} />
        </span>
      ))}
    </div>
  );
}

/** The article-tinted term (German word) with its gender pill + audio. Used as
 * the prompt on forward vocab and as the answer on reverse vocab. */
function TermReveal({ card }: { card: AnyCard }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const lang = cardLang(card, user?.learning_languages?.[0] ?? "");
  const tint = card.article !== "none" ? articleClass(card.article) : "";
  return (
    <>
      {card.article !== "none" && (
        <span className={articlePillClass(card.article)}>{articleLabel(card.article)}</span>
      )}
      <div className="face__termrow">
        <div className={`face__term ${termSize(card.front)} ${tint}`} dir="auto">{card.front}</div>
        <SpeakButton text={card.front} lang={lang} title={t("cardEditor.hearWord")} />
        <PronunciationCheck text={card.front} lang={lang} />
      </div>
      <Synonyms card={card} lang={lang} />
    </>
  );
}

/** The "what to recall" cue under a Perfekt card's verb — styled like a tag
 * so it reads as a question about the word, not part of it. */
function PerfektCue() {
  const { t } = useTranslation();
  return (
    <div className="face__cue" title={t("cardFace.perfektCueTitle")}>
      <span aria-hidden="true">⏱</span> {t("cardFace.perfektCue")}
    </div>
  );
}

/** "habe … gekauft" with the auxiliary (haben vs sein — the part learners mix
 * up) picked out. Anything that isn't aux + participle renders as-is. */
function PerfektAnswer({ text }: { text: string }) {
  const m = /^\s*(\S+)\s*(?:…|\.{2,})?\s*(.+)$/u.exec(text);
  if (!m) return <>{text}</>;
  const aux = m[1].toLowerCase();
  const isSein = ["bin", "bist", "ist", "sind", "seid"].includes(aux);
  const isHaben = ["habe", "hast", "hat", "haben", "habt"].includes(aux);
  if (!isSein && !isHaben) return <>{text}</>;
  return (
    <>
      <span className={`face__aux ${isSein ? "face__aux--sein" : "face__aux--haben"}`}>{m[1]}</span>
      <span className="face__gap"> … </span>
      {m[2]}
    </>
  );
}

/** The "(zu + Person)" hints from the import text, each with a one-line
 * explanation — a small grammar box on the back. A structure that has its own
 * Learn topic links to it, in a new tab so a review or an unsaved import
 * isn't lost. */
/** "auf = بالا، باز …" starts with a German word, so dir="auto" would lay the
 * whole Persian sentence out left to right. */
const hintDir = (text: string) => (/[\u0600-\u06ff]/.test(text) ? "rtl" : "auto");
const hintLang = (text: string) =>
  // Letters only Persian has, or only Arabic; the shared script alone means Persian.
  /[\u0600-\u06ff]/.test(text) ? (/[ةيىكأإؤ]/.test(text) && !/[پچژگکی]/.test(text) ? "ar" : "fa") : text ? "en" : undefined;

/** SeparableVerb has its meanings in English and Persian. */
const meaningLang = (text: string) => {
  const lang = hintLang(text);
  return lang === "ar" ? undefined : lang;
};

function GrammarHints({ hints }: { hints: GrammarHint[] }) {
  const { t } = useTranslation();
  const rows = hints.filter((h) => h.pattern || h.explanation);
  if (!rows.length) return null;
  return (
    <div className="face__grammar">
      <div className="face__grammartitle">{t("cardFace.grammarTitle")}</div>
      {rows.map((h, i) => {
        const topic = topicForHint(h.pattern);
        const parts = separableParts(h.pattern);
        return (
          <div key={i} className="face__grammarrow">
            {parts
              ? <SeparableVerb {...parts} lang={meaningLang(h.explanation)} />
              : h.pattern && <span className="face__grammarpattern" dir="ltr">{h.pattern}</span>}
            {h.explanation && <span className="face__grammarwhy" dir={hintDir(h.explanation)}>{h.explanation}</span>}
            {topic && (
              <a
                className="face__grammarlink"
                href={`/app/learn/${topic.language}/${topic.slug}`}
                target="_blank"
                rel="noopener"
              >
                {t("cardFace.grammarTopic")}
              </a>
            )}
          </div>
        );
      })}
    </div>
  );
}

/** Connector front: the two clauses to join, with the connector between
 * them. The colour of the connector's group stays hidden — which word order
 * it forces is what the learner has to recall. */
function ConnectorFront({ card, wo }: { card: AnyCard; wo: WordOrder }) {
  const { t } = useTranslation();
  const lead = leadingConnector(card.front, wo);
  if (!wo.clause1 || !wo.clause2) {
    return (
      <div className="face face--front">
        <div className={`face__term ${termSize(card.front)}`} dir="ltr">{card.front}</div>
        <div className="face__cue face__cue--neutral">{t("cardFace.connectorOrder")}</div>
      </div>
    );
  }
  return (
    <div className="face face--front">
      <div className="wo-join" dir="ltr">
        <div className="wo-join__clause">{wo.clause1}</div>
        <span className="wo-join__chip">+ {wo.join || wo.connector}</span>
        <div className="wo-join__clause">{wo.clause2}</div>
      </div>
      <div className="face__cue face__cue--neutral">
        {lead
          ? t("cardFace.connectorStart", { word: lead })
          : t("cardFace.connectorJoin", { join: wo.join || wo.connector })}
      </div>
    </div>
  );
}

function SlotStrip({ slots }: { slots: Slot[] }) {
  const { t } = useTranslation();
  const label = (pos: string) =>
    pos === "start" ? t("cardFace.slotStart") : pos === "end" ? t("cardFace.slotEnd") : pos;
  return (
    <div className="wo-slots" dir="ltr">
      {slots.map((s, i) => (
        <div key={i} className={`wo-slot wo-slot--${s.kind}`}>
          <span className="wo-slot__pos">{label(s.pos)}</span>
          <span className="wo-slot__text">{s.text}</span>
        </div>
      ))}
    </div>
  );
}

/** Connector back: the full sentence with the connector (in its group's
 * colour) and the verb picked out, the clause as numbered slots, the rule
 * in one line, then the translation. */
function ConnectorAnswer({ card, wo, lang }: { card: AnyCard; wo: WordOrder; lang: string }) {
  const { t } = useTranslation();
  const view = wordOrderView(card.front, wo);
  return (
    <div className={`wo wo--${wo.group}`}>
      <div className="face__termrow">
        <div className={`face__answer wo-sentence ${answerSize(card.front)}`} dir="ltr">
          {view
            ? view.segments.map((seg, i) =>
                seg.kind === "plain" ? (
                  <span key={i}>{seg.text}</span>
                ) : (
                  <span key={i} className={seg.kind === "conn" ? "wo-conn" : "wo-verb"}>{seg.text}</span>
                ),
              )
            : card.front}
        </div>
        <SpeakButton text={card.front} lang={lang} small title={t("cardEditor.hearWord")} />
      </div>
      {view && <SlotStrip slots={view.slots} />}
      {view?.main && (
        <>
          <div className="wo-note">{t("cardFace.connectorMainNote")}</div>
          <SlotStrip slots={view.main} />
        </>
      )}
      <div className="wo-rule">{t(`cardFace.wo_${wo.group}`)}</div>
      {card.back && <div className="wo-meaning" dir="auto">{card.back}</div>}
    </div>
  );
}

/** The front of a card (the recall prompt). Article-tinted for German nouns.
 * On a reverse card the prompt is the meaning instead of the term. */
export function CardFront({ card }: { card: AnyCard }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const isVocab = card.card_type === "vocab";

  // Reverse (any word type, not just vocab): prompt with the meaning, recall the (tinted) word.
  if (cardDirection(card) === "reverse") {
    return (
      <div className="face face--front">
        <span className="face__dirbadge">⇄ {t("cardFace.recallWord")}</span>
        <div className="face__termrow">
          <div className={`face__term face__term--meaning ${termSize(card.back)}`} dir="auto">{card.back}</div>
        </div>
      </div>
    );
  }

  // Forward vocab: tint the whole single term by its article. Sentence/grammar:
  // only the articles + their nouns are coloured (verbs etc. stay plain).
  const lang = cardLang(card, user?.learning_languages?.[0] ?? "");
  const vocabTint = isVocab && card.article !== "none" ? articleClass(card.article) : "";

  if (card.card_type === "connector" && isWordOrder(card.word_order)) {
    return <ConnectorFront card={card} wo={card.word_order} />;
  }

  if (isForms(card.table)) return <FormsFront title={card.front} table={card.table} />;

  if (card.card_type === "perfekt") {
    return (
      <div className="face face--front">
        <div className="face__termrow">
          <div className={`face__term ${termSize(card.front)}`} dir="auto">{card.front}</div>
          <SpeakButton text={speakableFront(card)} lang={lang} title={t("cardEditor.hearWord")} />
        </div>
        <PerfektCue />
      </div>
    );
  }

  return (
    <div className="face face--front">
      {isVocab && card.article !== "none" && (
        <span className={articlePillClass(card.article)}>{articleLabel(card.article)}</span>
      )}
      <div className="face__termrow">
        <div className={`face__term ${termSize(card.front)} ${vocabTint}`} dir="auto">
          {isVocab ? (
            card.front
          ) : (
            <GermanText text={card.front} lang={lang} genders={card.genders} />
          )}
        </div>
        <SpeakButton text={card.front} lang={lang} title={t("cardEditor.hearWord")} />
        <PronunciationCheck text={card.front} lang={lang} />
      </div>
      <Synonyms card={card} lang={lang} />
      {card.card_type === "grammar" && card.notes && (
        <div className="face__hint">{t("cardFace.completeSentence")}</div>
      )}
    </div>
  );
}

/** The back of a card: answer + reading + example (+ grammar table/notes).
 * On a reverse card the answer is the tinted term itself. */
export function CardBack({ card }: { card: AnyCard }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const lang = cardLang(card, user?.learning_languages?.[0] ?? "");
  const isReverse = cardDirection(card) === "reverse";
  const emoji = wordEmoji(card, lang);
  return (
    <div className="face face--back">
      {!isReverse && isForms(card.table) && <FormsBack table={card.table} lang={lang} />}
      {emoji && <div className="face__emoji" aria-hidden="true">{emoji}</div>}
      {isReverse ? (
        <TermReveal card={card} />
      ) : card.card_type === "connector" && isWordOrder(card.word_order) ? (
        <ConnectorAnswer card={card} wo={card.word_order} lang={lang} />
      ) : card.card_type === "perfekt" ? (
        card.back && (
          <div className="face__termrow">
            <div className={`face__answer ${answerSize(card.back)}`} dir="ltr">
              <PerfektAnswer text={card.back} />
            </div>
            <SpeakButton text={speakablePerfekt(card.back)} lang={lang} small title={t("cardEditor.hearWord")} />
          </div>
        )
      ) : (
        card.back && (
          <div className={isForms(card.table) ? "face__notes" : `face__answer ${answerSize(card.back)}`} dir="auto">
            {card.back}
          </div>
        )
      )}
      {card.reading && (
        <div className="face__readingrow">
          <span className="face__reading">/{card.reading}/</span>
          <SpeakButton text={card.front} lang={lang} small title={t("cardEditor.hearPronunciation")} />
        </div>
      )}
      {"images" in card && card.images && card.images.length > 0 && (
        <div className="face__images">
          {card.images.map((im) => (
            <img key={im.id} className="face__img" src={im.url} alt="" loading="lazy" />
          ))}
        </div>
      )}
      {card.card_type === "vocab" && card.plural && (
        <div className="face__plural">
          {t("cardFace.plural")} <span className="art-plural">{card.plural}</span>
          <SpeakButton text={card.plural} lang={lang} small title={t("cardEditor.hearPlural")} />
        </div>
      )}
      {(card.grammar_hints?.length ?? 0) > 0 && <GrammarHints hints={card.grammar_hints!} />}
      {card.notes && <div className="face__notes">{card.notes}</div>}
      {card.table && !isForms(card.table) && <GrammarTable table={card.table} />}
      {/* Not gated on card_type: conjugations that survive a type change should
        * stay visible rather than silently disappearing from the card. */}
      {card.conjugations?.length > 0 && (
        <ConjTable rows={card.conjugations} lang={lang} />
      )}
      {card.card_type === "sentence" && card.genders.length > 0 && (
        <CaseTable items={card.genders} />
      )}
      {card.example && (
        <div className="face__examplerow">
          <div className="face__example">
            <GermanText text={card.example} lang={lang} />
          </div>
          <SpeakButton text={card.example} lang={lang} small title={t("cardEditor.hearExample")} />
        </div>
      )}
      {card.tags.length > 0 && (
        <div className="face__tags">
          {card.tags.map((t) => (
            <span key={t} className="tag">{t}</span>
          ))}
        </div>
      )}
    </div>
  );
}
