/**
 * The deck the user last added cards to, shared by every "add to deck" picker
 * (podcast word/sentence sheet, Import). Kept per user in localStorage, so it
 * survives reloads and differs between accounts on one browser. Callers check
 * the id against the user's current decks and fall back when it is gone.
 */

const LEGACY_KEYS = ["podcasts.lastDeck", "nemo-anki.importDeck"];

const keyFor = (userId: number | null | undefined) => `nemo-anki.lastDeck.${userId ?? "anon"}`;

export function readLastDeck(userId: number | null | undefined): number | null {
  try {
    for (const key of [keyFor(userId), ...LEGACY_KEYS]) {
      const v = Number(localStorage.getItem(key));
      if (v > 0) return v;
    }
  } catch {
    /* storage unavailable */
  }
  return null;
}

export function saveLastDeck(userId: number | null | undefined, deckId: number): void {
  try {
    localStorage.setItem(keyFor(userId), String(deckId));
  } catch {
    /* storage unavailable */
  }
}
