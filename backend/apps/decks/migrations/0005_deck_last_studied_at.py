from django.db import migrations, models
from django.db.models import Max


def backfill_last_studied(apps, schema_editor):
    """Seed last_studied_at from review history so Home's "continue" list isn't
    empty for existing users. The log doesn't say which deck a session was
    opened on, so this lands on the deck that directly holds the reviewed
    cards — close enough until the next real study session stamps it."""
    Deck = apps.get_model("decks", "Deck")
    ReviewLog = apps.get_model("cards", "ReviewLog")
    rows = ReviewLog.objects.values("card__deck_id").annotate(last=Max("reviewed_at"))
    for row in rows.iterator():
        Deck.objects.filter(id=row["card__deck_id"]).update(last_studied_at=row["last"])


class Migration(migrations.Migration):

    dependencies = [
        ("decks", "0004_languagelimit"),
        ("cards", "0014_card_word_order_alter_card_card_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="deck",
            name="last_studied_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(backfill_last_studied, migrations.RunPython.noop),
    ]
