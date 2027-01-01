import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  analyzeGerman,
  conjugateVerb,
  enrichCard,
  type Article,
  type Card,
  type CardType,
  type Conjugation,
  type DraftCard,
  type GrammarHint,
  type WordOrder,
  type WordOrderGroup,
} from "../auth/api";
import { topicForHint } from "../lib/hintTopics";
import { detectArticle } from "../lib/article";
import { CARD_TYPES, isWordType } from "../lib/cardTypes";
import { languageName } from "../lib/languages";
import { getTranslateLang, setTranslateLang, TRANSLATE_LANGS } from "../lib/translateLang";
import CaseTable from "./CaseTable";
import { FormsEditor, isForms } from "./FormsCard";
import SpeakButton from "./SpeakButton";

const ARTICLES: Article[] = ["none", "der", "die", "das", "plural"];

export function emptyDraft(language: "de" | "en" | "" = "", card_type: CardType = "vocab"): DraftCard {
  return {
    card_type,
    language,
    front: "",
    back: "",
    reading: "",
    article: "none",
    plural: "",
    example: "",
    notes: "",
    table: null,
    genders: [],
    conjugations: [],
    tags: [],
    synonyms: [],
    grammar_hints: [],
    word_order: {},
  };
}

/** Snapshot a saved card's editable content into a draft for the editor. */
export function cardToDraft(c: Card): DraftCard {
  return {
    card_type: c.card_type,
    language: c.language as DraftCard["language"],
    front: c.front,
    back: c.back,
    reading: c.reading,
    article: c.article,
    plural: c.plural,
    example: c.example,
    notes: c.notes,
    table: c.table,
    genders: c.genders,
    conjugations: c.conjugations ?? [],
    tags: c.tags,
    synonyms: c.synonyms ?? [],
    grammar_hints: c.grammar_hints ?? [],
    word_order: c.word_order ?? {},
  };
}

type Props = {
  value: DraftCard;
  onChange: (next: DraftCard) => void;
  compact?: boolean;
  /** Language the back is written in (e.g. the target deck's) — overrides the
   * user's last-used translate language. */
  backLanguage?: string;
};

/** "a = b, c" -> ["a", "b", "c"]. Synonyms are typed separated by "=" (as in
 * the import text) or commas. */
function parseSynonyms(text: string): string[] {
  const out: string[] = [];
  for (const part of text.split(/[=,،]/)) {
    const v = part.trim();
    if (v && !out.includes(v)) out.push(v);
  }
  return out;
}

/** Keeps the raw text locally so typing a trailing " = " isn't eaten. */
function SynonymsInput({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const { t } = useTranslation();
  const [text, setText] = useState(value.join(" = "));
  useEffect(() => {
    if (parseSynonyms(text).join("\u0000") !== value.join("\u0000")) setText(value.join(" = "));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);
  return (
    <label className="cardeditor__field">
      <span>{t("cardEditor.synonymsLabel")}</span>
      <input
        className="input"
        value={text}
        placeholder={t("cardEditor.synonymsPlaceholder")}
        onChange={(e) => {
          setText(e.target.value);
          onChange(parseSynonyms(e.target.value));
        }}
      />
    </label>
  );
}

export default function CardEditor({ value, onChange, compact, backLanguage }: Props) {
  const { t, i18n } = useTranslation();
  const [translating, setTranslating] = useState(false);
  const [translateErr, setTranslateErr] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [conjugating, setConjugating] = useState(false);
  // Language the translation (back) is written in — defaults to the last used.
  const [backLang, setBackLang] = useState(() => backLanguage || getTranslateLang());
  useEffect(() => {
    if (backLanguage) setBackLang(backLanguage);
  }, [backLanguage]);

  const set = <K extends keyof DraftCard>(key: K, v: DraftCard[K]) =>
    onChange({ ...value, [key]: v });

  const isGerman = value.language === "de";
  const isSentence = value.card_type === "sentence";
  const isVerb = value.card_type === "verb";
  const isPerfekt = value.card_type === "perfekt";
  const isConnector = value.card_type === "connector";
  const forms = isForms(value.table);
  const isWord = isWordType(value.card_type);
  const hasReading = (isWord || isSentence) && !isPerfekt;
  // Only nouns carry an article, and those are the ones typed as plain vocab.
  const showArticle = isGerman && value.card_type === "vocab";
  // Accurate colouring only matters for multi-word German noun/sentence cards.
  const showColourGenders = isGerman && !isWord && !isPerfekt && !forms;

  // Editing the front invalidates a previous gender analysis.
  function onFrontChange(v: string) {
    onChange({ ...value, front: v, genders: [] });
  }

  // Strip a leading "der/die/das " off the typed word into the article field.
  function onFrontBlur() {
    if (!showArticle) return;
    const d = detectArticle(value.front);
    if (d) onChange({ ...value, front: d.rest, article: d.article });
  }

  async function translate() {
    if (!value.front.trim()) return;
    setTranslating(true);
    setTranslateErr(null);
    try {
      const hints = value.grammar_hints ?? [];
      const r = await enrichCard({
        front: value.front.trim(),
        language: (value.language as any) || undefined,
        card_type: value.card_type,
        back_language: backLang,
        hint_patterns: hints.filter((h) => h.pattern && !h.explanation).map((h) => h.pattern),
      });
      // "(zu + Person)" typed into the front moves to the grammar hints, and
      // hints without an explanation get one. Existing explanations are kept.
      const hintPatch: Partial<DraftCard> = {};
      if (r.grammar_hints?.length) {
        const merged = hints.map((h) => {
          const got = r.grammar_hints!.find((g) => g.pattern === h.pattern);
          return !h.explanation && got ? { ...h, explanation: got.explanation } : h;
        });
        for (const g of r.grammar_hints) {
          // The learner's own wording for the same structure is enough.
          const topic = topicForHint(g.pattern);
          if (!merged.some((h) => h.pattern === g.pattern || (topic && topicForHint(h.pattern) === topic))) {
            merged.push(g);
          }
        }
        hintPatch.grammar_hints = merged;
        if (r.front) hintPatch.front = r.front;
      }
      // The part of speech comes back detected; the caller's guess was only a
      // hint. Sentence/grammar cards keep the type the user deliberately chose.
      if (isPerfekt) {
        // The answer is the verb's own Perfekt form, not a translation.
        onChange({
          ...value,
          ...hintPatch,
          back: r.back || value.back,
          example: r.example || value.example,
          notes: r.notes || value.notes,
        });
        return;
      }
      const detected = isWordType(value.card_type) && r.card_type ? r.card_type : value.card_type;
      onChange({
        ...value,
        ...hintPatch,
        card_type: detected,
        back: r.back || value.back,
        reading: r.reading || value.reading,
        article: r.article && r.article !== "none" ? r.article : value.article,
        // Plural form is only meaningful for vocab nouns.
        plural: detected === "vocab" ? r.plural || value.plural : value.plural,
        // A sentence card is its own example — don't add a separate one.
        example: isSentence || isConnector ? "" : r.example || value.example,
      });
    } catch (err) {
      setTranslateErr(err instanceof Error ? err.message : t("cardEditor.errTranslate"));
    } finally {
      setTranslating(false);
    }
  }

  async function colourGenders() {
    if (!value.front.trim()) return;
    setAnalyzing(true);
    setTranslateErr(null);
    try {
      const r = await analyzeGerman(value.front.trim());
      onChange({ ...value, genders: r.nouns });
    } catch (err) {
      setTranslateErr(err instanceof Error ? err.message : t("cardEditor.errAnalysis"));
    } finally {
      setAnalyzing(false);
    }
  }

  // AI-fill the verb's conjugations (and the meaning if it's still empty).
  async function fillConjugations() {
    if (!value.front.trim()) return;
    setConjugating(true);
    setTranslateErr(null);
    try {
      const r = await conjugateVerb({
        front: value.front.trim(),
        language: (value.language as any) || undefined,
        back_language: backLang,
      });
      onChange({
        ...value,
        conjugations: r.conjugations.length ? r.conjugations : value.conjugations,
        back: value.back || r.back,
      });
    } catch (err) {
      setTranslateErr(err instanceof Error ? err.message : t("cardEditor.errConjugate"));
    } finally {
      setConjugating(false);
    }
  }

  const hints = value.grammar_hints ?? [];
  const setHints = (rows: GrammarHint[]) => set("grammar_hints", rows);
  const updateHint = (i: number, key: keyof GrammarHint, v: string) =>
    setHints(hints.map((h, j) => (j === i ? { ...h, [key]: v } : h)));

  const wo: WordOrder = {
    group: "pos0", connector: "", verb: "", clause1: "", clause2: "", join: "",
    ...((value.word_order ?? {}) as Partial<WordOrder>),
  };
  const setWo = (key: keyof WordOrder, v: string) => set("word_order", { ...wo, [key]: v });

  const setConj = (rows: Conjugation[]) => set("conjugations", rows);
  const addConjRow = () => setConj([...value.conjugations, { tense: "", form: "", meaning: "" }]);
  const updateConjRow = (i: number, key: keyof Conjugation, v: string) =>
    setConj(value.conjugations.map((r, j) => (j === i ? { ...r, [key]: v } : r)));
  const removeConjRow = (i: number) => setConj(value.conjugations.filter((_, j) => j !== i));

  return (
    <div className={`cardeditor ${compact ? "cardeditor--compact" : ""}`}>
      <div className="cardeditor__row">
        <select
          className="input input--sm"
          value={value.card_type}
          onChange={(e) => set("card_type", e.target.value as CardType)}
        >
          {CARD_TYPES.map((type) => (
            <option key={type} value={type}>{t(`deckCards.type.${type}`)}</option>
          ))}
        </select>
        {showArticle && (
          <select
            className={`input input--sm art-select art-select--${value.article}`}
            value={value.article}
            onChange={(e) => set("article", e.target.value as Article)}
            title={t("cardEditor.articleTitle")}
          >
            {ARTICLES.map((a) => (
              <option key={a} value={a}>{a === "none" ? t("cardEditor.noArticle") : a}</option>
            ))}
          </select>
        )}
        <div className="cardeditor__tools">
          {showColourGenders && (
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={colourGenders}
              disabled={analyzing || !value.front.trim()}
              title={t("cardEditor.colourGendersTitle")}
            >
              {analyzing
                ? t("cardEditor.analysing")
                : value.genders.length
                  ? t("cardEditor.coloured", { count: value.genders.length })
                  : t("cardEditor.colourGenders")}
            </button>
          )}
          {/* A grouped card's front is a title: there is nothing to translate. */}
          {!forms && <div className="translate-group" title={t("cardEditor.backLangTitle")}>
            <select
              className="input input--sm translate-group__lang"
              value={backLang}
              onChange={(e) => {
                setBackLang(e.target.value);
                setTranslateLang(e.target.value);
              }}
            >
              {TRANSLATE_LANGS.map((l) => (
                <option key={l} value={l}>{languageName(l, i18n.language)}</option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn--ghost btn--sm translate-group__btn"
              onClick={translate}
              disabled={translating || !value.front.trim()}
              title={t("cardEditor.translateTitle")}
            >
              {translating ? t("cardEditor.translating") : t("cardEditor.translate")}
            </button>
          </div>}
        </div>
      </div>

      <label className="cardeditor__field">
        <span>{t(forms ? "cardEditor.formsTitleLabel" : value.card_type === "grammar" ? "cardEditor.promptLabel" : "cardEditor.frontLabel")}</span>
        <div className="cardeditor__inline cardeditor__inline--top">
          <textarea
            className="input cardeditor__text"
            rows={2}
            value={value.front}
            onChange={(e) => onFrontChange(e.target.value)}
            onBlur={onFrontBlur}
            placeholder={showArticle ? t("cardEditor.frontPlaceholder") : ""}
          />
          <SpeakButton text={value.front} lang={value.language} title={t("cardEditor.hearFront")} />
        </div>
        {showColourGenders && value.genders.length > 0 && (
          <div className="cardeditor__cases">
            <CaseTable items={value.genders} />
          </div>
        )}
      </label>

      {(isWord || (value.synonyms?.length ?? 0) > 0) && (
        <SynonymsInput value={value.synonyms ?? []} onChange={(v) => set("synonyms", v)} />
      )}

      <label className="cardeditor__field">
        <span>{t(forms ? "cardEditor.notesLabel" : value.card_type === "grammar" ? "cardEditor.answerLabel" : "cardEditor.backLabel")}</span>
        <textarea
          className="input cardeditor__text"
          rows={2}
          dir="auto"
          value={value.back}
          onChange={(e) => set("back", e.target.value)}
          placeholder={isPerfekt ? "habe … gekauft" : ""}
        />
        {isPerfekt && <small className="cardeditor__hint">{t("cardEditor.perfektBackHint")}</small>}
      </label>

      {(forms || (value.card_type === "grammar" && !value.table)) && (
        <FormsEditor value={value} onChange={onChange} />
      )}

      {isConnector && (
        <div className="cardeditor__field">
          <span>{t("cardEditor.wordOrderLabel")}</span>
          <div className="wo-editor">
            <select
              className="input input--sm"
              value={wo.group}
              onChange={(e) => setWo("group", e.target.value as WordOrderGroup)}
            >
              {(["pos0", "pos1", "sub"] as const).map((g) => (
                <option key={g} value={g}>{t(`cardFace.wo_${g}`)}</option>
              ))}
            </select>
            <input
              className="input input--sm"
              dir="ltr"
              value={wo.connector}
              onChange={(e) => setWo("connector", e.target.value)}
              placeholder={t("cardEditor.woConnector")}
            />
            <input
              className="input input--sm"
              dir="ltr"
              value={wo.verb}
              onChange={(e) => setWo("verb", e.target.value)}
              placeholder={t("cardEditor.woVerb")}
            />
          </div>
          <div className="wo-editor">
            <input
              className="input input--sm"
              dir="ltr"
              value={wo.clause1}
              onChange={(e) => setWo("clause1", e.target.value)}
              placeholder="Ich bin müde."
            />
            <input
              className="input input--sm wo-editor__join"
              dir="ltr"
              value={wo.join}
              onChange={(e) => setWo("join", e.target.value)}
              placeholder={wo.connector || "deshalb"}
            />
            <input
              className="input input--sm"
              dir="ltr"
              value={wo.clause2}
              onChange={(e) => setWo("clause2", e.target.value)}
              placeholder="Ich gehe früh schlafen."
            />
          </div>
          <small className="cardeditor__hint">{t("cardEditor.wordOrderHint")}</small>
        </div>
      )}

      {hasReading && (
        <label className="cardeditor__field">
          <span>{t("cardEditor.readingLabel")}</span>
          <div className="cardeditor__inline">
            <input
              className="input mono"
              value={value.reading}
              onChange={(e) => set("reading", e.target.value)}
              placeholder="/ˈtɪʃ/"
            />
            <SpeakButton text={value.front} lang={value.language} title={t("cardEditor.hearPronunciation")} />
          </div>
        </label>
      )}

      {value.card_type === "vocab" && (
        <label className="cardeditor__field">
          <span>{t("cardEditor.pluralLabel")}</span>
          <div className="cardeditor__inline">
            <input
              className="input"
              value={value.plural}
              onChange={(e) => set("plural", e.target.value)}
              placeholder={t("cardEditor.pluralPlaceholder")}
            />
            <SpeakButton text={value.plural} lang={value.language} title={t("cardEditor.hearPlural")} />
          </div>
        </label>
      )}

      {translateErr && <p className="auth__error">{translateErr}</p>}

      {!compact && (
        <>
          {/* Also shown for a non-verb card that still carries conjugations, so
            * stale rows stay visible and can be deleted rather than lingering
            * invisibly on the card. */}
          {(isVerb || value.conjugations.length > 0) && (
            <div className="cardeditor__field">
              <div className="cardeditor__conjhead">
                <span>{t("cardEditor.conjugationsLabel")}</span>
                {isVerb && (
                  <button
                    type="button"
                    className="btn btn--ghost btn--sm"
                    onClick={fillConjugations}
                    disabled={conjugating || !value.front.trim()}
                    title={t("cardEditor.fillConjTitle")}
                  >
                    {conjugating ? t("cardEditor.filling") : t("cardEditor.fillConj")}
                  </button>
                )}
              </div>
              {value.conjugations.length > 0 && (
                <div className="conjeditor">
                  {value.conjugations.map((row, i) => (
                    <div key={i} className="conjeditor__row">
                      <input
                        className="input input--sm conjeditor__tense"
                        value={row.tense}
                        title={row.tense}
                        onChange={(e) => updateConjRow(i, "tense", e.target.value)}
                        placeholder={t("cardEditor.tense")}
                      />
                      <div className="conjeditor__form">
                        <input
                          className="input input--sm"
                          value={row.form}
                          title={row.form}
                          onChange={(e) => updateConjRow(i, "form", e.target.value)}
                          placeholder={t("cardEditor.form")}
                        />
                        <SpeakButton text={row.form} lang={value.language} small title={t("cardEditor.hearForm")} />
                      </div>
                      <input
                        className="input input--sm conjeditor__meaning"
                        dir="auto"
                        value={row.meaning}
                        title={row.meaning}
                        onChange={(e) => updateConjRow(i, "meaning", e.target.value)}
                        placeholder={t("cardEditor.meaning")}
                      />
                      <button
                        type="button"
                        className="conjeditor__del"
                        onClick={() => removeConjRow(i)}
                        title={t("cardEditor.removeRow")}
                        aria-label={t("cardEditor.removeRow")}
                      >
                        ✕
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <button type="button" className="btn btn--ghost btn--sm conjeditor__add" onClick={addConjRow}>
                {t("cardEditor.addRow")}
              </button>
            </div>
          )}
          {/* A sentence card is itself the example — no separate Example field. */}
          {!isSentence && !isConnector && (
            <label className="cardeditor__field">
              <span>{t("cardEditor.exampleLabel")}</span>
              <div className="cardeditor__inline cardeditor__inline--top">
                <textarea
                  className="input cardeditor__text"
                  rows={2}
                  dir="auto"
                  value={value.example}
                  onChange={(e) => set("example", e.target.value)}
                  placeholder={t("cardEditor.examplePlaceholder")}
                />
                <SpeakButton text={value.example} lang={value.language} title={t("cardEditor.hearExample")} />
              </div>
            </label>
          )}
          <div className="cardeditor__field">
            <span>{t("cardEditor.grammarHintsLabel")}</span>
            {hints.map((h, i) => (
              <div key={i} className="grammarhint__row">
                <input
                  className="input input--sm"
                  dir="ltr"
                  value={h.pattern}
                  onChange={(e) => updateHint(i, "pattern", e.target.value)}
                  placeholder="zu + Person"
                />
                <input
                  className="input input--sm"
                  dir="auto"
                  value={h.explanation}
                  onChange={(e) => updateHint(i, "explanation", e.target.value)}
                  placeholder={t("cardEditor.grammarHintExplanation")}
                />
                <button
                  type="button"
                  className="conjeditor__del"
                  onClick={() => setHints(hints.filter((_, j) => j !== i))}
                  title={t("cardEditor.removeRow")}
                  aria-label={t("cardEditor.removeRow")}
                >
                  ✕
                </button>
              </div>
            ))}
            <button
              type="button"
              className="btn btn--ghost btn--sm conjeditor__add"
              onClick={() => setHints([...hints, { pattern: "", explanation: "" }])}
            >
              {t("cardEditor.addGrammarHint")}
            </button>
            {hints.some((h) => h.pattern && !h.explanation) && (
              <small className="cardeditor__hint">{t("cardEditor.grammarHintTip")}</small>
            )}
          </div>
          {(value.card_type === "grammar" || isPerfekt) && (
            <label className="cardeditor__field">
              <span>{t(isPerfekt ? "cardEditor.meaningLabel" : "cardEditor.notesLabel")}</span>
              <input className="input" value={value.notes} onChange={(e) => set("notes", e.target.value)} />
            </label>
          )}
          <label className="cardeditor__field">
            <span>{t("cardEditor.tagsLabel")}</span>
            <input
              className="input"
              value={value.tags.join(", ")}
              onChange={(e) =>
                set("tags", e.target.value.split(",").map((t) => t.trim()).filter(Boolean))
              }
            />
          </label>
        </>
      )}
    </div>
  );
}
