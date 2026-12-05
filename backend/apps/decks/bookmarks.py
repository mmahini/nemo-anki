"""Deck bookmarks — which decks Home lists under "Continue".

A deck's `bookmark` is one of four states:

  ""        nobody has decided yet
  "auto"    the system bookmarked it because the user studies it
  "pinned"  the user bookmarked it
  "hidden"  the user removed the bookmark — the system must not put it back

Home shows auto + pinned. The system only ever touches "" and "auto"; a user's
choice (pinned / hidden) stays until they change it themselves.

Studying a deck studies its whole subtree, so a deck and one of its ancestors
are the same cards twice. Automatic bookmarks therefore never overlap each
other — the newest one wins and the others on its branch are dropped — and
never sit below a pinned deck, which already covers them.
"""
from __future__ import annotations

from .models import Deck

# How many automatic bookmarks a user keeps. Someone working through a book
# lesson by lesson would otherwise collect one per lesson; the oldest fall off.
AUTO_LIMIT = 4

NONE, AUTO, PINNED, HIDDEN = (
    Deck.Bookmark.NONE,
    Deck.Bookmark.AUTO,
    Deck.Bookmark.PINNED,
    Deck.Bookmark.HIDDEN,
)


def _branch(deck_id: int, parent_of: dict[int, int | None]) -> tuple[set[int], set[int]]:
    """(ancestors, descendants) of `deck_id`, itself excluded."""
    ancestors: set[int] = set()
    node = parent_of.get(deck_id)
    while node is not None:
        ancestors.add(node)
        node = parent_of.get(node)
    children: dict[int, list[int]] = {}
    for child, parent in parent_of.items():
        if parent is not None:
            children.setdefault(parent, []).append(child)
    descendants: set[int] = set()
    frontier = [deck_id]
    while frontier:
        frontier = [c for p in frontier for c in children.get(p, [])]
        descendants.update(frontier)
    return ancestors, descendants


def note_studied(deck: Deck, now) -> None:
    """A study session was just opened on `deck`: stamp it, and bookmark it
    unless the user has already decided about it, or pinned a deck above it
    (which already covers it). Only ever adds this one deck — others are
    dropped to make room, never brought back."""
    Deck.objects.filter(id=deck.id).update(last_studied_at=now)
    if deck.bookmark != NONE:
        return
    decks = list(
        Deck.objects.filter(user_id=deck.user_id)
        .exclude(id=deck.id)
        .values("id", "parent_id", "bookmark", "last_studied_at")
    )
    parent_of = {d["id"]: d["parent_id"] for d in decks} | {deck.id: deck.parent_id}
    ancestors, descendants = _branch(deck.id, parent_of)
    if any(d["bookmark"] == PINNED for d in decks if d["id"] in ancestors):
        return
    branch = ancestors | descendants
    autos = [d for d in decks if d["bookmark"] == AUTO]
    drop = {d["id"] for d in autos if d["id"] in branch}
    # Of the rest, the most recently studied stay; the new one takes a slot.
    rest = sorted(
        (d for d in autos if d["id"] not in branch),
        key=lambda d: (d["last_studied_at"] is not None, d["last_studied_at"]),
        reverse=True,
    )
    drop.update(d["id"] for d in rest[AUTO_LIMIT - 1 :])
    if drop:
        Deck.objects.filter(id__in=drop).update(bookmark=NONE)
    Deck.objects.filter(id=deck.id).update(bookmark=AUTO)


def set_bookmarked(deck: Deck, bookmarked: bool) -> None:
    """The user's own choice, from the deck menu or Home. Pinning a deck drops
    the automatic bookmarks below it — it now covers them. One above it stays:
    a pinned lesson doesn't replace the parent the user studies."""
    deck.bookmark = PINNED if bookmarked else HIDDEN
    deck.save(update_fields=["bookmark"])
    if bookmarked:
        parent_of = dict(Deck.objects.filter(user_id=deck.user_id).values_list("id", "parent_id"))
        _, descendants = _branch(deck.id, parent_of)
        Deck.objects.filter(id__in=descendants, bookmark=AUTO).update(bookmark=NONE)
