import type { WordOrder } from "../auth/api";

/** One box of the word-order strip. `pos` is the slot label: a position
 * number, "…" for the rest of the clause, or "start"/"end" (translated by
 * the caller) for a subordinate clause. */
export type Slot = { pos: string; text: string; kind: "conn" | "verb" | "plain" | "clause" };

/** The full sentence cut into runs, for highlighting the connector and verb. */
export type Segment = { text: string; kind: "conn" | "verb" | "plain" };

export type WordOrderView = {
  segments: Segment[];
  /** The connector's clause, slot by slot. */
  slots: Slot[];
  /** "Wenn ich Zeit habe, besuche ich …": the main clause after a leading
   * subordinate clause, where the whole Nebensatz is Position 1. */
  main: Slot[] | null;
};

const LETTER = "A-Za-zÄÖÜäöüß";
const PRONOUNS = new Set(["ich", "du", "er", "sie", "es", "wir", "ihr", "man"]);
const DETERMINERS = new Set([
  "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer",
  "mein", "meine", "dein", "deine", "sein", "seine", "ihre", "unser", "unsere",
  "euer", "eure", "kein", "keine", "dieser", "diese", "dieses",
]);

export function isWordOrder(wo: unknown): wo is WordOrder {
  return !!wo && typeof wo === "object" && "group" in wo && "connector" in wo && !!(wo as WordOrder).connector;
}

function escapeRe(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Whole-word, case-insensitive search: [start, end) or null. */
function findWord(text: string, word: string, from = 0): [number, number] | null {
  if (!word.trim()) return null;
  const re = new RegExp(`(^|[^${LETTER}])(${escapeRe(word.trim())})(?=[^${LETTER}]|$)`, "gi");
  re.lastIndex = from;
  const m = re.exec(text);
  if (!m) return null;
  const start = m.index + m[1].length;
  return [start, start + m[2].length];
}

/** How many leading words make up the subject: "ich" one, "meine Frau" two. */
function subjectLength(words: string[]): number {
  if (words.length >= 2 && DETERMINERS.has(words[0].toLowerCase())) return 2;
  return words.length ? 1 : 0;
}

function words(text: string): string[] {
  return text.trim().split(/\s+/).filter(Boolean);
}

/** Split off sentence-final punctuation ("schlafen." -> "schlafen"). */
function stripEnd(text: string): string {
  return text.trim().replace(/[.!?]+$/, "").trim();
}

/** Cut a connector sentence into its highlighted runs and slot strip.
 * Returns null when the connector isn't in the sentence. */
export function wordOrderView(sentence: string, wo: WordOrder): WordOrderView | null {
  const c = findWord(sentence, wo.connector);
  if (!c) return null;
  const before = sentence.slice(0, c[0]);
  const conn = sentence.slice(c[0], c[1]);
  const rest = sentence.slice(c[1]);
  const v = findWord(rest, wo.verb);

  if (!v) {
    return {
      segments: [
        { text: before, kind: "plain" },
        { text: conn, kind: "conn" },
        { text: rest, kind: "plain" },
      ],
      slots: [
        { pos: wo.group === "pos0" ? "0" : wo.group === "pos1" ? "1" : "start", text: conn, kind: "conn" },
        { pos: "…", text: stripEnd(rest), kind: "plain" },
      ],
      main: null,
    };
  }

  const between = rest.slice(0, v[0]);
  const verb = rest.slice(v[0], v[1]);
  let tail = rest.slice(v[1]);
  const segments: Segment[] = [
    { text: before, kind: "plain" },
    { text: conn, kind: "conn" },
    { text: between, kind: "plain" },
    { text: verb, kind: "verb" },
    { text: tail, kind: "plain" },
  ];

  let main: Slot[] | null = null;
  if (wo.group === "sub" && !before.trim() && tail.trim().startsWith(",")) {
    // Leading Nebensatz: it fills Position 1, so the main verb is next.
    const mainWords = words(stripEnd(tail.trim().slice(1)));
    if (mainWords.length) {
      main = [
        { pos: "1", text: `${conn} … ${verb}`, kind: "clause" },
        { pos: "2", text: mainWords[0], kind: "verb" },
      ];
      if (mainWords.length > 1) main.push({ pos: "…", text: mainWords.slice(1).join(" "), kind: "plain" });
    }
    tail = "";
  } else if (wo.group === "sub") {
    // Anything after the verb (rare) belongs to the main clause.
    tail = "";
  }

  const mid = stripEnd(between);
  const after = words(stripEnd(tail));
  const slots: Slot[] = [];
  if (wo.group === "pos0") {
    slots.push({ pos: "0", text: conn, kind: "conn" });
    if (mid) slots.push({ pos: "1", text: mid, kind: "plain" });
    slots.push({ pos: "2", text: verb, kind: "verb" });
    if (after.length) slots.push({ pos: "…", text: after.join(" "), kind: "plain" });
  } else if (wo.group === "pos1") {
    slots.push({ pos: "1", text: conn, kind: "conn" });
    if (mid) slots.push({ pos: "…", text: mid, kind: "plain" });
    slots.push({ pos: "2", text: verb, kind: "verb" });
    const n = PRONOUNS.has(after[0]?.toLowerCase() ?? "") ? 1 : subjectLength(after);
    if (n) slots.push({ pos: "3", text: after.slice(0, n).join(" "), kind: "plain" });
    if (after.length > n) slots.push({ pos: "…", text: after.slice(n).join(" "), kind: "plain" });
  } else {
    slots.push({ pos: "start", text: conn, kind: "conn" });
    if (mid) slots.push({ pos: "…", text: mid, kind: "plain" });
    slots.push({ pos: "end", text: verb, kind: "verb" });
  }
  return { segments, slots, main };
}

/** "Wenn …" when the sentence opens with its connector, else null — the
 * front then says to start with it. */
export function leadingConnector(sentence: string, wo: WordOrder): string | null {
  const c = findWord(sentence, wo.connector);
  if (!c || sentence.slice(0, c[0]).trim()) return null;
  return sentence.slice(c[0], c[1]);
}
