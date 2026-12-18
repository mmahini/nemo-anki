"""Custom review: an extra pass over a filtered set of a deck's cards.

The user picks a deck (its sub-decks included) and narrows it down — e.g.
"every noun", "every verb", "cards whose next review is more than a month
away" — then goes through those cards just like a normal study session.

It is practice only. Answers are written to CustomReviewLog, never to the
card's schedule or to ReviewLog, so the daily limits, the streak, the
retention stats and undo of the normal routine don't see them.

Filters come in as query parameters (all optional):

- ``types``      comma list of card types, plus ``noun`` (a vocab card with a
                 German article). Empty = every type.
- ``states``     comma list of ``new`` / ``learning`` (incl. relearning) /
                 ``review`` / ``suspended``. Empty = everything but suspended.
- ``due_after``  days: only review cards whose next review is at least this
                 far away — the "haven't seen these in a long time" filter.
- ``lapsed``     ``1``: only cards forgotten at least once.
- ``direction``  ``forward`` / ``reverse``; empty = both.
- ``order``      ``random`` (default) / ``deck`` / ``hardest``.
- ``limit``      how many cards to take, 1..MAX_CARDS (default MAX_CARDS).

The same keys can come as a JSON body (lists for ``types``/``states``) when a
round is started. A started round is a CustomReviewSession: its cards are
fixed when it starts and it is worked through answer by answer — see
`apply_answer` / `undo_answer` — so it can be left and resumed any time.
"""
from __future__ import annotations

import datetime

from django.db.models import Q, QuerySet

from .models import Article, Card, CardDirection, CardState, CardType

MAX_CARDS = 500

NOUN = "noun"
NOUN_ARTICLES = [Article.DER, Article.DIE, Article.DAS, Article.PLURAL]
STATE_GROUPS = {
    "new": [CardState.NEW],
    "learning": [CardState.LEARNING, CardState.RELEARNING],
    "review": [CardState.REVIEW],
    "suspended": [CardState.SUSPENDED],
}
ORDERS = ("random", "deck", "hardest")


def _csv(raw) -> list[str]:
    """A comma list from a query string, or a list from a JSON body."""
    items = raw if isinstance(raw, (list, tuple)) else str(raw or "").split(",")
    return [str(p).strip() for p in items if str(p).strip()]


def _int(raw, default: int | None, lo: int, hi: int) -> int | None:
    try:
        return max(lo, min(hi, int(raw)))
    except (TypeError, ValueError):
        return default


def parse_filters(params) -> dict:
    """Normalise the query parameters; unknown values are dropped."""
    valid_types = set(CardType.values) | {NOUN}
    order = params.get("order") or "random"
    direction = params.get("direction") or ""
    return {
        "types": [t for t in _csv(params.get("types")) if t in valid_types],
        "states": [s for s in _csv(params.get("states")) if s in STATE_GROUPS],
        "due_after": _int(params.get("due_after"), None, 0, 36500),
        "lapsed": params.get("lapsed") in ("1", "true", True, 1),
        "direction": direction if direction in CardDirection.values else "",
        "order": order if order in ORDERS else "random",
        "limit": _int(params.get("limit"), MAX_CARDS, 1, MAX_CARDS),
    }


def filter_cards(deck, filters: dict, now: datetime.datetime) -> QuerySet[Card]:
    """Every card of `deck`'s subtree that matches `filters`, unordered."""
    qs = Card.objects.filter(deck_id__in=deck.descendant_ids())

    if filters["types"]:
        q = Q()
        plain = [t for t in filters["types"] if t != NOUN]
        if plain:
            q |= Q(card_type__in=plain)
        if NOUN in filters["types"]:
            q |= Q(card_type=CardType.VOCAB, article__in=NOUN_ARTICLES)
        qs = qs.filter(q)

    states = filters["states"] or ["new", "learning", "review"]
    qs = qs.filter(state__in=[s for g in states for s in STATE_GROUPS[g]])

    if filters["due_after"] is not None:
        qs = qs.filter(
            state=CardState.REVIEW,
            due__gte=now + datetime.timedelta(days=filters["due_after"]),
        )
    if filters["lapsed"]:
        qs = qs.filter(lapses__gt=0)
    if filters["direction"]:
        qs = qs.filter(direction=filters["direction"])
    return qs


def order_cards(qs: QuerySet[Card], order: str) -> QuerySet[Card]:
    if order == "deck":
        return qs.order_by("deck_id", "position", "id", "direction")
    if order == "hardest":
        # Most forgotten first, then the lowest ease (the ones that felt hard).
        return qs.order_by("-lapses", "ease", "id")
    return qs.order_by("?")


def summary(session) -> dict:
    """What the round lists and the summary screen show."""
    firsts = session.first_ratings.values()
    return {
        "id": session.id,
        "deck": session.deck_id,
        "deck_name": session.deck.full_name,
        "filters": session.filters,
        "total": len(session.card_ids),
        "remaining": len(set(session.queue)),
        "answered": len(session.first_ratings),
        "knew": sum(1 for r in firsts if r > 1),
        "missed": sum(1 for r in firsts if r == 1),
        "answers": session.answers,
        "retry_of": session.retry_of_id,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
        "finished_at": session.finished_at,
    }


def missed_ids(session) -> list[int]:
    """Cards answered "Again" the first time they came up, in deal order."""
    return [i for i in session.card_ids if session.first_ratings.get(str(i)) == 1]


def apply_answer(session, card_id: int, rating: int, now) -> None:
    """Move `card_id` through the round's queue (caller saves). "Again" sends
    it to the back so it comes round once more; anything else is done."""
    queue = list(session.queue)
    queue.remove(card_id)
    if rating == 1:
        queue.append(card_id)
    session.queue = queue
    session.first_ratings = {**session.first_ratings}
    session.first_ratings.setdefault(str(card_id), rating)
    session.answers += 1
    session.finished_at = None if queue else now


def undo_answer(session, log, other_answers_for_card: bool) -> None:
    """Reverse `log` (this round's latest answer) on the queue (caller saves
    and deletes the log): the card goes back to the front, un-answered."""
    queue = list(session.queue)
    if log.rating == 1 and log.card_id in queue:
        idx = len(queue) - 1 - queue[::-1].index(log.card_id)
        queue.pop(idx)
    session.queue = [log.card_id, *queue]
    if not other_answers_for_card:
        session.first_ratings = {
            k: v for k, v in session.first_ratings.items() if k != str(log.card_id)
        }
    session.answers = max(0, session.answers - 1)
    session.finished_at = None
