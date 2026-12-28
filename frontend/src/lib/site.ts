/** The app's main domain. Links people share always point here. */
export const CANONICAL_ORIGIN = "https://anki.nemowise.com";

/** The old domain. It only sends people on to the main one (see below). */
export const LEGACY_HOST = "anki.nemoapps.xyz";

/** Every other address the production app answers on. */
const OTHER_HOSTS = [LEGACY_HOST, "nemo-anki.vercel.app", "nemo-anki-frontend.onrender.com"];

/** The origin to build shareable links with: the main domain in production, and
 * the current one anywhere else, so links made in local dev open locally. */
export function linkOrigin(): string {
  return OTHER_HOSTS.includes(window.location.hostname) ? CANONICAL_ORIGIN : window.location.origin;
}

/** Whether to send this visit from the old domain to the same page on the main
 * one. That includes signed-in visitors: the session is stored per domain, so
 * they sign in once more over there.
 *
 * The one exception is someone signed in who opens the app they installed from
 * the old domain. Sent away, it would show the new site inside a browser bar on
 * every start. A shared link that opens in it still goes to the main domain. */
export function leavesLegacyDomain(visit: {
  hostname: string;
  pathname: string;
  signedIn: boolean;
  installed: boolean;
}): boolean {
  if (visit.hostname !== LEGACY_HOST) return false;
  const sharedLink = /^\/[dp]\//.test(visit.pathname);
  return sharedLink || !(visit.signedIn && visit.installed);
}
