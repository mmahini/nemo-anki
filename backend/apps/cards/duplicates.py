"""Is an imported card already in the deck?

Matching is on the front, ignoring case, spacing, closing punctuation and a
leading German article, within the same kind of card: "kaufen" as a word and
"kaufen" as a Perfekt drill are different cards. Two German words that merely
look alike stay apart: "der See" / "die See", "das Essen" / "essen".
"""
from __future__ import annotations

import re
import unicodedata

from apps.imports.form_groups import form_rows

from .models import WORD_TYPES, Article, CardType

_ARTICLE = re.compile(r"^(der|die|das)\s+(?=\S)", re.IGNORECASE)


def _is_word(card) -> bool:
    return card.card_type in WORD_TYPES and card.card_type != CardType.PERFEKT


def _split(card) -> tuple[str, str]:
    """(gender article or "", front without it)."""
    text = " ".join(unicodedata.normalize("NFKC", card.front or "").split())
    article = "" if card.article == Article.NONE else card.article
    if _is_word(card) and card.language in ("de", ""):
        m = _ARTICLE.match(text)
        if m:
            article = article or m.group(1).lower()
            text = text[m.end():]
    if card.card_type == CardType.PERFEKT:
        text = re.sub(r"(?<=\w)\.(?=\w)", "", text)  # "an.rufen"
    if article == Article.PLURAL:
        article = "die"
    return article, text.rstrip(" .!?…") or text


def _key(card) -> tuple[str, str]:
    return ("word" if _is_word(card) else card.card_type), _split(card)[1].casefold()


def _same(a, b) -> bool:
    """For two cards with equal keys: really the same, not a look-alike."""
    if not _is_word(a):
        # Grouped grammar cards: one title can cover different sets of forms.
        return form_rows(a.table) == form_rows(b.table)
    (art_a, text_a), (art_b, text_b) = _split(a), _split(b)
    if art_a and art_b:
        return art_a == art_b
    # One is known to be a noun: a lowercase twin is another word.
    return not (art_a or art_b) or text_a[:1].isupper() == text_b[:1].isupper()


class CardIndex:
    """Cards looked up by what they teach."""

    def __init__(self, cards=()):
        self._by_key: dict[tuple[str, str], list] = {}
        for card in cards:
            self.add(card)

    def add(self, card) -> None:
        self._by_key.setdefault(_key(card), []).append(card)

    def matches(self, card) -> list:
        return [c for c in self._by_key.get(_key(card), []) if _same(c, card)]
