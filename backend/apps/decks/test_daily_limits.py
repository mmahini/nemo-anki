"""How much a user wants to study a day: set per language, asked in onboarding
and once of everyone else."""
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.urls import reverse
from rest_framework.test import APITestCase

User = get_user_model()


class AskedTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="daily@example.com")
        self.client.force_authenticate(self.user)

    def asked(self):
        return self.client.get(reverse("me")).data["daily_limits_asked"]

    def test_setting_a_languages_limits_is_an_answer(self):
        self.assertFalse(self.asked())
        url = reverse("language-limit-detail", args=["de"])
        self.assertEqual(self.client.put(url, {"new_per_day": 501}, format="json").status_code, 400)
        self.assertFalse(self.asked())
        self.client.put(url, {"new_per_day": 50, "reviews_per_day": 250}, format="json")
        self.assertTrue(self.asked())

    def test_not_now_is_remembered(self):
        res = self.client.patch(reverse("me"), {"daily_limits_asked": True}, format="json")
        self.assertTrue(res.data["daily_limits_asked"])
        self.user.refresh_from_db()
        first = self.user.daily_limits_asked_at
        self.client.patch(reverse("me"), {"daily_limits_asked": True}, format="json")
        self.user.refresh_from_db()
        self.assertEqual(self.user.daily_limits_asked_at, first)


class MoveDeckLimitsToLanguagesTests(TransactionTestCase):
    """Migration 0011, run for real: the deck limits it reads are gone from the
    models."""

    def migrate(self, name):
        executor = MigrationExecutor(connection)
        executor.migrate([("decks", name)])
        return MigrationExecutor(connection).loader.project_state([("decks", name)]).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_users_keep_the_most_any_deck_of_a_language_allowed(self):
        apps = self.migrate("0010_mark_chosen_daily_limits")
        Config, Deck, Limit = (apps.get_model("decks", m) for m in ("DeckConfig", "Deck", "LanguageLimit"))
        OldUser, Card = apps.get_model("accounts", "User"), apps.get_model("cards", "Card")

        def user(name, learning=(), **limits):
            u = OldUser.objects.create(email=f"{name}@example.com", referral_code=name, learning_languages=list(learning))
            return u, Config.objects.create(user=u, name="Default", **limits)

        untouched, cfg = user("untouched", ["de"])
        Deck.objects.create(user=untouched, name="D", language="de", config=cfg)

        # Chose 50/500 for all decks; one German deck has its own 80, and Italian
        # has no deck yet. English was already set as a language.
        chose, cfg = user("chose", ["de", "it"], new_per_day=50, reviews_per_day=500)
        own = Config.objects.create(user=chose, name="Own", new_per_day=80, new_min_per_day=5, reviews_per_day=100)
        Deck.objects.create(user=chose, name="A", language="de", config=cfg)
        Deck.objects.create(user=chose, name="B", language="de", config=own)
        mixed = Deck.objects.create(user=chose, name="C", language="", config=cfg)
        Card.objects.create(deck=mixed, front="cat", back="b", language="en")
        Card.objects.create(deck=mixed, front="?", back="b")
        Limit.objects.create(user=chose, language="en", new_per_day=3)

        # Lowered one deck only: the others still gave 20.
        lowered, cfg = user("lowered")
        low = Config.objects.create(user=lowered, name="Low", new_per_day=5, reviews_per_day=50)
        Deck.objects.create(user=lowered, name="A", language="de", config=cfg)
        Deck.objects.create(user=lowered, name="B", language="de", config=low)
        Deck.objects.create(user=lowered, name="C", language="fr", config=low)

        apps = self.migrate("0011_daily_limits_per_language")
        got = {
            (email.split("@")[0], lang): rest
            for email, lang, *rest in apps.get_model("decks", "LanguageLimit").objects.values_list(
                "user__email", "language", "new_per_day", "new_min_per_day", "reviews_per_day"
            )
        }
        self.assertEqual(
            got,
            {
                ("chose", "de"): [80, 5, 500],
                ("chose", "it"): [50, 0, 500],
                ("chose", "none"): [50, 0, 500],
                ("chose", "en"): [3, 0, 200],
                ("lowered", "fr"): [5, 0, 50],
            },
        )
        # The version still running during the deploy reads and fills the columns.
        with connection.cursor() as cursor:
            apps.get_model("decks", "DeckConfig").objects.create(user_id=untouched.id, name="After")
            cursor.execute("SELECT new_per_day, new_min_per_day, reviews_per_day FROM decks_deckconfig WHERE name = 'After'")
            self.assertEqual(cursor.fetchone(), (20, 0, 200))
