import { useLayoutEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigationType } from "react-router-dom";
import { useTranslation } from "react-i18next";

import DailyLimitsPrompt from "../components/DailyLimitsPrompt";
import InstallPrompt from "../components/InstallPrompt";
import InviteButton from "../components/InviteButton";
import AiLimitBanner from "../components/AiLimitBanner";
import UserMenu from "../components/UserMenu";
import { SubscriptionProvider, aiLimitReached, useSubscription } from "../subscription/SubscriptionContext";

/* Small inline nav icons for the mobile bottom bar. */
function IconHome() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M4 10.5L12 4l8 6.5V20a1 1 0 01-1 1h-5v-6h-4v6H5a1 1 0 01-1-1v-9.5z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
    </svg>
  );
}
function IconDecks() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M12 3l9 5-9 5-9-5 9-5z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
      <path d="M3 13l9 5 9-5" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" opacity=".6" />
    </svg>
  );
}
function IconPractice() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M4 20l3.5-.9L18 8.6a2 2 0 000-2.8l-.8-.8a2 2 0 00-2.8 0L3.9 15.5 3 19l1 1z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
      <path d="M13.5 6.5l4 4" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}
export function IconReels() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden>
      <rect x="3" y="4" width="18" height="16" rx="3" stroke="currentColor" strokeWidth="2" />
      <path d="M3 9h18M9 4l3 5M15 4l3 5" stroke="currentColor" strokeWidth="2" opacity=".6" />
      <path d="M11 12.5l4 2.2-4 2.3v-4.5z" fill="currentColor" />
    </svg>
  );
}
export function IconLearn() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M12 6.5C10 5 7.5 4.5 4 4.5v14c3.5 0 6 .5 8 2 2-1.5 4.5-2 8-2v-14c-3.5 0-6 .5-8 2z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
      <path d="M12 6.5v14" stroke="currentColor" strokeWidth="2" opacity=".6" />
    </svg>
  );
}

/* Home carries the daily dashboard plus the Import doorway, so it
   needs no nav slot; Books is hidden (BOOKS_ENABLED); Support lives in the account menu, and Writing +
   Conversation merged into Practice. Quiz (the placement test) now sits in
   the Practice menu beside Write / Speak / Read aloud, which freed this slot
   for Learn — the in-depth topic pages.

   Five tabs is the ceiling on a phone: the labels are already short, and a
   sixth would either wrap or force scrolling. Anything added after Reels has
   to displace something, not squeeze in beside it. */
const NAV = [
  { to: "/app", end: true, key: "nav.home", Icon: IconHome },
  { to: "/app/decks", end: false, key: "nav.decks", Icon: IconDecks },
  { to: "/app/practice", end: false, key: "nav.practice", Icon: IconPractice },
  { to: "/app/reels", end: false, key: "nav.reels", Icon: IconReels },
  { to: "/app/learn", end: false, key: "nav.learn", Icon: IconLearn },
] as const;

function AiUsageChip() {
  const { sub } = useSubscription();
  const { t } = useTranslation();
  if (!sub) return null;
  return (
    <Link
      to="/app/ai-limit"
      className={`shell__usage ${aiLimitReached(sub) ? "shell__usage--over" : ""}`}
      title={t("aiLimit.title")}
    >
      {sub.ai_limit == null
        ? t("aiLimit.chipUnlimited", { used: sub.ai_used })
        : t("aiLimit.chip", { used: sub.ai_used, limit: sub.ai_limit })}
    </Link>
  );
}

/* The five top-level destinations. Only these show the mobile bottom tab bar;
   anything deeper (deck cards, a book, import, support…) is a sub-page that
   hides the bar and offers its own back button instead. Practice keeps the bar
   across its tabs — they're a segmented control, not deeper navigation. */
const MAIN_ROUTES = [
  /^\/app\/?$/,
  /^\/app\/decks\/?$/,
  /^\/app\/practice(\/[\w-]+)?\/?$/,
  /^\/app\/reels\/?$/,
  /^\/app\/learn\/?$/,
];

export default function AppShell() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const navigation = useNavigationType();
  const [limitsSaved, setLimitsSaved] = useState(0);
  // A page opened from a link starts at its top; going back keeps the place the
  // browser restores.
  useLayoutEffect(() => {
    if (navigation !== "POP") window.scrollTo(0, 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);
  const isMain = MAIN_ROUTES.some((re) => re.test(pathname));
  // Reels is an immersive full-bleed feed: the shell drops its gutters and
  // pins its height so the feed can snap one-reel-per-screen.
  const isReels = /^\/app\/reels\/?$/.test(pathname);

  return (
    <SubscriptionProvider>
      <div className={`shell${isMain ? "" : " shell--subpage"}${isReels ? " shell--reels" : ""}`}>
        <header className="shell__bar">
          <Link to="/app" className="shell__brand">Nemo&nbsp;Anki</Link>
          <nav className="shell__nav">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.end} className="shell__link">
                {t(n.key)}
              </NavLink>
            ))}
          </nav>
          <div className="shell__account">
            <AiUsageChip />
            <InviteButton />
            <UserMenu />
          </div>
        </header>

        <AiLimitBanner />
        {/* Mobile-browser visitors get a one-time Add-to-Home-Screen nudge. */}
        <InstallPrompt />

        <DailyLimitsPrompt onSaved={() => setLimitsSaved((n) => n + 1)} />

        {/* New limits change today's counts: the key loads the page afresh. */}
        <main className="shell__main" key={limitsSaved}>
          <Outlet />
        </main>

        {/* Mobile bottom tab bar (hidden on desktop via CSS) — main pages only. */}
        {isMain && (
          <nav className="shell__tabbar">
            {NAV.map(({ to, end, key, Icon }) => (
              <NavLink key={to} to={to} end={end} className="tabbar__link">
                <span className="tabbar__icon"><Icon /></span>
                <span className="tabbar__label">{t(key)}</span>
              </NavLink>
            ))}
          </nav>
        )}
      </div>
    </SubscriptionProvider>
  );
}
