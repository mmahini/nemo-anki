/** Learn topics — in-depth, interactive explainers, one HTML page each.
 *
 * The pages are static files under public/topics/<language>/, one per UI
 * language: `<slug>.fa.html` and `<slug>.en.html`. They're plain HTML so a
 * topic can carry its own small interactive widgets without touching the app
 * bundle; pages/Topic.tsx shows them in an iframe. Shared styling is in
 * public/topics/topic.css.
 *
 * Adding a topic = write the two HTML files, then add an entry here.
 */
export type UiLang = "en" | "fa";

export type Topic = {
  slug: string;
  /** Language the topic teaches (LanguageCode). */
  language: string;
  /** Rough CEFR band, shown as a tag. */
  level: string;
  title: Record<UiLang, string>;
  summary: Record<UiLang, string>;
};

export const TOPICS: Topic[] = [
  {
    slug: "sentence-frame",
    language: "de",
    level: "A2–B1",
    title: {
      en: "The sentence frame: connectors and verb position",
      fa: "قاب جمله: رابط‌ها و جای فعل",
    },
    summary: {
      en: "Why denn is position 0, deshalb position 1, and weil sends the verb to the end — one model instead of three lists.",
      fa: "چرا denn جایگاه صفر است، deshalb جایگاه یک، و weil فعل را آخر می‌فرستد؛ یک مدل به‌جای سه فهرست.",
    },
  },
];

export function findTopic(language: string, slug: string): Topic | undefined {
  return TOPICS.find((t) => t.language === language && t.slug === slug);
}

export function topicUrl(topic: Topic, ui: UiLang): string {
  return `/topics/${topic.language}/${topic.slug}.${ui}.html`;
}

export function asUiLang(lang: string | undefined): UiLang {
  return lang?.startsWith("fa") ? "fa" : "en";
}
