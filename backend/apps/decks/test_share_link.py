"""Sharing a deck by link: the token, joining, what a viewer may and may not
do, and how the owner's changes reach them (apps.decks.mirrors)."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.cards.models import (
    Card,
    CardImage,
    CustomReviewLog,
    ReviewLog,
    add_reverse_cards,
)

from . import mirrors
from .models import Deck, DeckConfig, DeckShareLink, LanguageLimit

User = get_user_model()


def _user(email):
    user = User.objects.create_user(email=email)
    client = APIClient()
    client.force_authenticate(user)
    return user, client


class ShareLinkCase(APITestCase):
    def setUp(self):
        self.owner, self.as_owner = _user("owner@example.com")
        self.viewer, self.as_viewer = _user("viewer@example.com")
        cfg = DeckConfig.objects.create(user=self.owner, name="Default")
        self.deck = Deck.objects.create(user=self.owner, name="German", config=cfg, language="de")
        self.sub = Deck.objects.create(
            user=self.owner, name="Lektion 1", parent=self.deck, config=cfg, language="de"
        )
        self.tisch = self._card(self.deck, "Tisch", "table")
        self.lampe = self._card(self.sub, "Lampe", "lamp")
        # Every read brings the copy up to date, without waiting in tests.
        for name in ("OPEN_MAX_AGE", "LIST_MAX_AGE"):
            p = patch.object(mirrors, name, timedelta(0))
            p.start()
            self.addCleanup(p.stop)

    def _card(self, deck, front, back, **kw):
        card = Card.objects.create(deck=deck, front=front, back=back, language="de", **kw)
        add_reverse_cards([card])
        return card

    def _link(self):
        res = self.as_owner.post(f"/api/decks/{self.deck.id}/link/")
        self.assertEqual(res.status_code, 200, res.data)
        return res.data["token"]

    def _join(self, client=None):
        res = (client or self.as_viewer).post(f"/api/shared-decks/{self._link()}/join/")
        self.assertIn(res.status_code, (200, 201), res.data)
        return Deck.objects.get(id=res.data["deck"])

    def _open(self, deck, client=None):
        """Open the deck as its page does; returns {front: card row}."""
        res = (client or self.as_viewer).get("/api/cards/", {"deck": deck.id, "page_size": 100})
        self.assertEqual(res.status_code, 200)
        return {c["front"]: c for c in res.data["results"]}

    def _copy(self, card, user=None):
        return Card.objects.get(source=card, deck__user=user or self.viewer)


class LinkTests(ShareLinkCase):
    def test_link_is_unguessable_and_stable(self):
        self.assertEqual(
            self.as_owner.get(f"/api/decks/{self.deck.id}/link/").data,
            {"token": None, "turned_off": False, "people": []},
        )
        token = self._link()
        self.assertGreaterEqual(len(token), 22)
        self.assertNotEqual(token, str(self.deck.id))
        self.assertEqual(self._link(), token)

    def test_only_the_owner_reaches_the_link(self):
        token = self._link()
        url = f"/api/decks/{self.deck.id}/link/"
        for method in ("get", "post", "delete"):
            self.assertEqual(getattr(self.as_viewer, method)(url).status_code, 404)
            self.assertEqual(getattr(APIClient(), method)(url).status_code, 401)
        self.assertEqual(self._link(), token)

    def test_visitor_preview_says_nothing_about_the_owner(self):
        res = APIClient().get(f"/api/shared-decks/{self._link()}/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.data, {"name": "German", "language": "de", "card_count": 2, "subdeck_count": 1}
        )

    def test_joining_needs_an_account(self):
        res = APIClient().post(f"/api/shared-decks/{self._link()}/join/")
        self.assertEqual(res.status_code, 401)

    def test_invalid_token_and_deck_id_do_not_work(self):
        self._link()
        for token in ("nope", str(self.deck.id)):
            self.assertEqual(APIClient().get(f"/api/shared-decks/{token}/").status_code, 404)
            res = self.as_viewer.post(f"/api/shared-decks/{token}/join/")
            self.assertEqual(res.status_code, 404)
        self.assertFalse(Deck.objects.filter(user=self.viewer).exists())

    def test_turned_off_link_stops_new_people_but_not_those_who_joined(self):
        token, copy = self._link(), self._join()
        late, as_late = _user("late@example.com")
        res = self.as_owner.delete(f"/api/decks/{self.deck.id}/link/")
        self.assertEqual((res.data["token"], res.data["turned_off"], len(res.data["people"])), (None, True, 1))
        self.assertEqual(APIClient().get(f"/api/shared-decks/{token}/").status_code, 410)
        self.assertEqual(as_late.post(f"/api/shared-decks/{token}/join/").status_code, 410)
        self.assertFalse(Deck.objects.filter(user=late).exists())
        # Still there, and still following the owner.
        self._card(self.deck, "Stuhl", "chair")
        self.assertIn("Stuhl", self._open(copy))
        # On again: a new link; the old one stays dead.
        fresh = self._link()
        self.assertNotEqual(fresh, token)
        self.assertEqual(as_late.post(f"/api/shared-decks/{token}/join/").status_code, 404)
        self.assertEqual(as_late.post(f"/api/shared-decks/{fresh}/join/").status_code, 201)


class JoinTests(ShareLinkCase):
    def test_joining_copies_the_tree_view_only_with_a_fresh_schedule(self):
        Card.objects.filter(id=self.tisch.id).update(state="review", interval_days=30, reps=9)
        copy = self._join()
        self.assertEqual((copy.user, copy.name, copy.parent, copy.view_only),
                         (self.viewer, "German", None, True))
        child = copy.children.get()
        self.assertEqual((child.name, child.view_only, child.config.user),
                         ("Lektion 1", True, self.viewer))
        cards = Card.objects.filter(deck__user=self.viewer)
        self.assertEqual(cards.count(), 4)  # two notes, both directions
        self.assertEqual(set(cards.values_list("state", "interval_days", "reps")), {("new", 0, 0)})
        reverse = cards.get(front="Tisch", direction="reverse")
        self.assertEqual(reverse.reverse_of, self._copy(self.tisch))

    def test_joining_twice_gives_one_deck(self):
        token = self._link()
        first = self.as_viewer.post(f"/api/shared-decks/{token}/join/")
        again = self.as_viewer.post(f"/api/shared-decks/{token}/join/")
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.data["deck"], again.data["deck"])
        self.assertEqual((first.data["created"], again.data["created"]), (True, False))
        self.assertEqual(Deck.objects.filter(user=self.viewer, parent=None).count(), 1)
        self.assertEqual(Card.objects.filter(deck__user=self.viewer).count(), 4)

    def test_the_database_refuses_a_second_copy(self):
        copy = self._join()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Deck.objects.create(user=self.viewer, name="x", config=copy.config,
                                source=self.deck, view_only=True)

    def test_owner_gets_their_own_deck(self):
        res = self.as_owner.post(f"/api/shared-decks/{self._link()}/join/")
        self.assertEqual(res.data, {"deck": self.deck.id, "is_owner": True, "created": False})
        self.assertEqual(Deck.objects.filter(user=self.owner).count(), 2)

    def test_link_to_a_subdeck_already_inside_a_joined_deck(self):
        copy = self._join()
        token = self.as_owner.post(f"/api/decks/{self.sub.id}/link/").data["token"]
        res = self.as_viewer.post(f"/api/shared-decks/{token}/join/")
        self.assertEqual(res.data["deck"], copy.children.get().id)

    def test_deck_list_marks_it_and_hides_the_owner(self):
        copy = self._join()
        res = self.as_viewer.get("/api/decks/")
        row = next(d for d in res.data if d["id"] == copy.id)
        self.assertTrue(row["view_only"])
        self.assertFalse(row["is_owner"])
        self.assertFalse(row["orphaned"])
        self.assertEqual((row["owner_email"], row["shared_with"]), ("", []))
        for url in ("/api/decks/", f"/api/cards/?deck={copy.id}", f"/api/decks/{copy.id}/"):
            self.assertNotIn(b"owner@example.com", self.as_viewer.get(url).content)
        mine = next(d for d in self.as_owner.get("/api/decks/").data if d["id"] == self.deck.id)
        self.assertEqual((mine["view_only"], mine["is_owner"]), (False, True))

    def test_owner_alone_sees_who_joined(self):
        self.viewer.display_name = "Vi"
        self.viewer.save()
        copy = self._join()
        _, as_other = _user("other@example.com")
        self._join(as_other)
        both = [{"name": "", "email": "other@example.com"}, {"name": "Vi", "email": "viewer@example.com"}]
        # The sub-deck came along, so they have that too.
        for deck in (self.deck, self.sub):
            self.assertEqual(self.as_owner.get(f"/api/decks/{deck.id}/link/").data["people"], both)
        for client, deck in ((as_other, self.deck), (self.as_viewer, self.deck), (self.as_viewer, copy)):
            res = client.get(f"/api/decks/{deck.id}/link/")
            self.assertIn(res.status_code, (403, 404))
            self.assertNotIn(b"@example.com", res.content)
        self.assertNotIn(b"other@example.com", self.as_viewer.get("/api/decks/").content)

    def test_leaving_affects_nobody_else(self):
        copy = self._join()
        _, as_other = _user("other@example.com")
        other_copy = self._join(as_other)
        self.assertEqual(self.as_viewer.delete(f"/api/decks/{copy.id}/").status_code, 204)
        self.assertFalse(Deck.objects.filter(user=self.viewer).exists())
        self.assertEqual(Card.objects.filter(deck__user=self.owner).count(), 4)
        self.assertEqual(len(self._open(other_copy, as_other)), 2)
        self.assertEqual(self.as_owner.get(f"/api/decks/{self.deck.id}/link/").data["people"], [{"name": "", "email": "other@example.com"}])
        # and they can come back
        self.assertNotEqual(self._join().id, copy.id)


class ViewerStudyTests(ShareLinkCase):
    def setUp(self):
        super().setUp()
        self.copy = self._join()

    def test_progress_is_separate_both_ways(self):
        res = self.as_viewer.get(f"/api/decks/{self.copy.id}/study/")
        self.assertEqual(len(res.data), 4)
        self.assertTrue(all(c["view_only"] for c in res.data))
        mine = self._copy(self.tisch)
        before = Card.objects.filter(deck__user=self.owner).values()
        before = list(before)
        res = self.as_viewer.post(f"/api/cards/{mine.id}/answer/", {"rating": 4})
        self.assertEqual(res.status_code, 200)
        mine.refresh_from_db()
        self.assertEqual(mine.state, "review")
        self.assertEqual(list(Card.objects.filter(deck__user=self.owner).values()), before)
        # The owner's answer doesn't reach the viewer either.
        self.as_owner.post(f"/api/cards/{self.tisch.id}/answer/", {"rating": 1})
        self._open(self.copy)
        after = Card.objects.get(id=mine.id)
        self.assertEqual((after.state, after.due, after.reps), (mine.state, mine.due, mine.reps))
        # Undo works on their own card.
        self.assertEqual(self.as_viewer.post("/api/cards/undo/").status_code, 200)
        mine.refresh_from_db()
        self.assertEqual(mine.state, "new")

    def test_owners_cards_are_out_of_reach(self):
        self.assertEqual(
            self.as_viewer.post(f"/api/cards/{self.tisch.id}/answer/", {"rating": 3}).status_code, 404
        )

    def test_custom_review_and_limits_and_bookmark(self):
        res = self.as_viewer.post(f"/api/decks/{self.copy.id}/custom-review/", {}, format="json")
        self.assertEqual(res.status_code, 201)
        card = res.data["queue"][0]
        res = self.as_viewer.post(
            f"/api/custom-reviews/{res.data['id']}/answer/", {"card": card, "rating": 3}
        )
        self.assertEqual(res.data["knew"], 1)
        # The viewer's own limits hold on the copy, and stay theirs.
        lang = self.copy.language or "none"
        res = self.as_viewer.put(f"/api/language-limits/{lang}/", {"new_per_day": 1}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(LanguageLimit.objects.exclude(user=self.copy.user).exists())
        self.assertEqual(len(self.as_viewer.get(f"/api/decks/{self.copy.id}/study/").data), 1)
        res = self.as_viewer.patch(f"/api/decks/{self.copy.id}/", {"bookmarked": True}, format="json")
        self.assertTrue(res.data["bookmarked"])


class OwnerChangesTests(ShareLinkCase):
    def setUp(self):
        super().setUp()
        self.copy = self._join()
        self.mine = self._copy(self.tisch)
        self.as_viewer.post(f"/api/cards/{self.mine.id}/answer/", {"rating": 4})
        self.mine.refresh_from_db()

    def test_edit_reaches_the_viewer_and_keeps_their_schedule(self):
        res = self.as_owner.patch(
            f"/api/cards/{self.tisch.id}/", {"back": "desk", "article": "der"}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self._open(self.copy)["Tisch"]["back"], "desk")
        now = Card.objects.get(id=self.mine.id)
        self.assertEqual((now.back, now.article), ("desk", "der"))
        self.assertEqual(now.scheduling_snapshot(), self.mine.scheduling_snapshot())
        self.assertEqual(now.reverses.get().back, "desk")

    def test_bulk_import_reaches_the_viewer(self):
        # bulk_create sends no signals: this is why the copy compares on read.
        res = self.as_owner.post(
            "/api/cards/bulk/",
            {"deck": self.sub.id, "cards": [{"front": "Buch", "back": "book", "card_type": "vocab"}]},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        fronts = {c["front"] for c in self.as_viewer.get(f"/api/decks/{self.copy.id}/study/").data}
        self.assertIn("Buch", fronts)
        self.assertEqual(
            Card.objects.filter(deck__user=self.viewer, front="Buch").count(), 2
        )

    def test_deleted_card_goes_but_the_viewers_history_stays(self):
        log = CustomReviewLog.objects.create(card=self.mine, user=self.viewer, rating=3)
        self.as_owner.delete(f"/api/cards/{self.tisch.id}/")
        self.assertNotIn("Tisch", self._open(self.copy))
        self.assertFalse(Card.objects.filter(id=self.mine.id).exists())
        self.assertEqual(Card.objects.filter(deck__user=self.viewer).count(), 2)
        self.assertIsNone(ReviewLog.objects.get(user=self.viewer).card)
        log.refresh_from_db()
        self.assertIsNone(log.card)
        # Everything that reads the history copes with the missing card.
        self.assertEqual(self.as_viewer.get("/api/stats/activity/").data["total_reviews"], 1)
        self.assertEqual(self.as_viewer.get("/api/stats/activity/").data["streak"], 1)
        self.assertEqual(self.as_viewer.get("/api/stats/overview/").data["range"]["reviews"], 1)
        self.assertEqual(self.as_viewer.post("/api/cards/undo/").status_code, 404)
        self.assertEqual(self.as_viewer.post("/api/cards/custom-undo/").status_code, 404)
        self.assertEqual(self.as_viewer.get("/api/decks/").status_code, 200)

    def test_moves_renames_and_new_subdecks(self):
        self.as_owner.patch(f"/api/decks/{self.deck.id}/", {"name": "Deutsch"}, format="json")
        res = self.as_owner.post(
            "/api/decks/", {"name": "Lektion 2", "parent": self.deck.id}, format="json"
        )
        two = Deck.objects.get(id=res.data["id"])
        self.as_owner.patch(f"/api/cards/{self.tisch.id}/", {"deck": two.id}, format="json")
        self._open(self.copy)
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.name, "Deutsch")
        self.assertEqual(set(self.copy.children.values_list("name", flat=True)),
                         {"Lektion 1", "Lektion 2"})
        moved = Card.objects.get(id=self.mine.id)
        self.assertEqual(moved.deck.name, "Lektion 2")
        self.assertEqual(moved.scheduling_snapshot(), self.mine.scheduling_snapshot())

    def test_swapped_names_and_cards_rescued_from_a_deleted_subdeck(self):
        cfg = self.deck.config
        two = Deck.objects.create(user=self.owner, name="Lektion 2", parent=self.deck, config=cfg)
        inner = Deck.objects.create(user=self.owner, name="Inner", parent=self.sub, config=cfg)
        self._open(self.copy)
        # Swap the two names, then move everything out of one and delete it,
        # and give another deck its name.
        Deck.objects.filter(id=self.sub.id).update(name="tmp")
        Deck.objects.filter(id=two.id).update(name="Lektion 1")
        Deck.objects.filter(id=self.sub.id).update(name="Lektion 2")
        self._open(self.copy)
        self.assertEqual(Deck.objects.get(source=two).name, "Lektion 1")
        self.assertEqual(Deck.objects.get(source=self.sub).name, "Lektion 2")
        mine = self._copy(self.lampe)
        self.as_viewer.post(f"/api/cards/{mine.id}/answer/", {"rating": 4})
        Card.objects.filter(front="Lampe", deck=self.sub).update(deck=two)
        Deck.objects.filter(id=inner.id).update(parent=two)
        self.sub.delete()
        Deck.objects.filter(id=two.id).update(name="Lektion 2")
        self._open(self.copy)
        kept = Card.objects.get(id=mine.id)
        self.assertEqual((kept.state, kept.deck.name), ("review", "Lektion 2"))
        self.assertEqual(self.copy.children.count(), 1)
        self.assertEqual(Deck.objects.get(source=inner).parent, kept.deck)

    def test_photos_follow_without_a_second_file(self):
        img = CardImage.objects.create(card=self.tisch, image=SimpleUploadedFile("a.png", b"x"))
        self.assertEqual(self._open(self.copy)["Tisch"]["images"][0]["url"], img.image.url)
        self.assertEqual(self.mine.images.get().image.name, img.image.name)
        # Shown once, however often it is synced, and gone with the owner's.
        self._open(self.copy)
        self.assertEqual(self.mine.images.count(), 1)
        img.delete()
        self.assertEqual(self._open(self.copy)["Tisch"]["images"], [])

    def test_owner_deleting_the_deck_leaves_viewers_a_final_copy(self):
        token = self._link()
        self.as_owner.delete(f"/api/decks/{self.deck.id}/")
        row = next(d for d in self.as_viewer.get("/api/decks/").data if d["id"] == self.copy.id)
        self.assertTrue(row["view_only"])
        self.assertTrue(row["orphaned"])
        self.assertEqual(len(self._open(self.copy)), 2)
        self.assertEqual(Card.objects.get(id=self.mine.id).state, "review")
        self.assertEqual(APIClient().get(f"/api/shared-decks/{token}/").status_code, 404)
        self.assertEqual(self.as_viewer.delete(f"/api/cards/{self.mine.id}/").status_code, 403)
        self.assertEqual(self.as_viewer.delete(f"/api/decks/{self.copy.id}/").status_code, 204)

    def test_a_failed_sync_does_not_stop_studying(self):
        with patch.object(mirrors, "sync", side_effect=RuntimeError), self.assertLogs(mirrors.logger):
            self.assertEqual(
                self.as_viewer.get(f"/api/decks/{self.copy.id}/study/").status_code, 200
            )

    def test_nothing_is_written_when_nothing_changed(self):
        before = list(Card.objects.filter(deck__user=self.viewer).order_by("id").values())
        with patch.object(Card.objects, "bulk_update") as update:
            self._open(self.copy)
        update.assert_not_called()
        self.assertEqual(
            list(Card.objects.filter(deck__user=self.viewer).order_by("id").values()), before
        )


@override_settings(CARD_IMAGE_SEARCH_ENABLED=True, REELS_MAKE_CARDS_ENABLED=True)
class ViewerWriteTests(ShareLinkCase):
    """Every way content can be written, tried by a viewer on their copy."""

    def setUp(self):
        super().setUp()
        self.copy = self._join()
        self.child = self.copy.children.get()
        self.card = self._copy(self.tisch)
        self.photo = CardImage.objects.create(
            card=self.tisch, image=SimpleUploadedFile("a.png", b"x")
        )
        self._open(self.copy)
        self.before = self._content()

    def _content(self):
        return (
            list(Deck.objects.order_by("id").values("id", "name", "parent", "language", "user")),
            list(Card.objects.order_by("id").values("id", "deck", "front", "back", "article")),
            list(CardImage.objects.order_by("id").values("card_id", "image")),
            DeckShareLink.objects.count(),
        )

    def _refused(self, method, url, data=None, format="json"):
        res = getattr(self.as_viewer, method)(url, data, format=format)
        self.assertEqual(res.status_code, 403, f"{method} {url}: {res.status_code} {res.data}")
        self.assertEqual(res.data["detail"].code, "view_only")
        self.assertEqual(self._content(), self.before, url)

    def test_card_endpoints(self):
        # POST /api/cards/ is also what the browser extension and the podcast
        # word sheet call; bulk is what every text import ends in.
        for deck in (self.copy, self.child):
            self._refused("post", "/api/cards/", {"deck": deck.id, "front": "x", "back": "y"})
            self._refused("post", "/api/cards/bulk/",
                          {"deck": deck.id, "cards": [{"front": "x", "back": "y"}]})
        url = f"/api/cards/{self.card.id}/"
        self._refused("patch", url, {"back": "changed"})
        self._refused("delete", url)
        self._refused("post", f"{url}colourize/")
        self._refused("post", f"{url}mnemonic/")
        self._refused("post", f"{url}find-image/")
        self._refused("post", f"{url}images/", {"image": SimpleUploadedFile("b.png", b"x")}, "multipart")
        self._refused("delete", f"{url}images/{self.card.images.get().id}/")

    def test_moving_a_card_in_or_out(self):
        cfg = self.copy.config
        own = Deck.objects.create(user=self.viewer, name="Mine", config=cfg)
        loose = Card.objects.create(deck=own, front="own", back="b")
        self.before = self._content()
        self._refused("patch", f"/api/cards/{loose.id}/", {"deck": self.copy.id})
        self._refused("patch", f"/api/cards/{self.card.id}/", {"deck": own.id})

    def test_deck_endpoints(self):
        url = f"/api/decks/{self.copy.id}/"
        for change in ({"name": "x"}, {"language": "en"}, {"parent": None}, {"color": "red"},
                       {"bookmarked": True, "name": "x"}):
            self._refused("patch", url, change)
        self._refused("post", "/api/decks/", {"name": "x", "parent": self.copy.id})
        self._refused("delete", f"/api/decks/{self.child.id}/")
        self._refused("post", f"{url}colourize/")
        self._refused("post", f"{url}autotype/")
        self._refused("post", f"{url}import/")

    def test_moving_an_own_deck_under_it(self):
        own = Deck.objects.create(user=self.viewer, name="Mine", config=self.copy.config)
        self.before = self._content()
        self._refused("patch", f"/api/decks/{own.id}/", {"parent": self.copy.id})

    def test_resharing(self):
        for deck in (self.copy, self.child):
            url = f"/api/decks/{deck.id}/"
            for method in ("get", "post", "delete"):
                self._refused(method, f"{url}link/")
            self._refused("post", f"{url}shares/", {"email": "owner@example.com"})
            self._refused("delete", f"{url}shares/", {"email": "owner@example.com"})

    def test_imports_into_it(self):
        self._refused("post", "/api/import/anki/",
                      {"file": SimpleUploadedFile("a.apkg", b"x"), "parent_deck": self.copy.id},
                      "multipart")
        from apps.books.models import Book, BookLesson

        book = Book.objects.create(user=self.viewer, title="B")
        lesson = BookLesson.objects.create(book=book, title="L")
        self._refused("post", f"/api/books/{book.id}/lessons/{lesson.id}/import/",
                      {"parent_deck": self.copy.id})

    def test_mnemonic_the_owner_made_is_readable(self):
        self.tisch.mnemonic = "tisch, dish"
        self.tisch.save()
        self._open(self.copy)
        res = self.as_viewer.post(f"/api/cards/{self.card.id}/mnemonic/")
        self.assertEqual((res.status_code, res.data["mnemonic"]), (200, "tisch, dish"))


class DecksFoundByNameTests(ShareLinkCase):
    """Several features file cards into a deck they look up by name. A joined
    deck with that very name must never be the one they find."""

    def _joined(self, name):
        Deck.objects.filter(id=self.deck.id).update(name=name)
        copy = self._join()
        return copy, Card.objects.filter(deck__user=self.viewer, deck__view_only=True).count()

    def _untouched(self, copy, cards, own_deck):
        self.assertNotEqual(own_deck.id, copy.id)
        self.assertFalse(own_deck.view_only)
        self.assertEqual(
            Card.objects.filter(deck__user=self.viewer, deck__view_only=True).count(), cards
        )

    def test_telegram_and_word_to_card(self):
        from apps.imports.services import create_sentence_card, create_vocab_card

        for make, name in ((create_vocab_card, "Vocabulary (de)"), (create_sentence_card, "Sentences (de)")):
            Deck.objects.filter(user=self.viewer).delete()
            copy, cards = self._joined(name)
            self._untouched(copy, cards, make(self.viewer, "Haus", "de", {"back": "house"}).deck)

    def test_writing_problems(self):
        copy, cards = self._joined("Writing problems (de)")
        res = self.as_viewer.post(reverse("writing-card"), {"language": "de", "front": "x"})
        self.assertEqual(res.status_code, 201, res.data)
        self._untouched(copy, cards, Deck.objects.get(id=res.data["deck_id"]))

    def test_reel(self):
        from apps.reels.cards import WRAPPER_NAME, existing_deck_for, materialize
        from apps.reels.models import Reel

        reel = Reel(title="Lektion 1", target_language="de")
        copy, cards = self._joined(WRAPPER_NAME)
        self.assertIsNone(existing_deck_for(reel, self.viewer))
        deck = materialize(reel, self.viewer, [{"front": "x", "back": "y"}])
        self._untouched(copy, cards, deck)
        self.assertFalse(deck.parent.view_only)

    def test_starter_decks_and_library_and_shared_copy(self):
        from apps.books.models import Book, BookLesson
        from apps.books.views import _import_lesson
        from apps.cards.seeding import seed_for_user

        from .sharing import copy_deck_tree

        copy, cards = self._joined("German")
        seed_for_user(self.viewer)
        self._untouched(copy, cards, Deck.objects.get(user=self.viewer, name="German", view_only=False))
        book = Book.objects.create(user=self.owner, title="German")
        lesson = BookLesson.objects.create(book=book, title="Lektion 1")
        book_deck, lesson_deck, _ = _import_lesson(self.viewer, book, lesson)
        self._untouched(copy, cards, book_deck)
        self.assertFalse(lesson_deck.view_only)
        self._untouched(copy, cards, copy_deck_tree(self.sub, self.viewer, "German"))

    def test_anki_package(self):
        copy, cards = self._joined("German")
        parsed = {"crt": 0, "truncated": False, "notes": [
            {"deck": "German::Lektion 1", "kind": "vocab", "front": "Hund", "back": "dog",
             "tags": [], "cards": [], "two_sided": False}]}
        with patch("apps.imports.views.anki.parse_apkg", return_value=parsed):
            res = self.as_viewer.post(
                "/api/import/anki/", {"file": SimpleUploadedFile("a.apkg", b"x")}, format="multipart"
            )
        self.assertEqual(res.status_code, 201, res.data)
        self._untouched(copy, cards, Card.objects.get(front="Hund").deck)


class FreshnessTests(ShareLinkCase):
    def test_a_copy_synced_a_moment_ago_is_not_compared_again(self):
        copy = self._join()
        with (
            patch.object(mirrors, "OPEN_MAX_AGE", timedelta(seconds=5)),
            patch.object(mirrors, "_sync_cards") as work,
        ):
            self._open(copy)
            work.assert_not_called()
            Deck.objects.filter(id=copy.id).update(synced_at=timezone.now() - timedelta(minutes=1))
            self._open(copy)
            work.assert_called_once()
