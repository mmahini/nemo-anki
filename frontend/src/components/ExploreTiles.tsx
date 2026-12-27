import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { IconReels } from "../pages/AppShell";

function IconPodcasts() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M4 15v-2.5a8 8 0 0116 0V15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      <rect x="3" y="14" width="5" height="7" rx="2" stroke="currentColor" strokeWidth="2" />
      <rect x="16" y="14" width="5" height="7" rx="2" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}
function IconBooks() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M5 5.5A2.5 2.5 0 017.5 3H19v18H7.5A2.5 2.5 0 015 18.5v-13z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
      <path d="M5 18.5A2.5 2.5 0 017.5 16H19" stroke="currentColor" strokeWidth="2" />
      <path d="M9.5 7.5h5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" opacity=".6" />
    </svg>
  );
}

function Tile({ kind, to, icon, title, body, badge }: {
  kind: "reels" | "podcasts" | "books";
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

/** Home's side doors: things to watch, listen to and read. They share one row
 * at every width, so one, two or three of them always fill it. */
export default function ExploreTiles({ newReels, podcasts, hasBooks }: {
  newReels: number;
  podcasts: { sources: number; episodes: number; listened: number } | null;
  hasBooks: boolean;
}) {
  const { t } = useTranslation();
  const newEpisodes = podcasts ? podcasts.episodes - podcasts.listened : 0;

  return (
    <nav className="explore" aria-labelledby="explore-title">
      <h2 className="continue__title" id="explore-title">{t("home.exploreTitle")}</h2>
      <ul className="explore__grid">
        <Tile
          kind="reels"
          to="/app/reels"
          icon={<IconReels />}
          title={t("home.reelsTitle")}
          body={t("home.reelsBody")}
          badge={newReels > 0 ? t("home.reelsNew", { count: Math.min(newReels, 99) }) : undefined}
        />
        {podcasts && podcasts.sources > 0 && (
          <Tile
            kind="podcasts"
            to="/app/podcasts"
            icon={<IconPodcasts />}
            title={t("home.podcastsTitle")}
            body={t("home.podcastsBody")}
            badge={newEpisodes > 0 ? t("home.podcastsNew", { count: Math.min(newEpisodes, 99) }) : undefined}
          />
        )}
        {hasBooks && (
          <Tile kind="books" to="/app/books" icon={<IconBooks />} title={t("home.booksTitle")} body={t("home.booksBody")} />
        )}
      </ul>
    </nav>
  );
}
