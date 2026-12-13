# nemo-anki

A language-learning app: spaced-repetition decks, books, reels, and a Learn
tab of in-depth grammar topics. Backend: Django (`backend/`). Frontend: React +
Vite (`frontend/`). See `README.md` and `docs/` for the full picture.

## Learn topics

Before writing a new Learn topic or changing an existing one
(`frontend/public/topics/`), read **`docs/LEARN_TOPICS.md`** and follow it.
It is the framework the topics are written to: the teaching principles, the
page structure, the reusable parts, the colour system, the fa/en rules, and
the checklist a topic must pass before it ships.

When a topic teaches something new about how topics should be written, update
`docs/LEARN_TOPICS.md` in the same PR.
