from django.db import migrations, models

AUTO_LIMIT = 4


def seed_bookmarks(apps, schema_editor):
    """Bookmark what Home's "continue" list was already showing, so nothing
    changes for anyone on deploy: each user's most recently studied decks,
    newest first, skipping a deck on the same branch (ancestor or descendant)
    as one already taken, four at most."""
    Deck = apps.get_model("decks", "Deck")
    db = schema_editor.connection.alias

    parent_of = dict(Deck.objects.using(db).values_list("id", "parent_id"))

    def ancestors(deck_id):
        found = set()
        node = parent_of.get(deck_id)
        while node is not None:
            found.add(node)
            node = parent_of.get(node)
        return found

    picked_by_user = {}
    studied = (
        Deck.objects.using(db)
        .filter(last_studied_at__isnull=False)
        .order_by("-last_studied_at")
        .values_list("id", "user_id")
    )
    for deck_id, user_id in studied.iterator():
        picked = picked_by_user.setdefault(user_id, set())
        if len(picked) == AUTO_LIMIT:
            continue
        above = ancestors(deck_id)
        if above & picked or any(deck_id in ancestors(other) for other in picked):
            continue
        picked.add(deck_id)

    ids = [deck_id for picked in picked_by_user.values() for deck_id in picked]
    for start in range(0, len(ids), 500):
        Deck.objects.using(db).filter(id__in=ids[start : start + 500]).update(bookmark="auto")


class Migration(migrations.Migration):

    dependencies = [
        ("decks", "0006_rebackfill_last_studied_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="deck",
            name="bookmark",
            field=models.CharField(
                blank=True,
                choices=[
                    ("", "Undecided"),
                    ("auto", "Bookmarked by the system"),
                    ("pinned", "Bookmarked by the user"),
                    ("hidden", "Removed by the user"),
                ],
                default="",
                max_length=8,
            ),
        ),
        migrations.RunPython(seed_bookmarks, migrations.RunPython.noop),
    ]
