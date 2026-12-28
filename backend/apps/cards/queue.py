"""Queue gathering + daily-limit accounting for study sessions.

Order: learning due now first, then today's reviews with the day's new cards
spread evenly among them. See docs/ANKI_RESEARCH.md §5.5.

How many of each is decided per language, never per deck: a user has one daily
budget for each language they study (LanguageLimit, keyed by a card's front
language), shared by every deck holding cards in it. So today's answers are
counted per language across all the user's decks, and studying one German deck
leaves less for the next. A language nobody set a budget for has the model's
defaults, and cards whose language isn't known share a budget of their own
(NO_LANGUAGE). See `daily_allowance`.
"""
from __future__ import annotations

from datetime import datetime

from django.db.models import Count, F, Q, Value
from django.db.models.functions import Coalesce, NullIf

from .models import Card, CardState, CardDirection, ReviewLog


# Stands in for the language of cards that have none, here and in LanguageLimit.
NO_LANGUAGE = "none"


def _start_of_day(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def card_language(prefix: str = ""):
    """A card's front language: its own `language`, else its deck's, else
    NO_LANGUAGE. `prefix` reaches the card from another model, e.g. "card__"
    from ReviewLog."""
    return Coalesce(
        NullIf(F(f"{prefix}language"), Value("")),
        NullIf(F(f"{prefix}deck__language"), Value("")),
        Value(NO_LANGUAGE),
    )


def daily_allowance(
    limit, new_available: int, review_available: int, new_done: int, review_done: int
) -> tuple[int, int]:
    """How many (new, review) cards of one language are left for today.

    - `reviews_per_day` is the whole daily round; new cards count against it.
    - `new_min_per_day` slots of that round are kept for new cards first, so
      a pile of due reviews can't crowd new words out completely.
    - Reviews fill what's left of the round; new cards then take any slots
      still free, up to `new_per_day` new cards in the day.
    """
    budget = max(0, limit.reviews_per_day - new_done - review_done)
    new_cap = max(0, limit.new_per_day - new_done)
    guaranteed = min(max(limit.new_min_per_day - new_done, 0), new_cap, new_available, budget)
    review_take = min(review_available, budget - guaranteed)
    new_take = min(new_available, new_cap, budget - review_take)
    return new_take, review_take


def _spread(reviews: list, new: list) -> list:
    """Reviews with the new cards spaced evenly among them, so the day's new
    cards (the guaranteed ones especially) show up throughout a session
    rather than only once every review is done."""
    total = len(reviews) + len(new)
    if not new or not reviews:
        return reviews + new
    out, r, n = [], iter(reviews), iter(new)
    for k in range(total):
        # Bresenham-style: a new card goes where the running share ticks over.
        if (k + 1) * len(new) // total > k * len(new) // total:
            out.append(next(n))
        else:
            out.append(next(r))
    return out


class LanguageBudgets:
    """A user's daily limits per language, and what today's answers used of them."""

    def __init__(self, user_id: int, now: datetime):
        from apps.decks.models import LanguageLimit

        self._default = LanguageLimit()
        self._limits = {ll.language: ll for ll in LanguageLimit.objects.filter(user_id=user_id)}
        rows = (
            ReviewLog.objects.filter(
                user_id=user_id, reviewed_at__gte=_start_of_day(now), card__isnull=False
            )
            .annotate(lang=card_language("card__"))
            .values("lang")
            .annotate(
                new_done=Count("id", filter=Q(state_before=CardState.NEW)),
                # Only answers to *review* cards use up the daily round.
                # Relearning steps after a lapse are part of that one review (as
                # learning steps are part of a new card), so they don't eat
                # further slots.
                review_done=Count("id", filter=Q(state_before=CardState.REVIEW)),
            )
        )
        self._done = {r["lang"]: (r["new_done"], r["review_done"]) for r in rows}

    def limit(self, lang: str):
        return self._limits.get(lang, self._default)

    def allowances(self, available: dict[str, tuple[int, int]]) -> dict[str, tuple[int, int]]:
        """(new, review) cards to study now per language, out of the (new,
        review-due) ones `available`."""
        return {
            lang: daily_allowance(self.limit(lang), *cards, *self._done.get(lang, (0, 0)))
            for lang, cards in available.items()
        }

    def of_deck(self, available: dict[str, tuple[int, int]], deck_language: str) -> dict:
        """The limits holding a deck back: those of the language most of its new
        cards are in (a deck can mix languages), else of the deck's own."""
        lang = max(
            (lg for lg, (new, _) in available.items() if new),
            key=lambda lg: (available[lg][0], lg == deck_language, lg),
            default=deck_language or NO_LANGUAGE,
        )
        return {"language": lang, **self.limit(lang).as_dict()}


def available_by_language(cards, now: datetime) -> dict[str, tuple[int, int]]:
    rows = (
        cards.annotate(lang=card_language())
        .values("lang")
        .annotate(
            new=Count("id", filter=Q(state=CardState.NEW)),
            review=Count("id", filter=Q(state=CardState.REVIEW, due__lte=now)),
        )
    )
    return {r["lang"]: (r["new"], r["review"]) for r in rows}


def deck_counts(deck, now: datetime) -> dict:
    """Counts shown on the deck list — new / learning / due (review) — and the
    `limits` behind them (LanguageBudgets.of_deck)."""
    cards = Card.objects.filter(deck_id__in=deck.descendant_ids())
    budgets = LanguageBudgets(deck.user_id, now)
    available = available_by_language(cards, now)
    takes = budgets.allowances(available).values()
    learning = cards.filter(
        state__in=[CardState.LEARNING, CardState.RELEARNING], due__lte=now
    ).count()
    return {
        "limits": budgets.of_deck(available, deck.language),
        "new": sum(new for new, _ in takes),
        "learning": learning,
        "due": sum(review for _, review in takes),
        "total": cards.exclude(state=CardState.SUSPENDED).count(),
        # Not capped by today's limits like `new` is: every note in the subtree
        # nobody has opened yet. Forward cards only, so a word counts once
        # (the same unit as the deck's card count).
        "unseen": cards.filter(
            state=CardState.NEW, direction=CardDirection.FORWARD
        ).count(),
    }


def study_queue(deck, now: datetime, limit: int = 50) -> list[Card]:
    """Ordered list of cards to study right now, respecting daily limits."""
    # Everything CardSerializer touches, loaded up front: without this a
    # 50-card batch fired a handful of queries *per card* (deck, reverses,
    # reverse_of, images) and the study screen stalled on every refill.
    cards = (
        Card.objects.filter(deck_id__in=deck.descendant_ids())
        .select_related("deck", "reverse_of")
        .prefetch_related("images", "reverses", "reverse_of__images")
    )
    learning = list(
        cards.filter(
            state__in=[CardState.LEARNING, CardState.RELEARNING], due__lte=now
        ).order_by("due")
    )
    review, new = [], []
    with_lang = cards.annotate(lang=card_language())
    takes = LanguageBudgets(deck.user_id, now).allowances(available_by_language(cards, now))
    for lang, (new_take, review_take) in takes.items():
        in_lang = with_lang.filter(lang=lang)
        if review_take:
            review += in_lang.filter(state=CardState.REVIEW, due__lte=now).order_by("due", "id")[
                :review_take
            ]
        if new_take:
            new += in_lang.filter(state=CardState.NEW).order_by("position", "id")[:new_take]
    review.sort(key=lambda c: (c.due, c.id))
    new.sort(key=lambda c: (c.position, c.id))

    ordered = learning + _spread(review, new)
    return ordered[:limit] if limit else ordered


def bulk_deck_counts(decks, now: datetime) -> dict[int, dict]:
    """`deck_counts` + forward-card count for many decks in a fixed number of
    queries, keyed by deck id. Same numbers as calling deck_counts() per deck
    (the tests hold the two together) — that path costs ~10 queries a deck,
    which on a seeded account (dozens of decks) made every deck-list load
    crawl.

    `decks` must hold every descendant of every deck in it (e.g. all of one
    user's decks, as the deck list passes).
    """
    decks = list(decks)
    if not decks:
        return {}
    ids = [d.id for d in decks]
    user_id = decks[0].user_id
    children: dict[int, list[int]] = {}
    for d in decks:
        if d.parent_id is not None:
            children.setdefault(d.parent_id, []).append(d.id)

    # One row per (deck, front language).
    per_deck: dict[int, list[dict]] = {}
    for row in (
        Card.objects.filter(deck_id__in=ids)
        .annotate(lang=card_language())
        .values("deck_id", "lang")
        .annotate(
            new_total=Count("id", filter=Q(state=CardState.NEW)),
            learning=Count(
                "id",
                filter=Q(state__in=[CardState.LEARNING, CardState.RELEARNING], due__lte=now),
            ),
            review_due=Count("id", filter=Q(state=CardState.REVIEW, due__lte=now)),
            total=Count("id", filter=~Q(state=CardState.SUSPENDED)),
            forward=Count("id", filter=Q(direction=CardDirection.FORWARD)),
            unseen=Count(
                "id", filter=Q(state=CardState.NEW, direction=CardDirection.FORWARD)
            ),
        )
    ):
        per_deck.setdefault(row["deck_id"], []).append(row)
    budgets = LanguageBudgets(user_id, now)

    def subtree(deck_id: int) -> list[int]:
        out, stack = [], [deck_id]
        while stack:
            cur = stack.pop()
            out.append(cur)
            stack.extend(children.get(cur, []))
        return out

    result = {}
    for d in decks:
        tree = subtree(d.id)
        rows = [r for i in tree for r in per_deck.get(i, [])]
        available: dict[str, tuple[int, int]] = {}
        for r in rows:
            n, rv = available.get(r["lang"], (0, 0))
            available[r["lang"]] = (n + r["new_total"], rv + r["review_due"])
        takes = budgets.allowances(available).values()
        result[d.id] = {
            "limits": budgets.of_deck(available, d.language),
            "new": sum(new for new, _ in takes),
            "learning": sum(r["learning"] for r in rows),
            "due": sum(review for _, review in takes),
            "total": sum(r["total"] for r in rows),
            "unseen": sum(r["unseen"] for r in rows),
            "card_count": sum(r["forward"] for r in rows),
        }
    return result
