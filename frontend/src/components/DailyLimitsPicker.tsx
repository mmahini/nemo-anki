import { useRef } from "react";
import { useTranslation } from "react-i18next";

import { REVIEWS_PER_DAY_CHOICES, type DailyLimits } from "../auth/api";
import { NEW_PER_DAY_CHOICES, RECOMMENDED_NEW, recommendedReviews } from "../lib/dailyLimits";

/** One row of numbers to pick from, with our suggestion marked. */
function Choices({
  label,
  hint,
  choices,
  value,
  recommended,
  onPick,
}: {
  label: string;
  hint?: string;
  choices: readonly number[];
  value: number;
  recommended: number;
  onPick: (n: number) => void;
}) {
  const { t } = useTranslation();
  // A number set elsewhere (Settings takes any) still has to show as the choice.
  const all = choices.includes(value) ? choices : [...choices, value].sort((a, b) => a - b);
  return (
    <fieldset className="langpick__group">
      <legend className="langpick__legend">{label}</legend>
      {hint && <p className="langpick__hint">{hint}</p>}
      <div className="langpick__chips">
        {all.map((n) => (
          <button
            type="button"
            key={n}
            className={`langchip${n === value ? " langchip--on" : ""}`}
            aria-pressed={n === value}
            onClick={() => onPick(n)}
          >
            {n}
            {n === recommended && <span className="dailypick__tag">{t("dailyLimits.recommended")}</span>}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

/** How much to study a day in one language: new words, and cards in all. */
export default function DailyLimitsPicker({
  value,
  hints = true,
  onChange,
}: {
  value: DailyLimits;
  hints?: boolean;
  onChange: (next: DailyLimits) => void;
}) {
  const { t } = useTranslation();
  // Until they pick the total themselves, it follows the number of new words.
  const ownTotal = useRef(false);

  function pickNew(n: number) {
    const total = ownTotal.current ? value.reviews_per_day : recommendedReviews(n);
    // New words count towards the total, so it can't be the smaller number.
    onChange({ new_per_day: n, reviews_per_day: total < n ? recommendedReviews(n) : total });
  }

  return (
    <div className="langpick">
      <Choices
        label={t("dailyLimits.newLabel")}
        hint={hints ? t("dailyLimits.newHint") : undefined}
        choices={NEW_PER_DAY_CHOICES}
        value={value.new_per_day}
        recommended={RECOMMENDED_NEW}
        onPick={pickNew}
      />
      <Choices
        label={t("dailyLimits.totalLabel")}
        hint={hints ? t("dailyLimits.totalHint") : undefined}
        choices={REVIEWS_PER_DAY_CHOICES.filter((n) => n >= value.new_per_day)}
        value={value.reviews_per_day}
        recommended={recommendedReviews(value.new_per_day)}
        onPick={(n) => {
          ownTotal.current = true;
          onChange({ ...value, reviews_per_day: n });
        }}
      />
    </div>
  );
}
