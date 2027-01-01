import {
  REVIEWS_PER_DAY_CHOICES,
  updateLanguageLimits,
  type DailyLimits,
  type LanguageLimitRow,
} from "../auth/api";

/** New words a day the picker offers. Settings takes any number. */
export const NEW_PER_DAY_CHOICES = [5, 10, 20, 30, 50, 100];

export const RECOMMENDED_NEW = 20;

/** The whole day's cards that suit this many new ones. Each new word comes back
 * for review several times, so the usual rule is about ten times as many. */
export function recommendedReviews(newPerDay: number): number {
  const choices = REVIEWS_PER_DAY_CHOICES;
  return choices.find((n) => n >= newPerDay * 10) ?? choices[choices.length - 1];
}

export const RECOMMENDED_LIMITS: DailyLimits = {
  new_per_day: RECOMMENDED_NEW,
  reviews_per_day: recommendedReviews(RECOMMENDED_NEW),
};

export type LimitsByLanguage = Record<string, DailyLimits>;

export function limitsByLanguage(rows: LanguageLimitRow[]): LimitsByLanguage {
  return Object.fromEntries(
    rows.map(({ language, limits: { new_per_day, reviews_per_day } }) => [language, { new_per_day, reviews_per_day }]),
  );
}

/** Saves what LanguageLimitsPicker shows for these languages. */
export async function saveLanguageLimits(languages: string[], value: LimitsByLanguage): Promise<void> {
  await Promise.all(languages.map((l) => updateLanguageLimits(l, value[l] ?? RECOMMENDED_LIMITS)));
}
