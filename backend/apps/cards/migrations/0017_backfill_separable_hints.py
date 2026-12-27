from django.db import migrations


def add_hints(apps, schema_editor):
    """Show how a separable verb is built ("auf + machen") on the back of the
    German cards that already exist; new ones get it when they are imported."""
    from apps.imports.separable_verbs import backfill

    backfill(apps.get_model("cards", "Card"))


class Migration(migrations.Migration):

    dependencies = [
        ("cards", "0016_customreviewsession"),
    ]

    operations = [
        # Nothing to undo: the hints are ordinary card content.
        migrations.RunPython(add_hints, migrations.RunPython.noop),
    ]
