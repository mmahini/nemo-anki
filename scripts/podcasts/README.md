# Podcast pipeline (local, on a Mac)

Everything here runs on a maintainer's Mac. Production only receives the results
(audio, transcript PDF, word timings, glosses) and never calls an AI service.

Telegram credentials and the Telethon session live in `.secrets/` (gitignored, as is
`*.session`). They must never be copied to Render, CI, GitHub secrets or git.

```bash
python3 -m venv ~/.venvs/nemo-podcasts
~/.venvs/nemo-podcasts/bin/pip install -r scripts/podcasts/requirements.txt
PY=~/.venvs/nemo-podcasts/bin/python

$PY scripts/podcasts/tg_login.py                      # once; you type the phone code
$PY scripts/podcasts/tg_list.py > /tmp/dhochd.jsonl   # optional: see what's in the channel
$PY scripts/podcasts/tg_download.py ~/nemo-podcasts/raw   # new episodes only
$PY scripts/podcasts/align.py ~/nemo-podcasts/raw/*/      # Whisper on the GPU → timed.json
$PY scripts/podcasts/gloss.py ~/nemo-podcasts/raw/*/      # Gemini, ~$0.02/episode → gloss.json
```

In a git worktree, set `NEMO_SECRETS=/path/to/main/checkout/.secrets`.

Then import, from `backend/` with the production database and R2 settings in the
environment (see `.secrets/deploy.env`):

```bash
python manage.py import_podcasts ~/nemo-podcasts/raw/* --allow you@example.com
```

## What each step does

- **tg_download.py** pairs each `#Skript` PDF with the audio posted just before it and
  reads the level from the hashtag (`#B2`, `#A2_B1`). Writes `<series>-<msg id>/` folders.
- **parse_pdf.py** cleans the PDF: drops page headers and numbers, re-joins words split
  across lines, keeps bold lines as headings, speaker labels ("Anna:") and stage
  directions in italics ("(ironisch)", never timed).
- **align.py** transcribes the audio with word timestamps, then matches the PDF words
  onto what Whisper heard. Words it can't match get times interpolated between their
  neighbours. Transcribe-and-match beats forced alignment here: forced alignment
  squeezes words into the sound effects and jingles these episodes have.
- **gloss.py** gives every word its lemma and meaning *in its sentence* (so "rührt … um"
  glosses as "umrühren"), plus a Persian and English translation of each sentence.

## Visibility

Imported series are **private**: staff and the users passed with `--allow` only. We have
no right to redistribute this material. Open a series up (Django admin → Podcast series →
visibility) only once the rights holder agrees.
