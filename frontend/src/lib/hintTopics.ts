import { findTopic, type Topic } from "./topics";

/** Grammar hints that name a structure one of the Learn topics explains.
 * The import adds "zu + Infinitiv" hints itself (backend
 * apps/imports/zu_infinitive.py); learners write their own variants
 * ("vergessen + zu + Inf."), so this matches the idea, not one spelling.
 * Separable verbs ("auf + machen", backend apps/imports/separable_verbs.py)
 * are a first part + a lowercase infinitive and nothing else, so
 * "zu + Person" and "warten + auf" stay out. */
const RULES: { test: RegExp; language: string; slug: string }[] = [
  {
    test: /\bzu\b.*\binf|\binf\w*\.?\s*(mit|with|\+)\s*zu\b|\b(um|ohne|statt)\b\W*zu\b/i,
    language: "de",
    slug: "infinitive-zu",
  },
  {
    test: /^(ab|an|auf|aus|bei|da|dar|durch|ein|entgegen|fern|fertig|fest|fort|frei|heim|(her|hin|r)(auf|aus|ein|unter|über)|her|herum|hin|hoch|kaputt|kennen|krank|leid|los|mit|nach|statt|teil|über|um|unter|voll|vor|vorbei|weg|weiter|wider|wieder|zu|zurück|zusammen)\s*\+\s*[a-zäöüß]+n$/,
    language: "de",
    slug: "separable-verbs",
  },
];

/** The halves of a separable verb named by a hint: "auf + machen". */
export function separableParts(pattern: string): { prefix: string; base: string } | undefined {
  if (topicForHint(pattern)?.slug !== "separable-verbs") return undefined;
  const [prefix, base] = pattern.split("+").map((x) => x.trim());
  return { prefix, base };
}

export function topicForHint(pattern: string): Topic | undefined {
  const rule = RULES.find((r) => r.test.test(pattern));
  return rule && findTopic(rule.language, rule.slug);
}
