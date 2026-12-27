import { findTopic, type Topic } from "./topics";

/** Grammar hints that name a structure one of the Learn topics explains.
 * The import adds "zu + Infinitiv" hints itself (backend
 * apps/imports/zu_infinitive.py); learners write their own variants
 * ("vergessen + zu + Inf."), so this matches the idea, not one spelling. */
const RULES: { test: RegExp; language: string; slug: string }[] = [
  {
    test: /\bzu\b.*\binf|\binf\w*\.?\s*(mit|with|\+)\s*zu\b|\b(um|ohne|statt)\b\W*zu\b/i,
    language: "de",
    slug: "infinitive-zu",
  },
];

export function topicForHint(pattern: string): Topic | undefined {
  const rule = RULES.find((r) => r.test.test(pattern));
  return rule && findTopic(rule.language, rule.slug);
}
