"""Queue gathering + daily-limit accounting for study sessions.

Order: learning due now first, then today's reviews with the day's new cards
spread evenly among them. How many of each is decided by `daily_allowance`
from the deck's limits (see DeckConfig). See docs/ANKI_RESEARCH.md §5.5.

When a parent deck is studied, its own limits cover its whole subtree: the
cards and today's answers of every sub-deck are pooled against them.
"""
from __future__ import annotations

from datetime import datetime

from django.db.models import Count, Q

from .models import Card, CardState, CardDirection, ReviewLog


def _start_of_day(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _done_today(deck_ids: list[int], now: datetime):
    sod = _start_of_day(now)
    logs = ReviewLog.objects.filter(card__deck_id__in=deck_ids, reviewed_at__gte=sod)
    new_done = logs.filter(state_before=CardState.NEW).count()
    # Only answers to *review* cards use up the daily round. Relearning steps
    # after a lapse are part of that one review (as learning steps are part
    # of a new card), so they don't eat further slots.
    review_done = logs.filter(state_before=CardState.REVIEW).count()
    return new_done, review_done


def daily_allowance(
    cfg, new_available: int, review_available: int, new_done: int, review_done: int
) -> tuple[int, int]:
    """How many (new, review) cards are left for today.

    - `reviews_per_day` is the whole daily round; new cards count against it.
    - `new_min_per_day` slots of that round are kept for new cards first, so
      a pile of due reviews can't crowd new words out completely.
    - Reviews fill what's left of the round; new cards then take any slots
      still free, up to `new_per_day` new cards in the day.
    """
    budget = max(0, cfg.reviews_per_day - new_done - review_done)
    new_cap = max(0, cfg.new_per_day - new_done)
    guaranteed = min(max(0, cfg.new_min_per_day - new_done), new_cap, new_available, budget)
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


def deck_counts(deck, now: datetime) -> dict:
    """Counts shown on the deck list: new / learning / due (review)."""
    deck_ids = deck.descendant_ids()
    cfg = deck.config
    cards = Card.objects.filter(deck_id__in=deck_ids)

    new_done, review_done = _done_today(deck_ids, now)

    new_total = cards.filter(state=CardState.NEW).count()
    learning = cards.filter(
        state__in=[CardState.LEARNING, CardState.RELEARNING], due__lte=now
    ).count()
    review_due = cards.filter(state=CardState.REVIEW, due__lte=now).count()
    new_take, review_take = daily_allowance(cfg, new_total, review_due, new_done, review_done)

    return {
        "new": new_take,
        "learning": learning,
        "due": review_take,
        "total": cards.exclude(state=CardState.SUSPENDED).count(),
    }


def study_queue(deck, now: datetime, limit: int = 50) -> list[Card]:
    """Ordered list of cards to study right now, respecting daily limits."""
    deck_ids = deck.descendant_ids()
    cfg = deck.config
    # Everything CardSerializer touches, loaded up front: without this a
    # 50-card batch fired a handful of queries *per card* (deck, reverses,
    # reverse_of, images) and the study screen stalled on every refill.
    cards = (
        Card.objects.filter(deck_id__in=deck_ids)
        .select_related("deck", "reverse_of")
        .prefetch_related("images", "reverses", "reverse_of__images")
    )

    new_done, review_done = _done_today(deck_ids, now)
    new_qs = cards.filter(state=CardState.NEW)
    review_qs = cards.filter(state=CardState.REVIEW, due__lte=now)
    new_take, review_take = daily_allowance(
        cfg, new_qs.count(), review_qs.count(), new_done, review_done
    )

    learning = list(
        cards.filter(
            state__in=[CardState.LEARNING, CardState.RELEARNING], due__lte=now
        ).order_by("due")
    )
    review = list(review_qs.order_by("due")[:review_take])
    new = list(new_qs.order_by("position", "id")[:new_take])

    ordered = learning + _spread(review, new)
    return ordered[:limit] if limit else ordered


def bulk_deck_counts(decks, now: datetime) -> dict[int, dict]:
    """`deck_counts` + forward-card count for many decks in a fixed number of
    queries, keyed by deck id. Same numbers as calling deck_counts() per deck
    (the tests hold the two together) — that path costs ~10 queries a deck,
    which on a seeded account (dozens of decks) made every deck-list load
    crawl.

    `decks` must hold every descendant of every deck in it (e.g. all of one
    user's decks); each deck needs `config` loaded.
    """
    decks = list(decks)
    ids = [d.id for d in decks]
    children: dict[int, list[int]] = {}
    for d in decks:
        if d.parent_id is not None:
            children.setdefault(d.parent_id, []).append(d.id)

    per_deck = {
        row["deck_id"]: row
        for row in Card.objects.filter(deck_id__in=ids)
        .values("deck_id")
        .annotate(
            new_total=Count("id", filter=Q(state=CardState.NEW)),
            learning=Count(
                "id",
                filter=Q(state__in=[CardState.LEARNING, CardState.RELEARNING], due__lte=now),
            ),
            review_due=Count("id", filter=Q(state=CardState.REVIEW, due__lte=now)),
            total=Count("id", filter=~Q(state=CardState.SUSPENDED)),
            forward=Count("id", filter=Q(direction=CardDirection.FORWARD)),
        )
    }
    sod = _start_of_day(now)
    done = {
        row["card__deck_id"]: row
        for row in ReviewLog.objects.filter(card__deck_id__in=ids, reviewed_at__gte=sod)
        .values("card__deck_id")
        .annotate(
            new_done=Count("id", filter=Q(state_before=CardState.NEW)),
            review_done=Count("id", filter=Q(state_before=CardState.REVIEW)),
        )
    }

    def subtree(deck_id: int) -> list[int]:
        out, stack = [], [deck_id]
        while stack:
            cur = stack.pop()
            out.append(cur)
            stack.extend(children.get(cur, []))
        return out

    def total(rows: dict, tree: list[int], key: str) -> int:
        return sum(rows[i][key] for i in tree if i in rows)

    result = {}
    for d in decks:
        tree = subtree(d.id)
        new_take, review_take = daily_allowance(
            d.config,
            total(per_deck, tree, "new_total"),
            total(per_deck, tree, "review_due"),
            total(done, tree, "new_done"),
            total(done, tree, "review_done"),
        )
        result[d.id] = {
            "new": new_take,
            "learning": total(per_deck, tree, "learning"),
            "due": review_take,
            "total": total(per_deck, tree, "total"),
            "card_count": total(per_deck, tree, "forward"),
        }
    return result
