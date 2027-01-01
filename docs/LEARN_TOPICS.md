# Writing Learn topics

The framework for the in-depth grammar pages in the **Learn** tab
(`/app/learn`). Read this before you write a new topic or change an existing
one. It sets out the teaching ideas the topics so far are built on, the shape
every page follows, the parts you can reuse, and the checks a topic must pass
before it ships.

The topics written so far are the reference implementations. When this
document and a topic disagree, fix whichever one is wrong.

| Slug | Central model (the one idea the page hangs on) |
| --- | --- |
| `sentence-frame` | One frame with numbered positions explains `denn` (position 0), `deshalb` (position 1) and `weil` (verb to the end): one model instead of three lists. |
| `cases` | Three questions (wer? / wen? / wem?) decide the article. Wo? is a dot (dative), Wohin? is an arrow (accusative). Dative verbs are grouped by *why* they are dative. |
| `gender` | Learn the article and noun as one chunk, the way German children do, and read the clues (endings, meaning groups, the last word of a compound), each marked with how reliable it is. |
| `adjective-endings` | One flag per phrase: the gender/case ending (r, s, e, n, m) has to show once. If the word in front carries it, the adjective rests (-e after the singular dictionary form, otherwise -en); if not, the adjective carries it. Two questions instead of three tables. |
| `perfekt` | How Germans actually speak about the past. Build any participle from its parts. haben or sein follows the A→B picture: movement or a change of state takes sein. |
| `verb-prepositions` | Every preposition is a picture (auf = arrow at a target, an = touching, über = hovering over, vor = standing in front of you). The picture gives the meaning, and the movement gives the case, by the same dot/arrow rule as `cases`. |
| `separable-verbs` | A separable prefix is a direction (an = contact, aus = out, auf = up/open, zu = shut, ein = into, ab = away…). Prefix + verb = meaning, read in three layers: the literal direction, the picture carried on to a state (on/off, open/closed, finished), and idioms to learn as chunks. Covers every everyday first part: `her/hin`, the double agents (`über, um, durch …`: literal movement splits), and nouns, adjectives and verbs as first parts. |
| `infinitive-zu` | A second verb is a trailer with no driver and `zu` is the hook. Modal verbs take the verb on board (no hook), `um/ohne/statt` label the hook, and a new subject is a new driver, so `dass`. Extends the car-and-trailer picture of `sentence-frame`. |

---

## 1. Teaching principles

These are the ideas that make the topics work. A new topic should use most of
them, and a topic that uses none of them is a reference table, not a Learn
topic.

1. **One model instead of a list.** Look for the underlying logic that
   *generates* the rules, so the list becomes a set of consequences the learner
   can work out. Slogans that worked: "one model instead of three lists",
   "learn the picture, not the list". If you can't find a model, ask whether
   the topic belongs in Learn at all.

2. **Open with the learner's real mistake.** The lead paragraph names the
   mistake people actually make and why lists don't prevent it, e.g. "every
   list says just memorise them … a week later, *ich warte für dich*". It's a
   hook the reader recognises.

3. **The whole picture first.** Right after the header comes one figure (an
   inline SVG) that shows the entire model at once: "The whole picture in one
   image" or "The big picture". Everything after it zooms into part of that
   figure.

4. **Meaning before form: always say why.** Don't give a rule without its
   reason. Group items by *why* they behave as they do (dative verbs: towards
   someone, feelings, giving). In reference lists, **every single item carries
   its own reason**, in two parts where it applies: why this form (e.g. this
   preposition) *and* why this case. See `vwhy` in `verb-prepositions`.

5. **Pictures and physical metaphors.** Dot vs arrow, A→B movement, an arrow at
   a target, touching, hovering, a wall in front of you, a weight on top of
   you. Draw them as small SVGs and keep reusing the same image for the same
   idea everywhere.

6. **Prove the model with contrast pairs.** Show the same word in two settings
   where only the model's variable changes: `liegen / legen`,
   `sich freuen auf / über`, `schreiben an + Akk / + Dat`, `leiden an / unter`.
   If the model predicts both halves correctly, the reader trusts it.

7. **Build on earlier topics and link both ways.** Reuse an earlier model
   rather than inventing a new one: `verb-prepositions` is the `cases` dot/arrow
   rule applied to thoughts. Add a short bridge paragraph to the older topic
   that links to the new one, and link back from the new one.

8. **Be honest about the limits.** Every model has edges. Say where it stops,
   in a section like "Where the picture stops", and mark how reliable a clue is
   (`gender` uses reliability dots: almost always / usually / a tendency). Call
   a mnemonic a mnemonic ("a memory hook, not a law of physics"). Never claim
   100% where it isn't.

9. **When the model runs out: learn it as a chunk.** For the leftovers, tell
   the reader to learn the item with its partner as one unit (article + noun,
   verb + preposition + case), the way native speakers pick them up.

10. **Traps from the reader's own language.** Each language version has its
    *own* traps section, written for that reader, not translated: the English
    page covers English interference ("wait *for*" → `für`), the Persian page
    covers Persian interference («ترسیدن از» → `von`, «شرکت در» → `in`). Also
    point out where the reader's language *helps* («فکر کردن به» = `denken an`).

11. **Real usage, not textbook usage.** Say how much a form is used and where
    (the Perfekt is the spoken past and the Präteritum is mostly written), and
    use examples people would actually say.

12. **Practice that tests the logic, not recall.** Drills ask the reader to
    picture or reason first ("Don't reach for the list. Picture the scene
    first"). Every answer, right or wrong, shows **the reason**, the full
    correct sentence (coloured) and its **translation**. A wrong pick also
    highlights the right option.

13. **End by placing it on the map.** Close with a short note that connects
    the topic to the others ("The whole map: …").

---

## 2. Page structure

One topic = one HTML page per interface language. The numbered sections vary,
but the order of the kinds of section below is the standard. A typical topic
has 8–11 numbered sections.

```
header.topic-head
  p.kicker      "German grammar · <area> (<German term>)"
  h1            the question or promise, in plain words
  p.lead        the hook: the real mistake, and why lists don't fix it

section         The whole picture in one image   ← SVG overview, no number
section 1..n    The model, one part per section
section         Contrast pairs ("One verb, several pictures")
section         The fixed / regular cases you already know (link back)
section         Related forms (questions, pronoun forms, wo-/da- …)
section         Traps from the reader's language
section         Where the model stops (honest limits, learn-as-chunk advice)
section         Reference explorer (searchable list, every item with its why)
section         Drill (one at a time, with feedback)
section         Check yourself (self-check quiz)
section         Closing note: the whole map
```

Section headings are numbered (`1.`, `۱.`) in the page language. Keep
paragraphs short: one idea per paragraph, and examples in `.pair` boxes
rather than inline whenever there are two or more.

---

## 3. Reusable parts

All shared styling is in `frontend/public/topics/topic.css`. Interactive
behaviour lives in one script per topic (`<slug>.js`) shared by all language
pages.

### The data contract

- The **German data** (words, examples, answers) lives **once**, in the
  topic's `.js` file.
- **Everything in the reader's language** (meanings, translations, reasons,
  button labels) lives in a `window.TOPIC = { … }` block at the bottom of
  each HTML page, set before the script loads.
- Key the per-language entries by a stable id (`"warten-auf"`, or
  `"schreiben-an-A"` when one verb has two entries). Never key them by array
  index for anything a reader can filter or search.
- Document the expected `TOPIC` keys in the comment at the top of the `.js`
  file.

### Example markup

In example strings, `{x}` renders as **dative** (teal) and `[x]` as
**accusative** (orange), through the topic's `mark()` helper. Escape
everything else with `esc()`; never put raw data into `innerHTML`.

### Building blocks (class → use)

| Part | Classes / ids | Seen in |
| --- | --- | --- |
| Overview figure | `figure.fig` + inline `svg`, `.figs` grid | every topic |
| Picture cards | `.pics` grid of `.pic` (SVG + one-line meaning + German examples) | `verb-prepositions` |
| Content card | `.card` with `h3` | all |
| Example box | `.pair` (German, `b` for the highlighted part, `.muted.tr` translation) | all |
| Right / wrong line | `p.ok` / `p.no` | `cases`, `verb-prepositions` |
| Aside / key idea | `.note` | all |
| Table | `table` inside `.scroll` (for narrow screens) | all |
| Segmented picker | `.seg` with `button[aria-pressed]` | `cases`, `verb-prepositions` |
| Output rows | `.rows` / `.row` with a `.badge` (case label) | `cases` |
| Searchable explorer | `.vsearch` + `.seg` filter + `.vlist` of `details` (summary, `.why`, `.ex`, `.tr`) | `cases`, `verb-prepositions` |
| Practice cards | `.drill.pcard`: show the item, ask step 1, then step 2, then reveal the why | `verb-prepositions` |
| One-at-a-time drill | `.card.drill` (`.say`, `.opts`, `.fb`, `.meta`, `.next`, score) | `cases`, `perfekt`, `verb-prepositions` |
| Self-check | `#quiz` of `.q` boxes, retry until right, then why + translation | most topics |
| Lab / builder | the reader picks inputs and sees the result change (article builder, connector lab, verb lab) | `cases`, `sentence-frame`, `perfekt` |
| Detective | type a word and the page names the clue that decides it | `gender` |
| Guessing game | `.drill.game` | `gender` |
| Glossary | `#gloss` (built by the script, coloured by slot); `.gloss dl` for a static one | `sentence-frame`, `gender` |
| Reliability | `.lvl` dots | `gender`, `separable-verbs` (layers) |
| Equation lab | `.eq` of `.eqbox` (part + part = result, each with a small picture and meaning) | `separable-verbs` |
| Worked scene | One everyday object drawn in SVG (a form) with each verb pointing at what it does, then a card per verb | `separable-verbs` (ausfüllen, ankreuzen) |

| Form map | `.amap` table with `.z-e` / `.z-en` areas: same words in every box, so only the ending moves | `adjective-endings` |
| Printable sheet | One A4 page as PDF, shown as a PNG preview with open and download buttons (`.sheet`) | every topic |

**Printable sheets.** Every topic has one: a single coloured A4 page with what
a reader needs to *review*, not a shorter version of the text. Keep the central
idea in one line, the tables and lists, the tests, and the mistakes; leave out
the explanations. Put it just before the first practice section, under an
unnumbered heading.

- Source: `frontend/scripts/sheets/<lang>-<slug>.html`, one file for every
  language (`L("فارسی", "English")`; the others are in
  `sheets/i18n/<slug>.<ui>.json`, and `--strings` adds the texts still missing). The look is in `sheet.css`, the helpers
  and the colour markup (`[A:den]`, `‹German›`) in `sheet.js`.
- Take verbs, meanings and pictures from the topic (`S.topic(slug)`), so the
  two can't drift apart. `.js` data is handed over through `TOPIC_SHEET`.
- Run `python3 frontend/scripts/make_topic_sheets.py [slug]`. It writes
  `<slug>-sheet.<ui>.pdf` and `.png` next to the topic and fails if the sheet is
  longer than one page. Look at the PNGs.
- Link the PDF with `target="_blank"`: printing the topic page itself doesn't
  work inside the app's iframe.

Reuse these before inventing new ones. If a topic needs something new, put its
CSS in a `<style>` block in the page when only that page uses it, or in a
commented section of `topic.css` when more than one will.

### Interaction rules

- Every drill and quiz answer shows **why + full coloured sentence +
  translation**.
- A wrong answer also highlights the right option, and the reader can always
  move on.
- Shuffle practice decks, and make filters apply to practice as well as to
  the list.
- Show a counter ("3 of 14 · correct: 2") and a *Start over* at the end.

---

## 4. Colour system

Colour carries information, and a colour means the same thing in every topic.
Say what each colour means in the text the first time it appears ("orange is
accusative and teal is dative").

| Meaning | Variable | Class |
| --- | --- | --- |
| Outside the clause / linker, auxiliary verb | `--k0` (amber) | `.c0`, `.aux` |
| Vorfeld (first position) | `--vf` (blue) | `.c1` |
| Verb bracket | `--kl` (red) | `.c2` |
| Nominative / accusative / dative / genitive | `--nom` / `--akk` / `--dat` / `--gen` | `.cN` / `.cA` / `.cD` / `.cG`, `.badge.N/A/D/G` |
| Ending that shows gender + case / ending at rest | gender colour / `--muted` | `.sig.m/.f/.n/.p` (filled chip) / `.rest` (dotted) |
| der / die / das / plural | `--der` blue / `--die` red / `--das` green / `--pl` yellow | `.gM` / `.gF` / `.gN` / `.gP` |
| Separable prefix | `--sep` (purple) | `.ppP` |

- Gender colours match the app's article colours (`docs/GERMAN_COLORS.md`).
  Case colours are deliberately different, so the two never read as the same
  thing.
- Don't override a gender, case or auxiliary colour with generic red emphasis
  inside an example. `.pair b` is red by default, so give the `b` the right
  class (`b.cA`, `b.gF` …).
- In a topic about gender, colour **every** article by its gender.
- Dark mode: only use the variables, never fixed hex values in markup.
- When a topic adds a new colour class, also add it to the `.pair` / `.sentence`
  override rules at the end of `topic.css`, or `.pair b` turns it red inside
  example boxes (this happened to `.ppP` in `separable-verbs`).

---

## 5. Every interface language

A topic ships in **every language the app has** (`frontend/src/i18n/languages.ts`:
en, fa, de, ar, tr), as separate files written for their own readers. The build
fails if one is missing.

- Write each one natively; don't translate sentence by sentence. Traps
  sections and asides that compare languages differ (principle 10).
- Same skeleton everywhere: same ids, sections, numbering, widgets, and the
  same keys and list lengths in `window.TOPIC`.
- Address the reader informally: «تو», "you" (plain British English), `du`,
  أنت, `sen`. Keep sentences short and plain.
- Established terms. fa: آکوزاتیو، داتیو، نومیناتیو، حرف اضافه، حرف تعریف، حالت.
  ar: الأكوزاتيف، الداتيف، أداة التعريف، حرف الجر، السابقة، اسم المفعول (Partizip II).
  tr: artikel, edat, ön ek, mastar, ayrılabilen fiiller, yan cümle.
- `fa` and `ar` are `dir="rtl"`. Digits are Persian in `fa`, Latin elsewhere.
- **The German page** explains in simple German (about B1). Where the others
  translate, it gives a short paraphrase or synonym, never the same sentence
  again. Its traps are mistakes every learner makes.
- A new interface language means: its page for every topic, its
  `scripts/sheets/i18n/` files and printed sheets, titles in `topics.ts`, and
  the texts in `chrome.js` and `build/topicsSeo.ts`.
- **German inside Persian or Arabic text** must sit in an element with `class="de"` (or
  inside `.pair`, `.ex`, `.sentence`, `.say`), which sets `direction: ltr`.
  Otherwise punctuation jumps to the wrong end. This happened once, in the
  practice card: a German example rendered RTL with its full stop on the left.
  Any new widget that shows German needs an LTR rule.
- Translations sit in `.muted.tr` right under the German.
- **Check with** `node frontend/scripts/check_topic_languages.mjs [slug] [--ui ar,tr]`:
  it compares each page with the English one (structure, `TOPIC` keys, empty or
  untranslated texts, lost German examples).

---

## 6. Technical setup

```
frontend/public/topics/
  topic.css                  shared styles + colour system + public chrome
  chrome.js                  public header, share button, call to action
  <lang>/<slug>.<ui>.html    one page per interface language
  <lang>/<slug>.js           shared German data + widgets
frontend/src/lib/topics.ts   the catalogue (order, level, title, summary)
frontend/src/pages/Learn.tsx the shelf
frontend/src/pages/Topic.tsx the reader (iframe + language menu + share)
frontend/build/topicsSeo.ts  public URLs, SEO <head>, topic list, sitemap
frontend/scripts/make_og_images.py   share-preview images
```

- **Register** the topic in `TOPICS` in `frontend/src/lib/topics.ts`: `slug`,
  `language`, `level` (CEFR band, e.g. `"A2–B1"`), and `title` and `summary`
  in every interface language. Array order is shelf order, so put a topic after the
  one it builds on.
- Pages are **plain static HTML**: no build step, no modules, no framework, no
  CDN, no web fonts beyond the self-hosted ones in `topic.css`. Scripts are a
  single IIFE in plain ES5-style JavaScript.
- The page must work **on its own** (open the file URL) and **embedded**. The
  reader loads it in a same-origin iframe, adds `embedded` to `<html>`, pins
  the light theme, and grows the iframe to the content height with a
  `ResizeObserver`. So don't use fixed heights, `position: fixed`, or
  internal scroll areas for the main content.
- **Links to other topics** use the app route and break out of the iframe:
  `<a href="/app/learn/de/cases" target="_top">`. On a public page,
  `chrome.js` rewrites them to the public address in the same language.
- `/topics/` is in the service worker's `navigateFallbackDenylist`
  (`frontend/vite.config.ts`), so the iframe always gets the real file. Keep
  it there.
- Hide things with the `hidden` attribute. If the element also has an inline
  `display`, add `[hidden] { display: none !important }` for it, because
  inline styles beat `hidden`.

### Public pages, sharing and SEO

Every topic is also a public page that needs no account, so it can be shared
and found by search engines:

| Address | Serves |
| --- | --- |
| `/learn/<lang>/<slug>` | the Persian page (default) |
| `/learn/<lang>/<slug>/<ui>` | the page in `en`, `de`, `ar` or `tr` |
| `/learn/<lang>` and `/learn/<lang>/<ui>` | the topic list, generated |
| `/sitemap.xml` | every public page with its hreflang links, generated |

- **Nothing to do per topic beyond registering it.** `build/topicsSeo.ts`
  reads `topics.ts` and, at build time, adds the following to each page's
  `<head>`:
  - the description (the topic's `summary`) and a canonical URL
  - `hreflang` links, Open Graph and Twitter tags
  - JSON-LD (`LearningResource` + `BreadcrumbList`)
  - `window.TOPIC_META` and `chrome.js`

  It also writes the topic-list pages and the sitemap. The same middleware
  serves all of this in `vite dev` and `vite preview`.
- **Don't hand-write SEO tags** into a topic page; change `topics.ts` (the
  `title` and `summary` are what search results and link previews show, so
  write them well).
- `chrome.js` adds the public header (Nemo Anki, all topics, language menu,
  share) and the end panel (share + call to action). It does nothing inside
  the app's iframe. Sharing uses the system share sheet where there is one,
  otherwise its own sheet: copy link, Telegram, WhatsApp, X, email.
- **Share-preview image:** run `python3 frontend/scripts/make_og_images.py`
  after adding a topic and commit the new `public/og/topics/<lang>-<slug>.png`.
  Without it, the page falls back to the generic image.
- **Server:** the build also writes each public page as a real file,
  `dist/learn/<lang>/<slug>[/<ui>]/index.html`. Render only finds that file
  when the address ends in `/`, so each public address has an exact rewrite
  to its file. A `/learn/*` rule after them sends every other address to
  `dist/learn/404.html`, a bilingual not-found page that links to the topic
  list. **This is automatic:** on every push to main that touches the
  topics, `.github/workflows/learn-routes.yml` waits for the deploy and runs
  `frontend/scripts/sync_render_routes.py`, which adds the topic's rules (one per language)
  and keeps the order right. If that workflow fails, the new topic's address
  shows the not-found page; rerun it from the Actions tab, or run the script
  by hand with `RENDER_API_KEY` from `.secrets/deploy.env`.
  Don't use placeholder rewrites (`/learn/:lang/:slug`): when the target file
  is missing, Render answers 200 with an empty body.
- **Reading language:** the app opens topics in the language last picked in the
  menu (kept on the device, `src/lib/topicLanguage.ts`), else in the interface
  language. A public address always shows its own language.
- Topic pages are cached by the service worker when they're read, not all up
  front: there are too many of them.
- `/learn`, `/sitemap.xml` and `/robots.txt` are in the service worker's
  `navigateFallbackDenylist` with `/topics/`.

---

## 7. Workflow for a new topic or an update

1. **Find the model.** Write the central idea in one sentence (see the table
   at the top). If it's a new angle on an existing model, **update that topic
   and add a bridge**. If it has its own model, **create a new topic** and
   link the two.
2. **Collect the content**: the model, its contrast pairs, its real
   exceptions, the traps for speakers of each page language, and a
   reference list in which every item has a reason.
3. **Check the German.** Every example must be natural and correct, and
   every highlighted article must have the right case and gender. When a
   model claims a case, check each item against it; anything that doesn't fit
   goes in the honest-limits section.
4. **Write the `.js`** first (data + widgets, reusing the parts above), then
   the **`en` page**, then the **other languages**, written natively.
   If learners meet the structure on imported cards, also add a rule to
   `frontend/src/lib/hintTopics.ts`, so a card's grammar hint links to the
   topic (`infinitive-zu` does this). When the backend shows a topic's
   explanations on cards, export them instead of writing them twice:
   after changing a verb, prefix or picture in `separable-verbs`, run
   `node frontend/scripts/export_separable_verbs.mjs`. The picture that
   carries the model belongs on the card too, not only the words: every
   verb there has a scene (before → after) in `SCENES`.
5. **Register** it in `topics.ts` and add **bridge links** to and from the
   related topics. Run `make_og_images.py` for its share-preview image.
6. **Verify** (checklist below), open a PR, wait for the checks to pass,
   merge, and confirm it's live.

---

## 8. Checklist before shipping

Content
- [ ] One central model, named in the lead and drawn in the overview figure.
- [ ] The lead opens with a real learner mistake.
- [ ] Contrast pairs that prove the model.
- [ ] Every reference item has its own why (form + case where relevant).
- [ ] An honest-limits section; nothing claimed as a rule that is a tendency.
- [ ] A traps section written for each language separately.
- [ ] A drill and a self-check whose feedback gives why + coloured sentence +
      translation.
- [ ] Bridge links to and from related topics (`target="_top"`).
- [ ] German examples checked: natural, correct case and gender, coloured
      correctly.

Technical
- [ ] Registered in `topics.ts` with title and summary in every language.
- [ ] Start the `frontend` dev server and open
      `/topics/<lang>/<slug>.<ui>.html` in each language. Click through every
      widget; run each drill and the practice deck to the end.
- [ ] In the browser console, check that no list item renders an empty
      meaning, translation or why (e.g. count
      `[...document.querySelectorAll('#vlist .why')].filter(x => !x.textContent.trim())`).
- [ ] `check_topic_languages.mjs` says `ok`, and its warnings were looked at.
- [ ] German renders LTR on the Persian and Arabic pages, including inside widgets.
- [ ] No console errors from the topic page.
- [ ] `npm run build` passes in `frontend/`.
- [ ] Printable sheet made (every language, one page), PNGs looked at, and
      embedded before the first practice section.
- [ ] Share-preview image generated (`public/og/topics/<lang>-<slug>.png`).
- [ ] Before testing a new build, unregister the service worker and clear
      caches in the browser, or you may be looking at the old files.
- [ ] With `vite preview`, open `/learn/<lang>/<slug>` and another language on a phone
      size and a desktop size: header, share sheet, end panel and links
      between topics all work.
- [ ] After merge, the **Learn routes** workflow passed, and the page is live at
      `https://anki.nemowise.com/learn/<lang>/<slug>` and listed in
      `https://anki.nemowise.com/sitemap.xml`.
