import { useTranslation } from "react-i18next";

import { UI_LANGUAGES, type UiLanguage } from "../i18n";

/** Which language to read Learn topics in, apart from the interface language. */
export default function TopicLanguageSelect({ value, onChange }: { value: UiLanguage; onChange: (next: UiLanguage) => void }) {
  const { t } = useTranslation();
  return (
    <label className="topic__lang">
      <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden>
        <path
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          d="M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18"
        />
      </svg>
      <select
        className="topic__langselect"
        aria-label={t("learn.readIn")}
        value={value}
        onChange={(e) => onChange(e.target.value as UiLanguage)}
      >
        {UI_LANGUAGES.map((l) => (
          <option key={l.code} value={l.code} lang={l.code}>
            {l.name}
          </option>
        ))}
      </select>
    </label>
  );
}
