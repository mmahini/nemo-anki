from django.db import migrations


def add_hints(apps, schema_editor):
    """The Learn topic explains 63 more separable verbs: give existing German
    cards with those verbs the full explanation instead of "ab = … + …"."""
    from apps.imports.separable_verbs import backfill

    backfill(apps.get_model("cards", "Card"))


class Migration(migrations.Migration):

    dependencies = [
        ("cards", "0017_backfill_separable_hints"),
    ]

    operations = [
        migrations.RunPython(add_hints, migrations.RunPython.noop),
    ]
