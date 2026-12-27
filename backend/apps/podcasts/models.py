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

A **folder** is a source with an `owner`: a user's own collection of podcasts, each
one a series read from a public RSS feed (feeds.py). It is `private` (the owner and
the people who joined through its share link, its `allowed_users`; staff see it neither in
the app nor in the admin) or `open` (public: every signed-in user). Its audio stays on the publisher's server; we keep the link only.
An episode's text in a folder (transcript, glosses, PDF, the link to the publisher's
script) is for the owner and the people the owner gave it to, its `transcript_users`;
see `may_see_text`. Everyone else gets the episode without it.
Every query that returns podcasts goes through `listed_sources`,
`accessible_source_ids` or `visible_episodes`, which is where this is enforced.

Takedown is one step in the Django admin, no redeploy: untick `is_published` on
the source (everything goes) or on a single episode.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from core.share_links import ShareLink, new_share_token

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

    # Set on a user's own folder; null on the library's sources.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="podcast_folders"
    )
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=200)  # "Deutsch hoch Deutsch"
    handle = models.CharField(max_length=80, blank=True, default="")  # "@dhochd"
    url = models.URLField(blank=True, default="")  # the channel
    access = models.CharField(max_length=10, choices=ACCESS, default=REQUEST)
    allowed_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="podcast_sources",
        help_text="Always have access, without a request. For a folder: who joined through its link.",
    )
    # Folders only: which of the people it's shared with also get the episodes' text.
    transcript_users = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    is_published = models.BooleanField(
        default=True, help_text="Untick to take the whole source down at once."
    )
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "name"]
        constraints = [
            # A folder is private or public; "by request" is for the library's sources.
            models.CheckConstraint(
                check=Q(owner__isnull=True) | Q(access__in=[PRIVATE, OPEN]), name="podcast_folder_private_or_open"
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.handle})" if self.handle else self.name

    def set_transcript(self, user, allowed: bool) -> None:
        if allowed:
            self.transcript_users.add(user)
        else:
            self.transcript_users.remove(user)

    def post_url(self, post_id: int | None) -> str:
        """Link to one post, for Telegram channels (https://t.me/<handle>/<id>)."""
        if not post_id or not self.url.startswith("https://t.me/"):
            return ""
        return f"{self.url.rstrip('/')}/{post_id}"


class PodcastFolderLink(ShareLink):
    """The link that adds whoever opens it to a folder's `allowed_users`.

    It comes in two: joining with `token` gives the folder without the episodes' text,
    joining with `transcript_token` gives the text too (`transcript_users`). They are
    separate so a link sent out without the text can never turn into one with it.
    They go on and off together."""

    folder = models.OneToOneField(PodcastSource, on_delete=models.CASCADE, related_name="share_link")
    transcript_token = models.CharField(max_length=43, unique=True, null=True, editable=False)

    @classmethod
    def turn_on(cls, **target):
        cls.objects.filter(**target, active=False).update(transcript_token=None)  # like token: a new one
        return super().turn_on(**target).with_transcript_token()

    def with_transcript_token(self):
        """Makes the second link where it's missing. Safe when two requests do it at once."""
        if self.active and not self.transcript_token:
            type(self).objects.filter(pk=self.pk, transcript_token=None).update(transcript_token=new_share_token())
            self.refresh_from_db()
        return self


class PodcastSeries(models.Model):
    source = models.ForeignKey(PodcastSource, on_delete=models.CASCADE, related_name="series")
    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    language = models.CharField(max_length=4, default="de")
    # Who made the material, when that isn't the source itself (e.g. Deutsche Welle).
    publisher = models.CharField(max_length=200, blank=True, default="")
    # For a podcast in a folder: its RSS feed, and its own web page.
    feed_url = models.URLField(max_length=500, blank=True, default="")
    page_url = models.URLField(max_length=1000, blank=True, default="")
    # For a course, whose feed isn't in lesson order: [[episode guid, YouTube id or "",
    # link to the lesson's text or "" (may be left out)], …].
    lessons = models.JSONField(default=list, blank=True)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "title"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "feed_url"], condition=~Q(feed_url=""), name="uniq_podcast_feed_per_folder"
            )
        ]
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
    # Blank when a feed doesn't say.
    level = models.CharField(max_length=8, db_index=True, blank=True, default="")
    description = models.TextField(blank=True, default="")
    published_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)

    # Either our own private file, or (feed episodes) the publisher's file, never copied.
    audio = models.FileField(storage=get_private_storage, upload_to=media_upload_to, max_length=200, blank=True)
    remote_audio_url = models.URLField(max_length=1000, blank=True, default="")
    page_url = models.URLField(max_length=1000, blank=True, default="")  # the publisher's page
    # The episode as a video on the publisher's own YouTube channel, shown in YouTube's player.
    youtube_id = models.CharField(max_length=20, blank=True, default="")
    # The publisher's own page with the episode's text. We link to it and never copy it.
    text_url = models.URLField(max_length=1000, blank=True, default="")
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
        return self.page_url or self.series.source.post_url(self.source_post_id)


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


def not_someone_elses_private(user, prefix: str = "") -> Q:
    """Everything except private folders of other users. Applies to staff too.
    `prefix` is the lookup path to the source, e.g. "series__source__". Used by the
    admin as is; in the app, folders shared with the user come on top."""
    return (
        Q(**{f"{prefix}owner__isnull": True}) | Q(**{f"{prefix}owner": user}) | Q(**{f"{prefix}access": OPEN})
    )


def _open_to(user) -> Q:
    # A subquery, not a join on allowed_users, so no source comes back twice.
    return not_someone_elses_private(user) | Q(id__in=user.podcast_sources.values("id"))


def listed_sources(user):
    """Sources (library cards and folders) whose card this user may see."""
    qs = PodcastSource.objects.filter(is_published=True)
    if not user or not user.is_authenticated:
        return qs.none()
    qs = qs.filter(_open_to(user))
    if user.is_staff:
        return qs
    return qs.filter(Q(owner=user) | Q(access__in=[REQUEST, OPEN]) | Q(allowed_users=user)).distinct()


def accessible_source_ids(user) -> set[int]:
    """Sources whose episodes this user may list, open and stream."""
    if not user or not user.is_authenticated:
        return set()
    qs = PodcastSource.objects.filter(is_published=True).filter(_open_to(user))
    if user.is_staff:
        return set(qs.values_list("id", flat=True))
    approved = PodcastAccessRequest.objects.filter(user=user, status=APPROVED).values("source_id")
    return set(
        qs.filter(
            Q(owner=user) | Q(access=OPEN) | Q(allowed_users=user) | Q(id__in=approved)
        ).values_list("id", flat=True)
    )


def visible_episodes(user):
    """Episodes this user may list, open and stream."""
    ids = accessible_source_ids(user)
    return Episode.objects.filter(
        is_published=True, series__source_id__in=ids
    ).select_related("series", "series__source")


def may_see_text(user, source: PodcastSource) -> bool:
    """Whether someone who can open the source's episodes also gets their text.
    In a folder that takes the owner's say-so for that person, public or not, staff or not."""
    if source.owner_id is None or source.owner_id == user.id:
        return True
    return (
        source.transcript_users.filter(pk=user.pk).exists() and source.allowed_users.filter(pk=user.pk).exists()
    )


class EpisodeProgress(models.Model):
    """Where a user is in an episode, and whether they've finished it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="podcast_progress")
    episode = models.ForeignKey(Episode, on_delete=models.CASCADE, related_name="progress")
    position_seconds = models.FloatField(default=0)
    listened_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "episode"], name="uniq_podcast_progress")]
