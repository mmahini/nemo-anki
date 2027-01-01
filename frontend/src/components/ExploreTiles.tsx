import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { TOPICS } from "../lib/topics";
import { IconLearn, IconReels } from "../pages/AppShell";

function IconPodcasts() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M4 15v-2.5a8 8 0 0116 0V15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      <rect x="3" y="14" width="5" height="7" rx="2" stroke="currentColor" strokeWidth="2" />
      <rect x="16" y="14" width="5" height="7" rx="2" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

function IconSettings() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
      <path d="M4 7h8M18 7h2M4 17h2M12 17h8" />
      <circle cx="15" cy="7" r="3" />
      <circle cx="9" cy="17" r="3" />
    </svg>
  );
}

function Tile({ kind, to, icon, title, body, badge }: {
  kind: "learn" | "reels" | "podcasts" | "settings";
  to: string;
  icon: ReactNode;
  title: string;
  body: string;
  badge?: string;
}) {
  return (
    <li>
      <Link className={`exptile exptile--${kind}`} to={to}>
        <span className="exptile__icon">{icon}</span>
        <span className="exptile__title">{title}</span>
        {badge && <span className="exptile__badge">{badge}</span>}
        <span className="exptile__body">{body}</span>
      </Link>
    </li>
  );
}

/** Home's doors to Learn, Reels, Podcasts and Settings: equal tiles, two by two
 * at every width. */
export default function ExploreTiles({ newReels }: { newReels: number }) {
  const { t } = useTranslation();
  return (
    <nav className="explore" aria-labelledby="explore-title">
      <h2 className="continue__title" id="explore-title">{t("home.exploreTitle")}</h2>
      <ul className="explore__grid">
        <Tile
          kind="learn"
          to="/app/learn"
          icon={<IconLearn />}
          title={t("learn.title")}
          body={t("learn.subtitle")}
          badge={t("home.learnTopics", { count: TOPICS.length })}
        />
        <Tile
          kind="reels"
          to="/app/reels"
          icon={<IconReels />}
          title={t("home.reelsTitle")}
          body={t("home.reelsBody")}
          badge={newReels > 0 ? t("home.reelsNew", { count: Math.min(newReels, 99) }) : undefined}
        />
        <Tile
          kind="podcasts"
          to="/app/podcasts"
          icon={<IconPodcasts />}
          title={t("home.podcastsTitle")}
          body={t("home.podcastsBody")}
        />
        <Tile
          kind="settings"
          to="/app/settings"
          icon={<IconSettings />}
          title={t("nav.settings")}
          body={t("home.settingsBody")}
        />
      </ul>
    </nav>
  );
}
