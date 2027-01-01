/* Checks that a topic's pages in the other languages match its English page:
 *
 *   node frontend/scripts/check_topic_languages.mjs [slug ...] [--ui ar,tr]
 *
 * Same ids, scripts, links, sections and widgets, the same keys and list
 * lengths in window.TOPIC, nothing empty, nothing left in English, and the
 * German examples unchanged. Warnings are for a human to judge.
 */
import fs from "node:fs";
import vm from "node:vm";

const DIR = new URL("../public/topics/de/", import.meta.url).pathname;
const args = process.argv.slice(2);
const at = args.indexOf("--ui");
const uis = at < 0 ? ["fa", "de", "ar", "tr"] : args.splice(at, 2)[1].split(",");
const slugs = args.length ? args : fs.readdirSync(DIR).filter((f) => f.endsWith(".en.html")).map((f) => f.slice(0, -8));
const RTL = ["fa", "ar"];
let errors = 0;

const read = (slug, ui) => fs.readFileSync(`${DIR}${slug}.${ui}.html`, "utf8");
const topic = (html) => {
  const m = html.match(/<script>\s*(window\.TOPIC\s*=[\s\S]*?)<\/script>/);
  const ctx = { window: {} };
  vm.runInNewContext(m[1], ctx);
  return ctx.window.TOPIC;
};
const body = (html) => html.replace(/<script>[\s\S]*?<\/script>/g, "").replace(/<style>[\s\S]*?<\/style>/g, "");
const count = (list) => list.reduce((o, x) => ((o[x] = (o[x] || 0) + 1), o), {});
const all = (s, re) => [...s.matchAll(re)].map((m) => m[1]);
const text = (s) => s.replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim();

for (const slug of slugs) {
  const en = read(slug, "en"), enB = body(en), enT = topic(en);
  for (const ui of uis) {
    const say = (kind, msg) => { if (kind === "ERROR") errors++; console.log(`${kind} ${slug}.${ui}: ${msg}`); };
    if (!fs.existsSync(`${DIR}${slug}.${ui}.html`)) { say("ERROR", "no page"); continue; }
    const html = read(slug, ui), b = body(html);
    let t;
    try { t = topic(html); } catch (e) { say("ERROR", "TOPIC doesn't parse: " + e.message); continue; }
    if (!html.includes(`<html lang="${ui}" dir="${RTL.includes(ui) ? "rtl" : "ltr"}">`)) say("ERROR", "wrong <html lang dir>");
    if (!html.trimEnd().endsWith("</html>")) say("ERROR", "page is cut off");
    for (const [what, re] of [["id", /\bid="([^"]+)"/g], ["script", /<script src="([^"]+)"/g], ["link to a topic", /href="(\/app\/learn[^"]*)"/g]]) {
      const a = count(all(enB, re)), c = count(all(b, re));
      for (const k of new Set([...Object.keys(a), ...Object.keys(c)])) if (a[k] !== c[k]) say(what.startsWith("link") ? "warn" : "ERROR", `${what} "${k}": ${c[k] || 0}, English has ${a[k] || 0}`);
    }
    for (const tag of ["section", "h2", "svg", "table", "tr", "div", "p", "li", "span", "b", "figure"]) {
      const open = (b.match(new RegExp(`<${tag}[\\s>]`, "g")) || []).length, close = (b.match(new RegExp(`</${tag}>`, "g")) || []).length;
      if (open !== close) say("ERROR", `<${tag}> opened ${open}x, closed ${close}x`);
      const n = (enB.match(new RegExp(`<${tag}[\\s>]`, "g")) || []).length;
      if (["section", "svg", "table"].includes(tag) && n !== open) say("warn", `${open} <${tag}>, English has ${n}`);
    }
    const sheet = `${slug}-sheet.${ui}.`;
    if ((b.split(sheet).length - 1) !== 4) say("ERROR", `sheet links should all be ${sheet}pdf/png`);
    // window.TOPIC: same shape, nothing empty, nothing left in English
    const walk = (e, v, path) => {
      if (typeof e !== typeof v || Array.isArray(e) !== Array.isArray(v)) return say("ERROR", `TOPIC.${path}: missing or another type`);
      if (typeof e === "string") {
        if (e && !v.trim()) say("ERROR", `TOPIC.${path} is empty`);
        else if (e === v && /[a-z]{3,} [a-z]{2,}/i.test(text(e.replace(/<(span|b) class="de"[^>]*>.*?<\/\1>/g, "")))) say("warn", `TOPIC.${path} is the English text: ${e.slice(0, 60)}`);
        for (const ph of e.match(/\{[a-z]+\}/g) || []) if (!v.includes(ph)) say("ERROR", `TOPIC.${path}: lost ${ph}`);
        return;
      }
      if (!e || typeof e !== "object") return e !== v && say("warn", `TOPIC.${path}: ${v}, English has ${e}`);
      if (Array.isArray(e) && e.length !== v.length) say("ERROR", `TOPIC.${path}: ${v.length} items, English has ${e.length}`);
      for (const k of Object.keys(e)) walk(e[k], v[k], path ? `${path}.${k}` : k);
      for (const k of Object.keys(v)) if (!(k in e)) say("ERROR", `TOPIC.${path}.${k}: not in the English page`);
    };
    walk(enT, t, "");
    // German example sentences outside the scripts
    const de = (s) => new Set(all(s, /<(?:span|p|td|b) class="de[^"]*"[^>]*>([\s\S]*?)<\/(?:span|p|td|b)>/g).map(text).filter((x) => /\s/.test(x) && x.length > 12));
    const a = de(enB), c = de(b), lost = [...a].filter((x) => !c.has(x));
    if (ui !== "fa" && lost.length) say("warn", `${lost.length} of ${a.size} German examples not found: ${lost.slice(0, 6).join(" / ")}`);
  }
}
console.log(errors ? `${errors} errors` : "ok");
process.exit(errors ? 1 : 0);
