"""The decks a user gets without asking: one empty "My German" per language
they are learning, so a new user can add cards before knowing what a deck is.

`User.default_deck_languages` records every language already dealt with. It is
what keeps this to once per language: a deck the user renames, changes or
deletes is never made again, however often onboarding is replayed or reset.

Separate from the Menschen/Oxford starter trees (apps.cards.seeding), which
come with the placement test.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q

from apps.accounts.languages import LANGUAGES

from .models import Deck, DeckConfig

# The catalogue only has English names and endonyms; a Persian interface needs
# the Persian ones.
_PERSIAN_NAMES = {
    "de": "آلمانی",
    "en": "انگلیسی",
    "fa": "فارسی",
    "ar": "عربی",
    "tr": "ترکی",
    "fr": "فرانسوی",
    "es": "اسپانیایی",
    "it": "ایتالیایی",
    "ru": "روسی",
    "nl": "هلندی",
}


def default_config(user) -> DeckConfig:
    cfg, _ = DeckConfig.objects.get_or_create(user=user, name="Default")
    return cfg


def default_deck_name(language: str, ui_language: str) -> str:
    """"My German", or "آلمانی من" when the interface is Persian."""
    if ui_language == "fa":
        return f"{_PERSIAN_NAMES[language]} من"
    return f"My {LANGUAGES[language][0]}"


def ensure_default_decks(user) -> list[Deck]:
    """Create the missing default decks of an onboarded user; returns them.

    A language the user already has a deck in counts as dealt with: they have
    somewhere to put their cards. One joined through a link doesn't count, since
    it is view-only."""
    if user.onboarded_at is None or not (
        set(user.learning_languages) - set(user.default_deck_languages)
    ):
        return []
    created = []
    with transaction.atomic():
        # Lock the row, and re-read the record under the lock: a double-tapped
        # finish button must not make two decks (the unique constraint on deck
        # names doesn't cover top-level decks, whose parent is NULL).
        done = list(
            get_user_model()
            .objects.select_for_update()
            .values_list("default_deck_languages", flat=True)
            .get(pk=user.pk)
        )
        for language in user.learning_languages:
            if language in done or language not in LANGUAGES:
                continue
            done.append(language)
            name = default_deck_name(language, user.ui_language)
            if Deck.objects.filter(
                Q(language=language) | Q(parent=None, name=name), user=user, view_only=False
            ).exists():
                continue
            created.append(
                Deck.objects.create(
                    user=user, name=name, language=language, config=default_config(user)
                )
            )
        user.default_deck_languages = done
        user.save(update_fields=["default_deck_languages"])
    return created
