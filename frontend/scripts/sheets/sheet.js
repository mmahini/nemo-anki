/* Helpers for the printable sheets. One file per topic covers every language:
 * L("فارسی", "English") picks the text. The other languages look the English
 * text up in i18n/<slug>.<ui>.json; one that is missing fails the sheet.
 *
 * Text markup: ‹…› German inside a sentence (kept left-to-right), **bold**,
 * \n new line, and [X:…] a colour from topic.css: N A D G cases, m f n p
 * genders, 0 1 2 linker / Vorfeld / verb, P prefix, g ge-, e ending,
 * i inseparable prefix. */
(function () {
  var ui = (location.search.match(/ui=([a-z]{2})/) || [])[1] || "fa", fa = ui === "fa", rtl = fa || ui === "ar", root = document.documentElement;
  var slug = location.pathname.match(/\/[a-z]{2}-([^/]+)\.html$/)[1];
  var words = null, strings = {}, missing = [];
  root.lang = ui;
  root.dataset.theme = "light";
  root.classList.toggle("rtl", rtl);
  var CLS = { N: "cN", A: "cA", D: "cD", G: "cG", m: "gM", f: "gF", n: "gN", p: "gP", 0: "c0", 1: "c1", 2: "c2", P: "ppP", g: "ppG", e: "ppE", i: "ppI" };
  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  /** German or mixed text with the markup above. */
  function x(s) {
    return esc(s).replace(/\[([A-Za-z0-2]):([^\]]*)\]/g, function (_m, k, v) { return '<b class="' + CLS[k] + '">' + v + "</b>"; })
      .replace(/‹/g, '<span class="de">').replace(/›/g, "</span>")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");
  }
  function t(s) { return '<span class="t">' + x(s) + "</span>"; }
  function g(s) { return '<span class="g">' + x(s) + "</span>"; }
  /** Table. A cell that starts with ~ is in the reader's language. */
  function table(head, rows, widths) {
    function cell(tag, c, i) {
      var own = c.charAt(0) === "~";
      return "<" + tag + (own ? ' class="t"' : "") + (widths && widths[i] ? ' style="width:' + widths[i] + '"' : "") + ">" + (c.charAt(0) === "<" ? c : x(own ? c.slice(1) : c)) + "</" + tag + ">";
    }
    return '<table class="tb">' + (head ? "<thead><tr>" + head.map(function (c, i) { return cell("th", c, i); }).join("") + "</tr></thead>" : "") +
      "<tbody>" + rows.map(function (r) { return "<tr>" + r.map(function (c, i) { return cell("td", c, i); }).join("") + "</tr>"; }).join("") + "</tbody></table>";
  }
  function load(url) { var r = new XMLHttpRequest(); r.open("GET", url, false); r.send(); return r.responseText; }
  /** The English text (or a list / object of texts) in the page's language. */
  function tr(v) {
    if (typeof v !== "string") {
      if (Array.isArray(v)) return v.map(tr);
      return Object.keys(v).reduce(function (o, k) { o[k] = tr(v[k]); return o; }, {});
    }
    strings[v] = "";
    if (ui === "en") return v;
    words = words || JSON.parse(load("i18n/" + slug + "." + ui + ".json"));
    if (!words[v]) { missing.push(v); return v; }
    return words[v];
  }
  /** Footer address. */
  function address() { return "anki.nemowise.com/learn/de/" + slug + (fa ? "" : "/" + ui); }
  /** ?strings=1: show the texts to translate instead of the sheet. */
  function done() {
    if (/strings=1/.test(location.search)) document.body.innerHTML = "<pre>" + esc(JSON.stringify(strings, null, 1)) + "</pre>";
    else if (missing.length) { document.title = "missing: " + missing.join(" | "); return true; }
  }
  window.SHEET = {
    ui: ui, address: address, done: done, x: x, t: t, g: g, table: table, esc: esc,
    L: function (f, e) { return fa ? f : tr(e); },
    h: function (n, de, s) { return "<h2><i>" + n + "</i>" + x(de) + (s ? t(s) : "") + "</h2>"; },
    blk: function () { return '<div class="blk">' + [].join.call(arguments, "") + "</div>"; },
    /** Side by side; flow = in reading order (right to left in Persian). */
    cols: function (w, items, flow) { return '<div class="cols' + (flow ? " flow" : "") + '" style="grid-template-columns:' + w + '">' + items.join("") + "</div>"; },
    box: function (s) { return '<div class="box t">' + x(s) + "</div>"; },
    /** [German, meaning] lines. */
    list: function (rows) { return '<div class="li">' + rows.map(function (r) { return "<div><span>" + x(r[0]) + "</span>" + g(r[1]) + "</div>"; }).join("") + "</div>"; },
    /** Box with a title in the reader's language, then wrong and right German. */
    fix: function (title, bad, good) { return '<div class="box">' + t("**" + title + "**") + '<div class="bad">' + x(bad) + '</div><div class="good">' + x(good) + "</div></div>"; },
    /** The topic's own words: its TOPIC (meanings) and the German data its
     * script hands over, if it does (TOPIC_SHEET). */
    topic: function (slug) {
      var dir = "../../public/topics/de/", page = load(dir + slug + "." + root.lang + ".html"), data;
      (0, eval)(page.match(/<script>\s*(window\.TOPIC\s*=[\s\S]*?)<\/script>/)[1]);
      window.TOPIC_SHEET = function (d) { data = d; };
      var src = load(dir + slug + ".js");
      if (src.indexOf("TOPIC_SHEET") > 0) (0, eval)(src);
      return { T: window.TOPIC, data: data };
    },
    render: function (slug, title, tag, parts) {
      var p = document.body.appendChild(document.createElement("div"));
      p.className = "page";
      p.innerHTML = "<header><h1>" + x(title) + "</h1>" + t(tag) + "</header>" + parts.join("") +
        "<footer><span>Nemo Anki</span><span>" + address() + "</span></footer>";
      if (done()) { p.classList.add("over"); return; }
      document.fonts.ready.then(function () {
        var wide = [].some.call(p.querySelectorAll(".box, .tb, .blk, .li"), function (e) { return e.getBoundingClientRect().right > p.getBoundingClientRect().right - 38 || e.scrollWidth > e.clientWidth + 2; });
        document.title = title + (wide ? " (too wide)" : "") + " " + p.scrollHeight + "/" + p.clientHeight;
        if (p.scrollHeight > p.clientHeight + 1 || wide) p.classList.add("over");
      });
    }
  };
})();
