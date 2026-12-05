from django.db import migrations
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import Max
from django.utils import timezone


def rebackfill_last_studied(apps, schema_editor):
    """0005 seeded last_studied_at onto every deck that directly holds reviewed
    cards. For someone who studies a parent deck that put its lessons on Home
    instead of the deck they actually press Study on.

    Redo the guess per deck tree: take the decks reviewed on the tree's most
    recent study day and stamp their lowest common ancestor. One lesson that
    day -> that lesson; reviews spread across lessons -> the parent they share,
    which is what a session opened on the parent looks like in the log.

    Stamps written by real study sessions since 0005 (anything at or after the
    moment it was applied) are left alone.
    """
    Deck = apps.get_model("decks", "Deck")
    ReviewLog = apps.get_model("cards", "ReviewLog")
    db = schema_editor.connection.alias

    applied = (
        MigrationRecorder.Migration.objects.using(db)
        .filter(app="decks", name="0005_deck_last_studied_at")
        .values_list("applied", flat=True)
        .first()
    )
    cutoff = applied or timezone.now()

    parent_of = dict(Deck.objects.using(db).values_list("id", "parent_id"))

    def path_from_root(deck_id):
        path = []
        while deck_id is not None:
            path.append(deck_id)
            deck_id = parent_of.get(deck_id)
        return path[::-1]

    # Latest review per deck, grouped under the tree's root.
    trees = {}
    rows = (
        ReviewLog.objects.using(db).values("card__deck_id").annotate(last=Max("reviewed_at"))
    )
    for row in rows.iterator():
        path = path_from_root(row["card__deck_id"])
        trees.setdefault(path[0], []).append((path, row["last"]))

    guesses = {}
    for reviewed in trees.values():
        newest = max(last for _, last in reviewed)
        day = timezone.localtime(newest).date()
        paths = [path for path, last in reviewed if timezone.localtime(last).date() == day]
        common = paths[0]
        for path in paths[1:]:
            shared = 0
            while shared < min(len(common), len(path)) and common[shared] == path[shared]:
                shared += 1
            common = common[:shared]
        guesses[common[-1]] = newest

    backfilled = Deck.objects.using(db).filter(last_studied_at__lt=cutoff)
    backfilled.update(last_studied_at=None)
    for deck_id, newest in guesses.items():
        Deck.objects.using(db).filter(id=deck_id, last_studied_at__isnull=True).update(
            last_studied_at=newest
        )


class Migration(migrations.Migration):

    dependencies = [
        ("decks", "0005_deck_last_studied_at"),
        ("cards", "0014_card_word_order_alter_card_card_type"),
    ]

    operations = [
        migrations.RunPython(rebackfill_last_studied, migrations.RunPython.noop),
    ]
