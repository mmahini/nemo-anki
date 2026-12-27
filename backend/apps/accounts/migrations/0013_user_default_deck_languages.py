from django.db import migrations, models


def settle_onboarded_users(apps, schema_editor):
    """Users who already finished onboarding must not find a new deck in their
    account on their next profile change, so the languages they are learning
    today count as dealt with. Only a language they add later brings a deck."""
    User = apps.get_model("accounts", "User")
    User.objects.filter(onboarded_at__isnull=False).update(
        default_deck_languages=models.F("learning_languages")
    )


class Migration(migrations.Migration):
    dependencies = [("accounts", "0012_user_analytics_consent")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="default_deck_languages",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.RunPython(settle_onboarded_users, migrations.RunPython.noop),
    ]
