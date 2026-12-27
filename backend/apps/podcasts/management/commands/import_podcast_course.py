"""Put a course made of podcast feeds in a private folder of one user's, with its
lessons in course order and, where there is one, each lesson's YouTube video and a link
to the publisher's page with its text (scripts/podcasts/course_text_links.py).

The course is a JSON file, kept out of git because folders are private:

    {"folder": "Name", "podcasts": [
        {"title": "Part 1", "url": "https://…/podcast.rss", "lessons": [["<guid>", "<YouTube id or empty>", "<text link, optional>"], …]}
    ]}

Safe to run again: it updates in place, keeps progress, and leaves the folder's name
and public/private setting as the owner has them.

    python manage.py import_podcast_course course.json --owner me@example.com
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.podcasts.feeds import FeedError, add_or_refresh
from apps.podcasts.models import PRIVATE, PodcastSource


class Command(BaseCommand):
    help = "Import a course of podcast feeds into a user's private folder."

    def add_arguments(self, parser):
        parser.add_argument("course", help="JSON file describing the course")
        parser.add_argument("--owner", required=True, help="Email of the folder's owner")

    def handle(self, *args, course, owner, **opts):
        user = get_user_model().objects.filter(email__iexact=owner).first()
        if user is None:
            raise CommandError("No user with that email")
        data = json.loads(Path(course).expanduser().read_text())
        # Found by its feeds first, so a folder the owner has renamed is still the same one.
        mine = PodcastSource.objects.filter(owner=user)
        folder = (
            mine.filter(series__feed_url__in=[p["url"] for p in data["podcasts"]]).first()
            or mine.filter(name=data["folder"]).first()
            or PodcastSource.objects.create(
                owner=user, name=data["folder"], access=PRIVATE, slug=f"f-{uuid.uuid4().hex[:16]}"
            )
        )
        for podcast in data["podcasts"]:
            try:
                series, created, updated = add_or_refresh(
                    folder, podcast["url"], title=podcast["title"], lessons=podcast["lessons"]
                )
            except FeedError as e:
                raise CommandError(f"{podcast['title']}: {e.code}") from None
            self.stdout.write(f"{series.title}: {series.episodes.count()} episodes ({created} new, {updated} updated)")
            without = series.episodes.filter(text_url="").order_by("number").values_list("title", flat=True)
            if without:
                self.stdout.write(f"  without a text link ({len(without)}): " + ", ".join(without))
        self.stdout.write(self.style.SUCCESS(f"folder is {folder.access}"))
