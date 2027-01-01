/**
 * Public, shareable, search-friendly Learn topics.
 *
 * Each topic is a static page under public/topics/<lang>/<slug>.<ui>.html.
 * This plugin turns the catalogue in src/lib/topics.ts into everything a
 * public page needs, so a new topic gets it all just by being registered:
 *
 *   - clean URLs:   /learn/<lang>/<slug>       (Persian, the default)
 *                   /learn/<lang>/<slug>/<ui>  (en, de, ar, tr)
 *                   /learn/<lang>[/<ui>]       (the topic list)
 *     The build writes each one as a real file (dist/learn/.../index.html);
 *     Render rewrites each address to its file with an exact rule
 *     (scripts/sync_render_routes.py) and any other /learn address to
 *     dist/learn/404.html. In dev and preview the
 *     middleware below does the same.
 *   - <head> SEO: description, canonical, hreflang, Open Graph, Twitter,
 *     JSON-LD, plus window.TOPIC_META for the public chrome
 *     (public/topics/chrome.js: header, share button, call to action).
 *   - the topic-list pages and /sitemap.xml.
 *
 * Build: pages are rewritten in dist during writeBundle, which runs before
 * vite-plugin-pwa builds its precache list in closeBundle.
 */
import fs from "node:fs";
import path from "node:path";
import type { Plugin } from "vite";

import { CANONICAL_ORIGIN, LEGACY_HOST } from "../src/lib/site";
import { uiLanguage } from "../src/i18n/languages";
import { TOPIC_UIS, TOPICS, uiSuffix, type Topic, type UiLang } from "../src/lib/topics";

export const SITE_URL = (process.env.VITE_SITE_URL || "https://anki.nemowise.com").replace(/\/$/, "");
const UIS = TOPIC_UIS;
const LANG_NAME: Record<string, Record<UiLang, string>> = {
  de: { en: "German", fa: "آلمانی", de: "Deutsche", ar: "الألمانية", tr: "Almanca" },
  en: { en: "English", fa: "انگلیسی", de: "Englische", ar: "الإنجليزية", tr: "İngilizce" },
};
const HUB_TITLE: Record<UiLang, (lang: string) => string> = {
  en: (l) => `${LANG_NAME[l]?.en ?? l} grammar, explained properly`,
  fa: (l) => `گرامر ${LANG_NAME[l]?.fa ?? l}، درست و کامل`,
  de: (l) => `${LANG_NAME[l]?.de ?? l} Grammatik, richtig erklärt`,
  ar: (l) => `قواعد ${LANG_NAME[l]?.ar ?? l} بشرح وافٍ`,
  tr: (l) => `${LANG_NAME[l]?.tr ?? l} dilbilgisi, adamakıllı anlatım`,
};
const HUB_DESC: Record<UiLang, (lang: string) => string> = {
  en: (l) =>
    `Free, interactive ${LANG_NAME[l]?.en ?? l} grammar topics: one clear model instead of lists to memorise, with pictures, drills and self-checks. In English, Persian, German, Arabic and Turkish.`,
  fa: (l) =>
    `درس‌های رایگان و تعاملی گرامر ${LANG_NAME[l]?.fa ?? l}: به‌جای فهرست‌های حفظی، یک مدل روشن، با تصویر، تمرین و خودآزمایی. به فارسی، انگلیسی، آلمانی، عربی و ترکی.`,
  de: (l) =>
    `Kostenlose, interaktive Themen: ${LANG_NAME[l]?.de ?? l} Grammatik mit einem klaren Modell statt Listen zum Auswendiglernen, mit Bildern, Übungen und Selbsttests. Auch auf Englisch, Persisch, Arabisch und Türkisch.`,
  ar: (l) =>
    `دروس مجانية وتفاعلية في قواعد ${LANG_NAME[l]?.ar ?? l}: نموذج واضح واحد بدل قوائم للحفظ، مع صور وتمارين واختبار ذاتي. بالعربية والإنجليزية والفارسية والألمانية والتركية.`,
  tr: (l) =>
    `Ücretsiz, etkileşimli ${LANG_NAME[l]?.tr ?? l} dilbilgisi konuları: ezberlenecek listeler yerine tek bir net model; resimler, alıştırmalar ve kendini sınama bölümleriyle. Türkçe, İngilizce, Farsça, Almanca ve Arapça.`,
};

export function topicPath(lang: string, slug: string, ui: UiLang): string {
  return `/learn/${lang}/${slug}${uiSuffix(ui)}`;
}
export function hubPath(lang: string, ui: UiLang): string {
  return `/learn/${lang}${uiSuffix(ui)}`;
}
/** The same page in every language. */
function everyUi(at: (ui: UiLang) => string): Record<UiLang, string> {
  return Object.fromEntries(UIS.map((u) => [u, SITE_URL + at(u)])) as Record<UiLang, string>;
}
const langLinks = (alts: Record<UiLang, string>) => UIS.map((u) => ({ code: u, name: uiLanguage(u).name, url: alts[u].slice(SITE_URL.length) }));
const OG_LOCALE: Record<UiLang, string> = { fa: "fa_IR", en: "en_GB", de: "de_DE", ar: "ar_AR", tr: "tr_TR" };

const esc = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
// JSON inside <script>: never let a string close the tag.
const json = (v: unknown) => JSON.stringify(v).replace(/</g, "\\u003c");

function ogImage(publicDir: string, topic?: Topic): string {
  if (topic) {
    const own = `/og/topics/${topic.language}-${topic.slug}.png`;
    if (fs.existsSync(path.join(publicDir, own))) return SITE_URL + own;
  }
  return `${SITE_URL}/og/nemo-anki.png`;
}

function headBlock(opts: {
  ui: UiLang;
  title: string;
  description: string;
  url: string;
  alternates: Record<UiLang, string>;
  image: string;
  type: "article" | "website";
  jsonLd: unknown[];
  meta: unknown;
}): string {
  const { ui, title, description, url, alternates, image } = opts;
  return [
    "<!-- SEO + public chrome: generated from src/lib/topics.ts by build/topicsSeo.ts -->",
    LEAVE_LEGACY,
    `<meta name="description" content="${esc(description)}">`,
    `<link rel="canonical" href="${url}">`,
    ...UIS.map((u) => `<link rel="alternate" hreflang="${u}" href="${alternates[u]}">`),
    `<link rel="alternate" hreflang="x-default" href="${alternates.fa}">`,
    `<meta name="theme-color" content="#4c6ef5">`,
    `<link rel="icon" href="/favicon.ico" sizes="48x48">`,
    `<link rel="apple-touch-icon" href="/apple-touch-icon-180x180.png">`,
    `<meta property="og:type" content="${opts.type}">`,
    `<meta property="og:site_name" content="Nemo Anki">`,
    `<meta property="og:title" content="${esc(title)}">`,
    `<meta property="og:description" content="${esc(description)}">`,
    `<meta property="og:url" content="${url}">`,
    `<meta property="og:image" content="${image}">`,
    `<meta property="og:image:width" content="1200">`,
    `<meta property="og:image:height" content="630">`,
    `<meta property="og:locale" content="${OG_LOCALE[ui]}">`,
    ...UIS.filter((u) => u !== ui).map((u) => `<meta property="og:locale:alternate" content="${OG_LOCALE[u]}">`),
    `<meta name="twitter:card" content="summary_large_image">`,
    `<meta name="twitter:title" content="${esc(title)}">`,
    `<meta name="twitter:description" content="${esc(description)}">`,
    `<meta name="twitter:image" content="${image}">`,
    ...opts.jsonLd.map((ld) => `<script type="application/ld+json">${json(ld)}</script>`),
    `<script>window.TOPIC_META=${json(opts.meta)};</script>`,
    `<script src="/topics/chrome.js" defer></script>`,
  ].join("\n");
}

/** On the old domain, /learn pages send visitors to the same page on the main
 * one, like the app does (src/lib/site.ts). Only /learn: the app shows the
 * /topics copies of these pages in a frame. */
const LEAVE_LEGACY = `<script>if(location.hostname===${JSON.stringify(LEGACY_HOST)}&&location.pathname.startsWith("/learn"))location.replace(${JSON.stringify(CANONICAL_ORIGIN)}+location.pathname+location.search+location.hash);</script>`;

const PUBLISHER = { "@type": "Organization", name: "Nemo Anki", url: SITE_URL + "/" };

function breadcrumbs(ui: UiLang, lang: string, topic?: Topic) {
  const items = [
    { name: "Nemo Anki", item: SITE_URL + "/" },
    { name: HUB_TITLE[ui](lang), item: SITE_URL + hubPath(lang, ui) },
  ];
  if (topic) items.push({ name: topic.title[ui], item: SITE_URL + topicPath(lang, topic.slug, ui) });
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((it, i) => ({ "@type": "ListItem", position: i + 1, ...it })),
  };
}

/** Put the SEO block into a topic page and brand its <title>. */
export function transformTopicPage(html: string, topic: Topic, ui: UiLang, publicDir: string): string {
  if (html.includes("build/topicsSeo.ts")) return html; // already done
  const url = SITE_URL + topicPath(topic.language, topic.slug, ui);
  const title = topic.title[ui];
  const description = topic.summary[ui];
  const image = ogImage(publicDir, topic);
  const alternates = everyUi((u) => topicPath(topic.language, topic.slug, u));
  const block = headBlock({
    ui,
    title,
    description,
    url,
    image,
    type: "article",
    alternates,
    jsonLd: [
      {
        "@context": "https://schema.org",
        "@type": "LearningResource",
        name: title,
        headline: title,
        description,
        url,
        image,
        inLanguage: ui,
        learningResourceType: "Explanation",
        educationalLevel: topic.level,
        about: `${LANG_NAME[topic.language]?.en ?? topic.language} grammar`,
        isAccessibleForFree: true,
        publisher: PUBLISHER,
      },
      breadcrumbs(ui, topic.language, topic),
    ],
    meta: {
      ui,
      kind: "topic",
      title,
      summary: description,
      url,
      langs: langLinks(alternates),
      hub: hubPath(topic.language, ui),
    },
  });
  return html
    .replace(/<title>([^<]*)<\/title>/, (_m, t) => `<title>${t} · Nemo Anki</title>`)
    .replace("</head>", block + "\n</head>");
}

const HUB_TEXT: Record<UiLang, { kicker: string; lead: string }> = {
  fa: {
    kicker: "درس‌های گرامر · Nemo Anki",
    lead: "هر درس یک ایده‌ی روشن است، نه یک فهرست برای حفظ کردن: با تصویر، مثال، تمرین و خودآزمایی. رایگان، و بدون نیاز به ثبت‌نام.",
  },
  en: {
    kicker: "Grammar topics · Nemo Anki",
    lead: "Each topic is one clear idea, not a list to memorise: with pictures, examples, drills and a self-check. Free, no sign-up needed.",
  },
  de: {
    kicker: "Grammatikthemen · Nemo Anki",
    lead: "Jedes Thema ist eine klare Idee und keine Liste zum Auswendiglernen: mit Bildern, Beispielen, Übungen und Selbsttest. Kostenlos und ohne Anmeldung.",
  },
  ar: {
    kicker: "دروس القواعد · Nemo Anki",
    lead: "كل درس فكرة واحدة واضحة، لا قائمة للحفظ: مع صور وأمثلة وتمارين واختبار ذاتي. مجانًا وبلا تسجيل.",
  },
  tr: {
    kicker: "Dilbilgisi konuları · Nemo Anki",
    lead: "Her konu tek bir net fikir, ezberlenecek bir liste değil: resimler, örnekler, alıştırmalar ve kendini sınama ile. Ücretsiz, kayıt gerekmez.",
  },
};

/** The public topic list for one taught language. */
export function hubPage(lang: string, ui: UiLang, publicDir: string): string {
  const topics = TOPICS.filter((t) => t.language === lang);
  const title = HUB_TITLE[ui](lang);
  const description = HUB_DESC[ui](lang);
  const url = SITE_URL + hubPath(lang, ui);
  const alternates = everyUi((u) => hubPath(lang, u));
  const block = headBlock({
    ui,
    title,
    description,
    url,
    image: ogImage(publicDir),
    type: "website",
    alternates,
    jsonLd: [
      {
        "@context": "https://schema.org",
        "@type": "ItemList",
        name: title,
        itemListElement: topics.map((t, i) => ({
          "@type": "ListItem",
          position: i + 1,
          url: SITE_URL + topicPath(lang, t.slug, ui),
          name: t.title[ui],
        })),
      },
      breadcrumbs(ui, lang),
    ],
    meta: { ui, kind: "hub", title, summary: description, url, langs: langLinks(alternates), hub: hubPath(lang, ui) },
  });
  const { kicker, lead } = HUB_TEXT[ui];
  const items = topics
    .map(
      (t, i) => `<li><a class="hub-item" href="${topicPath(lang, t.slug, ui)}">
<span class="hub-num">${(i + 1).toLocaleString(uiLanguage(ui).locale)}</span>
<span class="hub-text"><strong>${esc(t.title[ui])}</strong><span class="muted">${esc(t.summary[ui])}</span><span class="hub-level">${esc(t.level)}</span></span>
</a></li>`,
    )
    .join("\n");
  return `<!DOCTYPE html>
<html lang="${ui}" dir="${uiLanguage(ui).dir}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)} · Nemo Anki</title>
<link rel="stylesheet" href="/topics/topic.css">
${block}
</head>
<body>
<main>
<header class="topic-head">
<p class="kicker">${esc(kicker)}</p>
<h1>${esc(title)}</h1>
<p class="lead">${esc(lead)}</p>
</header>
<ol class="hub-list">
${items}
</ol>
</main>
</body>
</html>
`;
}

/** The page for a /learn address that doesn't exist, in Persian and English:
 * we can't tell which language the visitor wanted. Not indexed. */
export function notFoundPage(): string {
  const hubs = [...new Set(TOPICS.map((t) => t.language))];
  const links = (ui: UiLang) =>
    hubs.map((l) => `<a class="pub-btn" href="${hubPath(l, ui)}">${esc(HUB_TITLE[ui](l))}</a>`).join("\n");
  return `<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
${LEAVE_LEGACY}
<title>این صفحه پیدا نشد · Page not found · Nemo Anki</title>
<link rel="stylesheet" href="/topics/topic.css">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
</head>
<body class="pub">
<header class="pub-bar"><div class="pub-bar__inner"><a class="pub-brand" href="/">Nemo&nbsp;Anki</a></div></header>
<main class="nf">
<section class="nf-block">
<p class="nf-code">404</p>
<h1>این صفحه پیدا نشد</h1>
<p class="lead">شاید آدرس اشتباه تایپ شده یا این درس جابه‌جا شده. از فهرست درس‌ها پیدایش کن:</p>
<div class="nf-links">
${links("fa")}
<a class="pub-btn" href="/">صفحه‌ی اصلی Nemo Anki</a>
</div>
</section>
<section class="nf-block" lang="en" dir="ltr">
<h2>Page not found</h2>
<p class="lead">The address may be mistyped, or the topic has moved. Find it in the topic list:</p>
<div class="nf-links">
${links("en")}
<a class="pub-btn" href="/">Nemo Anki home</a>
</div>
</section>
</main>
</body>
</html>
`;
}

export function sitemap(): string {
  const urls: string[] = [];
  const entry = (loc: string, alts: Record<UiLang, string>) =>
    `<url><loc>${loc}</loc>${UIS.map((u) => `<xhtml:link rel="alternate" hreflang="${u}" href="${alts[u]}"/>`).join("")}<xhtml:link rel="alternate" hreflang="x-default" href="${alts.fa}"/></url>`;
  urls.push(`<url><loc>${SITE_URL}/</loc></url>`);
  urls.push(`<url><loc>${SITE_URL}/privacy</loc></url>`);
  for (const lang of [...new Set(TOPICS.map((t) => t.language))]) {
    const alts = everyUi((u) => hubPath(lang, u));
    for (const ui of UIS) urls.push(entry(alts[ui], alts));
  }
  for (const t of TOPICS) {
    const alts = everyUi((u) => topicPath(t.language, t.slug, u));
    for (const ui of UIS) urls.push(entry(alts[ui], alts));
  }
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
${urls.join("\n")}
</urlset>
`;
}

/** The page language at the end of an address ("/en"); Persian has none. */
const SUFFIXES = UIS.filter((u) => uiSuffix(u)).join("|");

/** Which file a clean /learn URL serves, mirroring the Render rewrites. */
export function resolveLearnPath(p: string): string | null {
  const m = p.replace(/\/$/, "").match(new RegExp(`^/learn/([a-z]{2})(?:/(?!(?:${SUFFIXES})(?:/|$))([a-z0-9-]+))?(?:/(${SUFFIXES}))?$`));
  return m && `/topics/${m[1]}/${m[2] ?? "index"}.${m[3] ?? "fa"}.html`;
}

const PAGE_FILE = new RegExp(`^/topics/([a-z]{2})/([a-z0-9-]+)\\.(${UIS.join("|")})\\.html$`);

function findTopic(file: string): { topic: Topic; ui: UiLang } | null {
  const m = file.match(PAGE_FILE);
  if (!m) return null;
  const topic = TOPICS.find((t) => t.language === m[1] && t.slug === m[2]);
  return topic ? { topic, ui: m[3] as UiLang } : null;
}

export default function topicsSeo(): Plugin {
  let publicDir = "";
  let outDir = "";
  // Serves the clean URLs, generated pages and transformed topics in dev and preview.
  const middleware = (root: string) => (req: { url?: string }, res: { statusCode?: number; setHeader: (k: string, v: string) => void; end: (b: string) => void }, next: () => void) => {
    const p = (req.url || "").split("?")[0];
    if (p === "/sitemap.xml") {
      res.setHeader("Content-Type", "application/xml; charset=utf-8");
      return res.end(sitemap());
    }
    const file = resolveLearnPath(p) ?? (p.startsWith("/topics/") && p.endsWith(".html") ? p : null);
    if (!file) return /^\/learn\/./.test(p) ? notFound(res) : next();
    const page = file.match(PAGE_FILE);
    let html: string | null = null;
    if (page?.[2] === "index") html = hubPage(page[1], page[3] as UiLang, root);
    else {
      const found = findTopic(file);
      const abs = path.join(root, file);
      if (found && fs.existsSync(abs)) html = transformTopicPage(fs.readFileSync(abs, "utf8"), found.topic, found.ui, root);
    }
    if (html === null) return p.startsWith("/learn/") ? notFound(res) : next();
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.end(html);
  };
  const notFound = (res: { statusCode?: number; setHeader: (k: string, v: string) => void; end: (b: string) => void }) => {
    res.statusCode = 404;
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.end(notFoundPage());
  };
  return {
    name: "nemo-topics-seo",
    configResolved(config) {
      publicDir = config.publicDir;
      outDir = path.resolve(config.root, config.build.outDir);
    },
    configureServer(server) {
      server.middlewares.use(middleware(publicDir));
    },
    configurePreviewServer(server) {
      server.middlewares.use(middleware(outDir));
    },
    writeBundle: {
      // /learn/... pages as real files (<path>/index.html), plus the page for
      // every other /learn address, learn/404.html.
      sequential: true,
      order: "pre",
      handler() {
        const writeLearn = (urlPath: string, html: string) => {
          const dir = path.join(outDir, urlPath);
          fs.mkdirSync(dir, { recursive: true });
          fs.writeFileSync(path.join(dir, "index.html"), html);
        };
        fs.rmSync(path.join(outDir, "learn"), { recursive: true, force: true });
        fs.mkdirSync(path.join(outDir, "learn"), { recursive: true });
        for (const t of TOPICS) {
          for (const ui of UIS) {
            const file = path.join(outDir, "topics", t.language, `${t.slug}.${ui}.html`);
            if (!fs.existsSync(file)) {
              this.error(`Learn topic ${t.language}/${t.slug} has no ${ui} page at ${file}`);
            }
            const html = transformTopicPage(fs.readFileSync(file, "utf8"), t, ui, publicDir);
            fs.writeFileSync(file, html);
            writeLearn(topicPath(t.language, t.slug, ui), html);
          }
        }
        for (const lang of [...new Set(TOPICS.map((t) => t.language))]) {
          for (const ui of UIS) {
            const html = hubPage(lang, ui, publicDir);
            fs.writeFileSync(path.join(outDir, "topics", lang, `index.${ui}.html`), html);
            writeLearn(hubPath(lang, ui), html);
          }
        }
        fs.writeFileSync(path.join(outDir, "learn", "404.html"), notFoundPage());
        fs.writeFileSync(path.join(outDir, "sitemap.xml"), sitemap());
      },
    },
  };
}
