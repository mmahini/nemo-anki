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

# "My German" in the interface languages other than English. A language missing
# here gets the English name.
_NAMES = {
    "fa": {
        "de": "آلمانی من",
        "en": "انگلیسی من",
        "fa": "فارسی من",
        "ar": "عربی من",
        "tr": "ترکی من",
        "fr": "فرانسوی من",
        "es": "اسپانیایی من",
        "it": "ایتالیایی من",
        "ru": "روسی من",
        "nl": "هلندی من",
    },
    "de": {
        "de": "Mein Deutsch",
        "en": "Mein Englisch",
        "fa": "Mein Persisch",
        "ar": "Mein Arabisch",
        "tr": "Mein Türkisch",
        "fr": "Mein Französisch",
        "es": "Mein Spanisch",
        "it": "Mein Italienisch",
        "ru": "Mein Russisch",
        "nl": "Mein Niederländisch",
    },
    "ar": {
        "de": "لغتي الألمانية",
        "en": "لغتي الإنجليزية",
        "fa": "لغتي الفارسية",
        "ar": "لغتي العربية",
        "tr": "لغتي التركية",
        "fr": "لغتي الفرنسية",
        "es": "لغتي الإسبانية",
        "it": "لغتي الإيطالية",
        "ru": "لغتي الروسية",
        "nl": "لغتي الهولندية",
    },
    "tr": {
        "de": "Almancam",
        "en": "İngilizcem",
        "fa": "Farsçam",
        "ar": "Arapçam",
        "tr": "Türkçem",
        "fr": "Fransızcam",
        "es": "İspanyolcam",
        "it": "İtalyancam",
        "ru": "Rusçam",
        "nl": "Felemenkçem",
    },
}


# The config every deck starts on; other places look it up by this name too.
DEFAULT_CONFIG_NAME = "Default"


def default_config(user) -> DeckConfig:
    cfg, _ = DeckConfig.objects.get_or_create(user=user, name=DEFAULT_CONFIG_NAME)
    return cfg


def default_deck_name(language: str, ui_language: str) -> str:
    """"My German", in the interface language: "آلمانی من", "Mein Deutsch"."""
    english = f"My {LANGUAGES[language][0]}"
    return _NAMES.get(ui_language, {}).get(language, english)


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
