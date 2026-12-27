import { useEffect, useState } from "react";
import i18n, { type TFunction } from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./en.json";
import { FALLBACK_LANGUAGE, matchUiLanguage, uiLanguage, type UiLanguage } from "./languages";

export * from "./languages";

// English is always there, as the fallback. The others load when needed, so
// nobody downloads four languages they don't read.
const files = import.meta.glob<{ default: Record<string, unknown> }>(["./*.json", "!./en.json"]);

i18n.use(initReactI18next).init({
  resources: { en: { translation: en } },
  lng: FALLBACK_LANGUAGE,
  fallbackLng: FALLBACK_LANGUAGE,
  interpolation: { escapeValue: false },
});

const DEVICE_KEY = "nemo-anki.uiLanguage";

/** The language to start in: the last one used on this device, else the
 * browser's. A signed-in user's saved choice takes over in AuthContext. */
export function startLanguage(): UiLanguage {
  try {
    const last = localStorage.getItem(DEVICE_KEY);
    if (last) return uiLanguage(last).code;
  } catch {
    // storage blocked
  }
  return matchUiLanguage(navigator.languages ?? [navigator.language]) ?? FALLBACK_LANGUAGE;
}

// A page written in one fixed language (see useDocumentLanguage).
let pageLanguage: UiLanguage | null = null;

function markDocument() {
  const { code, dir } = uiLanguage(pageLanguage ?? i18n.language);
  document.documentElement.setAttribute("dir", dir);
  document.documentElement.setAttribute("lang", code);
}
i18n.on("languageChanged", markDocument);

async function loadLanguage(code: UiLanguage) {
  if (i18n.hasResourceBundle(code, "translation")) return;
  i18n.addResourceBundle(code, "translation", (await files[`./${code}.json`]()).default);
}

let latest: UiLanguage | null = null;

/** Switch the whole interface. Rejects when the language can't be loaded
 * (offline on first use); the app then stays in the language it was in.
 * `remember: false` is for a guess, which must not look like a choice later. */
export async function applyLanguage(lang: string, { remember = true } = {}): Promise<void> {
  const { code } = uiLanguage(lang);
  latest = code;
  await loadLanguage(code);
  // A slower, older request must not undo a newer choice.
  if (latest !== code) return;
  if (i18n.language !== code) await i18n.changeLanguage(code);
  if (!remember) return;
  try {
    localStorage.setItem(DEVICE_KEY, code);
  } catch {
    // storage blocked: the choice still holds for this page load
  }
}

/** For a page that exists in fewer languages than the app: its direction and
 * `lang` follow the page while it is open, not the interface. Returns `t` in
 * the page's language. */
export function usePageLanguage(code: UiLanguage): TFunction {
  const [, setLoaded] = useState<UiLanguage | null>(null);
  useEffect(() => {
    let left = false;
    pageLanguage = code;
    markDocument();
    // Draw again once the texts are here; until then they show in English.
    loadLanguage(code).then(() => !left && setLoaded(code), () => {});
    return () => {
      left = true;
      pageLanguage = null;
      markDocument();
    };
  }, [code]);
  return i18n.getFixedT(code);
}

export default i18n;
