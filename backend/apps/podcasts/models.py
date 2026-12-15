"""Podcasts: audio episodes with a word-timed transcript and precomputed glosses.

Everything heavy happens offline on a maintainer's Mac (scripts/podcasts/):
downloading from the source, cleaning the transcript PDF, aligning it to the
audio with Whisper and translating words and sentences. Production only stores
and serves the results, so nothing here calls an AI service at runtime.

Structure: a **source** (where the material comes from, e.g. the Telegram channel
Deutsch hoch Deutsch, @dhochd) holds one or more **series**, which hold **episodes**.

Access is decided per source, because permission is given per source:
  * `request` (the default): every signed-in user sees the source's card (credit,
    episode count, levels) but no episode content until staff approve their
    PodcastAccessRequest;
  * `open`: every signed-in user gets the episodes;
  * `private`: only staff and the source's `allowed_users` even see the card.
Staff always have access. Nothing is ever served to anonymous users.

Takedown is one step in the Django admin, no redeploy: untick `is_published` on
the source (everything goes) or on a single episode.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from .storage import get_private_storage, media_upload_to

# Source access modes.
PRIVATE = "private"
REQUEST = "request"
OPEN = "open"

# Access request states.
PENDING = "pending"
APPROVED = "approved"
REJECTED = "rejected"
REVOKED = "revoked"


class PodcastSource(models.Model):
    ACCESS = [
        (REQUEST, "By request: card visible to all, episodes after approval"),
        (OPEN, "Open: every signed-in user"),
        (PRIVATE, "Private: staff and allowed users only"),
    ]

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=200)  # "Deutsch hoch Deutsch"
    handle = models.CharField(max_length=80, blank=True, default="")  # "@dhochd"
    url = models.URLField(blank=True, default="")  # the channel
    access = models.CharField(max_length=10, choices=ACCESS, default=REQUEST)
    allowed_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="podcast_sources",
        help_text="Always have access, without a request.",
    )
    is_published = models.BooleanField(
        default=True, help_text="Untick to take the whole source down at once."
    )
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.handle})" if self.handle else self.name

    def post_url(self, post_id: int | None) -> str:
        """Link to one post, for Telegram channels (https://t.me/<handle>/<id>)."""
        if not post_id or not self.url.startswith("https://t.me/"):
            return ""
        return f"{self.url.rstrip('/')}/{post_id}"


class PodcastSeries(models.Model):
    source = models.ForeignKey(PodcastSource, on_delete=models.CASCADE, related_name="series")
    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    language = models.CharField(max_length=4, default="de")
    # Who made the material, when that isn't the source itself (e.g. Deutsche Welle).
    publisher = models.CharField(max_length=200, blank=True, default="")
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "title"]
        verbose_name_plural = "podcast series"

    def __str__(self) -> str:
        return self.title


class Episode(models.Model):
    series = models.ForeignKey(PodcastSeries, on_delete=models.CASCADE, related_name="episodes")
    # Stable identity from the source (e.g. "dhochd:69"), so re-imports update in place.
    key = models.CharField(max_length=80, unique=True)
    # The source's own post for this episode, for the credit link.
    source_post_id = models.PositiveIntegerField(null=True, blank=True)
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
    # Precomputed meanings (format: scripts/podcasts/gloss.py).
    glossary = models.JSONField(default=dict, blank=True)

    is_published = models.BooleanField(default=True, help_text="Untick to take this episode down.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at", "-id"]

    def __str__(self) -> str:
        return f"{self.series.title} – {self.title}"

    @property
    def source_post_url(self) -> str:
        return self.series.source.post_url(self.source_post_id)


class PodcastAccessRequest(models.Model):
    STATUS = [(PENDING, "Pending"), (APPROVED, "Approved"), (REJECTED, "Rejected"), (REVOKED, "Revoked")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="podcast_requests")
    source = models.ForeignKey(PodcastSource, on_delete=models.CASCADE, related_name="requests")
    status = models.CharField(max_length=10, choices=STATUS, default=PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "source"], name="uniq_podcast_access_request")]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user} → {self.source} ({self.status})"


class PodcastReport(models.Model):
    """'Report / request removal' from a listener — a rights claim or a problem."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    source = models.ForeignKey(PodcastSource, on_delete=models.CASCADE, related_name="reports")
    episode = models.ForeignKey(Episode, on_delete=models.SET_NULL, null=True, blank=True, related_name="reports")
    message = models.TextField(blank=True, default="")
    handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


def listed_sources(user):
    """Sources whose card this user may see."""
    qs = PodcastSource.objects.filter(is_published=True)
    if not user or not user.is_authenticated:
        return qs.none()
    if user.is_staff:
        return qs
    return qs.filter(Q(access__in=[REQUEST, OPEN]) | Q(allowed_users=user)).distinct()


def accessible_source_ids(user) -> set[int]:
    """Sources whose episodes this user may list, open and stream."""
    if not user or not user.is_authenticated:
        return set()
    qs = PodcastSource.objects.filter(is_published=True)
    if user.is_staff:
        return set(qs.values_list("id", flat=True))
    approved = PodcastAccessRequest.objects.filter(user=user, status=APPROVED).values("source_id")
    return set(
        qs.filter(Q(access=OPEN) | Q(allowed_users=user) | Q(id__in=approved)).values_list("id", flat=True)
    )


def visible_episodes(user):
    """Episodes this user may list, open and stream."""
    ids = accessible_source_ids(user)
    return Episode.objects.filter(
        is_published=True, series__source_id__in=ids
    ).select_related("series", "series__source")


class EpisodeProgress(models.Model):
    """Where a user is in an episode, and whether they've finished it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="podcast_progress")
    episode = models.ForeignKey(Episode, on_delete=models.CASCADE, related_name="progress")
    position_seconds = models.FloatField(default=0)
    listened_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "episode"], name="uniq_podcast_progress")]
