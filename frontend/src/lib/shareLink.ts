/**
 * Share links: `/d/<token>` for a deck, `/p/<token>` for a podcast folder.
 * Opening one signed in adds the thing to your own (pages/JoinShared). A visitor
 * has to sign in first, maybe go through the whole welcome flow too, so the link
 * waits here until they are through.
 */

import { linkOrigin } from "./site";

export type ShareKind = "deck" | "folder";

const PREFIX: Record<ShareKind, string> = { deck: "/d/", folder: "/p/" };
const KEY = "nemo-anki.pendingShare";
/** Long enough to fetch a code from e-mail, short enough that someone who gave
 * up isn't sent there days later. */
const TTL_MS = 60 * 60 * 1000;

function sharePath(kind: ShareKind, token: string): string {
  return PREFIX[kind] + encodeURIComponent(token);
}

export function shareUrl(kind: ShareKind, token: string): string {
  return linkOrigin() + sharePath(kind, token);
}

/** A share link is a key: whoever has it can use it. Keep it out of analytics. */
export function withoutShareToken(url: string): string {
  return url.replace(/\/([dp])\/[^/?#]+/, "/$1/:token");
}

export function rememberPendingShare(kind: ShareKind, token: string) {
  try {
    localStorage.setItem(KEY, JSON.stringify({ kind, token, at: Date.now() }));
  } catch {
    /* storage unavailable: they open the link again after signing in */
  }
}

export function clearPendingShare() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}

/** Where to go after signing in / the welcome flow, if a link is waiting. */
export function pendingSharePath(): string | null {
  try {
    const { kind, token, at } = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return (kind === "deck" || kind === "folder") && token && Date.now() - at < TTL_MS
      ? sharePath(kind, token)
      : null;
  } catch {
    return null;
  }
}
