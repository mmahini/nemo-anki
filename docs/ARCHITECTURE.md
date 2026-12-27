# Architecture

Three Docker services, same shape as the sibling nemo-* projects.

```
┌────────────┐    /api proxy    ┌────────────┐     ┌────────────┐
│  frontend  │ ───────────────▶ │  backend   │ ──▶ │  postgres  │
│ Vite/React │   :5176 → :5173  │ Django/DRF │     │    :5436   │
└────────────┘                  │  :8004     │     └────────────┘
                                └────────────┘
                                      │
                                      ▼  Import flow
                                 Gemini API
```

## Backend apps

| App | Responsibility |
| --- | -------------- |
| `accounts` | Custom email User + email-OTP auth (JWT via SimpleJWT) |
| `decks` | `Deck` (hierarchical via `parent`) + `DeckConfig` (Anki deck options) |
| `cards` | `Card` (3 types + SRS state) + `ReviewLog`, the SM-2 `scheduler`, the study `queue` |
| `imports` | Gemini-backed text → draft-card parser (with deterministic fallback) |

## Key endpoints

| Method + path | Purpose |
| ------------- | ------- |
| `POST /api/auth/request-otp` · `/verify-otp` · `/refresh` | auth |
| `GET /api/me` | current user |
| `GET/POST /api/decks/` · `GET/PATCH/DELETE /api/decks/<id>/` | decks (with study counts) |
| `GET /api/decks/<id>/stats/` | new/learning/due counts |
| `GET /api/decks/<id>/study/` | next due queue (with interval previews) |
| `GET/POST /api/cards/` · `/cards/<id>/` | card CRUD |
| `POST /api/cards/<id>/answer/` | grade a card (1-4) → reschedule |
| `POST /api/cards/bulk/` | bulk-create (import "Proceed"); a card the deck already has is not added again, its review starts over |
| `POST /api/cards/undo/` | undo last answer |
| `GET /api/decks/<id>/custom-review/` | custom review: a deck's cards narrowed by filters (`types`, `states`, `due_after`, `lapsed`, `direction`, `order`, `limit`; `count=1` for just the total) |
| `POST /api/decks/<id>/custom-review/` | start a saved custom review round (same filters, as JSON) — its cards are dealt and fixed so it can be resumed |
| `GET /api/custom-reviews/` (`?status=active\|finished`, `?deck=`) · `GET/DELETE /api/custom-reviews/<id>/` | list rounds · resume one (remaining queue + cards) · discard it |
| `POST /api/custom-reviews/<id>/answer/` · `/undo/` · `/retry/` | answer the round's card (logs it, moves the queue; never reschedules, kept out of ReviewLog) · take back the latest answer · new round of the first-try misses |
| `POST /api/cards/<id>/custom-answer/` · `/cards/custom-undo/` | older unsaved custom-review answers (kept for cached clients) |
| `POST /api/import/parse/` | text → draft cards |
| `GET /api/health/` | liveness |

## Scheduling model

A `Card` carries its SRS state (`state`, `due`, `interval_days`, `ease`, `reps`,
`lapses`, `step_index`). Answering routes through `scheduler.answer(card, rating,
config, now)`, a pure SM-2 transition (see [ANKI_RESEARCH.md](./ANKI_RESEARCH.md)).
Every answer writes a `ReviewLog` with a pre-answer snapshot, enabling one-step
undo and stats.

## Data scoping

Everything is per-user. Decks/cards are filtered by `request.user`. Finishing
onboarding gives a user one empty deck per language they're learning ("My
German"), and a language added later gets one too — once per language, never
again after that (`apps.decks.defaults`). The Menschen + Oxford trees come with
the placement test, or on demand with `manage.py seed_decks`
(`apps.cards.seeding.seed_for_user`).

Decks and podcast folders can be shared by link (`core.share_links`); only the
owner sees who joined. Joining a folder adds the user to its `allowed_users`.
Joining a deck gives the user a view-only copy (`Deck.view_only`), because a
card's schedule is stored on the card row: `apps.decks.mirrors` brings the
copy's content in line with the original when it is opened, and never writes the
schedule. Anything that writes to a deck must call
`apps.decks.access.ensure_editable`, and anything that looks a deck up by name
to add to it must filter `view_only=False`.

## Production

Backend on Render (gunicorn, free tier), frontend on Vercel, shared Render
Postgres with a dedicated `nemo_anki` schema. See [DEPLOY.md](./DEPLOY.md).
