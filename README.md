# Nemo Anki

**An AI language tutor built around real Anki-style spaced repetition, for German and English.**

[**Live app: anki.nemowise.com**](https://anki.nemowise.com)

[![Nemo Anki landing page](docs/assets/landing.png)](https://anki.nemowise.com)

Paste a page from your coursebook and the AI drafts the flashcards. Then review
them on Anki's proven schedule, and practise reading, writing and conversation
with the same vocabulary.

## Features

- **Spaced repetition**: a faithful SM-2 scheduler with Again / Hard / Good / Easy grading
- **AI import**: turns pasted text into editable vocab, sentence and grammar cards
- **Made for each language**: der/die/das colour-coding, plurals and conjugations for German; collocations and IPA for English
- **Practice**: translation exercises with AI feedback, and conversation with an AI partner
- **Books, podcasts and Reels**: learn from real material and turn new words into cards
- **Learn**: in-depth German grammar topics in English and Persian
- **Study together**: study buddies, and a classroom view for teachers
- **Reminders**: Web Push and Telegram, in an installable PWA

![Pasted text turned into flashcards by the AI](docs/assets/ai-import.png)

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | React 18, TypeScript, Vite |
| Backend | Django 5, Django REST Framework, Celery |
| Data | PostgreSQL 16, Redis |
| AI | Google Gemini |
| Local setup | Docker Compose |

## Quick start

```bash
cp .env.example .env   # add GEMINI_API_KEY to enable the AI features
docker compose up --build
```

Then open:

- App: <http://localhost:5176>
- API: <http://localhost:8004/api/>
- Health check: <http://localhost:8004/api/health/>
- Django admin: <http://localhost:8004/admin/> (`make createsuperuser` first)

Sign in with any email. Without a `RESEND_API_KEY` (the local default) the 5-digit
code is shown on the verify screen; with one, it is emailed.

New accounts start with an empty deck list. Create your own decks (and nest them)
from the Decks page, or run `make seed-decks` to load the ready-made Menschen +
Oxford Word Skills trees.

## Repo layout

```
backend/    Django project + accounts / decks / cards / imports apps
frontend/   Vite + React + TS — auth, deck list, review UI, import
docs/       Anki research, review-UX research, deploy plan, design notes
```

## How it works

- **Scheduling** is a faithful re-implementation of Anki's classic **SM-2**
  algorithm (states, four buttons, learning steps, ease, lapses, leeches). It
  lives in [`backend/apps/cards/scheduler.py`](backend/apps/cards/scheduler.py)
  and is covered by a unit-test suite. See [docs/ANKI_RESEARCH.md](docs/ANKI_RESEARCH.md).
- **Review UI** is keyboard-first (`Space` flip, `1-4` grade, `u` undo, `Esc`
  exit) with predicted next-intervals on each button. See
  [docs/REVIEW_UX_RESEARCH.md](docs/REVIEW_UX_RESEARCH.md).
- **Import** (`/app/import`) parses pasted text into draft cards via Gemini, you
  edit them, pick a deck, and click **Proceed** to bulk-create.

## Documentation

- [docs/ANKI_RESEARCH.md](docs/ANKI_RESEARCH.md) — AnkiWeb features + the exact SM-2 logic we ship
- [docs/REVIEW_UX_RESEARCH.md](docs/REVIEW_UX_RESEARCH.md) — review-screen UX research & decisions
- [docs/GERMAN_COLORS.md](docs/GERMAN_COLORS.md) — der/die/das colour system
- [docs/GRAMMAR_CARDS.md](docs/GRAMMAR_CARDS.md) — the grammar-card design (cloze + table)
- [docs/LEARN_TOPICS.md](docs/LEARN_TOPICS.md) — how to write Learn topics: teaching principles, page structure, parts, checklist
- [docs/BOOK_CONTENT.md](docs/BOOK_CONTENT.md) — Menschen & Oxford deck structure
- [docs/DEPLOY.md](docs/DEPLOY.md) — Render + Vercel + shared Postgres deployment plan
- [docs/FUTURE.md](docs/FUTURE.md) — deferred ideas / backlog (e.g. background book processing)
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — day-to-day workflow
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — services, endpoints, structure

## Contributors

[mmahini](https://github.com/mmahini) ·
[ameneyazdian101](https://github.com/ameneyazdian101) ·
[ssalehi2112](https://github.com/ssalehi2112)
