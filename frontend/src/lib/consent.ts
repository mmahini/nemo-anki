/**
 * The visitor's answer to "may we collect usage analytics?".
 *
 * Nothing is sent to the analytics service — by the browser pixel
 * (lib/cdp-pixel.ts) or by the backend (core/cdp.py) — until the answer is yes.
 *
 * The answer lives in two places: here, so it works before sign-in, and on the
 * account (`User.analytics_consent`), which the backend checks and which
 * follows the user to other devices. `synced` says whether the account already
 * has this device's answer; reconcileConsent() settles the two after sign-in.
 */
import { useSyncExternalStore } from "react";

const KEY = "nemo-anki.analytics-consent";

type Stored = { granted: boolean; synced: boolean };

function read(): Stored | null {
  try {
    const raw = localStorage.getItem(KEY);
    const parsed = raw ? (JSON.parse(raw) as Partial<Stored>) : null;
    return typeof parsed?.granted === "boolean"
      ? { granted: parsed.granted, synced: parsed.synced === true }
      : null;
  } catch {
    return null;
  }
}

let current: Stored | null = read();
const listeners = new Set<() => void>();

function write(next: Stored | null): void {
  current = next;
  try {
    if (next) localStorage.setItem(KEY, JSON.stringify(next));
    else localStorage.removeItem(KEY);
  } catch {
    // storage blocked — the answer still holds for this page load
  }
  listeners.forEach((fn) => fn());
}

export function subscribeConsent(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

// Another tab answered: follow it.
if (typeof window !== "undefined") {
  window.addEventListener("storage", (e) => {
    if (e.key !== KEY && e.key !== null) return;
    current = read();
    listeners.forEach((fn) => fn());
  });
}

/** true = yes, false = no, null = not asked yet (treated as no). */
export function analyticsConsent(): boolean | null {
  return current ? current.granted : null;
}

export function useAnalyticsConsent(): boolean | null {
  return useSyncExternalStore(subscribeConsent, analyticsConsent);
}

/** Record an answer. `synced` once the account has it too. */
export function setAnalyticsConsent(granted: boolean, synced = false): void {
  if (current?.granted === granted && current.synced === synced) return;
  write({ granted, synced });
}

/** Sign-out: a yes belongs to the person who gave it, so whoever uses this
 * device next is asked again. A no is kept — keeping it shares nothing. */
export function forgetGrantedConsent(): void {
  if (current?.granted) write(null);
}

/** Is there an answer here the account doesn't have yet? */
export function hasUnsyncedConsent(): boolean {
  return current !== null && !current.synced;
}

/** Settle this device's answer with the account's. Returns the value that
 * still has to be saved on the account, or null when there's nothing to do.
 * A refusal always wins; a yes only fills in an account never asked. */
export function reconcileConsent(account: boolean | null | undefined): boolean | null {
  const local = current;
  if (local && !local.synced && local.granted !== account) {
    if (!local.granted || account == null) return local.granted;
  }
  if (account != null) setAnalyticsConsent(account, true);
  else if (local?.synced) return local.granted;
  return null;
}
