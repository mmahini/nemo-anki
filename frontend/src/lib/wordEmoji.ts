import type { Card, DraftCard } from "../auth/api";
import { LIBRARY, SENSES } from "./emojiLibrary";
import { separableParts } from "./hintTopics";

type Lang = "de" | "en";
type Entry = Record<Lang, Map<string, string>>;
let index: Entry | undefined;

const SENSE_KEYS = { de: new Set(Object.keys(SENSES.de)), en: new Set(Object.keys(SENSES.en)) };

function library(): Entry {
  if (index) return index;
  index = { de: new Map(), en: new Map() };
  for (const line of LIBRARY.trim().split("\n")) {
    const [emoji, de = "", en = ""] = line.split("|").map((x) => x.trim());
    for (const w of de.split(",")) if (w.trim()) index.de.set(w.trim(), emoji);
    for (const w of en.split(",")) if (w.trim()) index.en.set(w.trim().toLowerCase(), emoji);
  }
  return index;
}

/** The dictionary form of a front: "der Tisch, -e" -> "Tisch",
 * "to run" -> "run", "sich freuen (über)" stays "sich freuen". */
function headword(front: string, lang: Lang): string {
  const word = front.replace(/\([^()]*\)/g, " ").split(/[,;/=\n]/)[0].replace(/[.!?|·]/g, "").replace(/\s+/g, " ").trim();
  return lang === "de" ? word.replace(/^(der|die|das|ein|eine) /i, "") : word.replace(/^(the|an?|to) /i, "").toLowerCase();
}

const letters = (s: string) => s.replace(/ي/g, "ی").replace(/ك/g, "ک").toLowerCase();

/** Whole words only: "مار" (snake) is not in "بیمار", "ice" not in "nice". */
function mentions(back: string, word: string): boolean {
  const text = ` ${letters(back).replace(/[^\p{L}\p{M}\p{N}-]+/gu, " ")} `;
  return text.includes(` ${letters(word)} `);
}

/** The emoji that shows a word card's meaning, or "" when none clearly does.
 * Worked out from the word each time, so every card has it, old or new,
 * however it was made, and a better library improves all of them. */
export function wordEmoji(card: Card | DraftCard, language: string): string {
  if (card.card_type === "sentence" || card.card_type === "grammar" || card.card_type === "connector") return "";
  if (language !== "de" && language !== "en") return "";
  // Separable verbs already show their own scene.
  if (card.grammar_hints?.some((h) => separableParts(h.pattern))) return "";
  let word = headword(card.front, language);
  if (language === "de" && !library().de.has(word) && !SENSE_KEYS.de.has(word)) word = word.replace(/^sich /, "");
  if (SENSE_KEYS[language].has(word)) {
    return SENSES[language][word].find(([, words]) => words.some((w) => mentions(card.back, w)))?.[0] ?? "";
  }
  // "Müde" typed with a capital still means "müde".
  return library()[language].get(word) ?? library()[language].get(word.toLowerCase()) ?? "";
}
