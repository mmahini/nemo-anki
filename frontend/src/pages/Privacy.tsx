import { useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import AnalyticsChoice from "../components/AnalyticsChoice";
import { CONTACT_EMAIL, IMPRINT_URL, PRIVACY, PRIVACY_UPDATED } from "../lib/privacyPolicy";
import { usePageLanguage, uiLanguage } from "../i18n";
import { asUiLang, type UiLang } from "../lib/topics";

/** Public privacy policy. Opens in the interface language; `?lang=fa|en` picks
 * one for visitors who aren't signed in (and for links from the /learn pages). */
export default function Privacy() {
  const { i18n } = useTranslation();
  const [params] = useSearchParams();
  const asked = params.get("lang");
  const lang: UiLang =
    asked === "fa" || asked === "en" ? asked : asUiLang(i18n.language);
  const other: UiLang = lang === "fa" ? "en" : "fa";
  const t = usePageLanguage(lang);
  const ui = uiLanguage(i18n.language);

  useEffect(() => {
    const before = document.title;
    document.title = `${t("privacy.title")} · Nemo Anki`;
    window.scrollTo(0, 0);
    return () => {
      document.title = before;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang]);

  const updated = new Intl.DateTimeFormat(uiLanguage(lang).locale, {
    dateStyle: "long",
    timeZone: "UTC",
  }).format(new Date(PRIVACY_UPDATED));

  return (
    <main className="legal" lang={lang} dir={uiLanguage(lang).dir}>
      <nav className="legal__nav">
        <Link to="/">Nemo Anki</Link>
        <Link to={`/privacy?lang=${other}`} replace lang={other} hrefLang={other}>
          {uiLanguage(other).name}
        </Link>
      </nav>
      {asUiLang(ui.code) !== ui.code && (
        <p className="legal__note" lang={ui.code} dir={ui.dir}>{i18n.t("common.englishOnly")}</p>
      )}
      <h1>{t("privacy.title")}</h1>
      <p className="legal__meta">{t("privacy.updated", { date: updated })}</p>
      {PRIVACY[lang].map((s) => (
        <section key={s.id} id={s.id}>
          <h2>{s.title}</h2>
          {s.body.map((b, i) =>
            typeof b === "string" ? (
              <p key={i}>{b}</p>
            ) : (
              <ul key={i}>
                {b.list.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            ),
          )}
          {s.id === "analytics" && <AnalyticsChoice lang={lang} />}
        </section>
      ))}
      <section id="contact">
        <h2>{t("privacy.contact")}</h2>
        <p>
          <a href={`mailto:${CONTACT_EMAIL}`} dir="ltr">{CONTACT_EMAIL}</a>
          {" · "}
          <a href={IMPRINT_URL}>{t("privacy.imprint")}</a>
        </p>
      </section>
    </main>
  );
}
