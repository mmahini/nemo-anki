"""Folders: a private one must leave no trace for anyone but its owner."""

import json
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from . import feeds
from .models import (
    APPROVED,
    OPEN,
    PRIVATE,
    REQUEST,
    Episode,
    EpisodeProgress,
    PodcastAccessRequest,
    PodcastReport,
    PodcastSeries,
    PodcastSource,
)
from .views import media_token

FEED = "https://feeds.example.com/a1.rss"
NAME = "Geheimer Ordner"


def rss(items, title="Kurs A1 | Videos"):
    body = "".join(
        f"""<item><title>{t}</title><guid>{g}</guid><pubDate>{d}</pubDate>
        <link>https://example.com/{g}</link><itunes:duration>1:30</itunes:duration>
        <description><![CDATA[{t} – <p>Worum geht es?</p>]]></description>
        <enclosure url="https://cdn.example.com/{g}.mp3" type="audio/mpeg" length="1"/></item>"""
        for t, g, d in items
    )
    return (
        '<?xml version="1.0"?><rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
        f"<title>{title}</title><itunes:author>DW</itunes:author>{body}</channel></rss>"
    ).encode()


TWO = [
    ("Zwei", "g2", "Tue, 07 Jul 2020 14:01:00 +0000"),
    ("Eins", "g1", "Tue, 07 Jul 2020 14:00:00 +0000"),
]


class FolderTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.other = User.objects.create_user(email="other@example.com", password="x")
        self.staff = User.objects.create_superuser(email="staff@example.com", password="x")
        library = PodcastSource.objects.create(slug="lib", name="Library", access=OPEN)
        series = PodcastSeries.objects.create(source=library, slug="lib-s", title="S")
        self.library_ep = Episode.objects.create(series=series, key="lib:1", title="L", level="A1")

        r = self.api(self.owner).post(reverse("podcast-folders"), {"name": NAME}, format="json")
        self.assertEqual(r.status_code, 201)
        self.slug = r.json()["slug"]
        self.folder = PodcastSource.objects.get(slug=self.slug)
        with patch.object(feeds, "fetch", return_value=rss(TWO)):
            r = self.api(self.owner).post(self.url("podcast-folder-podcasts"), {"url": FEED}, format="json")
        self.assertEqual((r.status_code, r.json()["created"]), (200, 2))
        self.ep = Episode.objects.get(title="Eins")

    def api(self, user=None):
        c = APIClient()
        if user:
            c.force_authenticate(user)
        return c

    def url(self, name, *extra):
        return reverse(name, args=[self.slug, *extra])

    def publish(self, value):
        r = self.api(self.owner).patch(self.url("podcast-folder"), {"is_public": value}, format="json")
        self.assertEqual((r.status_code, r.json()["is_public"]), (200, value))

    def assert_no_trace(self, user):
        c = self.api(user)
        r = c.get(reverse("podcast-list"))
        self.assertEqual(r.json()["folders"], [])
        self.assertEqual([s["slug"] for s in r.json()["sources"]], ["lib"])
        self.assertEqual([e["id"] for e in r.json()["episodes"]], [self.library_ep.id])
        self.assertNotIn(NAME, json.dumps(r.json(), ensure_ascii=False))
        self.assertEqual(
            c.get(reverse("podcast-summary")).json(), {"sources": 1, "episodes": 1, "listened": 0}
        )
        series = self.folder.series.get().slug
        calls = [
            c.get(self.url("podcast-folder")),
            c.patch(self.url("podcast-folder"), {"is_public": True}, format="json"),
            c.delete(self.url("podcast-folder")),
            c.post(self.url("podcast-folder-podcasts"), {"url": FEED}, format="json"),
            c.delete(self.url("podcast-folder-podcast", series)),
            c.post(self.url("podcast-folder-shares"), {"email": user.email}, format="json"),
            c.delete(self.url("podcast-folder-shares"), {"email": user.email}, format="json"),
            c.get(reverse("podcast-episode", args=[self.ep.id])),
            c.post(reverse("podcast-progress", args=[self.ep.id]), {"listened": True}, format="json"),
            c.post(reverse("podcast-request-access", args=[self.slug])),
            c.post(reverse("podcast-report"), {"source": self.slug}, format="json"),
            c.get(reverse("podcast-media", args=[self.ep.id, "audio"]),
                  {"t": media_token(user.id, self.ep.id, "audio")}),
        ]
        self.assertEqual([r.status_code for r in calls], [404] * len(calls))
        # Exactly the answer a made-up folder gets.
        made_up = c.get(reverse("podcast-folder", args=["f-nope"]))
        self.assertEqual(calls[0].json(), made_up.json())

    # --- privacy -------------------------------------------------------------

    def test_new_folder_is_private_and_owner_sees_everything(self):
        self.assertEqual(self.folder.access, PRIVATE)
        data = self.api(self.owner).get(reverse("podcast-list")).json()
        self.assertEqual([(f["name"], f["is_owner"], f["is_public"], f["episode_count"]) for f in data["folders"]],
                         [(NAME, True, False, 2)])
        # The folder's episodes stay in the folder, out of the library list and the "new" badge.
        self.assertEqual([e["id"] for e in data["episodes"]], [self.library_ep.id])
        self.assertEqual(
            self.api(self.owner).get(reverse("podcast-summary")).json(), {"sources": 2, "episodes": 1, "listened": 0}
        )
        folder = self.api(self.owner).get(self.url("podcast-folder")).json()
        self.assertEqual([(e["number"], e["title"], e["level"]) for e in folder["episodes"]],
                         [(1, "Eins", "A1"), (2, "Zwei", "A1")])
        ep = self.api(self.owner).get(reverse("podcast-episode", args=[self.ep.id])).json()
        self.assertEqual(ep["source_post_url"], "https://example.com/g1")
        self.assertEqual(ep["description"], "Worum geht es?")
        self.assertEqual(ep["folder"], {"slug": self.slug, "name": NAME, "is_owner": True, "is_public": False})

    def test_owner_plays_from_the_publisher(self):
        ep = self.api(self.owner).get(reverse("podcast-episode", args=[self.ep.id])).json()
        r = APIClient().get(ep["audio_url"])
        self.assertEqual((r.status_code, r["Location"]), (302, "https://cdn.example.com/g1.mp3"))

    def test_private_folder_leaves_no_trace_for_others_or_staff(self):
        self.assert_no_trace(self.other)
        self.assert_no_trace(self.staff)
        self.folder.refresh_from_db()  # and none of those attempts changed it
        self.assertEqual((self.folder.access, self.folder.series.count()), (PRIVATE, 1))

    def test_an_access_request_does_not_open_a_private_folder(self):
        PodcastAccessRequest.objects.create(user=self.other, source=self.folder, status=APPROVED)
        self.assert_no_trace(self.other)

    def share(self, email, method="post", **extra):
        return getattr(self.api(self.owner), method)(
            self.url("podcast-folder-shares"), {"email": email, **extra}, format="json"
        )

    def test_sharing_opens_it_to_that_person_only_and_can_be_undone(self):
        r = self.share(" Other@Example.com ")
        self.assertEqual((r.status_code, r.json()["shared_with"], r.json()["is_public"]),
                         (200, ["other@example.com"], False))
        self.assertEqual(self.share("other@example.com").json()["shared_with"], ["other@example.com"])

        c = self.api(self.other)
        (card,) = c.get(reverse("podcast-list")).json()["folders"]
        self.assertEqual(
            (card["name"], card["is_owner"], card["is_public"], card["owner_email"], card["shared_with"]),
            (NAME, False, False, "owner@example.com", []),
        )
        self.assertEqual(len(c.get(self.url("podcast-folder")).json()["episodes"]), 2)
        url = c.get(reverse("podcast-episode", args=[self.ep.id])).json()["audio_url"]
        self.assertEqual(APIClient().get(url).status_code, 302)
        # They can listen, not change it or pass it on.
        third = get_user_model().objects.create_user(email="third@example.com", password="x")
        for r in (
            c.patch(self.url("podcast-folder"), {"is_public": True}, format="json"),
            c.delete(self.url("podcast-folder")),
            c.post(self.url("podcast-folder-shares"), {"email": "third@example.com"}, format="json"),
        ):
            self.assertEqual(r.status_code, 404)
        self.assert_no_trace(third)
        self.assert_no_trace(self.staff)

        self.assertEqual(self.share("other@example.com", "delete").json()["shared_with"], [])
        self.assertEqual(APIClient().get(url).status_code, 404)
        self.assert_no_trace(self.other)

    # --- the episodes' text -----------------------------------------------------

    TEXT = {"text_url": "https://example.com/g1/lm", "transcript": {"blocks": [{"geheim": 1}]},
            "glossary": {"sentences": {"0": {}}}}

    def add_text(self, ep):
        for k, v in self.TEXT.items():
            setattr(ep, k, v)
        ep.pdf.save("t.pdf", ContentFile(b"%PDF-geheim"))

    def assert_text(self, user, ep, allowed):
        """The episode always opens and plays; its text comes only when allowed."""
        r = self.api(user).get(reverse("podcast-episode", args=[ep.id]))
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertTrue(data["audio_url"])
        self.assertEqual(data["text_withheld"], not allowed)
        none = {"text_url": "", "transcript": {}, "glossary": {}}
        self.assertEqual({k: data[k] for k in none}, self.TEXT if allowed else none)
        self.assertEqual(bool(data["pdf_url"]), allowed)
        if not allowed:
            self.assertNotIn("geheim", r.content.decode())
            self.assertNotIn("/lm", r.content.decode())
        # Even with a valid token, e.g. one handed out before the owner changed their mind.
        pdf = APIClient().get(reverse("podcast-media", args=[ep.id, "pdf"]), {"t": media_token(user.id, ep.id, "pdf")})
        self.assertEqual(pdf.status_code, 200 if allowed else 404)

    def test_text_only_for_the_owner_and_people_given_it(self):
        self.add_text(self.ep)
        self.assert_text(self.owner, self.ep, True)

        r = self.share("other@example.com").json()  # nothing said: without
        self.assertEqual((r["shared_with"], r["transcript_with"]), (["other@example.com"], []))
        self.assert_text(self.other, self.ep, False)

        r = self.share("staff@example.com", transcript=True).json()
        self.assertEqual(r["transcript_with"], ["staff@example.com"])
        self.assert_text(self.staff, self.ep, True)
        self.assert_text(self.other, self.ep, False)
        # Who else gets the text is the owner's business.
        card = self.api(self.staff).get(self.url("podcast-folder")).json()
        self.assertEqual((card["shared_with"], card["transcript_with"]), ([], []))

    def test_the_choice_can_be_changed_and_ends_with_the_share(self):
        self.add_text(self.ep)
        self.share("other@example.com", transcript=True)
        self.assert_text(self.other, self.ep, True)
        self.assertEqual(self.share("other@example.com", transcript=False).json()["transcript_with"], [])
        self.assert_text(self.other, self.ep, False)
        self.assertEqual(self.share("other@example.com", transcript="yes").status_code, 400)

        self.share("other@example.com", transcript=True)
        self.share("other@example.com", "delete")
        self.publish(True)
        self.assert_text(self.other, self.ep, False)
        self.publish(False)
        self.share("other@example.com")  # shared anew: the old grant isn't remembered
        self.assert_text(self.other, self.ep, False)

    def test_a_grant_doesnt_outlive_the_share_however_it_ended(self):
        self.add_text(self.ep)
        self.share("other@example.com", transcript=True)
        self.folder.allowed_users.clear()  # as the admin can, on a public folder
        self.publish(True)
        self.assert_text(self.other, self.ep, False)

    def test_public_folder_has_no_text_without_a_grant(self):
        self.add_text(self.ep)
        self.share("other@example.com", transcript=True)
        self.publish(True)
        third = get_user_model().objects.create_user(email="third@example.com", password="x")
        self.assert_text(third, self.ep, False)
        self.assert_text(self.staff, self.ep, False)
        self.assert_text(self.other, self.ep, True)
        self.assert_text(self.owner, self.ep, True)

    def test_an_episode_without_text_isnt_called_withheld(self):
        self.share("other@example.com")
        ep = self.api(self.other).get(reverse("podcast-episode", args=[self.ep.id])).json()
        self.assertIs(ep["text_withheld"], False)

    def test_library_episodes_keep_their_text_for_everyone_with_access(self):
        self.add_text(self.library_ep)
        Episode.objects.filter(pk=self.library_ep.pk).update(remote_audio_url="https://cdn.example.com/l.mp3")
        for user in (self.owner, self.other, self.staff):
            self.assert_text(user, self.library_ep, True)

    def test_share_needs_another_existing_user(self):
        self.assertEqual(self.share("nobody@example.com").json(), {"detail": "no_such_user"})
        self.assertEqual(self.share("").json(), {"detail": "no_such_user"})
        self.assertEqual(self.share("owner@example.com").json(), {"detail": "thats_you"})
        self.assertEqual(self.folder.allowed_users.count(), 0)

    def test_public_viewers_dont_see_the_owner_or_the_people_shared_with(self):
        self.share("other@example.com")
        self.publish(True)
        page = self.api(self.staff).get(reverse("podcast-list")).content.decode()
        self.assertIn(NAME, page)
        self.assertNotIn("owner@example.com", page)
        self.assertNotIn("other@example.com", page)
        self.publish(False)  # the list is kept
        self.assertEqual(self.api(self.owner).get(self.url("podcast-folder")).json()["shared_with"],
                         ["other@example.com"])

    def test_shared_with_staff_shows_in_the_app_once_and_never_in_the_admin(self):
        self.share("staff@example.com")
        self.assertEqual(len(self.api(self.staff).get(reverse("podcast-list")).json()["folders"]), 1)
        self.client.force_login(self.staff)
        self.assertNotContains(self.client.get(reverse("admin:podcasts_podcastsource_changelist")), NAME)

    def test_anonymous_gets_401_whether_or_not_it_exists(self):
        c = self.api()
        for slug in (self.slug, "f-nope"):
            self.assertEqual(c.get(reverse("podcast-folder", args=[slug])).status_code, 401)
        for pk in (self.ep.id, 999999):
            self.assertEqual(c.get(reverse("podcast-episode", args=[pk])).status_code, 401)
            self.assertEqual(c.get(reverse("podcast-media", args=[pk, "audio"])).status_code, 403)

    def test_public_shows_it_and_private_hides_it_again(self):
        self.publish(True)
        c = self.api(self.other)
        cards = c.get(reverse("podcast-list")).json()["folders"]
        self.assertEqual([(f["name"], f["is_owner"]) for f in cards], [(NAME, False)])
        self.assertNotIn("owner@example.com", json.dumps(cards))
        self.assertEqual(len(c.get(self.url("podcast-folder")).json()["episodes"]), 2)
        token = media_token(self.other.id, self.ep.id, "audio")
        media = reverse("podcast-media", args=[self.ep.id, "audio"])
        self.assertEqual(APIClient().get(media, {"t": token}).status_code, 302)
        c.post(reverse("podcast-progress", args=[self.ep.id]), {"listened": True}, format="json")

        self.publish(False)
        self.assertEqual(APIClient().get(media, {"t": token}).status_code, 404)
        self.assert_no_trace(self.other)

    def test_public_folder_is_still_only_the_owners_to_change(self):
        self.publish(True)
        c = self.api(self.other)
        series = self.folder.series.get().slug
        for r in (
            c.patch(self.url("podcast-folder"), {"is_public": False}, format="json"),
            c.delete(self.url("podcast-folder")),
            c.post(self.url("podcast-folder-podcasts"), {"url": FEED}, format="json"),
            c.delete(self.url("podcast-folder-podcast", series)),
        ):
            self.assertEqual(r.status_code, 404)
        self.assertEqual(self.api(self.owner).get(self.url("podcast-folder")).json()["is_public"], True)

    def test_admin_hides_private_folders_and_shows_public_ones(self):
        EpisodeProgress.objects.create(user=self.owner, episode=self.ep)
        self.client.force_login(self.staff)
        lists = ["podcastsource", "podcastseries", "episode", "episodeprogress"]
        add = reverse("admin:podcasts_podcastseries_add")  # its dropdown lists sources
        change = reverse("admin:podcasts_podcastsource_change", args=[self.folder.id])

        def pages():
            urls = [reverse(f"admin:podcasts_{m}_changelist") for m in lists] + [add]
            return "".join(self.client.get(u).content.decode() for u in urls)

        page = pages()
        for secret in (NAME, "Kurs A1", "Eins"):
            self.assertNotIn(secret, page)
        self.assertEqual(self.client.get(change).status_code, 302)  # "doesn't exist"
        self.publish(True)
        self.assertIn(NAME, pages())
        self.assertEqual(self.client.get(change).status_code, 200)

    @patch("apps.podcasts.notifications.notify_report")
    def test_reporting_a_private_folder_doesnt_alert_the_admins(self, alert):
        self.share("other@example.com")  # nor does someone it's shared with
        for user in (self.owner, self.other):
            r = self.api(user).post(reverse("podcast-report"), {"source": self.slug}, format="json")
            self.assertEqual(r.status_code, 404)
        alert.assert_not_called()
        self.assertFalse(PodcastReport.objects.exists())

    def test_folder_cannot_be_by_request(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            PodcastSource.objects.filter(pk=self.folder.pk).update(access=REQUEST)

    # --- managing --------------------------------------------------------------

    def test_rename_remove_podcast_and_delete(self):
        c = self.api(self.owner)
        r = c.patch(self.url("podcast-folder"), {"name": "Neu"}, format="json").json()
        self.assertEqual((r["name"], r["is_public"]), ("Neu", False))
        self.assertEqual(c.patch(self.url("podcast-folder"), {"name": " "}, format="json").status_code, 400)
        self.assertEqual(c.patch(self.url("podcast-folder"), {"is_public": "no"}, format="json").status_code, 400)
        self.assertEqual(c.delete(self.url("podcast-folder-podcast", "lib-s")).status_code, 404)
        self.assertEqual(c.delete(self.url("podcast-folder-podcast", self.folder.series.get().slug)).status_code, 204)
        self.assertEqual(c.get(self.url("podcast-folder")).json()["episodes"], [])
        self.assertEqual(c.delete(self.url("podcast-folder")).status_code, 204)
        self.assertEqual(c.get(self.url("podcast-folder")).status_code, 404)
        self.assertTrue(Episode.objects.filter(pk=self.library_ep.pk).exists())

    # --- feeds -------------------------------------------------------------------

    def test_adding_the_same_feed_again_updates_in_place(self):
        EpisodeProgress.objects.create(user=self.owner, episode=self.ep, position_seconds=12)
        newer = [("Drei", "g3", "Wed, 08 Jul 2020 10:00:00 +0000"), TWO[0], ("Eins!", "g1", TWO[1][2])]
        with patch.object(feeds, "fetch", return_value=rss(newer)):
            _, created, updated = feeds.add_or_refresh(self.folder, FEED)
            self.assertEqual((created, updated), (1, 1))
            self.assertEqual(feeds.add_or_refresh(self.folder, FEED)[1:], (0, 0))
        eps = Episode.objects.filter(series__source=self.folder).order_by("number")
        self.assertEqual([e.title for e in eps], ["Eins!", "Zwei", "Drei"])
        self.assertEqual(eps[0].progress.get().position_seconds, 12)

    def test_import_course_is_ordered_private_and_repeatable(self):
        urls = ["https://feeds.example.com/k1.rss", "https://feeds.example.com/k2.rss"]
        lessons = [[f"g{n}", "" if n == 2 else f"video{n}", f"https://example.com/g{n}/lm"] for n in range(5)]
        lessons[3][2] = ""  # no text
        lessons[4].pop()  # a file from before text links
        course = {"folder": "Kurs", "podcasts": [
            {"title": f"Kurs {n}", "url": u, "lessons": lessons} for n, u in enumerate(urls, start=1)
        ]}
        # Feed order reversed: the command must restore the course order.
        body = rss([(f"L{g}", g, TWO[0][2]) for g, *_ in reversed(lessons)])

        def run():
            with tempfile.NamedTemporaryFile("w", suffix=".json") as f, open("/dev/null", "w") as out:
                json.dump(course, f)
                f.flush()
                call_command("import_podcast_course", f.name, owner="OWNER@example.com", stdout=out)

        def check():
            for s in folder.series.all():
                self.assertEqual([(e.title, e.youtube_id, e.text_url) for e in s.episodes.order_by("number")],
                                 [(f"L{g}", v, (*t, "")[0]) for g, v, *t in lessons])

        with patch.object(feeds, "fetch", return_value=body):
            run()
            folder = PodcastSource.objects.get(owner=self.owner, name="Kurs")
            self.assertEqual(folder.access, PRIVATE)
            self.assertEqual([s.title for s in folder.series.all()], ["Kurs 1", "Kurs 2"])
            check()
            # Again, after the owner renamed it and made it public: same folder, same setting.
            PodcastSource.objects.filter(pk=folder.pk).update(name="Neu", access=OPEN)
            run()
            folder.refresh_from_db()
            self.assertEqual((folder.name, folder.access), ("Neu", OPEN))
            self.assertEqual(PodcastSource.objects.filter(owner=self.owner).count(), 2)
            self.assertEqual(Episode.objects.filter(series__source=folder).count(), 10)
            # The app's "check for new episodes" keeps order, videos and text links.
            self.assertEqual(feeds.add_or_refresh(folder, urls[0])[1:], (0, 0))
            check()


class FeedSafetyTests(SimpleTestCase):
    def code(self, fn, *args):
        with self.assertRaises(feeds.FeedError) as e:
            fn(*args)
        return e.exception.code

    def resolve(self, *ips):
        return patch.object(feeds.socket, "getaddrinfo", return_value=[(2, 1, 6, "", (ip, 443)) for ip in ips])

    def test_only_public_https_addresses(self):
        with self.resolve("93.184.216.34"):
            feeds._check_public_https("https://example.com/f.rss")
            for bad in ("http://example.com/f", "file:///etc/passwd", "https://example.com:8000/", "https://u@example.com/",
                        "", "https://[bad"):
                self.assertEqual(self.code(feeds._check_public_https, bad), "bad_url", bad)
        for ips in (["127.0.0.1"], ["10.0.0.5"], ["169.254.169.254"], ["::1"], ["93.184.216.34", "192.168.1.1"]):
            with self.resolve(*ips):
                self.assertEqual(self.code(feeds._check_public_https, "https://example.com/"), "bad_url", ips)

    def test_redirect_to_an_internal_address_is_refused(self):
        class Redirect:
            is_redirect, headers = True, {"Location": "https://internal.example/"}
            __enter__ = lambda self: self
            __exit__ = lambda self, *a: None

        def lookup(host, *a, **k):
            return [(2, 1, 6, "", ("10.0.0.1" if host.startswith("internal") else "93.184.216.34", 443))]

        with patch.object(feeds.socket, "getaddrinfo", side_effect=lookup), \
                patch.object(feeds.requests, "get", return_value=Redirect()) as get:
            self.assertEqual(self.code(feeds.fetch, "https://example.com/f.rss"), "bad_url")
        self.assertEqual(get.call_count, 1)

    def test_rejects_what_is_not_an_audio_feed(self):
        self.assertEqual(self.code(feeds.parse, b"<html>"), "not_a_feed")
        self.assertEqual(self.code(feeds.parse, b"<html></html>"), "not_a_feed")
        self.assertEqual(self.code(feeds.parse, b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>'), "not_a_feed")
        self.assertEqual(self.code(feeds.parse, rss([])), "no_audio")

    def test_unsafe_links_are_dropped(self):
        body = rss(TWO).replace(b"<link>https://example.com/g1", b"<link>javascript:alert(1)")
        eps = {e["guid"]: e for e in feeds.parse(body)["episodes"]}
        self.assertEqual(eps["g1"]["page_url"], "")
        self.assertEqual(eps["g2"]["page_url"], "https://example.com/g2")
        self.assertEqual(eps["g1"]["duration_seconds"], 90)
