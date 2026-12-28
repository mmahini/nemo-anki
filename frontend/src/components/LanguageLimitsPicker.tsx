import { useTranslation } from "react-i18next";

import type { DailyLimits } from "../auth/api";
import { RECOMMENDED_LIMITS, type LimitsByLanguage } from "../lib/dailyLimits";
import { limitLanguageName } from "../lib/languages";
import DailyLimitsPicker from "./DailyLimitsPicker";

/** How much to study a day in each of these languages. Shared by onboarding and
 * the one-time question. A language missing from `value` shows our suggestion. */
export default function LanguageLimitsPicker({
  languages,
  value,
  onChange,
}: {
  languages: string[];
  value: LimitsByLanguage;
  onChange: (language: string, limits: DailyLimits) => void;
}) {
  const { t, i18n } = useTranslation();
  return (
    <div className="langlimits">
      {languages.map((language, i) => (
        <section className="langlimits__item" key={language}>
          <h2 className="langlimits__name">{limitLanguageName(language, i18n.language, t)}</h2>
          {/* The explanations are the same for every language: once is enough. */}
          <DailyLimitsPicker
            hints={i === 0}
            value={value[language] ?? RECOMMENDED_LIMITS}
            onChange={(limits) => onChange(language, limits)}
          />
        </section>
      ))}
    </div>
  );
}
