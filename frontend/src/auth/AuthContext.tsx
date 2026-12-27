import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import type { AuthTokens, AuthUser } from "./api";
import {
  configureAuth,
  fetchMe,
  refreshAccessToken,
  updateMe,
  NetworkError,
  ServerError,
} from "./api";
import { cdpIdentify, cdpReset } from "../lib/cdp-pixel";
import {
  forgetGrantedConsent,
  hasUnsyncedConsent,
  reconcileConsent,
  setAnalyticsConsent,
  useAnalyticsConsent,
} from "../lib/consent";
import { applyLanguage } from "../i18n";

const STORAGE_KEY = "nemo-anki.auth";
const PROACTIVE_REFRESH_MS = 10 * 60 * 1000;

type StoredAuth = AuthTokens & { user: AuthUser };

type AuthContextValue = {
  user: AuthUser | null;
  isLoading: boolean;
  signIn: (payload: StoredAuth, opts?: { isNewUser?: boolean }) => void;
  signOut: () => void;
  refreshUser: () => Promise<void>;
  /** Answer the usage-analytics question, here and on the account. */
  answerAnalytics: (granted: boolean) => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

function loadStored(): StoredAuth | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as StoredAuth) : null;
  } catch {
    return null;
  }
}

function saveStored(payload: StoredAuth) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
}

/** Tokens were refreshed: keep whatever user is stored *now*. The copy from when
 * the session began may be out of date (language, analytics answer…). */
function saveTokens(tokens: AuthTokens, fallback: AuthUser) {
  saveStored({ ...tokens, user: loadStored()?.user ?? fallback });
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setLoading] = useState(true);
  const consent = useAnalyticsConsent();

  const signOut = useCallback(() => {
    localStorage.removeItem(STORAGE_KEY);
    configureAuth({ tokens: null });
    cdpReset(); // Wiser CDP: clear identity for the next user on this device
    forgetGrantedConsent();
    setUser(null);
  }, []);

  const signIn = useCallback(
    // isNewUser stays in the signature for callers (Verify keys its welcome
    // redirect off it) even though the CDP signup event moved server-side.
    (payload: StoredAuth, _opts?: { isNewUser?: boolean }) => {
      saveStored(payload);
      configureAuth({
        tokens: { access: payload.access, refresh: payload.refresh },
        onTokensChange: (updated) => saveTokens(updated, payload.user),
        onAuthFailed: () => signOut(),
      });
      setUser(payload.user);
      // Wiser CDP: `signup` and `login` are both emitted SERVER-side in
      // verify-otp (apps.accounts.views) — everything the backend can see
      // happen is tracked there, beyond the reach of ad-blockers. The pixel
      // keeps only what's inherently client-shaped: page, identify,
      // page_leave, and the sign-out `logout` (there is no logout endpoint).
      // identify is handled by the user effect below (sign-in and restore).
    },
    [signOut],
  );

  const applyUser = useCallback((fresh: AuthUser) => {
    setUser(fresh);
    const stored = loadStored();
    if (stored) saveStored({ ...stored, user: fresh });
  }, []);

  const refreshUser = useCallback(async () => applyUser(await fetchMe()), [applyUser]);

  const answerAnalytics = useCallback(
    async (granted: boolean) => {
      if (granted && user?.analytics_consent === false) {
        // Taking back a refusal has to reach the account first: until then the
        // account's "no" wins. The effect below then updates this device.
        applyUser(await updateMe({ analytics_consent: true }));
      } else {
        // Takes effect here at once; the effect below saves it on the account.
        setAnalyticsConsent(granted);
      }
    },
    [user, applyUser],
  );

  useEffect(() => {
    const stored = loadStored();
    if (!stored) {
      setLoading(false);
      return;
    }
    configureAuth({
      tokens: { access: stored.access, refresh: stored.refresh },
      onTokensChange: (updated) => saveTokens(updated, stored.user),
      onAuthFailed: () => signOut(),
    });

    let cancelled = false;
    (async () => {
      try {
        const fresh = await fetchMe();
        if (!cancelled) {
          setUser(fresh);
          saveStored({ access: stored.access, refresh: stored.refresh, user: fresh });
        }
      } catch (err) {
        if (cancelled) return;
        if (err instanceof NetworkError || err instanceof ServerError) {
          setUser(stored.user);
          setLoading(false);
          return;
        }
        try {
          const newAccess = await refreshAccessToken();
          if (!newAccess) {
            signOut();
            return;
          }
          const fresh = await fetchMe();
          if (!cancelled) {
            setUser(fresh);
            saveStored({ access: newAccess, refresh: stored.refresh, user: fresh });
          }
        } catch (refreshErr) {
          if (cancelled) return;
          if (refreshErr instanceof NetworkError || refreshErr instanceof ServerError) {
            setUser(stored.user);
            setLoading(false);
            return;
          }
          signOut();
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Apply saved UI language whenever the user object changes (login or session restore).
  useEffect(() => {
    if (!user) return;
    applyLanguage(user.ui_language).catch(() => {});
  }, [user]);

  // Keep this device's analytics answer and the account's in step. A failed
  // save (offline) is retried on the next load, because it stays unsynced.
  // Runs before the identify below, so a refusal given on another device is
  // applied here before anything identifying is sent.
  const settledFor = useRef<AuthUser | null>(null);
  useEffect(() => {
    if (!user) return;
    // Another tab may have changed the answer and this tab's `user` is older
    // than that: only an unsaved answer or a freshly loaded user needs settling.
    if (settledFor.current === user && !hasUnsyncedConsent()) return;
    settledFor.current = user;
    const toSave = reconcileConsent(user.analytics_consent);
    if (toSave === null) return;
    let cancelled = false;
    updateMe({ analytics_consent: toSave })
      .then((fresh) => {
        // A backend that doesn't know the field yet (mid-deploy) ignores it.
        // Applying that reply would start this over at once, without end.
        if (!cancelled && fresh.analytics_consent === toSave) applyUser(fresh);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [user, consent, applyUser]);

  // Wiser CDP: attach the signed-in user to events whenever it becomes available
  // (sign-in or restored session), so every event folds into one profile.
  // Does nothing without consent; runs again the moment it's given.
  useEffect(() => {
    if (!user || !consent) return;
    cdpIdentify({ external_id: String(user.id), email: user.email, name: user.display_name });
  }, [user, consent]);

  useEffect(() => {
    if (!user) return;
    const id = window.setInterval(() => {
      refreshAccessToken().catch(() => {});
    }, PROACTIVE_REFRESH_MS);
    return () => window.clearInterval(id);
  }, [user]);

  const value = useMemo<AuthContextValue>(
    () => ({ user, isLoading, signIn, signOut, refreshUser, answerAnalytics }),
    [user, isLoading, signIn, signOut, refreshUser, answerAnalytics],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
