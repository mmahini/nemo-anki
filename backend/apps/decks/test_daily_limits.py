"""How much a user wants to study a day: asked in onboarding, once of everyone
else, and used by every deck without limits of its own."""
from importlib import import_module

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.cards.models import Card
from apps.cards.queue import deck_counts

from .defaults import default_config
from .models import Deck, DeckConfig, LanguageLimit

User = get_user_model()


class DailyLimitsTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="daily@example.com")
        self.client.force_authenticate(self.user)
        self.url = reverse("daily-limits")

    def deck(self, name, user=None):
        user = user or self.user
        return Deck.objects.create(user=user, name=name, language="de", config=default_config(user))

    def choose(self, new, reviews):
        return self.client.put(
            self.url, {"new_per_day": new, "reviews_per_day": reviews}, format="json"
        )

    def asked(self):
        return self.client.get(reverse("me")).data["daily_limits_asked"]

    def test_starts_at_the_defaults_and_unasked(self):
        self.assertEqual(self.client.get(self.url).data, {"new_per_day": 20, "reviews_per_day": 200})
        self.assertFalse(self.asked())

    def test_the_choice_raises_todays_new_cards_and_covers_later_decks(self):
        before = self.deck("Before")
        for i in range(60):
            Card.objects.create(deck=before, front=f"w{i}", back="x", language="de")
        self.assertEqual(deck_counts(before, timezone.now())["new"], 20)

        res = self.choose(50, 350)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, {"new_per_day": 50, "reviews_per_day": 350})
        self.assertTrue(self.asked())
        before = Deck.objects.get(id=before.id)
        self.assertEqual(deck_counts(before, timezone.now())["new"], 50)
        self.assertEqual(self.deck("After").config.new_per_day, 50)

    def test_a_deck_with_its_own_limits_is_left_alone(self):
        own, other = self.deck("Own"), self.deck("Other")
        self.client.put(reverse("deck-limits", args=[own.id]), {"new_per_day": 7}, format="json")
        self.choose(30, 350)
        self.assertEqual(Deck.objects.get(id=own.id).config.new_per_day, 7)
        self.assertEqual(Deck.objects.get(id=other.id).config.new_per_day, 30)

    def test_limits_of_the_only_deck_do_not_become_everyones(self):
        only = self.deck("Only")
        self.client.put(reverse("deck-limits", args=[only.id]), {"new_per_day": 7}, format="json")
        self.assertEqual(self.client.get(self.url).data["new_per_day"], 20)

    def test_a_minimum_above_the_new_choice_comes_down_with_it(self):
        DeckConfig.objects.filter(id=default_config(self.user).id).update(new_min_per_day=15)
        self.choose(5, 50)
        self.assertEqual(default_config(self.user).new_min_per_day, 5)

    def test_rejects_other_numbers(self):
        for new, reviews in ((-1, 200), (501, 200), (20, 123), (None, 200)):
            self.assertEqual(self.choose(new, reviews).status_code, 400, (new, reviews))
        self.assertFalse(self.asked())

    def test_other_users_are_untouched(self):
        other = User.objects.create_user(email="other@example.com")
        self.choose(5, 50)
        self.assertEqual(default_config(other).new_per_day, 20)
        other.refresh_from_db()
        self.assertIsNone(other.daily_limits_asked_at)

    def test_not_now_is_remembered_and_changes_nothing(self):
        res = self.client.patch(reverse("me"), {"daily_limits_asked": True}, format="json")
        self.assertTrue(res.data["daily_limits_asked"])
        self.assertEqual(self.client.get(self.url).data["new_per_day"], 20)
        self.user.refresh_from_db()
        first = self.user.daily_limits_asked_at
        self.choose(30, 350)
        self.user.refresh_from_db()
        self.assertEqual(self.user.daily_limits_asked_at, first)

    def test_setting_a_deck_or_language_limit_counts_as_an_answer(self):
        self.client.put(
            reverse("deck-limits", args=[self.deck("D").id]), {"new_per_day": 9}, format="json"
        )
        self.assertTrue(self.asked())
        User.objects.filter(id=self.user.id).update(daily_limits_asked_at=None)
        self.user.refresh_from_db()
        self.client.put(reverse("language-limit-detail", args=["de"]), {"new_per_day": 9}, format="json")
        self.assertTrue(self.asked())

    def test_needs_sign_in(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_migration_skips_only_users_who_changed_a_limit(self):
        def user(name):
            u = User.objects.create_user(email=f"{name}@example.com")
            default_config(u)
            return u

        untouched, deck_limit, language_limit = user("a"), user("b"), user("c")
        DeckConfig.objects.create(user=deck_limit, name="X #1", new_per_day=40)
        LanguageLimit.objects.create(user=language_limit, language="de")
        migration = import_module("apps.decks.migrations.0010_mark_chosen_daily_limits")
        migration.settle_users_with_own_limits(django_apps, None)
        for u, done in ((untouched, False), (deck_limit, True), (language_limit, True)):
            u.refresh_from_db()
            self.assertEqual(u.daily_limits_asked_at is not None, done, u.email)
