"""Podcasts: audio episodes with a word-timed transcript and precomputed glosses.

Everything heavy happens offline on a maintainer's Mac (scripts/podcasts/):
downloading from the source, cleaning the transcript PDF, aligning it to the
audio with Whisper and translating words/sentences. Production only stores and
serves the results, so nothing here calls an AI service at runtime.

Visibility is deliberate. The first source (the @dhochd Telegram channel, which
reposts Deutsche Welle and other publishers' material with content protection
on) is imported for one user's personal study: we hold no right to redistribute
it. So a series starts **private**: visible to staff and to the users listed in
`allowed_users` only, and never on a public or shareable page. Flip a series (or
a single episode) to public only once the rights holder has agreed.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from .storage import get_private_storage, media_upload_to

PRIVATE = "private"
PUBLIC = "public"
INHERIT = "inherit"


class PodcastSeries(models.Model):
    VISIBILITY = [(PRIVATE, "Private: staff and allowed users"), (PUBLIC, "Public: every signed-in user")]

    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    language = models.CharField(max_length=4, default="de")
    # Where the episodes came from, for attribution and re-imports.
    source_url = models.URLField(blank=True, default="")
    publisher = models.CharField(max_length=200, blank=True, default="")
    visibility = models.CharField(max_length=10, choices=VISIBILITY, default=PRIVATE)
    allowed_users = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="podcast_series")
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "title"]
        verbose_name_plural = "podcast series"

    def __str__(self) -> str:
        return self.title


class Episode(models.Model):
    VISIBILITY = [(INHERIT, "Same as series"), *PodcastSeries.VISIBILITY]

    series = models.ForeignKey(PodcastSeries, on_delete=models.CASCADE, related_name="episodes")
    # Stable identity from the source (e.g. "dhochd:69"), so re-imports update in place.
    key = models.CharField(max_length=80, unique=True)
    number = models.PositiveIntegerField(default=0)
    title = models.CharField(max_length=200)
    # CEFR, as the source labels it: "B2", or a span like "A2-B1".
    level = models.CharField(max_length=8, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)

    audio = models.FileField(storage=get_private_storage, upload_to=media_upload_to, max_length=200)
    pdf = models.FileField(storage=get_private_storage, upload_to=media_upload_to, max_length=200, blank=True)
    # The word-timed transcript (format: scripts/podcasts/align.py).
    transcript = models.JSONField(default=dict, blank=True)
    # Precomputed meanings (format: scripts/podcasts/gloss.py): {"words": {...}, "sentences": {...}}.
    glossary = models.JSONField(default=dict, blank=True)

    visibility = models.CharField(max_length=10, choices=VISIBILITY, default=INHERIT)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at", "-id"]

    def __str__(self) -> str:
        return f"{self.series.title} – {self.title}"

    @property
    def effective_visibility(self) -> str:
        return self.series.visibility if self.visibility == INHERIT else self.visibility


def visible_episodes(user):
    """Episodes this user may list, open and stream. Staff see everything published."""
    qs = Episode.objects.filter(is_published=True).select_related("series")
    if not user or not user.is_authenticated:
        return qs.none()
    if user.is_staff:
        return qs
    public = Q(visibility=PUBLIC) | Q(visibility=INHERIT, series__visibility=PUBLIC)
    allowed = Q(series__allowed_users=user)
    return qs.filter(public | allowed).distinct()


class EpisodeProgress(models.Model):
    """Where a user is in an episode, and whether they've finished it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="podcast_progress")
    episode = models.ForeignKey(Episode, on_delete=models.CASCADE, related_name="progress")
    position_seconds = models.FloatField(default=0)
    listened_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "episode"], name="uniq_podcast_progress")]
