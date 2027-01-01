from django.db import migrations, models
from django.db.models import F, Value
from django.db.models.functions import Coalesce, NullIf

DEFAULTS = (20, 0, 200)  # new_per_day, new_min_per_day, reviews_per_day
FIELDS = ("new_per_day", "new_min_per_day", "reviews_per_day")


def move_deck_limits_to_languages(apps, schema_editor):
    """Daily limits used to sit on each deck's config; now a language has one
    budget for all its decks. Users who changed a deck's limits keep the most
    any deck of that language allowed, so nobody ends up with less than one of
    their decks gave them. Limits already set on a language stay as they are."""
    DeckConfig = apps.get_model("decks", "DeckConfig")
    Deck = apps.get_model("decks", "Deck")
    LanguageLimit = apps.get_model("decks", "LanguageLimit")
    Card = apps.get_model("cards", "Card")
    User = apps.get_model("accounts", "User")

    configs = {}
    for pk, user_id, name, *limits in DeckConfig.objects.values_list("id", "user_id", "name", *FIELDS):
        configs.setdefault(user_id, {})[pk] = (name, tuple(limits))
    changed = [u for u, cs in configs.items() if any(limits != DEFAULTS for _, limits in cs.values())]
    learning = dict(User.objects.filter(id__in=changed).values_list("id", "learning_languages"))

    for user_id in changed:
        mine = configs[user_id]
        used = set(
            Card.objects.filter(deck__user_id=user_id)
            .annotate(
                lang=Coalesce(
                    NullIf(F("language"), Value("")),
                    NullIf(F("deck__language"), Value("")),
                    Value("none"),
                )
            )
            .values_list("lang", "deck__config_id")
            .distinct()
        )
        used |= set(
            Deck.objects.filter(user_id=user_id).exclude(language="").values_list("language", "config_id")
        )
        # A language they are learning but have no deck in yet would have started
        # on the limits they chose for all decks.
        default = [pk for pk, (name, _) in mine.items() if name == "Default"]
        with_deck = {lang for lang, _ in used}
        used |= {
            (lang, pk) for lang in learning.get(user_id) or [] if lang not in with_deck for pk in default
        }

        by_language = {}
        for lang, config_id in used:
            if config_id in mine:
                by_language.setdefault(lang, []).append(mine[config_id][1])
        has_limit = set(LanguageLimit.objects.filter(user_id=user_id).values_list("language", flat=True))
        for lang, limits in by_language.items():
            new, new_min, reviews = (max(values) for values in zip(*limits))
            if lang not in has_limit and (new, new_min, reviews) != DEFAULTS:
                LanguageLimit.objects.create(
                    user_id=user_id,
                    language=lang,
                    new_per_day=new,
                    new_min_per_day=min(new_min, new, reviews),
                    reviews_per_day=reviews,
                )


class Migration(migrations.Migration):
    """The three columns stay in the table, unused and with a default the
    database fills in: the version still running while this deploys reads them.
    A later migration can drop them."""

    dependencies = [
        ("decks", "0010_mark_chosen_daily_limits"),
        ("cards", "0019_card_source_and_optional_log_card"),
    ]

    operations = [
        *[
            migrations.AlterField(
                "deckconfig", field, models.PositiveIntegerField(default=value, db_default=value)
            )
            for field, value in zip(FIELDS, DEFAULTS)
        ],
        migrations.RunPython(move_deck_limits_to_languages, migrations.RunPython.noop),
        migrations.SeparateDatabaseAndState(
            state_operations=[migrations.RemoveField("deckconfig", field) for field in FIELDS]
        ),
    ]
