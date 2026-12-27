import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { TOPICS } from "../lib/topics";
import { IconLearn } from "../pages/AppShell";

/** Home's door to the Learn tab: the whole card is one link. */
export default function LearnCard() {
  const { t } = useTranslation();
  return (
    <Link className="learncard" to="/app/learn">
      <span className="learncard__icon"><IconLearn /></span>
      <span className="learncard__text">
        <span className="learncard__head">
          <span className="learncard__title">{t("learn.title")}</span>
          <span className="learncard__badge">{t("home.learnTopics", { count: TOPICS.length })}</span>
        </span>
        <span className="learncard__body">{t("learn.subtitle")}</span>
      </span>
      <svg className="learncard__chev" viewBox="0 0 24 24" fill="none" aria-hidden>
        <path d="M9 5l7 7-7 7" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </Link>
  );
}
