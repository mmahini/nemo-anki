/**
 * Deck share links: `/d/<token>`. Opening one signed in adds the deck to your
 * list (pages/JoinDeck). A visitor has to sign in first, maybe go through the
 * whole welcome flow too, so the token waits here until they are through.
 */

const KEY = "nemo-anki.pendingDeck";
/** Long enough to fetch a code from e-mail, short enough that someone who gave
 * up isn't sent to a deck days later. */
const TTL_MS = 60 * 60 * 1000;

export function deckLinkPath(token: string): string {
  return `/d/${encodeURIComponent(token)}`;
}

export function deckLinkUrl(token: string): string {
  return window.location.origin + deckLinkPath(token);
}

export function rememberPendingDeck(token: string) {
  try {
    localStorage.setItem(KEY, JSON.stringify({ token, at: Date.now() }));
  } catch {
    /* storage unavailable: they open the link again after signing in */
  }
}

export function clearPendingDeck() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}

/** Where to go after signing in / the welcome flow, if a deck is waiting. */
export function pendingDeckPath(): string | null {
  try {
    const { token, at } = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return token && Date.now() - at < TTL_MS ? deckLinkPath(token) : null;
  } catch {
    return null;
  }
}
