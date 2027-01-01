import { useState } from "react";
import { useTranslation } from "react-i18next";

import { UI_LANGUAGES, uiLanguage, type UiLanguage } from "../i18n";

/** Also written by the public pages' language menu (public/topics/chrome.js). */
const KEY = "nemo-anki.topicLanguage";

function stored(): UiLanguage | null {
  try {
    const code = localStorage.getItem(KEY);
    return UI_LANGUAGES.find((l) => l.code === code)?.code ?? null;
  } catch {
    return null; // storage blocked
  }
}

/** The language Learn topics are read in: the last one picked on this device,
 * else the interface language (which can land a moment after mount, when the
 * stored user is applied). */
export function useTopicLanguage(): [UiLanguage, (next: UiLanguage) => void] {
  const { i18n } = useTranslation();
  const [picked, setPicked] = useState(stored);
  function pick(next: UiLanguage) {
    setPicked(next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // storage blocked: the choice still holds while the page is open
    }
  }
  return [picked ?? uiLanguage(i18n.language).code, pick];
}
