from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.cards.models import Card

from .models import Deck, DeckConfig, DeckShare

User = get_user_model()


def _config(user) -> DeckConfig:
    cfg, _ = DeckConfig.objects.get_or_create(user=user, name="Default")
    return cfg


class DeckSeedViewTests(APITestCase):
    """POST /api/decks/seed/ provisions the Menschen + Oxford starter trees —
    used when the placement test is submitted or skipped (see apps.placement
    and apps.cards.seeding.seed_for_user)."""

    def setUp(self):
        self.user = User.objects.create_user(email="seeder@example.com")
        self.client.force_authenticate(self.user)
        self.url = reverse("deck-seed")

    def test_seeds_starter_decks(self):
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(Deck.objects.filter(user=self.user, name="Menschen").exists())
        self.assertTrue(Deck.objects.filter(user=self.user, name="Oxford Word Skills").exists())

    def test_is_idempotent(self):
        self.client.post(self.url)
        count_after_first = Deck.objects.filter(user=self.user).count()
        self.client.post(self.url)
        self.assertEqual(Deck.objects.filter(user=self.user).count(), count_after_first)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(self.url).status_code, 401)


class DeckShareViewTests(APITestCase):
    """POST/DELETE /api/decks/<pk>/shares/ — mirrors apps.books' BookSharesView."""

    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.friend = User.objects.create_user(email="friend@example.com")
        self.deck = Deck.objects.create(
            user=self.owner, name="Idioms", config=_config(self.owner), language="de"
        )
        self.client.force_authenticate(self.owner)
        self.url = reverse("deck-shares", args=[self.deck.id])

    def test_owner_can_share_by_email(self):
        res = self.client.post(self.url, {"email": "friend@example.com"})
        self.assertEqual(res.status_code, 201)
        self.assertTrue(DeckShare.objects.filter(deck=self.deck, user=self.friend).exists())
        self.assertEqual(res.data["shared_with"], ["friend@example.com"])

    def test_sharing_is_idempotent(self):
        self.client.post(self.url, {"email": "friend@example.com"})
        self.client.post(self.url, {"email": "friend@example.com"})
        self.assertEqual(DeckShare.objects.filter(deck=self.deck).count(), 1)

    def test_cannot_share_with_self(self):
        res = self.client.post(self.url, {"email": "owner@example.com"})
        self.assertEqual(res.status_code, 400)

    def test_cannot_share_with_unknown_email(self):
        res = self.client.post(self.url, {"email": "nobody@example.com"})
        self.assertEqual(res.status_code, 404)

    def test_non_owner_cannot_share(self):
        self.client.force_authenticate(self.friend)
        res = self.client.post(self.url, {"email": "friend@example.com"})
        self.assertEqual(res.status_code, 404)

    def test_owner_can_unshare(self):
        DeckShare.objects.create(deck=self.deck, user=self.friend)
        res = self.client.delete(self.url, {"email": "friend@example.com"})
        self.assertEqual(res.status_code, 200)
        self.assertFalse(DeckShare.objects.filter(deck=self.deck, user=self.friend).exists())


class DecksSharedViewTests(APITestCase):
    """GET /api/decks/shared/ — decks shared with me, not decks I own."""

    def setUp(self):
        self.owner = User.objects.create_user(email="owner2@example.com")
        self.friend = User.objects.create_user(email="friend2@example.com")
        self.deck = Deck.objects.create(
            user=self.owner, name="Idioms", config=_config(self.owner), language="de"
        )
        DeckShare.objects.create(deck=self.deck, user=self.friend)
        self.url = reverse("deck-shared")

    def test_lists_decks_shared_with_me(self):
        self.client.force_authenticate(self.friend)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual([d["id"] for d in res.data], [self.deck.id])

    def test_does_not_list_own_decks(self):
        self.client.force_authenticate(self.owner)
        res = self.client.get(self.url)
        self.assertEqual(res.data, [])


class DeckImportViewTests(APITestCase):
    """POST /api/decks/<pk>/import/ — copies a shared deck's subtree into the
    requesting user's own account, under a "Shared by {owner email}" wrapper,
    with fresh SRS state (see apps.decks.sharing.copy_deck_tree)."""

    def setUp(self):
        self.owner = User.objects.create_user(email="owner3@example.com")
        self.friend = User.objects.create_user(email="friend3@example.com")
        cfg = _config(self.owner)
        self.root = Deck.objects.create(user=self.owner, name="Idioms", config=cfg, language="de")
        self.child = Deck.objects.create(
            user=self.owner, parent=self.root, name="Animals", config=cfg, language="de"
        )
        Card.objects.create(deck=self.child, card_type="vocab", front="Hund", back="dog", language="de")
        DeckShare.objects.create(deck=self.root, user=self.friend)
        self.client.force_authenticate(self.friend)
        self.url = reverse("deck-import", args=[self.root.id])

    def test_import_copies_tree_under_wrapper_with_fresh_cards(self):
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 201)

        imported_root = Deck.objects.get(id=res.data["deck"])
        self.assertEqual(imported_root.name, "Idioms")
        self.assertEqual(imported_root.user, self.friend)
        self.assertEqual(imported_root.parent.name, "Shared by owner3@example.com")

        imported_child = Deck.objects.get(user=self.friend, parent=imported_root, name="Animals")
        cards = Card.objects.filter(deck=imported_child, direction="forward")
        self.assertEqual(cards.count(), 1)
        card = cards.first()
        self.assertEqual(card.front, "Hund")
        self.assertEqual(card.state, "new")
        # Reverse companion is regenerated fresh, never copied cross-user.
        self.assertTrue(
            Card.objects.filter(deck=imported_child, direction="reverse", reverse_of=card).exists()
        )

    def test_reimport_does_not_duplicate_cards(self):
        self.client.post(self.url)
        self.client.post(self.url)
        imported_child = Deck.objects.get(user=self.friend, name="Animals")
        self.assertEqual(Card.objects.filter(deck=imported_child, direction="forward").count(), 1)

    def test_user_without_share_cannot_import(self):
        stranger = User.objects.create_user(email="stranger@example.com")
        self.client.force_authenticate(stranger)
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 404)


class DeckListPerformanceTests(APITestCase):
    """The deck list is loaded by both the deck page and the card list. It used
    to cost ~10 queries per deck; on a seeded account that was hundreds."""

    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        from apps.cards.models import CardState, ReviewLog

        self.user = User.objects.create_user(email="perf@example.com")
        cfg = _config(self.user)
        cfg.new_per_day = 3
        cfg.save()
        self.client.force_authenticate(self.user)

        root = Deck.objects.create(user=self.user, name="Root", config=cfg)
        mid = Deck.objects.create(user=self.user, name="Mid", parent=root, config=cfg)
        leaf = Deck.objects.create(user=self.user, name="Leaf", parent=mid, config=cfg)
        other = Deck.objects.create(user=self.user, name="Other", config=cfg)
        self.decks = [root, mid, leaf, other]

        now = timezone.now()
        past = now - timedelta(hours=1)
        future = now + timedelta(days=3)
        for i, (deck, state, due) in enumerate(
            [
                (root, CardState.NEW, now),
                (mid, CardState.NEW, now),
                (leaf, CardState.NEW, now),
                (leaf, CardState.NEW, now),
                (leaf, CardState.LEARNING, past),
                (leaf, CardState.REVIEW, past),
                (leaf, CardState.REVIEW, future),
                (mid, CardState.SUSPENDED, past),
                (other, CardState.RELEARNING, past),
            ]
        ):
            Card.objects.create(deck=deck, front=f"f{i}", back="b", state=state, due=due)
        reviewed = Card.objects.create(deck=leaf, front="done", back="b", state=CardState.REVIEW, due=future)
        ReviewLog.objects.create(
            card=reviewed, user=self.user, rating=3,
            state_before=CardState.NEW, state_after=CardState.LEARNING, prev_snapshot={},
        )

    def test_bulk_counts_match_per_deck_counts(self):
        from django.utils import timezone

        from apps.cards.queue import bulk_deck_counts, deck_counts

        now = timezone.now()
        decks = list(Deck.objects.filter(user=self.user).select_related("config"))
        bulk = bulk_deck_counts(decks, now)
        for d in decks:
            expected = dict(deck_counts(d, now))
            expected["card_count"] = Card.objects.filter(
                deck_id__in=d.descendant_ids(), direction="forward"
            ).count()
            self.assertEqual(bulk[d.id], expected, d.name)

    def test_unseen_counts_every_unstarted_word_once(self):
        """`unseen` ignores today's limits and counts a word once, however many
        of its cards (forward + reverse) are still new."""
        from django.utils import timezone

        from apps.cards.models import CardState
        from apps.cards.queue import bulk_deck_counts

        cfg = self.decks[0].config
        deck = Deck.objects.create(user=self.user, name="Fresh", config=cfg)
        child = Deck.objects.create(user=self.user, name="Sub", parent=deck, config=cfg)
        now = timezone.now()
        for i in range(3):
            fwd = Card.objects.create(deck=child, front=f"w{i}", back="b")
            Card.objects.create(deck=child, front="b", back=f"w{i}", direction="reverse", reverse_of=fwd)
        Card.objects.create(deck=child, front="seen", back="b", state=CardState.REVIEW, due=now)

        decks = list(Deck.objects.filter(user=self.user).select_related("config"))
        bulk = bulk_deck_counts(decks, now)
        self.assertEqual(bulk[child.id]["unseen"], 3)
        self.assertEqual(bulk[deck.id]["unseen"], 3)  # rolls up to the parent

    def test_list_is_constant_in_queries(self):
        res = self.client.get(reverse("deck-list"))
        self.assertEqual(res.status_code, 200)
        names = {d["full_name"] for d in res.data}
        self.assertIn("Root::Mid::Leaf", names)

        cfg = _config(self.user)
        for i in range(15):
            Deck.objects.create(user=self.user, name=f"Extra {i}", parent=self.decks[2], config=cfg)
        # decks + shares prefetch + card counts + review-log counts + language limits
        with self.assertNumQueries(5):
            res = self.client.get(reverse("deck-list"))
        self.assertEqual(len(res.data), 19)


class DeckProfileViewTests(APITestCase):
    """GET /api/decks/<id>/profile/ — the import page's target-deck summary."""

    def setUp(self):
        self.user = User.objects.create_user(email="profile@example.com")
        self.client.force_authenticate(self.user)
        self.deck = Deck.objects.create(user=self.user, name="Wörter", config=_config(self.user), language="de")

    def test_infers_persian_backs_and_returns_samples(self):
        for front, back in [("Tisch", "میز"), ("Stuhl", "صندلی"), ("Haus", "خانه")]:
            Card.objects.create(deck=self.deck, front=front, back=back, language="de")
        res = self.client.get(reverse("deck-profile", args=[self.deck.id]))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["language"], "de")
        self.assertEqual(res.data["back_language"], "Persian")
        self.assertEqual(res.data["card_count"], 3)
        self.assertEqual(len(res.data["samples"]), 3)

    def test_empty_deck_has_no_guess(self):
        res = self.client.get(reverse("deck-profile", args=[self.deck.id]))
        self.assertEqual(res.data["back_language"], "")
        self.assertEqual(res.data["samples"], [])

    def test_other_users_deck_is_404(self):
        other = User.objects.create_user(email="other-profile@example.com")
        deck = Deck.objects.create(user=other, name="X", config=_config(other))
        res = self.client.get(reverse("deck-profile", args=[deck.id]))
        self.assertEqual(res.status_code, 404)


class GuessBackLanguageTests(APITestCase):
    def test_scripts(self):
        from .views import guess_back_language

        self.assertEqual(guess_back_language(["to begin", "table"]), "English")
        self.assertEqual(guess_back_language(["كتاب", "قلم"]), "Arabic")
        self.assertEqual(guess_back_language(["Tisch", "Stühle"], "en"), "German")
        self.assertEqual(guess_back_language(["стол"]), "Russian")
        self.assertEqual(guess_back_language(["", "123"]), "")


class DeckProfileFrontLanguageTests(APITestCase):
    def test_other_deck_takes_front_language_from_its_cards(self):
        user = User.objects.create_user(email="front-lang@example.com")
        self.client.force_authenticate(user)
        deck = Deck.objects.create(user=user, name="Eng", config=_config(user), language="")
        for w in ("table", "chair", "house"):
            Card.objects.create(deck=deck, front=w, back="x", language="en")
        Card.objects.create(deck=deck, front="Tisch", back="x", language="de")
        res = self.client.get(reverse("deck-profile", args=[deck.id]))
        self.assertEqual(res.data["front_language"], "en")
        self.assertEqual(res.data["language"], "")


class DeckLimitsViewTests(APITestCase):
    """PUT /api/decks/<id>/limits/ — the Settings page's per-deck limits."""

    def setUp(self):
        self.user = User.objects.create_user(email="limits@example.com")
        self.client.force_authenticate(self.user)
        self.cfg = _config(self.user)
        self.a = Deck.objects.create(user=self.user, name="A", config=self.cfg)
        self.b = Deck.objects.create(user=self.user, name="B", config=self.cfg)

    def _put(self, deck, **data):
        return self.client.put(reverse("deck-limits", args=[deck.id]), data, format="json")

    def test_updates_only_this_deck_even_when_the_config_is_shared(self):
        res = self._put(self.a, reviews_per_day=50, new_min_per_day=5, new_per_day=15)
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(
            res.data["limits"], {"reviews_per_day": 50, "new_min_per_day": 5, "new_per_day": 15}
        )
        self.a.refresh_from_db()
        self.b.refresh_from_db()
        self.assertNotEqual(self.a.config_id, self.cfg.id)
        self.assertEqual(self.b.config_id, self.cfg.id)
        self.cfg.refresh_from_db()
        self.assertEqual((self.cfg.reviews_per_day, self.cfg.new_per_day, self.cfg.new_min_per_day), (200, 20, 0))
        # The "Default" config is still the only one by that name.
        self.assertEqual(DeckConfig.objects.filter(user=self.user, name="Default").count(), 1)

    def test_a_deck_with_its_own_config_keeps_it(self):
        self._put(self.a, reviews_per_day=50)
        self.a.refresh_from_db()
        own = self.a.config_id
        self._put(self.a, reviews_per_day=100)
        self.a.refresh_from_db()
        self.assertEqual(self.a.config_id, own)
        self.assertEqual(self.a.config.reviews_per_day, 100)

    def test_partial_update_keeps_the_other_limits(self):
        res = self._put(self.a, new_min_per_day=3)
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(
            res.data["limits"], {"reviews_per_day": 200, "new_min_per_day": 3, "new_per_day": 20}
        )

    def test_rejects_review_limit_outside_the_choices(self):
        res = self._put(self.a, reviews_per_day=120)
        self.assertEqual(res.status_code, 400)
        self.assertIn("reviews_per_day", res.data)

    def test_rejects_min_above_max(self):
        res = self._put(self.a, new_min_per_day=30, new_per_day=10)
        self.assertEqual(res.status_code, 400)
        self.assertIn("new_min_per_day", res.data)

    def test_rejects_min_above_the_review_limit(self):
        res = self._put(self.a, reviews_per_day=25, new_min_per_day=30, new_per_day=40)
        self.assertEqual(res.status_code, 400)

    def test_other_users_deck_is_404(self):
        other = User.objects.create_user(email="other@example.com")
        deck = Deck.objects.create(user=other, name="X", config=_config(other))
        self.assertEqual(self._put(deck, reviews_per_day=50).status_code, 404)

    def test_deck_list_exposes_limits(self):
        res = self.client.get(reverse("deck-list"))
        self.assertEqual(res.data[0]["limits"]["reviews_per_day"], 200)


class LanguageLimitViewTests(APITestCase):
    """/api/language-limits/ — the Settings page's per-language limits."""

    def setUp(self):
        self.user = User.objects.create_user(email="lang@example.com")
        self.client.force_authenticate(self.user)
        cfg = _config(self.user)
        de = Deck.objects.create(user=self.user, name="DE", config=cfg, language="de")
        other = Deck.objects.create(user=self.user, name="Mixed", config=cfg)
        Card.objects.create(deck=de, front="Haus", back="house")
        Card.objects.create(deck=de, front="Tisch", back="table")
        Card.objects.create(deck=other, front="cat", back="گربه", language="en")
        Card.objects.create(deck=other, front="?", back="?")  # no language at all

    def test_lists_front_languages_with_no_limit_by_default(self):
        res = self.client.get(reverse("language-limit-list"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.data,
            [
                {"language": "de", "card_count": 2, "limits": None},
                {"language": "en", "card_count": 1, "limits": None},
            ],
        )

    def test_put_then_delete(self):
        url = reverse("language-limit-detail", args=["de"])
        res = self.client.put(url, {"reviews_per_day": 50, "new_min_per_day": 5, "new_per_day": 10}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.data["limits"], {"reviews_per_day": 50, "new_min_per_day": 5, "new_per_day": 10})
        listed = self.client.get(reverse("language-limit-list")).data
        self.assertEqual(listed[0]["limits"]["reviews_per_day"], 50)

        self.assertEqual(self.client.delete(url).status_code, 204)
        listed = self.client.get(reverse("language-limit-list")).data
        self.assertIsNone(listed[0]["limits"])

    def test_validates_like_deck_limits(self):
        url = reverse("language-limit-detail", args=["de"])
        self.assertEqual(self.client.put(url, {"reviews_per_day": 120}, format="json").status_code, 400)
        res = self.client.put(url, {"new_min_per_day": 30, "new_per_day": 10}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("new_min_per_day", res.data)

    def test_rejects_a_bad_language_code(self):
        url = reverse("language-limit-detail", args=["german!"])
        self.assertEqual(self.client.put(url, {"reviews_per_day": 50}, format="json").status_code, 400)

    def test_limits_are_per_user(self):
        other = User.objects.create_user(email="other-lang@example.com")
        self.client.put(reverse("language-limit-detail", args=["de"]), {"reviews_per_day": 50}, format="json")
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(reverse("language-limit-list")).data, [])


class RebackfillLastStudiedTests(APITestCase):
    """Migration 0006: review history is turned into a guess at which deck each
    session was opened on — the lowest common ancestor of the decks reviewed on
    a tree's most recent study day."""

    def setUp(self):
        from django.utils import timezone

        self.user = User.objects.create_user(email="rebackfill@example.com")
        self.cfg = DeckConfig.objects.create(user=self.user, name="Default")
        self.now = timezone.now()
        self.book = self._deck("Book")
        self.l1 = self._deck("L1", self.book)
        self.l2 = self._deck("L2", self.book)
        self.l3 = self._deck("L3", self.book)
        self.words = self._deck("Words")

    def _deck(self, name, parent=None):
        return Deck.objects.create(user=self.user, name=name, parent=parent, config=self.cfg)

    def _ago(self, **kwargs):
        from datetime import timedelta

        return self.now - timedelta(**kwargs)

    def _review(self, deck, when):
        card = Card.objects.create(deck=deck, front=f"f{Card.objects.count()}", back="b", card_type="vocab")
        from apps.cards.models import ReviewLog

        log = ReviewLog.objects.create(
            card=card, user=self.user, rating=3, state_before="new", state_after="learning",
            prev_snapshot={},
        )
        ReviewLog.objects.filter(id=log.id).update(reviewed_at=when)
        # What 0005 did: stamp the deck that directly holds the card.
        Deck.objects.filter(id=deck.id).update(last_studied_at=when)

    def _run(self):
        from importlib import import_module
        from types import SimpleNamespace

        from django.apps import apps
        from django.db import connection

        migration = import_module("apps.decks.migrations.0006_rebackfill_last_studied_at")
        migration.rebackfill_last_studied(apps, SimpleNamespace(connection=connection))

    def _stamped(self):
        return set(
            Deck.objects.filter(user=self.user, last_studied_at__isnull=False).values_list("name", flat=True)
        )

    def test_reviews_across_lessons_point_at_the_parent(self):
        day = self._ago(days=2).replace(hour=10, minute=0)
        self._review(self.l1, day)
        self._review(self.l2, day.replace(minute=5))
        self._review(self.l3, day.replace(minute=5) - (self.now - self._ago(days=3)))  # an earlier day
        self._review(self.words, day.replace(minute=30))
        self._run()
        self.assertEqual(self._stamped(), {"Book", "Words"})
        self.book.refresh_from_db()
        self.assertEqual(self.book.last_studied_at, day.replace(minute=5))

    def test_a_single_lesson_stays_on_that_lesson(self):
        self._review(self.l1, self._ago(days=5))
        self._review(self.l2, self._ago(days=2))
        self._run()
        self.assertEqual(self._stamped(), {"L2"})

    def test_real_stamps_since_0005_are_kept(self):
        self._review(self.l1, self._ago(days=2))
        later = self._ago(minutes=-5)  # after 0005 was applied: a real session
        Deck.objects.filter(id=self.words.id).update(last_studied_at=later)
        self._run()
        self.assertEqual(self._stamped(), {"L1", "Words"})
        self.words.refresh_from_db()
        self.assertEqual(self.words.last_studied_at, later)


class DeckBookmarkTests(APITestCase):
    """Home lists bookmarked decks. The system bookmarks what the user studies;
    the user's own pin / removal always wins (apps.decks.bookmarks)."""

    def setUp(self):
        from django.utils import timezone

        self.user = User.objects.create_user(email="bookmarks@example.com")
        self.client.force_authenticate(self.user)
        self.cfg = DeckConfig.objects.create(user=self.user, name="Default")
        self.now = timezone.now()
        self.book = self._deck("Book")
        self.l1 = self._deck("L1", self.book)
        self.l2 = self._deck("L2", self.book)
        self.words = self._deck("Words")

    def _deck(self, name, parent=None):
        deck = Deck.objects.create(user=self.user, name=name, parent=parent, config=self.cfg)
        Card.objects.create(deck=deck, front=f"{name} card", back="b", card_type="vocab")
        return deck

    def _study(self, deck):
        res = self.client.get(reverse("deck-study", args=[deck.id]))
        self.assertTrue(res.data)

    def _set(self, deck, bookmarked):
        res = self.client.patch(
            reverse("deck-detail", args=[deck.id]), {"bookmarked": bookmarked}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        return res.data

    def _bookmarked(self):
        return {d["name"] for d in self.client.get(reverse("deck-list")).data if d["bookmarked"]}

    def test_studying_bookmarks_the_deck(self):
        self.assertEqual(self._bookmarked(), set())
        self._study(self.words)
        self.assertEqual(self._bookmarked(), {"Words"})

    def test_newest_wins_on_the_same_branch(self):
        self._study(self.l1)
        self._study(self.words)
        self.assertEqual(self._bookmarked(), {"L1", "Words"})
        # Studying the parent covers the lesson, so the lesson drops off...
        self._study(self.book)
        self.assertEqual(self._bookmarked(), {"Book", "Words"})
        # ...and going back to a single lesson swaps them again.
        self._study(self.l2)
        self.assertEqual(self._bookmarked(), {"L2", "Words"})

    def test_removed_bookmark_does_not_come_back(self):
        self._study(self.words)
        self.assertFalse(self._set(self.words, False)["bookmarked"])
        self._study(self.words)
        self.assertEqual(self._bookmarked(), set())

    def test_user_can_bookmark_a_deck_they_never_studied(self):
        self.assertTrue(self._set(self.l2, True)["bookmarked"])
        self.assertEqual(self._bookmarked(), {"L2"})

    def test_pinned_deck_is_not_displaced_by_studying_its_branch(self):
        self._study(self.l1)
        self._set(self.book, True)
        # Pinning the parent covers the automatically bookmarked lesson.
        self.assertEqual(self._bookmarked(), {"Book"})
        self._study(self.l2)
        self.assertEqual(self._bookmarked(), {"Book"})

    def test_pinning_a_lesson_keeps_the_parent_the_user_studies(self):
        self._study(self.book)
        self._set(self.l1, True)
        self.assertEqual(self._bookmarked(), {"Book", "L1"})
        # And the other way round: a pinned lesson doesn't stop the parent
        # from being bookmarked once it's studied.
        self._set(self.book, False)
        Deck.objects.filter(id=self.book.id).update(bookmark="")
        self._study(self.book)
        self.assertEqual(self._bookmarked(), {"Book", "L1"})

    def test_only_the_most_recent_automatic_bookmarks_are_kept(self):
        from .bookmarks import AUTO_LIMIT

        self._set(self.words, True)
        extras = [self._deck(f"Extra {i}") for i in range(AUTO_LIMIT + 1)]
        for deck in extras:
            self._study(deck)
        # The oldest automatic bookmark fell off; the pinned deck is untouched.
        self.assertEqual(self._bookmarked(), {"Words"} | {d.name for d in extras[1:]})

    def test_another_users_deck_cannot_be_bookmarked(self):
        other = User.objects.create_user(email="someone-else@example.com")
        theirs = Deck.objects.create(
            user=other, name="Theirs", config=DeckConfig.objects.create(user=other, name="Default")
        )
        res = self.client.patch(
            reverse("deck-detail", args=[theirs.id]), {"bookmarked": True}, format="json"
        )
        self.assertEqual(res.status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual(theirs.bookmark, "")
