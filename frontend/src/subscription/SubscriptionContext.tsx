import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { fetchSubscription, type SubscriptionSummary } from "../auth/api";

type Ctx = { sub: SubscriptionSummary | null; refresh: () => void };

const SubscriptionCtx = createContext<Ctx>({ sub: null, refresh: () => {} });

/** Single source of AI usage and its daily limit for the app chrome (header
 * usage chip, limit banner, user menu). Refetches on navigation so usage stays
 * current after AI actions. */
export function SubscriptionProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const location = useLocation();
  const [sub, setSub] = useState<SubscriptionSummary | null>(user?.subscription ?? null);

  const refresh = useCallback(() => {
    fetchSubscription()
      .then(setSub)
      .catch(() => {});
  }, []);

  useEffect(() => {
    refresh();
  }, [location.pathname, refresh]);

  return <SubscriptionCtx.Provider value={{ sub, refresh }}>{children}</SubscriptionCtx.Provider>;
}

/** Today's AI limit is used up. Never true for staff, who have none. */
export function aiLimitReached(sub: SubscriptionSummary | null): boolean {
  return sub?.ai_limit != null && sub.ai_used >= sub.ai_limit;
}

export function useSubscription(): Ctx {
  return useContext(SubscriptionCtx);
}
