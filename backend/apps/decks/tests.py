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

    def test_list_is_constant_in_queries(self):
        res = self.client.get(reverse("deck-list"))
        self.assertEqual(res.status_code, 200)
        names = {d["full_name"] for d in res.data}
        self.assertIn("Root::Mid::Leaf", names)

        cfg = _config(self.user)
        for i in range(15):
            Deck.objects.create(user=self.user, name=f"Extra {i}", parent=self.decks[2], config=cfg)
        # decks + shares prefetch + card counts + review-log counts
        with self.assertNumQueries(4):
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
