/** The interface languages: the one list everything else reads.
 *
 * To add a language:
 *  1. write `<code>.json` next to this file (`npm run check:i18n -- <code>`
 *     says what is missing),
 *  2. add its line here,
 *  3. add its code to UI_LANGUAGES in backend/apps/accounts/languages.py.
 *
 * This is only what the app is written in. What someone learns or already
 * understands is lib/languages.ts, and must not be derived from this list.
 *
 * Adding one also needs every Learn topic in it, or the build fails: see
 * docs/LEARN_TOPICS.md, "Every interface language". */
export const UI_LANGUAGES = [
  { code: "en", name: "English", dir: "ltr", locale: "en-GB" },
  { code: "fa", name: "فارسی", dir: "rtl", locale: "fa-IR" },
  { code: "de", name: "Deutsch", dir: "ltr", locale: "de" },
  { code: "ar", name: "العربية", dir: "rtl", locale: "ar-u-nu-latn" },
  { code: "tr", name: "Türkçe", dir: "ltr", locale: "tr" },
] as const satisfies readonly {
  code: string;
  /** What its speakers call it. */
  name: string;
  dir: "ltr" | "rtl";
  /** For dates and numbers (Intl). */
  locale: string;
}[];

export type UiLanguage = (typeof UI_LANGUAGES)[number]["code"];

export const FALLBACK_LANGUAGE: UiLanguage = "en";

/** The registry entry for a code; English for one we don't have (yet). */
export function uiLanguage(code: string | null | undefined) {
  return UI_LANGUAGES.find((l) => l.code === code) ?? UI_LANGUAGES[0];
}

/** The first of the browser's languages the app is written in ("de-AT" → de). */
export function matchUiLanguage(preferred: readonly string[]): UiLanguage | undefined {
  for (const tag of preferred) {
    const code = tag.toLowerCase().split("-")[0];
    const match = UI_LANGUAGES.find((l) => l.code === code);
    if (match) return match.code;
  }
  return undefined;
}
