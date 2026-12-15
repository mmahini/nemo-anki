"""Import episodes prepared offline by scripts/podcasts/ into the database and private storage.

Each episode folder holds meta.json, audio.mp3, transcript.pdf, timed.json and,
optionally, gloss.json. Re-running updates episodes in place (matched on `key`),
and re-uploads media only with --media. A new source starts as "by request"
(signed-in users see its card and must be approved for the episodes); --allow
puts users on the source's allow-list. Access is otherwise managed in the admin.

    python manage.py import_podcasts ~/nemo-podcasts/raw/* --allow me@example.com
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.podcasts.models import REQUEST, Episode, PodcastSeries, PodcastSource

SOURCES = {
    "dhochd": {"name": "Deutsch hoch Deutsch", "handle": "@dhochd", "url": "https://t.me/dhochd"},
}
SERIES = {
    "langsame-nachrichten": {
        "title": "Langsame Nachrichten",
        "publisher": "Deutsche Welle — Deutsch lernen mit Nachrichten",
        "description": "Die Nachrichten des Tages, langsam gesprochen.",
        "position": 20,
    },
    "gruesse-aus-deutschland": {
        "title": "Grüße aus Deutschland",
        "publisher": "",
        "description": "Anna und Ardhi sprechen über Alltag und Grammatik.",
        "position": 10,
    },
}


class Command(BaseCommand):
    help = "Import offline-prepared podcast episodes (private by default)."

    def add_arguments(self, parser):
        parser.add_argument("folders", nargs="+")
        parser.add_argument("--allow", action="append", default=[], help="Email put on the source's allow-list")
        parser.add_argument("--media", action="store_true", help="Re-upload audio/PDF for existing episodes")
        parser.add_argument("--source", default="dhochd", help="Source slug (and key prefix for episode identity)")

    def handle(self, *args, folders, allow, media, source: str, **opts):
        source_key = source
        users = []
        for email in allow:
            user = get_user_model().objects.filter(email__iexact=email).first()
            if user is None:
                raise CommandError(f"No user with email {email}")
            users.append(user)

        source = self._source(source_key)
        if users:
            source.allowed_users.add(*users)
        touched_series = set()
        for folder in sorted(Path(f).expanduser() for f in folders):
            if not (folder / "meta.json").exists():
                continue
            meta = json.loads((folder / "meta.json").read_text())
            timed_path = folder / "timed.json"
            if not timed_path.exists():
                self.stderr.write(f"skip {folder.name}: not aligned yet")
                continue
            timed = json.loads(timed_path.read_text())
            gloss_path = folder / "gloss.json"
            glossary = json.loads(gloss_path.read_text()) if gloss_path.exists() else {}
            series = self._series(source, meta["series"])
            touched_series.add(series)
            created = self._episode(series, meta, timed, glossary, folder, source_key, media)
            self.stdout.write(f"{'created' if created else 'updated'} {folder.name}")

        for series in touched_series:
            self._renumber(series)
        self.stdout.write(self.style.SUCCESS(f"done: {len(touched_series)} series"))

    def _source(self, key: str) -> PodcastSource:
        info = SOURCES.get(key, {"name": key, "handle": f"@{key}", "url": f"https://t.me/{key}"})
        source, _ = PodcastSource.objects.get_or_create(slug=key, defaults={**info, "access": REQUEST})
        return source

    def _series(self, source: PodcastSource, slug: str) -> PodcastSeries:
        info = SERIES.get(slug, {"title": slug.replace("-", " ").title()})
        series, created = PodcastSeries.objects.get_or_create(slug=slug, defaults={**info, "source": source})
        if not created and slug in SERIES:  # keep titles and credits in step with this file
            PodcastSeries.objects.filter(pk=series.pk).update(**info)
        return series

    @transaction.atomic
    def _episode(self, series, meta, timed, glossary, folder: Path, source: str, media: bool) -> bool:
        key = f"{source}:{meta['audio_msg_id']}"
        ep = Episode.objects.filter(key=key).first()
        created = ep is None
        if created:
            ep = Episode(key=key, series=series)
        ep.series = series
        ep.source_post_id = meta["audio_msg_id"]
        ep.title = timed.get("title") or self._title_from(meta)
        ep.level = meta["level"]
        ep.published_at = datetime.fromisoformat(meta["published_at"])
        ep.duration_seconds = int(meta.get("duration") or timed.get("duration") or 0)
        ep.transcript = timed
        if glossary:
            ep.glossary = glossary
        if created or media or not ep.audio:
            with open(folder / "audio.mp3", "rb") as fh:
                ep.audio.save("audio.mp3", File(fh), save=False)
        if (created or media or not ep.pdf) and (folder / "transcript.pdf").exists():
            with open(folder / "transcript.pdf", "rb") as fh:
                ep.pdf.save("transcript.pdf", File(fh), save=False)
        ep.save()
        return created

    @staticmethod
    def _title_from(meta) -> str:
        # DW news has no per-episode title: name it by the date in the PDF's file name
        # ("Langsame Nachrichten 11.12.2026.pdf"), which can differ from the post date.
        m = re.search(r"\d{2}\.\d{2}\.\d{4}", meta.get("pdf_filename", ""))
        day = m.group(0) if m else datetime.fromisoformat(meta["published_at"]).strftime("%d.%m.%Y")
        return f"Nachrichten vom {day}"

    @staticmethod
    def _renumber(series: PodcastSeries) -> None:
        for i, ep in enumerate(series.episodes.order_by("published_at", "id"), start=1):
            if ep.number != i:
                Episode.objects.filter(pk=ep.pk).update(number=i)
