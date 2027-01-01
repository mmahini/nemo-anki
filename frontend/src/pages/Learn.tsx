import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import TopicLanguageSelect from "../components/TopicLanguageSelect";
import { uiLanguage } from "../i18n";
import { LANGUAGES } from "../lib/languages";
import { useTopicLanguage } from "../lib/topicLanguage";
import { TOPICS } from "../lib/topics";

/**
 * Learn — a shelf of in-depth topic pages (grammar concepts explained
 * properly, with small interactive parts). Each row opens the topic in the
 * reader (pages/Topic.tsx), in the language picked here (the interface
 * language until someone picks another).
 */
export default function Learn() {
  const { t } = useTranslation();
  const [ui, pick] = useTopicLanguage();

  // Group by the language being taught, in catalogue order.
  const groups = LANGUAGES.map((lang) => ({
    lang,
    topics: TOPICS.filter((tp) => tp.language === lang.code),
  })).filter((g) => g.topics.length > 0);

  return (
    <div className="learn">
      <div>
        <div className="learn__head">
          <h1>{t("learn.title")}</h1>
          <TopicLanguageSelect value={ui} onChange={pick} />
        </div>
        <p className="learn__sub">{t("learn.subtitle")}</p>
      </div>

      {groups.map(({ lang, topics }) => (
        <section key={lang.code} className="learn__group">
          {groups.length > 1 && <h2 className="learn__lang">{lang.endonym}</h2>}
          <ol className="learn__list">
            {topics.map((tp, i) => (
              <li key={tp.slug}>
                <Link className="topicrow" to={`/app/learn/${tp.language}/${tp.slug}`} dir={uiLanguage(ui).dir}>
                  <span className="topicrow__num" aria-hidden>{(i + 1).toLocaleString(uiLanguage(ui).locale)}</span>
                  <span className="topicrow__text">
                    <span className="topicrow__title" lang={ui}>{tp.title[ui]}</span>
                    <span className="topicrow__summary" lang={ui}>{tp.summary[ui]}</span>
                    <span className="topicrow__meta">
                      <span className="topicrow__tag">{tp.level}</span>
                      <span className="topicrow__tag">{t("learn.interactive")}</span>
                    </span>
                  </span>
                  <span className="topicrow__chev" aria-hidden>›</span>
                </Link>
              </li>
            ))}
          </ol>
        </section>
      ))}

      <p className="learn__more">{t("learn.comingSoon")}</p>
    </div>
  );
}
