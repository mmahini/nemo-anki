/** Learn topics — in-depth, interactive explainers, one HTML page each.
 *
 * The pages are static files under public/topics/<language>/, one per UI
 * language: `<slug>.fa.html` and `<slug>.en.html`. They're plain HTML so a
 * topic can carry its own small interactive widgets without touching the app
 * bundle; pages/Topic.tsx shows them in an iframe. Shared styling is in
 * public/topics/topic.css.
 *
 * Adding a topic = write the two HTML files, then add an entry here.
 * Follow docs/LEARN_TOPICS.md: the teaching principles, page structure,
 * reusable parts and pre-ship checklist every topic is written to.
 */
/** The languages topics (and the privacy policy) are written in. Fewer than the
 * interface has: everyone else reads the English page (asUiLang). */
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
  {
    slug: "cases",
    language: "de",
    level: "A1–B1",
    title: {
      en: "Nominative, accusative, dative: the role of every noun",
      fa: "نومیناتیو، آکوزاتیو، داتیو: نقش هر اسم در جمله",
    },
    summary: {
      en: "Three questions decide the article. Then the patterns that make it stick: prepositions, Wo vs Wohin, and which verbs take the dative — and why.",
      fa: "سه سؤال حرف تعریف را تعیین می‌کند. بعد الگوهایی که حفظ‌کردن را آسان می‌کنند: حروف اضافه، کجا یا به کجا، و اینکه کدام فعل‌ها داتیو می‌خواهند و چرا.",
    },
  },
  {
    slug: "verb-prepositions",
    language: "de",
    level: "A2–B1",
    title: {
      en: "Verbs with prepositions: learn the picture, not the list",
      fa: "فعل‌های حرف‌اضافه‌دار: تصویر را یاد بگیر، نه فهرست را",
    },
    summary: {
      en: "warten auf, denken an, Angst vor: each preposition is a picture that gives the meaning, and the movement gives the case. With a verb explorer and drills.",
      fa: "warten auf، denken an، Angst vor: هر حرف اضافه یک تصویر است که معنا را می‌دهد، و حرکت، حالت را. با فهرست فعل‌ها و تمرین.",
    },
  },
  {
    slug: "gender",
    language: "de",
    level: "A1–B1",
    title: {
      en: "der, die, das: how to tell a noun's gender",
      fa: "der، die، das: جنس اسم را چطور بفهمیم",
    },
    summary: {
      en: "How Germans learn it, seven memory techniques, the endings and meaning groups that give gender away, a gender detective and a guessing game.",
      fa: "آلمانی‌ها خودشان چطور یاد می‌گیرند، هفت تکنیک برای حفظ کردن، پسوندها و گروه‌های معنایی که جنس را لو می‌دهند، کارآگاه جنس و یک بازی.",
    },
  },
  {
    slug: "adjective-endings",
    language: "de",
    level: "A2–B1",
    title: {
      en: "Adjective endings: one flag per phrase",
      fa: "پایانه‌ی صفت: هر گروه اسمی یک پرچم",
    },
    summary: {
      en: "der gute Kaffee but ein guter Kaffee: two questions give you every adjective ending, instead of three tables. With an ending lab, drills and a one-page colour chart to print.",
      fa: "چرا der gute Kaffee ولی ein guter Kaffee؟ دو سؤال، به‌جای سه جدول، همه‌ی پایانه‌های صفت را می‌دهند. با آزمایشگاه پایانه، تمرین و یک برگه‌ی رنگی یک‌صفحه‌ای برای چاپ.",
    },
  },
  {
    slug: "perfekt",
    language: "de",
    level: "A1–B1",
    title: {
      en: "Perfekt: the past tense Germans speak",
      fa: "پرفکت: گذشته‌ای که آلمانی‌ها با آن حرف می‌زنند",
    },
    summary: {
      en: "How to build any verb's participle, haben or sein and why, and where the Perfekt sits among the other tenses — with a verb lab and drills.",
      fa: "اسم مفعول هر فعل چطور ساخته می‌شود، haben یا sein و چرا، و جای پرفکت کنار بقیه‌ی زمان‌ها؛ با آزمایشگاه فعل و تمرین.",
    },
  },
  {
    slug: "separable-verbs",
    language: "de",
    level: "A1–B1",
    title: {
      en: "Separable verbs: the prefix is a direction (all about trennbare Verben)",
      fa: "فعل‌های جداشدنی: پیشوند یعنی جهت (راهنمای کامل trennbare Verben)",
    },
    summary: {
      en: "anmachen, aufmachen, ausmachen: fourteen pictures of direction explain hundreds of separable verbs. Then her and hin, the prefixes that sometimes split (über, um, durch), a verb lab, and 180 verbs, each with a picture and its why.",
      fa: "anmachen، aufmachen، ausmachen: چهارده تصویر از جهت، صدها فعل جداشدنی را توضیح می‌دهند. بعد her و hin، پیشوندهایی که گاهی جدا می‌شوند (über، um، durch)، آزمایشگاه فعل و ۱۸۰ فعل، هرکدام با تصویر و دلیلش.",
    },
  },
  {
    slug: "infinitive-zu",
    language: "de",
    level: "A2–B1",
    title: {
      en: "zu + infinitive: the hook for a second verb",
      fa: "zu + مصدر: قلابِ فعل دوم",
    },
    summary: {
      en: "Es ist wichtig, regelmäßig zu üben: when a second verb needs zu, when it doesn't, where zu sits (anzurufen), and how to choose between zu, um … zu and dass. With 35 sentence openers and drills.",
      fa: "Es ist wichtig, regelmäßig zu üben: فعل دوم کی zu می‌خواهد و کی نه، جای zu کجاست (anzurufen)، و انتخاب بین zu، um … zu و dass. با ۳۵ شروع جمله و تمرین.",
    },
  },
];

export function findTopic(language: string, slug: string): Topic | undefined {
  return TOPICS.find((t) => t.language === language && t.slug === slug);
}

/** The topic's public, shareable address (no sign-in needed). Production
 * rewrites it to the static page; see build/topicsSeo.ts. */
export function publicTopicPath(topic: Topic, ui: UiLang): string {
  return `/learn/${topic.language}/${topic.slug}${ui === "en" ? "/en" : ""}`;
}

export function topicUrl(topic: Topic, ui: UiLang): string {
  return `/topics/${topic.language}/${topic.slug}.${ui}.html`;
}

export function asUiLang(lang: string | undefined): UiLang {
  return lang?.startsWith("fa") ? "fa" : "en";
}
