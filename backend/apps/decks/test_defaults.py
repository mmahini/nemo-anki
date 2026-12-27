from importlib import import_module

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.languages import LANGUAGE_CODES, UI_LANGUAGES

from .defaults import default_deck_name
from .models import Deck, DeckConfig

User = get_user_model()


class DefaultDeckNameTests(SimpleTestCase):
    def test_every_language_has_a_name_in_every_interface(self):
        for ui in UI_LANGUAGES:
            names = {default_deck_name(code, ui) for code in LANGUAGE_CODES}
            self.assertEqual(len(names), len(LANGUAGE_CODES))
            if ui != "en":
                self.assertFalse([n for n in names if n.startswith("My ")])

    def test_an_interface_without_names_gets_english(self):
        self.assertEqual(default_deck_name("de", "xx"), "My German")


class DefaultDeckTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)

    def _patch(self, **data):
        # Each request loads its own user in production.
        self.client.force_authenticate(User.objects.get(pk=self.user.pk))
        res = self.client.patch(reverse("me"), data, format="json")
        self.assertEqual(res.status_code, 200, res.data)

    def _finish(self, *learning, ui="en"):
        self._patch(
            ui_language=ui, learning_languages=list(learning), known_languages=[ui], onboarded=True
        )

    def _decks(self):
        return set(Deck.objects.filter(user=self.user).values_list("name", "language"))

    def test_one_empty_deck_per_learning_language(self):
        self._finish("de", "fr")
        self.assertEqual(self._decks(), {("My German", "de"), ("My French", "fr")})
        config = DeckConfig.objects.get(user=self.user)
        self.assertEqual(config.name, "Default")
        self.assertEqual(config.decks.count(), 2)

    def test_named_in_the_language_saved_by_the_same_request(self):
        self._finish("de", "en", ui="fa")
        self.assertEqual(self._decks(), {("آلمانی من", "de"), ("انگلیسی من", "en")})

    def test_nothing_before_onboarding_is_finished(self):
        self._patch(learning_languages=["de"])
        self.assertEqual(self._decks(), set())
        self._patch(onboarded=True)
        self.assertEqual(self._decks(), {("My German", "de")})

    def test_no_language_chosen_means_no_deck(self):
        self._finish()
        self.assertEqual(self._decks(), set())

    def test_resubmitting_does_not_duplicate_even_in_another_interface_language(self):
        self._finish("de")
        self._finish("de")
        self._finish("de", ui="fa")
        self.assertEqual(self._decks(), {("My German", "de")})

    def test_stale_user_in_a_concurrent_request_does_not_duplicate(self):
        from .defaults import ensure_default_decks

        self._patch(learning_languages=["de"])
        User.objects.filter(pk=self.user.pk).update(onboarded_at=timezone.now())
        first, second = (User.objects.get(pk=self.user.pk) for _ in range(2))
        self.assertEqual(len(ensure_default_decks(first)), 1)
        Deck.objects.all().delete()  # leaves only the record to stop the second
        self.assertEqual(ensure_default_decks(second), [])

    def test_renamed_deck_is_left_alone(self):
        self._finish("de")
        Deck.objects.update(name="Deutsch", language="")
        self._finish("de")
        self.assertEqual(self._decks(), {("Deutsch", "")})

    def test_deleted_deck_does_not_come_back(self):
        self._finish("de")
        Deck.objects.all().delete()
        self._finish("de")
        self._patch(learning_languages=[])
        self._patch(learning_languages=["de"])
        self._patch(onboarded=False)
        self._finish("de")
        self.assertEqual(self._decks(), set())

    def test_language_added_later_gets_its_deck(self):
        self._finish("de")
        self._patch(learning_languages=["de", "en"])
        self.assertEqual(self._decks(), {("My German", "de"), ("My English", "en")})

    def test_language_with_a_deck_already_is_skipped(self):
        cfg = DeckConfig.objects.create(user=self.user, name="Default")
        Deck.objects.create(user=self.user, config=cfg, name="Menschen", language="de")
        self._finish("de")
        self.assertEqual(self._decks(), {("Menschen", "de")})

    def test_joined_view_only_deck_does_not_count(self):
        cfg = DeckConfig.objects.create(user=self.user, name="Default")
        Deck.objects.create(user=self.user, config=cfg, name="My German", language="de", view_only=True)
        self._finish("de")
        self.assertEqual(Deck.objects.filter(user=self.user, view_only=False).count(), 1)

    def test_other_users_decks_do_not_count(self):
        other = User.objects.create_user(email="other@example.com")
        cfg = DeckConfig.objects.create(user=other, name="Default")
        Deck.objects.create(user=other, config=cfg, name="My German", language="de")
        self._finish("de")
        self.assertEqual(self._decks(), {("My German", "de")})

    def test_users_onboarded_before_this_feature_get_nothing(self):
        migration = import_module("apps.accounts.migrations.0013_user_default_deck_languages")
        User.objects.filter(pk=self.user.pk).update(
            learning_languages=["de"], onboarded_at=timezone.now()
        )
        migration.settle_onboarded_users(django_apps, None)
        self._patch(display_name="Learner")
        self._finish("de")
        self.assertEqual(self._decks(), set())

    def test_deck_of_any_language_works_for_import_and_sub_decks(self):
        self._finish("fr")
        deck = Deck.objects.get(user=self.user)
        res = self.client.post(
            "/api/import/parse/", {"text": "chat — cat", "language": deck.language}, format="json"
        )
        self.assertEqual(res.status_code, 200, res.data)
        res = self.client.get(f"/api/decks/{deck.id}/profile/")
        self.assertEqual((res.data["language"], res.data["front_language"]), ("", ""))
        res = self.client.post(
            "/api/decks/", {"name": "Verbes", "parent": deck.id, "language": deck.language}, format="json"
        )
        self.assertEqual(res.status_code, 201, res.data)
