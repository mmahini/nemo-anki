/* Public chrome for Learn topics opened on their own (a shared link, a search
 * result): a slim header (brand, all topics, language switch, share), and a
 * share + call-to-action panel at the end. Inside the app the topic sits in an
 * iframe with the app's own bar, so nothing is added there.
 *
 * window.TOPIC_META is generated per page by build/topicsSeo.ts:
 *   { ui, kind: "topic"|"hub", title, summary, url, langs: [{ code, name, url }], hub }
 */
(function () {
  var M = window.TOPIC_META;
  if (!M || window.self !== window.top) return;
  var S = {
    fa: {
      share: "اشتراک‌گذاری", topics: "همه‌ی درس‌ها", lang: "زبان توضیح", copy: "کپی لینک", copied: "لینک کپی شد",
      email: "ایمیل", close: "بستن",
      endTitle: "این درس به کارت آمد؟", endText: "برای کسی که آلمانی یاد می‌گیرد بفرستش.",
      ctaTitle: "با Nemo Anki تمرین کن", ctaText: "فلش‌کارت با تکرار فاصله‌دار واقعی، کتاب با ترجمه‌ی کنار متن، و ویدیوهای کوتاه آموزشی. رایگان شروع کن.",
      cta: "شروع رایگان", more: "درس‌های دیگر", privacy: "حریم خصوصی", imprint: "مشخصات قانونی"
    },
    en: {
      share: "Share", topics: "All topics", lang: "Read in", copy: "Copy link", copied: "Link copied",
      email: "Email", close: "Close",
      endTitle: "Found this useful?", endText: "Send it to someone who's learning German.",
      ctaTitle: "Practise it with Nemo Anki", ctaText: "Flashcards with real spaced repetition, books with inline translations, and short teaching videos. Free to start.",
      cta: "Start free", more: "More topics", privacy: "Privacy", imprint: "Imprint"
    },
    de: {
      share: "Teilen", topics: "Alle Themen", lang: "Lesen auf", copy: "Link kopieren", copied: "Link kopiert",
      email: "E-Mail", close: "Schließen",
      endTitle: "Hat dir das geholfen?", endText: "Schick es jemandem, der Deutsch lernt.",
      ctaTitle: "Übe es mit Nemo Anki", ctaText: "Karteikarten mit echter verteilter Wiederholung, Bücher mit Übersetzung direkt im Text und kurze Lernvideos. Der Start ist kostenlos.",
      cta: "Kostenlos starten", more: "Mehr Themen", privacy: "Datenschutz", imprint: "Impressum"
    },
    ar: {
      share: "مشاركة", topics: "كل الدروس", lang: "لغة القراءة", copy: "نسخ الرابط", copied: "تم نسخ الرابط",
      email: "البريد الإلكتروني", close: "إغلاق",
      endTitle: "هل أفادك هذا الدرس؟", endText: "أرسله إلى شخص يتعلّم الألمانية.",
      ctaTitle: "تدرّب عليه مع Nemo Anki", ctaText: "بطاقات تعليمية بتكرار متباعد حقيقي، وكتب مع ترجمة داخل النص، وفيديوهات تعليمية قصيرة. البداية مجانية.",
      cta: "ابدأ مجانًا", more: "دروس أخرى", privacy: "الخصوصية", imprint: "البيانات القانونية"
    },
    tr: {
      share: "Paylaş", topics: "Tüm konular", lang: "Okuma dili", copy: "Bağlantıyı kopyala", copied: "Bağlantı kopyalandı",
      email: "E-posta", close: "Kapat",
      endTitle: "İşine yaradı mı?", endText: "Almanca öğrenen birine gönder.",
      ctaTitle: "Nemo Anki ile pratik yap", ctaText: "Gerçek aralıklı tekrarla bilgi kartları, metnin içinde çevirisi olan kitaplar ve kısa ders videoları. Başlamak ücretsiz.",
      cta: "Ücretsiz başla", more: "Diğer konular", privacy: "Gizlilik", imprint: "Yasal bilgiler"
    }
  }[M.ui];

  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  var ICON_SHARE = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M12 3v12M7 8l5-5 5 5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/></svg>';

  var ICON_LANG = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18"/></svg>';

  /* ---------- sharing ---------- */
  var toastTimer;
  function toast(msg) {
    var t = document.querySelector(".pub-toast") || document.body.appendChild(el("div", "pub-toast"));
    t.textContent = msg;
    t.classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove("on"); }, 1800);
  }
  function copy() {
    var done = function () { toast(S.copied); closeSheet(); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(M.url).then(done, fallbackCopy);
    else fallbackCopy();
    function fallbackCopy() {
      var i = el("input");
      i.value = M.url;
      document.body.appendChild(i);
      i.select();
      try { document.execCommand("copy"); } catch (e) { /* the URL stays visible in the sheet */ }
      i.remove();
      done();
    }
  }
  var sheet;
  function closeSheet() { if (sheet) { sheet.remove(); sheet = null; } }
  function openSheet() {
    closeSheet();
    var u = encodeURIComponent(M.url), txt = encodeURIComponent(M.title);
    var links = [
      ["Telegram", "https://t.me/share/url?url=" + u + "&text=" + txt],
      ["WhatsApp", "https://wa.me/?text=" + txt + "%20" + u],
      ["X", "https://x.com/intent/post?url=" + u + "&text=" + txt],
      [S.email, "mailto:?subject=" + txt + "&body=" + u]
    ];
    sheet = el("div", "pub-sheet");
    sheet.setAttribute("role", "dialog");
    sheet.setAttribute("aria-label", S.share);
    var box = el("div", "pub-sheet__box");
    box.appendChild(el("p", "pub-sheet__title", ""));
    box.firstChild.textContent = M.title;
    var url = el("p", "pub-sheet__url");
    url.textContent = M.url;
    box.appendChild(url);
    var row = el("div", "pub-sheet__row");
    var c = el("button", "pub-btn pub-btn--primary", null);
    c.type = "button";
    c.textContent = S.copy;
    c.addEventListener("click", copy);
    row.appendChild(c);
    links.forEach(function (l) {
      var a = el("a", "pub-btn");
      a.href = l[1];
      a.target = "_blank";
      a.rel = "noopener";
      a.textContent = l[0];
      a.addEventListener("click", closeSheet);
      row.appendChild(a);
    });
    box.appendChild(row);
    var x = el("button", "pub-sheet__close");
    x.type = "button";
    x.textContent = S.close;
    x.addEventListener("click", closeSheet);
    box.appendChild(x);
    sheet.appendChild(box);
    sheet.addEventListener("click", function (e) { if (e.target === sheet) closeSheet(); });
    document.body.appendChild(sheet);
    c.focus();
  }
  function share() {
    // The system share sheet on phones (and some desktops); our own sheet otherwise.
    if (navigator.share) {
      navigator.share({ title: M.title, text: M.summary, url: M.url }).catch(function (e) {
        if (e && e.name !== "AbortError") openSheet();
      });
    } else openSheet();
  }
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeSheet(); });
  function shareButton(cls) {
    var b = el("button", "pub-btn " + (cls || ""), ICON_SHARE + "<span>" + S.share + "</span>");
    b.type = "button";
    b.addEventListener("click", share);
    return b;
  }

  /* Links to other topics are written as in-app routes (/app/learn/...), which
   * need an account. On a public page, point them at the public page instead,
   * in the same language. */
  [].forEach.call(document.querySelectorAll('a[href^="/app/learn/"]'), function (a) {
    var m = a.getAttribute("href").match(/^\/app\/learn\/([a-z]{2})\/([a-z0-9-]+)\/?$/);
    if (!m) return;
    a.setAttribute("href", "/learn/" + m[1] + "/" + m[2] + (M.ui === "fa" ? "" : "/" + M.ui));
    a.removeAttribute("target");
  });

  /* ---------- header ---------- */
  var bar = el("header", "pub-bar");
  var inner = el("div", "pub-bar__inner");
  var brand = el("a", "pub-brand", "Nemo&nbsp;Anki");
  brand.href = "/";
  inner.appendChild(brand);
  var nav = el("nav", "pub-nav");
  if (M.kind === "topic") {
    var all = el("a", "pub-link pub-link--topics");
    all.href = M.hub;
    all.textContent = S.topics;
    nav.appendChild(all);
  }
  // Language menu: plain links, so they work for search engines too. The app
  // opens topics in the language picked here (src/lib/topicLanguage.ts).
  var menu = el("details", "pub-lang");
  var current = el("summary", "pub-link", ICON_LANG + "<span></span>");
  current.setAttribute("aria-label", S.lang);
  menu.appendChild(current);
  var list = el("div", "pub-lang__list");
  M.langs.forEach(function (l) {
    var a = el("a", "pub-link");
    a.href = l.url;
    a.hreflang = a.lang = l.code;
    a.textContent = l.name;
    if (l.code === M.ui) {
      a.setAttribute("aria-current", "true");
      current.lastChild.textContent = l.name;
      current.lastChild.lang = l.code;
    }
    a.addEventListener("click", function () {
      try { localStorage.setItem("nemo-anki.topicLanguage", l.code); } catch (e) { /* storage blocked */ }
    });
    list.appendChild(a);
  });
  menu.appendChild(list);
  document.addEventListener("click", function (e) { if (!menu.contains(e.target)) menu.open = false; });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && menu.open) { menu.open = false; current.focus(); } });
  nav.appendChild(menu);
  nav.appendChild(shareButton("pub-btn--icon"));
  inner.appendChild(nav);
  bar.appendChild(inner);
  document.body.insertBefore(bar, document.body.firstChild);
  document.documentElement.classList.add("pub");

  /* ---------- end panel ---------- */
  var main = document.querySelector("main");
  if (!main) return;
  var end = el("section", "pub-end");
  if (M.kind === "topic") {
    var sh = el("div", "pub-card pub-card--share");
    sh.appendChild(el("div", null, "<h2>" + S.endTitle + "</h2><p class=\"muted\">" + S.endText + "</p>"));
    sh.appendChild(shareButton("pub-btn--primary"));
    end.appendChild(sh);
  }
  var cta = el("div", "pub-card pub-card--cta");
  cta.appendChild(el("h2", null, S.ctaTitle));
  cta.appendChild(el("p", null, S.ctaText));
  var row = el("div", "pub-card__row");
  var go = el("a", "pub-btn pub-btn--primary");
  go.href = "/";
  go.textContent = S.cta;
  row.appendChild(go);
  if (M.kind === "topic") {
    var more = el("a", "pub-btn");
    more.href = M.hub;
    more.textContent = S.more;
    row.appendChild(more);
  } else row.appendChild(shareButton());
  cta.appendChild(row);
  end.appendChild(cta);
  var legal = el("p", "pub-legal");
  var priv = el("a", null, S.privacy);
  priv.href = "/privacy?lang=" + (M.ui === "fa" ? "fa" : "en");
  var imp = el("a", null, S.imprint);
  imp.href = "https://nemowise.com/impressum.html";
  legal.appendChild(priv);
  legal.appendChild(imp);
  end.appendChild(legal);
  main.appendChild(end);
})();
