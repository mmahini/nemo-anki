from django.db import migrations
from django.db.models import Q
from django.utils import timezone


def settle_users_with_own_limits(apps, schema_editor):
    """Everyone is asked once how much they want to study a day. Users who have
    already changed a daily limit, on a deck or a language, have answered."""
    User = apps.get_model("accounts", "User")
    DeckConfig = apps.get_model("decks", "DeckConfig")
    LanguageLimit = apps.get_model("decks", "LanguageLimit")
    changed = DeckConfig.objects.exclude(
        new_per_day=20, new_min_per_day=0, reviews_per_day=200
    ).values("user_id")
    User.objects.filter(
        Q(id__in=changed) | Q(id__in=LanguageLimit.objects.values("user_id")),
        daily_limits_asked_at__isnull=True,
    ).update(daily_limits_asked_at=timezone.now())


class Migration(migrations.Migration):
    dependencies = [
        ("decks", "0009_deck_share_links"),
        ("accounts", "0015_user_daily_limits_asked_at"),
    ]

    operations = [
        migrations.RunPython(settle_users_with_own_limits, migrations.RunPython.noop),
    ]
