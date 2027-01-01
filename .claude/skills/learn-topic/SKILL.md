---
name: learn-topic
description: Write or update a Learn topic (an in-depth interactive grammar page in frontend/public/topics/) for nemo-anki. Use when asked to make a new Learn topic, turn an idea or voice note into a topic, or extend an existing one.
---

# Learn topic

Learn topics are written to one framework: **`docs/LEARN_TOPICS.md`**. Read
it in full before you start, then:

1. **Find the model.** State the topic's central idea in one sentence. Decide
   whether it extends an existing topic (update it and add a bridge) or needs
   its own topic (create it and link the two). The table at the top of the
   doc lists each existing topic's model.
2. **Collect the content:** contrast pairs, honest limits, traps for English
   and for Persian speakers, and a reference list where every item has its own
   reason.
3. **Check the German** example by example: natural, correct case and gender,
   coloured with the right classes.
4. **Build** `<slug>.js` (German data + widgets, reusing the parts in the doc),
   then `<slug>.en.html`, then the other interface languages, written natively, with the
   same `window.TOPIC` keys.
5. **Register** the topic in `frontend/src/lib/topics.ts` and add bridge links
   to and from related topics.
6. **Verify** with the checklist at the end of the doc: start the `frontend`
   dev server, click through every widget on both pages, check for empty keys
   and LTR German in the Persian page, and run `npm run build`.
7. Open a PR. If this topic taught something new about how topics should be
   written, update `docs/LEARN_TOPICS.md` in the same PR.
