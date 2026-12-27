/* Export what the Learn topic "separable-verbs" knows for the back of cards:
 * - the verbs with their "why", for the backend
 *   (backend/apps/imports/separable_verbs.py)
 * - the picture of each prefix, and each verb's scene and meaning, for the app
 *   (src/components/SeparableVerb.tsx)
 * The topic is the one source:
 * run this after changing its verbs, prefixes or pictures.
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
const js = read(`${DIR}.js`);
const rows = vm.runInNewContext(js.match(/var VERBS = (\[[\s\S]*?\n  \]);/)[1]);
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

// The drawing without its <svg> and arrow head: the app adds those itself.
const { pic, names } = vm.runInNewContext(`(function () {
  ${js.match(/  var PREFIXES = [\s\S]*?(?=\n  \/\/ \[id, verb as shown)/)[0]}
  return { pic, names: PREFIXES.concat(HERHIN, MORE, FAMILIES[2][1], FAMILIES[3][1], Object.keys(LONG)) };
})()`);
const pictures = {};
for (const p of names) {
  pictures[p] = pic(p).replace(/^<svg.*?<\/defs>/, "").replace(/<\/svg>$/, "").replace(/url\(#m\d+\)/g, "url(#ARROW)");
  if (!pictures[p]) throw new Error(`No picture for ${p}`);
}
writeFileSync(
  new URL("../src/lib/prefixPictures.json", import.meta.url),
  JSON.stringify(pictures, null, 1) + "\n",
);

const table = (name) => vm.runInNewContext(`(${js.match(new RegExp(`var ${name} = (\\{[\\s\\S]*?\\n  \\});`))[1]})`);
const scenes = table("SCENES"), basePics = table("BASE_PICS");
const equations = { bases: {}, verbs: {} };
for (const b of Object.keys(basePics)) equations.bases[b] = { pic: basePics[b], en: en.bases[b], fa: fa.bases[b] };
for (const [id, , prefix, base] of rows) {
  const key = `${prefix}+${base}`, had = equations.verbs[key];
  if (!scenes[id]) throw new Error(`No scene for ${id}`);
  if (had) { had.en += ` / ${en.vmean[id]}`; had.fa += ` / ${fa.vmean[id]}`; }
  else equations.verbs[key] = { scene: scenes[id], en: en.vmean[id], fa: fa.vmean[id] };
}
writeFileSync(
  new URL("../src/lib/separableVerbs.json", import.meta.url),
  JSON.stringify(equations, null, 1) + "\n",
);
console.log(`${Object.keys(pictures).length} pictures, ${Object.keys(verbs).length} verbs, ${Object.keys(prefixes).length} prefixes`);
