import { REVIEWS_PER_DAY_CHOICES, type DailyLimits } from "../auth/api";

/** New words a day the picker offers. Settings takes any number per deck. */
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
