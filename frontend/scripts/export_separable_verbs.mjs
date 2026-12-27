/* Export the verbs of the Learn topic "separable-verbs" for the backend, which
 * puts the same "why" on the back of cards with these verbs
 * (backend/apps/imports/separable_verbs.py). The topic is the one source:
 * run this after changing its verbs or prefixes.
 *
 *   node frontend/scripts/export_separable_verbs.mjs
 */
import { readFileSync, writeFileSync } from "node:fs";
import vm from "node:vm";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
const DIR = "../public/topics/de/separable-verbs";

const topic = (lang) => {
  const ctx = { window: {} };
  vm.runInNewContext(read(`${DIR}.${lang}.html`).match(/window\.TOPIC = \{[\s\S]*?\n\};/)[0], ctx);
  return ctx.window.TOPIC;
};
const rows = vm.runInNewContext(read(`${DIR}.js`).match(/var VERBS = (\[[\s\S]*?\n  \]);/)[1]);
const en = topic("en"), fa = topic("fa");
const plain = (html) => html.replace(/<[^>]+>/g, "").replace(/&nbsp;/g, " ").trim();

const prefixes = {};
for (const p of Object.keys(en.prefixes)) {
  prefixes[p] = { English: plain(en.prefixes[p].pic), Persian: plain(fa.prefixes[p].pic) };
}
const verbs = {};
for (const [id, name, prefix, base] of rows) {
  const verb = name.replace(/^(sich|etwas) /, "").replace(/ \(.*$/, "");
  const why = { English: plain(en.vwhy[id]), Persian: plain(fa.vwhy[id]) };
  // A verb with two meanings (vorstellen) has two rows; keep both reasons.
  if (verbs[verb]) for (const k in why) verbs[verb][k] += ` / ${why[k]}`;
  else verbs[verb] = { prefix, base, ...why };
}
writeFileSync(
  new URL("../../backend/apps/imports/separable_verbs.json", import.meta.url),
  JSON.stringify({ prefixes, verbs }, null, 1) + "\n",
);
console.log(`${Object.keys(verbs).length} verbs, ${Object.keys(prefixes).length} prefixes`);
