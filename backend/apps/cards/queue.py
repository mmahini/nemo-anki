"""Queue gathering + daily-limit accounting for study sessions.

Order: learning due now first, then today's reviews with the day's new cards
spread evenly among them. How many of each is decided by `daily_allowance`
from the deck's limits (see DeckConfig). See docs/ANKI_RESEARCH.md §5.5.

When a parent deck is studied, its own limits cover its whole subtree: the
cards and today's answers of every sub-deck are pooled against them.

On top of the deck's limits a user can set limits per language (LanguageLimit,
keyed by a card's front language). Those are one budget shared by every deck
holding cards in that language, so today's answers are counted per language
across all the user's decks; the stricter of deck and language wins. See
`combined_allowance`.
"""
from __future__ import annotations

from datetime import datetime

from django.db.models import Count, F, Q, Value
from django.db.models.functions import Coalesce, NullIf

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


def card_language(prefix: str = ""):
    """A card's front language: its own `language`, else its deck's ("" when
    neither is known). `prefix` reaches the card from another model, e.g.
    "card__" from ReviewLog."""
    return Coalesce(
        NullIf(F(f"{prefix}language"), Value("")), F(f"{prefix}deck__language")
    )


def daily_allowance(
    cfg,
    new_available: int,
    review_available: int,
    new_done: int,
    review_done: int,
    guaranteed_floor: int = 0,
) -> tuple[int, int]:
    """How many (new, review) cards are left for today.

    - `reviews_per_day` is the whole daily round; new cards count against it.
    - `new_min_per_day` slots of that round are kept for new cards first, so
      a pile of due reviews can't crowd new words out completely.
    - Reviews fill what's left of the round; new cards then take any slots
      still free, up to `new_per_day` new cards in the day.
    - `guaranteed_floor` raises the reserved new slots to at least that many
      (the language minimums, see `combined_allowance`); caps still win.
    """
    budget = max(0, cfg.reviews_per_day - new_done - review_done)
    new_cap = max(0, cfg.new_per_day - new_done)
    guaranteed = min(
        max(cfg.new_min_per_day - new_done, guaranteed_floor, 0), new_cap, new_available, budget
    )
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


def combined_allowance(
    cfg,
    available: dict[str, tuple[int, int]],
    new_done: int,
    review_done: int,
    lang_limits: dict,
    lang_done: dict[str, tuple[int, int]],
) -> tuple[int, int, dict[str, tuple[int, int, int]]]:
    """Deck limits and language limits together.

    `available` maps each front language in the studied subtree to its
    (new, review-due) card counts there; `new_done`/`review_done` are today's
    answers in the subtree; `lang_limits` maps a language to its LanguageLimit
    and `lang_done` to today's (new, review) answers in that language across
    *all* the user's decks.

    Each limited language first gets its own allowance from its shared budget
    (`daily_allowance` on its LanguageLimit). The deck's limits then apply to
    the sum, with the languages' guaranteed new cards as a floor for the
    deck's reserved new slots. Returns (new, review) for the subtree plus,
    per language, (new cap, review cap, guaranteed new) — what the queue may
    draw from each language.
    """
    # The deck can't take more new cards than its own max allows today, so a
    # language never reserves slots for new cards the deck would refuse —
    # those slots stay open for that language's reviews instead.
    deck_new_cap = max(0, cfg.new_per_day - new_done)
    caps: dict[str, tuple[int, int, int]] = {}
    for lang, (new_avail, review_avail) in available.items():
        limit = lang_limits.get(lang) if lang else None
        if limit is None:
            caps[lang] = (new_avail, review_avail, 0)
            continue
        l_new_done, l_review_done = lang_done.get(lang, (0, 0))
        n, r = daily_allowance(
            limit, min(new_avail, deck_new_cap), review_avail, l_new_done, l_review_done
        )
        caps[lang] = (n, r, min(max(0, limit.new_min_per_day - l_new_done), n))
    new_take, review_take = daily_allowance(
        cfg,
        sum(c[0] for c in caps.values()),
        sum(c[1] for c in caps.values()),
        new_done,
        review_done,
        guaranteed_floor=sum(c[2] for c in caps.values()),
    )
    return new_take, review_take, caps


def _language_limits(user_id: int) -> dict:
    from apps.decks.models import LanguageLimit

    return {ll.language: ll for ll in LanguageLimit.objects.filter(user_id=user_id)}


def _language_done(user_id: int, langs, now: datetime) -> dict[str, tuple[int, int]]:
    """Today's (new, review) answers per front language, across all decks."""
    if not langs:
        return {}
    rows = (
        ReviewLog.objects.filter(user_id=user_id, reviewed_at__gte=_start_of_day(now))
        .annotate(lang=card_language("card__"))
        .filter(lang__in=list(langs))
        .values("lang")
        .annotate(
            new_done=Count("id", filter=Q(state_before=CardState.NEW)),
            review_done=Count("id", filter=Q(state_before=CardState.REVIEW)),
        )
    )
    return {r["lang"]: (r["new_done"], r["review_done"]) for r in rows}


def _available_by_language(cards, now: datetime) -> dict[str, tuple[int, int]]:
    rows = (
        cards.annotate(lang=card_language())
        .values("lang")
        .annotate(
            new=Count("id", filter=Q(state=CardState.NEW)),
            review=Count("id", filter=Q(state=CardState.REVIEW, due__lte=now)),
        )
    )
    return {r["lang"] or "": (r["new"], r["review"]) for r in rows}


def _subtree_allowance(deck, deck_ids, cards, now):
    new_done, review_done = _done_today(deck_ids, now)
    available = _available_by_language(cards, now)
    limits = _language_limits(deck.user_id)
    limited = [lang for lang in available if lang and lang in limits]
    lang_done = _language_done(deck.user_id, limited, now)
    new_take, review_take, caps = combined_allowance(
        deck.config, available, new_done, review_done, limits, lang_done
    )
    return new_take, review_take, caps, bool(limited)


def deck_counts(deck, now: datetime) -> dict:
    """Counts shown on the deck list: new / learning / due (review)."""
    deck_ids = deck.descendant_ids()
    cards = Card.objects.filter(deck_id__in=deck_ids)
    new_take, review_take, _, _ = _subtree_allowance(deck, deck_ids, cards, now)
    learning = cards.filter(
        state__in=[CardState.LEARNING, CardState.RELEARNING], due__lte=now
    ).count()
    return {
        "new": new_take,
        "learning": learning,
        "due": review_take,
        "total": cards.exclude(state=CardState.SUSPENDED).count(),
        # Not capped by today's limits like `new` is: every note in the subtree
        # nobody has opened yet. Forward cards only, so a word counts once
        # (the same unit as the deck's card count).
        "unseen": cards.filter(
            state=CardState.NEW, direction=CardDirection.FORWARD
        ).count(),
    }


def _pick_new(per_lang: dict[str, list], caps: dict, total: int) -> list:
    """`total` new cards: each language's guaranteed ones first (in position
    order across languages), then the rest by position."""
    key = lambda c: (c.position, c.id)  # noqa: E731
    guaranteed = sorted(
        (c for lang, cs in per_lang.items() for c in cs[: caps[lang][2]]), key=key
    )[:total]
    chosen = {c.id for c in guaranteed}
    rest = sorted(
        (c for cs in per_lang.values() for c in cs if c.id not in chosen), key=key
    )
    return sorted(guaranteed + rest[: total - len(guaranteed)], key=key)


def study_queue(deck, now: datetime, limit: int = 50) -> list[Card]:
    """Ordered list of cards to study right now, respecting daily limits."""
    deck_ids = deck.descendant_ids()
    # Everything CardSerializer touches, loaded up front: without this a
    # 50-card batch fired a handful of queries *per card* (deck, reverses,
    # reverse_of, images) and the study screen stalled on every refill.
    cards = (
        Card.objects.filter(deck_id__in=deck_ids)
        .select_related("deck", "reverse_of")
        .prefetch_related("images", "reverses", "reverse_of__images")
    )
    new_qs = cards.filter(state=CardState.NEW).order_by("position", "id")
    review_qs = cards.filter(state=CardState.REVIEW, due__lte=now).order_by("due")
    new_take, review_take, caps, any_limited = _subtree_allowance(deck, deck_ids, cards, now)

    learning = list(
        cards.filter(
            state__in=[CardState.LEARNING, CardState.RELEARNING], due__lte=now
        ).order_by("due")
    )
    if not any_limited:
        review = list(review_qs[:review_take])
        new = list(new_qs[:new_take])
    else:
        # Draw from each language up to what its own budget allows (never
        # more than the subtree's total is needed), then merge.
        with_lang = cards.annotate(lang=card_language())
        review_by_lang, new_by_lang = {}, {}
        for lang, (n_cap, r_cap, _) in caps.items():
            in_lang = with_lang.filter(lang=lang)
            review_by_lang[lang] = list(
                in_lang.filter(state=CardState.REVIEW, due__lte=now).order_by("due")[
                    : min(r_cap, review_take)
                ]
            )
            new_by_lang[lang] = list(
                in_lang.filter(state=CardState.NEW).order_by("position", "id")[
                    : min(n_cap, new_take)
                ]
            )
        review = sorted(
            (c for cs in review_by_lang.values() for c in cs), key=lambda c: (c.due, c.id)
        )[:review_take]
        new = _pick_new(new_by_lang, caps, new_take)

    ordered = learning + _spread(review, new)
    return ordered[:limit] if limit else ordered


def bulk_deck_counts(decks, now: datetime) -> dict[int, dict]:
    """`deck_counts` + forward-card count for many decks in a fixed number of
    queries, keyed by deck id. Same numbers as calling deck_counts() per deck
    (the tests hold the two together) — that path costs ~10 queries a deck,
    which on a seeded account (dozens of decks) made every deck-list load
    crawl.

    `decks` must hold every descendant of every deck in it (e.g. all of one
    user's decks, as the deck list passes); each deck needs `config` loaded.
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
    limits = _language_limits(user_id)
    present = {r["lang"] for rows in per_deck.values() for r in rows}
    lang_done = _language_done(user_id, [lang for lang in present if lang and lang in limits], now)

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
        rows = [r for i in tree for r in per_deck.get(i, [])]
        available: dict[str, tuple[int, int]] = {}
        for r in rows:
            lang = r["lang"] or ""
            n, rv = available.get(lang, (0, 0))
            available[lang] = (n + r["new_total"], rv + r["review_due"])
        new_take, review_take, _ = combined_allowance(
            d.config,
            available,
            total(done, tree, "new_done"),
            total(done, tree, "review_done"),
            limits,
            lang_done,
        )
        result[d.id] = {
            "new": new_take,
            "learning": sum(r["learning"] for r in rows),
            "due": review_take,
            "total": sum(r["total"] for r in rows),
            "unseen": sum(r["unseen"] for r in rows),
            "card_count": sum(r["forward"] for r in rows),
        }
    return result
