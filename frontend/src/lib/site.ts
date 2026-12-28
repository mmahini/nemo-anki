/** The app's main domain. Links people share always point here. */
export const CANONICAL_ORIGIN = "https://anki.nemowise.com";

/** The old domain. Signed-in users can still be on it (see main.tsx). */
export const LEGACY_HOST = "anki.nemoapps.xyz";

/** Every other address the production app answers on. */
const OTHER_HOSTS = [LEGACY_HOST, "nemo-anki.vercel.app", "nemo-anki-frontend.onrender.com"];

/** The origin to build shareable links with: the main domain in production, and
 * the current one anywhere else, so links made in local dev open locally. */
export function linkOrigin(): string {
  return OTHER_HOSTS.includes(window.location.hostname) ? CANONICAL_ORIGIN : window.location.origin;
}
