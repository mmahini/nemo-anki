/** Learn topics — in-depth, interactive explainers, one HTML page each.
 *
 * The pages are static files under public/topics/<language>/, one per
 * interface language: `<slug>.<ui>.html`. They're plain HTML so a
 * topic can carry its own small interactive widgets without touching the app
 * bundle; pages/Topic.tsx shows them in an iframe. Shared styling is in
 * public/topics/topic.css.
 *
 * Adding a topic = write its HTML files, then add an entry here.
 * Follow docs/LEARN_TOPICS.md: the teaching principles, page structure,
 * reusable parts and pre-ship checklist every topic is written to.
 */
import { UI_LANGUAGES, type UiLanguage } from "../i18n/languages";

/** Topics are written in every interface language. */
export type UiLang = UiLanguage;
export const TOPIC_UIS: readonly UiLang[] = UI_LANGUAGES.map((l) => l.code);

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
      de: "Der Satzrahmen: Konnektoren und die Position des Verbs",
      ar: "إطار الجملة: أدوات الربط وموضع الفعل",
      tr: "Cümle çerçevesi: bağlaçlar ve fiilin yeri",
    },
    summary: {
      en: "Why denn is position 0, deshalb position 1, and weil sends the verb to the end — one model instead of three lists.",
      fa: "چرا denn جایگاه صفر است، deshalb جایگاه یک، و weil فعل را آخر می‌فرستد؛ یک مدل به‌جای سه فهرست.",
      de: "Warum denn auf Position 0 steht, deshalb auf Position 1, und warum weil das Verb ans Ende schickt: ein Modell statt drei Listen.",
      ar: "لماذا يقف denn في الموضع 0 و deshalb في الموضع 1، ولماذا يرسل weil الفعل إلى آخر الجملة: نموذج واحد بدل ثلاث قوائم.",
      tr: "denn neden 0. konumda, deshalb neden 1. konumda ve weil neden fiili sona gönderiyor: üç liste yerine tek bir model.",
    },
  },
  {
    slug: "cases",
    language: "de",
    level: "A1–B1",
    title: {
      en: "Nominative, accusative, dative: the role of every noun",
      fa: "نومیناتیو، آکوزاتیو، داتیو: نقش هر اسم در جمله",
      de: "Nominativ, Akkusativ, Dativ: die Rolle jedes Nomens",
      ar: "النوميناتيف والأكوزاتيف والداتيف: دور كل اسم في الجملة",
      tr: "Nominativ, Akkusativ, Dativ: her ismin cümledeki rolü",
    },
    summary: {
      en: "Three questions decide the article. Then the patterns that make it stick: prepositions, Wo vs Wohin, and which verbs take the dative — and why.",
      fa: "سه سؤال حرف تعریف را تعیین می‌کند. بعد الگوهایی که حفظ‌کردن را آسان می‌کنند: حروف اضافه، کجا یا به کجا، و اینکه کدام فعل‌ها داتیو می‌خواهند و چرا.",
      de: "Drei Fragen bestimmen den Artikel. Dann die Muster, die beim Merken helfen: Präpositionen, Wo oder Wohin, und welche Verben den Dativ brauchen und warum.",
      ar: "ثلاثة أسئلة تحدد أداة التعريف. ثم الأنماط التي تسهّل الحفظ: حروف الجر، و Wo أو Wohin، وأي الأفعال تطلب الداتيف ولماذا.",
      tr: "Artikeli üç soru belirler. Sonra akılda tutmayı kolaylaştıran kalıplar: edatlar, Wo mu Wohin mi, hangi fiiller Dativ ister ve neden.",
    },
  },
  {
    slug: "verb-prepositions",
    language: "de",
    level: "A2–B1",
    title: {
      en: "Verbs with prepositions: learn the picture, not the list",
      fa: "فعل‌های حرف‌اضافه‌دار: تصویر را یاد بگیر، نه فهرست را",
      de: "Verben mit Präpositionen: lern das Bild, nicht die Liste",
      ar: "الأفعال مع حروف الجر: تعلّم الصورة لا القائمة",
      tr: "Edatlı fiiller: listeyi değil, resmi öğren",
    },
    summary: {
      en: "warten auf, denken an, Angst vor: each preposition is a picture that gives the meaning, and the movement gives the case. With a verb explorer and drills.",
      fa: "warten auf، denken an، Angst vor: هر حرف اضافه یک تصویر است که معنا را می‌دهد، و حرکت، حالت را. با فهرست فعل‌ها و تمرین.",
      de: "warten auf, denken an, Angst vor: Jede Präposition ist ein Bild, das die Bedeutung zeigt, und die Bewegung bestimmt den Fall. Mit Verbliste und Übungen.",
      ar: "warten auf و denken an و Angst vor: كل حرف جر صورة تعطي المعنى، والحركة تحدد الحالة الإعرابية. مع قائمة أفعال وتمارين.",
      tr: "warten auf, denken an, Angst vor: her edat anlamı veren bir resimdir, hâli ise hareket belirler. Fiil listesi ve alıştırmalarla.",
    },
  },
  {
    slug: "gender",
    language: "de",
    level: "A1–B1",
    title: {
      en: "der, die, das: how to tell a noun's gender",
      fa: "der، die، das: جنس اسم را چطور بفهمیم",
      de: "der, die, das: so erkennst du das Genus",
      ar: "der و die و das: كيف تعرف جنس الاسم",
      tr: "der, die, das: ismin cinsiyetini nasıl anlarsın",
    },
    summary: {
      en: "How Germans learn it, seven memory techniques, the endings and meaning groups that give gender away, a gender detective and a guessing game.",
      fa: "آلمانی‌ها خودشان چطور یاد می‌گیرند، هفت تکنیک برای حفظ کردن، پسوندها و گروه‌های معنایی که جنس را لو می‌دهند، کارآگاه جنس و یک بازی.",
      de: "Wie Deutsche es lernen, sieben Merktechniken, die Endungen und Bedeutungsgruppen, die das Genus verraten, ein Genus-Detektiv und ein Ratespiel.",
      ar: "كيف يتعلّمه الألمان، وسبع طرق للحفظ، والنهايات ومجموعات المعاني التي تكشف الجنس، ومحقق الأجناس ولعبة تخمين.",
      tr: "Almanlar bunu nasıl öğreniyor, yedi hafıza tekniği, cinsiyeti ele veren son ekler ve anlam grupları, bir cinsiyet dedektifi ve bir tahmin oyunu.",
    },
  },
  {
    slug: "adjective-endings",
    language: "de",
    level: "A2–B1",
    title: {
      en: "Adjective endings: one flag per phrase",
      fa: "پایانه‌ی صفت: هر گروه اسمی یک پرچم",
      de: "Adjektivendungen: ein Signal pro Nomengruppe",
      ar: "نهايات الصفة: علامة واحدة لكل مجموعة اسمية",
      tr: "Sıfat ekleri: her isim grubuna bir bayrak",
    },
    summary: {
      en: "der gute Kaffee but ein guter Kaffee: two questions give you every adjective ending, instead of three tables. With an ending lab, drills and a one-page colour chart to print.",
      fa: "چرا der gute Kaffee ولی ein guter Kaffee؟ دو سؤال، به‌جای سه جدول، همه‌ی پایانه‌های صفت را می‌دهند. با آزمایشگاه پایانه، تمرین و یک برگه‌ی رنگی یک‌صفحه‌ای برای چاپ.",
      de: "der gute Kaffee, aber ein guter Kaffee: Zwei Fragen geben dir jede Adjektivendung, statt drei Tabellen. Mit Endungslabor, Übungen und einer farbigen Seite zum Ausdrucken.",
      ar: "der gute Kaffee لكن ein guter Kaffee: سؤالان يعطيانك كل نهايات الصفة بدل ثلاثة جداول. مع مختبر للنهايات وتمارين وصفحة ملوّنة للطباعة.",
      tr: "der gute Kaffee ama ein guter Kaffee: üç tablo yerine iki soru sana bütün sıfat eklerini verir. Ek laboratuvarı, alıştırmalar ve yazdırmalık renkli bir sayfayla.",
    },
  },
  {
    slug: "perfekt",
    language: "de",
    level: "A1–B1",
    title: {
      en: "Perfekt: the past tense Germans speak",
      fa: "پرفکت: گذشته‌ای که آلمانی‌ها با آن حرف می‌زنند",
      de: "Perfekt: die Vergangenheit, die man spricht",
      ar: "البرفكت: الماضي الذي يتحدث به الألمان",
      tr: "Perfekt: Almanların konuşurken kullandığı geçmiş zaman",
    },
    summary: {
      en: "How to build any verb's participle, haben or sein and why, and where the Perfekt sits among the other tenses — with a verb lab and drills.",
      fa: "اسم مفعول هر فعل چطور ساخته می‌شود، haben یا sein و چرا، و جای پرفکت کنار بقیه‌ی زمان‌ها؛ با آزمایشگاه فعل و تمرین.",
      de: "Wie du das Partizip jedes Verbs bildest, haben oder sein und warum, und wo das Perfekt zwischen den anderen Zeiten steht. Mit Verblabor und Übungen.",
      ar: "كيف تصوغ اسم المفعول من أي فعل، و haben أم sein ولماذا، وأين يقع البرفكت بين بقية الأزمنة. مع مختبر للأفعال وتمارين.",
      tr: "Her fiilin Partizip II biçimi nasıl kurulur, haben mi sein mi ve neden, Perfekt öteki zamanların neresinde durur. Fiil laboratuvarı ve alıştırmalarla.",
    },
  },
  {
    slug: "separable-verbs",
    language: "de",
    level: "A1–B1",
    title: {
      en: "Separable verbs: the prefix is a direction (all about trennbare Verben)",
      fa: "فعل‌های جداشدنی: پیشوند یعنی جهت (راهنمای کامل trennbare Verben)",
      de: "Trennbare Verben: Das Präfix ist eine Richtung",
      ar: "الأفعال القابلة للفصل: السابقة هي الاتجاه (دليل كامل لـ trennbare Verben)",
      tr: "Ayrılabilen fiiller: ön ek bir yöndür (trennbare Verben rehberi)",
    },
    summary: {
      en: "anmachen, aufmachen, ausmachen: fourteen pictures of direction explain hundreds of separable verbs. Then her and hin, the prefixes that sometimes split (über, um, durch), a verb lab, and 180 verbs, each with a picture and its why.",
      fa: "anmachen، aufmachen، ausmachen: چهارده تصویر از جهت، صدها فعل جداشدنی را توضیح می‌دهند. بعد her و hin، پیشوندهایی که گاهی جدا می‌شوند (über، um، durch)، آزمایشگاه فعل و ۱۸۰ فعل، هرکدام با تصویر و دلیلش.",
      de: "anmachen, aufmachen, ausmachen: Vierzehn Bilder für Richtungen erklären Hunderte trennbare Verben. Dann her und hin, die Präfixe, die sich nur manchmal trennen (über, um, durch), ein Verblabor und 180 Verben, jedes mit Bild und Begründung.",
      ar: "anmachen و aufmachen و ausmachen: أربع عشرة صورة للاتجاهات تشرح مئات الأفعال القابلة للفصل. ثم her و hin، والسوابق التي تنفصل أحيانًا (über و um و durch)، ومختبر للأفعال، و180 فعلًا لكل منها صورة وسبب.",
      tr: "anmachen, aufmachen, ausmachen: on dört yön resmi yüzlerce ayrılabilen fiili açıklar. Sonra her ve hin, bazen ayrılan ön ekler (über, um, durch), bir fiil laboratuvarı ve her biri resmi ve nedeniyle 180 fiil.",
    },
  },
  {
    slug: "infinitive-zu",
    language: "de",
    level: "A2–B1",
    title: {
      en: "zu + infinitive: the hook for a second verb",
      fa: "zu + مصدر: قلابِ فعل دوم",
      de: "zu + Infinitiv: der Haken für das zweite Verb",
      ar: "zu + المصدر: الخطّاف الذي يربط الفعل الثاني",
      tr: "zu + mastar: ikinci fiilin kancası",
    },
    summary: {
      en: "Es ist wichtig, regelmäßig zu üben: when a second verb needs zu, when it doesn't, where zu sits (anzurufen), and how to choose between zu, um … zu and dass. With 35 sentence openers and drills.",
      fa: "Es ist wichtig, regelmäßig zu üben: فعل دوم کی zu می‌خواهد و کی نه، جای zu کجاست (anzurufen)، و انتخاب بین zu، um … zu و dass. با ۳۵ شروع جمله و تمرین.",
      de: "Es ist wichtig, regelmäßig zu üben: wann ein zweites Verb zu braucht und wann nicht, wo zu steht (anzurufen) und wie du zwischen zu, um … zu und dass wählst. Mit 35 Satzanfängen und Übungen.",
      ar: "Es ist wichtig, regelmäßig zu üben: متى يحتاج الفعل الثاني إلى zu ومتى لا، وأين تقف zu ‏(anzurufen)، وكيف تختار بين zu و um … zu و dass. مع 35 بداية جملة وتمارين.",
      tr: "Es ist wichtig, regelmäßig zu üben: ikinci fiil ne zaman zu ister, ne zaman istemez, zu nerede durur (anzurufen) ve zu, um … zu ve dass arasında nasıl seçim yaparsın. 35 cümle başlangıcı ve alıştırmalarla.",
    },
  },
];

export function findTopic(language: string, slug: string): Topic | undefined {
  return TOPICS.find((t) => t.language === language && t.slug === slug);
}

/** Persian is at the plain address (the first language topics had); the others
 * add their code. */
export function uiSuffix(ui: UiLang): string {
  return ui === "fa" ? "" : `/${ui}`;
}

/** The topic's public, shareable address (no sign-in needed). Production
 * rewrites it to the static page; see build/topicsSeo.ts. */
export function publicTopicPath(topic: Topic, ui: UiLang): string {
  return `/learn/${topic.language}/${topic.slug}${uiSuffix(ui)}`;
}

export function topicUrl(topic: Topic, ui: UiLang): string {
  return `/topics/${topic.language}/${topic.slug}.${ui}.html`;
}
