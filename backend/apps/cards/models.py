from django.db import models
from django.utils import timezone


class CardType(models.TextChoices):
    """What the card teaches. Mostly a part of speech — "vocab" is the catch-all
    for a word whose role has no type of its own, and "sentence"/"grammar" are
    the two non-word formats. "perfekt" drills one German verb's Perfekt form:
    front "kaufen" (shown with a "Perfekt?" cue), back "habe … gekauft".
    "connector" drills the word order a German connector forces ("Ich bin
    müde. Deshalb gehe ich …"); its structure lives in Card.word_order."""

    VOCAB = "vocab", "Vocabulary"
    SENTENCE = "sentence", "Sentence"
    GRAMMAR = "grammar", "Grammar"
    VERB = "verb", "Verb"
    ADJECTIVE = "adjective", "Adjective"
    ADVERB = "adverb", "Adverb"
    PREPOSITION = "preposition", "Preposition"
    PERFEKT = "perfekt", "Perfekt form"
    CONNECTOR = "connector", "Connector (word order)"


# Single words, whatever their part of speech — as opposed to the "sentence"
# and "grammar" formats.
WORD_TYPES = frozenset({
    CardType.VOCAB,
    CardType.VERB,
    CardType.ADJECTIVE,
    CardType.ADVERB,
    CardType.PREPOSITION,
    CardType.PERFEKT,
})

# Single-word notes worth drilling in both directions. Verbs are excluded for
# the same reason they always were: the reverse prompt ("to make") is ambiguous
# once the card carries a whole conjugation table.
REVERSIBLE_TYPES = frozenset({
    CardType.VOCAB,
    CardType.ADJECTIVE,
    CardType.ADVERB,
    CardType.PREPOSITION,
})


class CardState(models.TextChoices):
    NEW = "new", "New"
    LEARNING = "learning", "Learning"
    REVIEW = "review", "Review"
    RELEARNING = "relearning", "Relearning"
    SUSPENDED = "suspended", "Suspended"


class Article(models.TextChoices):
    """German article — drives the colour coding (see docs/GERMAN_COLORS.md)."""

    NONE = "none", "—"
    DER = "der", "der (m, blue)"
    DIE = "die", "die (f, red)"
    DAS = "das", "das (n, green)"
    PLURAL = "plural", "die (pl)"


class CardDirection(models.TextChoices):
    """Which way a card is reviewed. A vocab note becomes two cards — a forward
    (prompt = term) and a reverse (prompt = meaning) — each scheduled
    independently so their progress tracks separately."""

    FORWARD = "forward", "Forward (term → meaning)"
    REVERSE = "reverse", "Reverse (meaning → term)"


# Content fields shared by the two directions of a note. Scheduling fields are
# deliberately excluded — each direction keeps its own track.
CONTENT_FIELDS = [
    "card_type", "language", "front", "back", "reading", "article",
    "plural", "example", "notes", "table", "genders", "conjugations", "tags",
    "mnemonic", "synonyms", "grammar_hints", "word_order",
]


class Card(models.Model):
    deck = models.ForeignKey("decks.Deck", on_delete=models.CASCADE, related_name="cards")

    # ---- Content ----
    card_type = models.CharField(max_length=12, choices=CardType.choices, default=CardType.VOCAB)
    language = models.CharField(max_length=4, blank=True, default="")
    front = models.TextField()
    back = models.TextField(blank=True, default="")
    reading = models.TextField(blank=True, default="")          # phonetic (vocab/sentence)
    article = models.CharField(max_length=8, choices=Article.choices, default=Article.NONE)
    plural = models.CharField(max_length=120, blank=True, default="")  # e.g. "die Tische"
    example = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")            # rule explanation (grammar)
    table = models.JSONField(null=True, blank=True)             # declension/conjugation (grammar)
    # Per-noun true genders for German sentences, in order of appearance:
    # [{"noun": "Frau", "gender": "die"}]. Populated by the "Colour genders"
    # button so sentence colouring is grammatically correct (case-independent).
    genders = models.JSONField(default=list, blank=True)
    # Verb conjugations for verb cards: an ordered list of situations/tenses,
    # each with the conjugated form in the card's language and its English
    # meaning: [{"tense": "Perfekt", "form": "er hat gemacht", "meaning":
    # "he has made"}]. Filled in the editor (manually or via the AI button).
    conjugations = models.JSONField(default=list, blank=True)
    tags = models.JSONField(default=list, blank=True)
    # Same-language synonyms of the term on the front, e.g. front "anfangen",
    # synonyms ["beginnen", "starten"]. Written as "anfangen = beginnen" in the
    # import text. Shown alongside the term (front on forward, answer on reverse).
    synonyms = models.JSONField(default=list, blank=True)
    # Grammar hints written in parentheses after an item in the import text,
    # e.g. "Ich komme zu dir. (zu + Person)": the pattern is moved off the
    # front and shown on the back with a one-line explanation —
    # [{"pattern": "zu + Person", "explanation": "zu + a person = …"}].
    grammar_hints = models.JSONField(default=list, blank=True)
    # Connector cards only: which word order the connector forces and the two
    # clauses it joins — {"group": "pos0"|"pos1"|"sub", "connector", "verb",
    # "clause1", "clause2", "join"}. See apps/cards/word_order.py.
    word_order = models.JSONField(default=dict, blank=True)
    # AI-generated memory aid ("🧠" button) — generated once via Gemini and
    # cached here so repeat clicks never re-ask (see CardMnemonicView).
    mnemonic = models.TextField(blank=True, default="")

    # ---- Direction (two-sided review) ----
    # A vocab note is two rows: a forward card and a reverse card. The reverse
    # points at its forward via `reverse_of`; deleting the forward cascades to
    # it. Content is mirrored across the pair; scheduling is independent.
    direction = models.CharField(
        max_length=8, choices=CardDirection.choices, default=CardDirection.FORWARD
    )
    reverse_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="reverses"
    )
    # In a deck joined through a share link: the owner's card this one mirrors
    # (see apps.decks.mirrors). Null on every ordinary card.
    source = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="mirrors"
    )

    # ---- Scheduling (Anki SM-2; see docs/ANKI_RESEARCH.md §5) ----
    state = models.CharField(max_length=12, choices=CardState.choices, default=CardState.NEW)
    due = models.DateTimeField(default=timezone.now)            # available when due <= now
    interval_days = models.PositiveIntegerField(default=0)
    ease = models.PositiveIntegerField(default=2500)            # permille
    reps = models.PositiveIntegerField(default=0)
    lapses = models.PositiveIntegerField(default=0)
    step_index = models.PositiveIntegerField(default=0)         # position in (re)learning steps
    position = models.PositiveIntegerField(default=0)           # new-card ordering
    last_reviewed_at = models.DateTimeField(null=True, blank=True)
    is_leech = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "id"]
        indexes = [
            models.Index(fields=["deck", "state", "due"]),
        ]

    def __str__(self) -> str:
        return f"[{self.card_type}] {self.front[:40]}"

    def content_dict(self) -> dict:
        """The shared, direction-independent content of this card."""
        return {f: getattr(self, f) for f in CONTENT_FIELDS}

    def wants_reverse(self) -> bool:
        """Single-word notes are reviewed both ways; verbs, sentences and
        grammar cards are one-directional."""
        return self.card_type in REVERSIBLE_TYPES

    def build_reverse(self) -> "Card":
        """An unsaved reverse companion mirroring this (saved) forward card."""
        return Card(
            deck=self.deck,
            position=self.position,
            direction=CardDirection.REVERSE,
            reverse_of=self,
            **self.content_dict(),
        )

    def scheduling_snapshot(self) -> dict:
        """Capture the scheduling fields so a review can be undone."""
        return {
            "state": self.state,
            "due": self.due.isoformat(),
            "interval_days": self.interval_days,
            "ease": self.ease,
            "reps": self.reps,
            "lapses": self.lapses,
            "step_index": self.step_index,
            "last_reviewed_at": self.last_reviewed_at.isoformat() if self.last_reviewed_at else None,
            "is_leech": self.is_leech,
        }

    def restore_snapshot(self, snap: dict) -> None:
        from django.utils.dateparse import parse_datetime

        self.state = snap["state"]
        self.due = parse_datetime(snap["due"])
        self.interval_days = snap["interval_days"]
        self.ease = snap["ease"]
        self.reps = snap["reps"]
        self.lapses = snap["lapses"]
        self.step_index = snap["step_index"]
        self.last_reviewed_at = (
            parse_datetime(snap["last_reviewed_at"]) if snap["last_reviewed_at"] else None
        )
        self.is_leech = snap["is_leech"]


def add_reverse_cards(forward_cards) -> list["Card"]:
    """Create reverse companions for the eligible (vocab) forward cards.

    `forward_cards` must be saved (have PKs). Returns the created reverses.
    """
    reverses = [
        c.build_reverse()
        for c in forward_cards
        if c.direction == CardDirection.FORWARD and c.wants_reverse()
    ]
    if reverses:
        Card.objects.bulk_create(reverses)
    return reverses


def sync_card_group(edited: "Card") -> None:
    """Mirror an edited card's content (and deck) onto the other direction(s)
    of the same note. Scheduling is left untouched on every row."""
    primary = edited.reverse_of or edited
    group = [primary, *primary.reverses.all()]
    fields = [*CONTENT_FIELDS, "deck"]
    for other in group:
        if other.pk == edited.pk:
            continue
        for f in CONTENT_FIELDS:
            setattr(other, f, getattr(edited, f))
        other.deck = edited.deck
        other.save(update_fields=fields)


class ReviewLog(models.Model):
    """One row per answer — powers stats and single-step undo."""

    RATING_CHOICES = [(1, "Again"), (2, "Hard"), (3, "Good"), (4, "Easy")]

    # Null once the owner of a joined deck deletes the card: the viewer's streak
    # and stats must not change because of it (see apps.decks.mirrors).
    card = models.ForeignKey(Card, null=True, on_delete=models.CASCADE, related_name="review_logs")
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="review_logs")
    rating = models.PositiveSmallIntegerField(choices=RATING_CHOICES)
    state_before = models.CharField(max_length=12)
    state_after = models.CharField(max_length=12)
    interval_before = models.PositiveIntegerField(default=0)
    interval_after = models.PositiveIntegerField(default=0)
    ease_before = models.PositiveIntegerField(default=0)
    ease_after = models.PositiveIntegerField(default=0)
    time_ms = models.PositiveIntegerField(default=0)
    # Full pre-answer scheduling snapshot, for undo.
    prev_snapshot = models.JSONField()
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reviewed_at"]
        indexes = [models.Index(fields=["user", "-reviewed_at"])]


class CustomReviewSession(models.Model):
    """A custom review round, saved so it survives closing the app: started
    from a deck with some filters (see apps/cards/custom_review.py), worked
    through over any number of visits, then kept as history once finished.

    Like CustomReviewLog it never touches a card's schedule.
    """

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="custom_review_sessions"
    )
    deck = models.ForeignKey(
        "decks.Deck", on_delete=models.CASCADE, related_name="custom_review_sessions"
    )
    # The filters the round was started with (parse_filters' output), shown
    # in the history so a finished round says what it covered.
    filters = models.JSONField(default=dict, blank=True)
    # Every card of the round, in the order it was dealt.
    card_ids = models.JSONField(default=list, blank=True)
    # Still to go, front first. "Again" sends a card to the back, so an id can
    # appear more than once while it is being relearned.
    queue = models.JSONField(default=list, blank=True)
    # str(card id) -> the rating given the first time it came up this round.
    first_ratings = models.JSONField(default=dict, blank=True)
    answers = models.PositiveIntegerField(default=0)
    # Set for a "go over the ones I missed" round: the round it came from.
    retry_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="retries"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["user", "finished_at", "-updated_at"])]


class CustomReviewLog(models.Model):
    """One answer given in a *custom review* — an extra pass over a filtered
    set of a deck's cards (see apps/cards/custom_review.py).

    Kept apart from ReviewLog on purpose: a custom review never touches a
    card's schedule, so it must not count towards the daily limits, the
    streak, the retention stats or undo either — all of which read ReviewLog.
    These rows only record that the practice happened, for the activity panel.
    """

    # Null for the same reason as ReviewLog.card.
    card = models.ForeignKey(
        Card, null=True, on_delete=models.CASCADE, related_name="custom_review_logs"
    )
    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="custom_review_logs"
    )
    # The saved round this answer belongs to (null for answers given before
    # rounds were saved). Kept when a round is discarded: the practice still
    # happened, so it stays in the activity count.
    session = models.ForeignKey(
        CustomReviewSession, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs"
    )
    rating = models.PositiveSmallIntegerField(choices=ReviewLog.RATING_CHOICES)
    time_ms = models.PositiveIntegerField(default=0)
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reviewed_at"]
        indexes = [models.Index(fields=["user", "-reviewed_at"])]


class CardImage(models.Model):
    """A photo shown on a card's answer side. Always attached to the primary
    (forward) card so both directions of a note share the same images."""

    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="card_images/")
    position = models.PositiveIntegerField(default=0)
    auto = models.BooleanField(default=False)  # auto-found (replaced on regenerate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]
