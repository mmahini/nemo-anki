// Checks the interface translations in src/i18n/. Fails when a language misses
// a key, a plural form or a placeholder that English has, has a key English
// doesn't, or when the language lists (src/i18n/languages.ts, the JSON files
// and the backend's UI_LANGUAGES) disagree.
//
//   npm run check:i18n            every language
//   npm run check:i18n -- de ar   only these files (while writing one)
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const dir = join(here, "../src/i18n");
const only = process.argv.slice(2);
const problems = [];

const PLURAL = /_(zero|one|two|few|many|other)$/;
const flatten = (node, prefix = "") =>
  Object.entries(node).flatMap(([k, v]) =>
    typeof v === "string" ? [[prefix + k, v]] : flatten(v, `${prefix}${k}.`),
  );
const placeholders = (s) => [...new Set(s.match(/{{\s*[\w.]+\s*}}/g) ?? [])].sort().join(" ");

/** key without its plural ending -> { plural forms or "" : text } */
function load(code) {
  const groups = new Map();
  for (const [key, text] of flatten(JSON.parse(readFileSync(join(dir, `${code}.json`), "utf8")))) {
    const form = key.match(PLURAL)?.[1] ?? "";
    const base = form ? key.replace(PLURAL, "") : key;
    if (!groups.has(base)) groups.set(base, {});
    groups.get(base)[form] = text;
  }
  return groups;
}

const files = readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => f.replace(".json", ""));
const en = load("en");

for (const code of only.length ? only : files) {
  const say = (msg) => problems.push(`${code}: ${msg}`);
  const lang = load(code);
  const needed = new Intl.PluralRules(code).resolvedOptions().pluralCategories;

  for (const [key, source] of en) {
    const got = lang.get(key);
    if (!got) {
      say(`missing ${key}`);
      continue;
    }
    const plural = !("" in got);
    // A language may split a count English writes one way for every number
    // ("{{count}} cards"), but not the other way round.
    if (!("" in source) && !plural) say(`${key} needs plural forms (${needed.join(", ")})`);
    if (plural) {
      const missing = needed.filter((f) => !(f in got));
      if (missing.length) say(`${key} misses plural forms: ${missing.join(", ")}`);
    }
    const want = placeholders(source.other ?? source[""]);
    if (plural && !want.includes("{{count}}")) say(`${key} has plural forms but no {{count}} in English`);
    for (const [form, text] of Object.entries(got)) {
      const name = form ? `${key}_${form}` : key;
      if (!text.trim()) say(`${name} is empty`);
      // "one deck" and "two decks" may be written out without the number.
      const drop = (s) => (form && !["few", "many", "other"].includes(form) ? s.replace(/{{\s*count\s*}} ?/, "").trim() : s);
      if (drop(placeholders(text)) !== drop(want))
        say(`${name} has placeholders [${placeholders(text)}], English has [${want}]`);
    }
  }
  for (const key of lang.keys()) if (!en.has(key)) say(`${key} is not in English`);
}

if (!only.length) {
  const same = (name, list) => {
    if ([...list].sort().join() !== [...files].sort().join())
      problems.push(`${name} lists ${[...list].sort().join(", ")}, but src/i18n has ${[...files].sort().join(", ")}`);
  };
  const registry = readFileSync(join(dir, "languages.ts"), "utf8");
  same("src/i18n/languages.ts", [...registry.matchAll(/^\s*{ code: "(\w+)"/gm)].map((m) => m[1]));
  const backend = join(here, "../../backend/apps/accounts/languages.py");
  if (existsSync(backend)) {
    const block = readFileSync(backend, "utf8").match(/^UI_LANGUAGES = \[([^\]]*)\]/m)?.[1] ?? "";
    same("backend UI_LANGUAGES", [...block.matchAll(/"(\w+)"/g)].map((m) => m[1]));
  }
}

if (problems.length) {
  console.error(problems.join("\n"));
  console.error(`\n${problems.length} problem(s) in the interface translations.`);
  process.exit(1);
}
console.log(`Interface translations OK: ${(only.length ? only : files).join(", ")} (${en.size} texts each).`);
