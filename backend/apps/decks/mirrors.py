"""Decks joined through a share link: a linked, view-only copy per viewer.

A card's schedule (state, due, ease, ...) is stored on the Card row, so two
people can never review the same rows. A viewer therefore gets rows of their
own. Every deck and card in the copy points at the original (`source`), and
`sync` brings the copy's *content* in line with it: the owner's edits, new
cards, moves and deletions arrive, the viewer's schedule is never written.

The copy is an ordinary deck to everything that reads (queue, limits, stats,
custom review, undo), which is why none of that had to change, and why no
existing card row is touched. `view_only` marks it; apps.decks.access keeps
every writing endpoint out.

Syncing happens when the viewer opens something, not when the owner saves:
cards are written from many places, several of them with bulk queries that send
no signal, and a comparison on read can't miss any of them.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Deck, DeckConfig

logger = logging.getLogger(__name__)

# How out of date a copy may be when its deck is opened / when it is only
# listed. Comparing reads the whole deck, so one page load does it once.
OPEN_MAX_AGE = timedelta(seconds=5)
LIST_MAX_AGE = timedelta(minutes=1)

DECK_FIELDS = ("name", "language", "color")


def own_deck(user, pk) -> Deck | None:
    """The user's deck `pk`, brought up to date first if it is a joined one."""
    qs = Deck.objects.filter(id=pk, user=user).select_related("parent", "config")
    deck = qs.first()
    if deck is None or not deck.view_only:
        return deck
    root = deck
    while root.parent_id is not None:
        root = root.parent
    if not _refresh(root, timezone.now(), OPEN_MAX_AGE):
        return deck
    return qs.first()  # may have been renamed, or removed by the owner


def refresh_all(decks, now) -> bool:
    """Bring the joined ones among a user's `decks` up to date; True if any
    copy was synced, so the caller should load them again."""
    return any(
        [_refresh(d, now, LIST_MAX_AGE) for d in decks if d.view_only and d.parent_id is None]
    )


def _refresh(root: Deck, now, max_age) -> bool:
    if root.source_id is None or (root.synced_at and root.synced_at > now - max_age):
        return False
    try:
        return sync(root.id, max_age)
    except Exception:  # noqa: BLE001 - studying a slightly old copy beats an error
        logger.exception("Could not sync joined deck %s", root.id)
        return False


def join(source: Deck, user) -> tuple[Deck, bool]:
    """Give `user` a view-only copy of `source`'s tree, or the one they have —
    including as part of a larger deck they joined. Returns (deck, created)."""
    existing = Deck.objects.filter(user=user, source=source, view_only=True).first()
    if existing:
        return existing, False
    config, _ = DeckConfig.objects.get_or_create(user=user, name="Default")
    with transaction.atomic():
        # The unique constraint settles two joins at the same moment.
        deck, created = Deck.objects.get_or_create(
            user=user,
            source=source,
            parent=None,
            view_only=True,
            defaults={"config": config, **{f: getattr(source, f) for f in DECK_FIELDS}},
        )
        if created:
            sync(deck.id)
    return deck, created


@transaction.atomic
def sync(root_id: int, max_age: timedelta | None = None) -> bool:
    """Make the joined deck `root_id` match its original. The root is locked, so
    two requests can't both add the same new card; the second finds the work
    done (`max_age`) and returns False."""
    root = Deck.objects.select_for_update().filter(id=root_id, view_only=True).first()
    if root is None or root.source_id is None:
        return False
    now = timezone.now()
    if max_age is not None and root.synced_at and root.synced_at > now - max_age:
        return False

    mirror_of, stale = _sync_decks(root)
    _sync_cards(mirror_of, [*(d.id for d in mirror_of.values()), *stale])
    # Only now: cards the owner moved out of a deleted deck have left it.
    Deck.objects.filter(id__in=stale).delete()
    Deck.objects.filter(id=root.id).update(synced_at=now)
    return True


def _tree(root: Deck) -> list[Deck]:
    """`root` and everything below it, parents before children."""
    out, level = [root], [root.id]
    while level:
        children = list(Deck.objects.filter(parent_id__in=level))
        out += children
        level = [d.id for d in children]
    return out


def _sync_decks(root: Deck) -> tuple[dict[int, Deck], list[int]]:
    """Returns {original deck id: its copy} and the ids of copies whose
    original left the tree."""
    originals = _tree(Deck.objects.get(id=root.source_id))
    all_copies = _tree(root)
    copies = {d.source_id: d for d in all_copies if d.source_id is not None}
    kept = {o.id for o in originals}
    stale = [d.id for d in all_copies if d.source_id not in kept]

    def target(original: Deck, mirror_of: dict) -> dict:
        parent = None if original.id == root.source_id else mirror_of[original.parent_id].id
        return {"parent_id": parent, **{f: getattr(original, f) for f in DECK_FIELDS}}

    # Names are unique under a parent. Park every deck that is leaving or being
    # renamed/moved first, so two decks swapping names never collide.
    originals_by_id = {o.id: o for o in originals}
    for d in all_copies:
        o = originals_by_id.get(d.source_id)
        if d.id == root.id:
            continue  # at the top level, where names may repeat
        parent = copies.get(o.parent_id) if o else None
        if parent is None or d.name != o.name or d.parent_id != parent.id:
            Deck.objects.filter(id=d.id).update(name=f"~{d.id}")
            d.name = f"~{d.id}"

    config = None
    mirror_of: dict[int, Deck] = {}
    for original in originals:
        want = target(original, mirror_of)
        copy = copies.get(original.id)
        if copy is None:
            if config is None:
                config, _ = DeckConfig.objects.get_or_create(user_id=root.user_id, name="Default")
            copy = Deck.objects.create(
                user_id=root.user_id, config=config, source=original, view_only=True, **want
            )
        elif any(getattr(copy, f) != v for f, v in want.items()):
            for f, v in want.items():
                setattr(copy, f, v)
            copy.save(update_fields=["parent", *DECK_FIELDS])
        mirror_of[original.id] = copy
    return mirror_of, stale


def _sync_cards(mirror_of: dict[int, Deck], copy_deck_ids: list[int]) -> None:
    # Imported lazily to keep decks decoupled from the cards app.
    from apps.cards.models import CONTENT_FIELDS, Card, CustomReviewLog, ReviewLog

    # Everything that is the owner's to decide; the scheduling fields aren't here.
    fields = [*CONTENT_FIELDS, "position"]
    originals = {
        c["id"]: c
        for c in Card.objects.filter(deck_id__in=list(mirror_of)).values(
            "id", "deck_id", "direction", "reverse_of_id", *fields
        )
    }
    copies = list(
        Card.objects.filter(deck_id__in=copy_deck_ids).values("id", "source_id", "deck_id", *fields)
    )

    gone = [c["id"] for c in copies if c["source_id"] not in originals]
    if gone:
        # The answers were the viewer's: keep them for their streak and stats.
        ReviewLog.objects.filter(card_id__in=gone).update(card=None)
        CustomReviewLog.objects.filter(card_id__in=gone).update(card=None)
        Card.objects.filter(id__in=gone).delete()

    copy_id = {c["source_id"]: c["id"] for c in copies if c["source_id"] in originals}
    changed = []
    for c in copies:
        o = originals.get(c["source_id"])
        if o is None:
            continue
        deck_id = mirror_of[o["deck_id"]].id
        if c["deck_id"] != deck_id or any(c[f] != o[f] for f in fields):
            changed.append(Card(id=c["id"], deck_id=deck_id, **{f: o[f] for f in fields}))
    if changed:
        Card.objects.bulk_update(changed, ["deck", *fields], batch_size=200)

    # Forward cards first: a reverse points at its forward.
    new = [o for o in originals.values() if o["id"] not in copy_id]
    for batch in (
        [o for o in new if o["reverse_of_id"] is None],
        [o for o in new if o["reverse_of_id"] is not None],
    ):
        created = Card.objects.bulk_create(
            [
                Card(
                    deck_id=mirror_of[o["deck_id"]].id,
                    source_id=o["id"],
                    direction=o["direction"],
                    reverse_of_id=copy_id.get(o["reverse_of_id"]),
                    **{f: o[f] for f in fields},
                )
                for o in batch
            ],
            batch_size=500,
        )
        copy_id.update((c.source_id, c.id) for c in created)

    _sync_images(mirror_of, copy_id)


def _sync_images(mirror_of: dict[int, Deck], copy_id: dict[int, int]) -> None:
    """A copy's photos are rows pointing at the owner's stored files: nothing is
    uploaded again, and no code deletes a stored file when its row goes."""
    from apps.cards.models import CardImage

    def by_card(deck_ids) -> dict[int, list[tuple]]:
        out: dict[int, list[tuple]] = {}
        for card_id, *photo in (
            CardImage.objects.filter(card__deck_id__in=deck_ids)
            .order_by("position", "id")
            .values_list("card_id", "image", "position", "auto")
        ):
            out.setdefault(card_id, []).append(tuple(photo))
        return out

    want = {copy_id[card]: photos for card, photos in by_card(list(mirror_of)).items()}
    have = by_card([d.id for d in mirror_of.values()])
    differ = [c for c in {*want, *have} if want.get(c) != have.get(c)]
    if not differ:
        return
    CardImage.objects.filter(card_id__in=differ).delete()
    CardImage.objects.bulk_create(
        CardImage(card_id=c, image=image, position=position, auto=auto)
        for c in differ
        for image, position, auto in want.get(c, [])
    )
