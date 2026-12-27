import secrets

from django.db import models


class DeckConfig(models.Model):
    """Anki-style "deck options" preset. Ease and multipliers are stored as
    integers in permille (2500 = 250%, 1300 = 130%) exactly like Anki, to
    avoid floating-point drift. Steps are space-separated minutes.

    See docs/ANKI_RESEARCH.md §4 for the defaults shipped here.
    """

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="deck_configs")
    name = models.CharField(max_length=80, default="Default")

    # Learning / relearning (space-separated minutes)
    learning_steps = models.CharField(max_length=120, default="1 10")
    relearning_steps = models.CharField(max_length=120, default="10")

    graduating_interval = models.PositiveIntegerField(default=1)   # days
    easy_interval = models.PositiveIntegerField(default=4)         # days

    starting_ease = models.PositiveIntegerField(default=2500)      # permille
    easy_bonus = models.PositiveIntegerField(default=1300)         # permille
    hard_interval = models.PositiveIntegerField(default=1200)      # permille
    interval_modifier = models.PositiveIntegerField(default=1000)  # permille
    new_interval = models.PositiveIntegerField(default=0)          # permille (lapse)
    minimum_interval = models.PositiveIntegerField(default=1)      # days
    maximum_interval = models.PositiveIntegerField(default=36500)  # days

    # Daily limits. `reviews_per_day` is the size of the whole daily round —
    # new cards count against it too (as in Anki's v3 scheduler), so due
    # reviews normally crowd new cards out. `new_min_per_day` reserves that
    # many of the round's slots for new cards anyway; `new_per_day` is the
    # most new cards introduced in a day. See apps.cards.queue.daily_allowance.
    new_per_day = models.PositiveIntegerField(default=20)
    new_min_per_day = models.PositiveIntegerField(default=0)
    reviews_per_day = models.PositiveIntegerField(default=200)

    leech_threshold = models.PositiveIntegerField(default=8)
    leech_suspend = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.name}"


class Deck(models.Model):
    """A hierarchically nestable group of cards. `parent` builds the tree
    (Anki's `::` separation); `full_name` joins the chain for display.
    """

    LANGUAGE_CHOICES = [
        ("de", "German"),
        ("en", "English"),
        ("", "Other"),
    ]

    class Bookmark(models.TextChoices):
        """Whether Home lists this deck — see apps.decks.bookmarks."""

        NONE = "", "Undecided"
        AUTO = "auto", "Bookmarked by the system"
        PINNED = "pinned", "Bookmarked by the user"
        HIDDEN = "hidden", "Removed by the user"

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="decks")
    name = models.CharField(max_length=120)
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="children"
    )
    config = models.ForeignKey(DeckConfig, on_delete=models.PROTECT, related_name="decks")
    language = models.CharField(max_length=4, choices=LANGUAGE_CHOICES, blank=True, default="")
    color = models.CharField(max_length=20, blank=True, default="")
    # When the user last opened a study session on *this* deck (not a child or
    # parent of it) — Home's "continue" list is the most recent of these.
    last_studied_at = models.DateTimeField(null=True, blank=True)
    bookmark = models.CharField(
        max_length=8, choices=Bookmark.choices, blank=True, default=Bookmark.NONE
    )

    # ---- Decks joined through a share link (see apps.decks.mirrors) ----
    # True on a viewer's linked copy of someone else's deck, and on every deck
    # below it: content comes from `source`, only the schedule is the viewer's.
    view_only = models.BooleanField(default=False, db_default=False)
    # The deck this one mirrors. Null on a view-only deck means the original
    # was deleted: the viewer keeps the copy as it last was.
    source = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="mirrors"
    )
    # When the copy was last brought up to date (set on its root deck).
    synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "parent", "name"], name="unique_deck_name_per_parent"
            ),
            # Opening a share link twice (or twice at once) gives one deck.
            models.UniqueConstraint(
                fields=["user", "source"],
                condition=models.Q(view_only=True, parent__isnull=True),
                name="unique_joined_deck",
            ),
        ]

    @property
    def bookmarked(self) -> bool:
        return self.bookmark in (self.Bookmark.AUTO, self.Bookmark.PINNED)

    @property
    def full_name(self) -> str:
        parts = [self.name]
        node = self.parent
        while node is not None:
            parts.append(node.name)
            node = node.parent
        return "::".join(reversed(parts))

    def descendant_ids(self) -> list[int]:
        """Self + all descendant deck ids (studying a parent studies its tree)."""
        ids = [self.id]
        frontier = [self.id]
        while frontier:
            children = list(
                Deck.objects.filter(parent_id__in=frontier).values_list("id", flat=True)
            )
            ids.extend(children)
            frontier = children
        return ids

    def __str__(self) -> str:
        return self.full_name


class LanguageLimit(models.Model):
    """A user's daily limits for every card whose front is in one language
    (the card's `language`, else its deck's), shared across all their decks.
    Same three numbers and meaning as on DeckConfig; the deck's own limits
    still apply inside it, so whichever is stricter wins. No row = no
    language-level limit. See apps.cards.queue.combined_allowance."""

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="language_limits")
    language = models.CharField(max_length=4)
    reviews_per_day = models.PositiveIntegerField(default=200)
    new_min_per_day = models.PositiveIntegerField(default=0)
    new_per_day = models.PositiveIntegerField(default=20)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["language"]
        constraints = [
            models.UniqueConstraint(fields=["user", "language"], name="unique_language_limit"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.language}"


class DeckShare(models.Model):
    """A deck the owner has shared with another user — grants that user the
    ability to Import a copy (see apps.decks.sharing), not live access."""

    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name="shares")
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="shared_decks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["deck", "user"], name="unique_deck_share"),
        ]


def new_share_token() -> str:
    return secrets.token_urlsafe(16)  # 128 random bits


class DeckShareLink(models.Model):
    """The link that lets anyone holding it add the deck to their own list,
    view-only (see apps.decks.mirrors). Turning it off keeps the row, so the
    page can say so; turning it on again issues a new token, so a link that got
    around stays dead."""

    deck = models.OneToOneField(Deck, on_delete=models.CASCADE, related_name="share_link")
    token = models.CharField(max_length=43, unique=True, default=new_share_token)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
