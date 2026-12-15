"""Podcasts: the parts where being wrong leaks content, loses progress or ignores a takedown."""

import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .admin import decide
from .models import (
    APPROVED,
    OPEN,
    PENDING,
    PRIVATE,
    REJECTED,
    REVOKED,
    Episode,
    EpisodeProgress,
    PodcastAccessRequest,
    PodcastReport,
    PodcastSeries,
    PodcastSource,
)
from .views import media_token

TMP_MEDIA = tempfile.mkdtemp()
AUDIO = bytes(range(256)) * 40  # 10 KB of fake "audio"


@override_settings(
    MEDIA_ROOT=Path(TMP_MEDIA),
    R2_ACCESS_KEY="", R2_SECRET_KEY="", R2_ACCOUNT_ID="", R2_BUCKET="",
)
class PodcastTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        User = get_user_model()
        self.member = User.objects.create_user(email="member@example.com", password="x")
        self.other = User.objects.create_user(email="other@example.com", password="x")
        self.staff = User.objects.create_user(email="staff@example.com", password="x", is_staff=True)
        self.source = PodcastSource.objects.create(
            slug="dhochd", name="Deutsch hoch Deutsch", handle="@dhochd", url="https://t.me/dhochd"
        )
        self.series = PodcastSeries.objects.create(source=self.source, slug="s", title="S")
        self.ep = self._episode("dhochd:69", "B2", source_post_id=69)
        self.ep2 = self._episode("dhochd:90", "A2-B1", source_post_id=90)
        PodcastAccessRequest.objects.create(user=self.member, source=self.source, status=APPROVED)

    def _episode(self, key, level, **kw):
        ep = Episode(series=self.series, key=key, title=key, level=level,
                     transcript={"v": 1, "blocks": []}, **kw)
        ep.audio.save("audio.mp3", ContentFile(AUDIO), save=False)
        ep.save()
        return ep

    def client_for(self, user):
        c = APIClient()
        c.force_authenticate(user)
        return c

    def episode_ids(self, user):
        return {e["id"] for e in self.client_for(user).get(reverse("podcast-list")).json()["episodes"]}

    # --- access by request -------------------------------------------------

    def test_without_approval_card_is_listed_but_episodes_are_not(self):
        data = self.client_for(self.other).get(reverse("podcast-list")).json()
        self.assertEqual([s["slug"] for s in data["sources"]], ["dhochd"])
        card = data["sources"][0]
        self.assertEqual(card["access_state"], "none")
        self.assertEqual(card["episode_count"], 2)
        self.assertEqual(card["levels"], ["A2", "B1", "B2"])
        self.assertEqual(data["episodes"], [])
        self.assertEqual(self.client_for(self.other).get(reverse("podcast-episode", args=[self.ep.id])).status_code, 404)
        summary = self.client_for(self.other).get(reverse("podcast-summary")).json()
        self.assertEqual(summary, {"sources": 1, "episodes": 0, "listened": 0})

    def test_approved_user_and_staff_get_episodes(self):
        self.assertEqual(self.episode_ids(self.member), {self.ep.id, self.ep2.id})
        self.assertEqual(self.episode_ids(self.staff), {self.ep.id, self.ep2.id})
        card = self.client_for(self.member).get(reverse("podcast-list")).json()["sources"][0]
        self.assertEqual(card["access_state"], "granted")

    @patch("apps.podcasts.notifications.notify_access_request")
    def test_request_access_creates_one_pending_request_and_alerts_admins(self, alert):
        url = reverse("podcast-request-access", args=["dhochd"])
        r = self.client_for(self.other).post(url)
        self.assertEqual((r.status_code, r.json()["status"]), (201, PENDING))
        r = self.client_for(self.other).post(url)
        self.assertEqual((r.status_code, r.json()["status"]), (200, PENDING))
        self.assertEqual(alert.call_count, 1)
        self.assertEqual(PodcastAccessRequest.objects.filter(user=self.other).count(), 1)
        card = self.client_for(self.other).get(reverse("podcast-list")).json()["sources"][0]
        self.assertEqual(card["access_state"], "pending")
        self.assertEqual(self.episode_ids(self.other), set())

    @patch("apps.podcasts.notifications.notify_access_decision")
    def test_approve_then_revoke(self, told):
        req = PodcastAccessRequest.objects.create(user=self.other, source=self.source)
        decide(PodcastAccessRequest.objects.filter(pk=req.pk), APPROVED, self.staff)
        self.assertEqual(self.episode_ids(self.other), {self.ep.id, self.ep2.id})
        token = media_token(self.other.id, self.ep.id, "audio")
        decide(PodcastAccessRequest.objects.filter(pk=req.pk), REVOKED, self.staff)
        self.assertEqual(self.episode_ids(self.other), set())
        # A media link issued before the revoke stops working too.
        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        self.assertEqual(APIClient().get(url, {"t": token}).status_code, 404)
        self.assertEqual(told.call_count, 2)
        req.refresh_from_db()
        self.assertEqual(req.decided_by, self.staff)

    @patch("apps.podcasts.notifications.notify_access_decision")
    def test_rejected_request_isnt_reopened_by_asking_again(self, _):
        req = PodcastAccessRequest.objects.create(user=self.other, source=self.source, status=REJECTED)
        r = self.client_for(self.other).post(reverse("podcast-request-access", args=["dhochd"]))
        self.assertEqual(r.json()["status"], REJECTED)
        req.refresh_from_db()
        self.assertEqual(req.status, REJECTED)

    def test_open_source_needs_no_request(self):
        self.source.access = OPEN
        self.source.save()
        self.assertEqual(self.episode_ids(self.other), {self.ep.id, self.ep2.id})

    def test_private_source_hides_even_the_card(self):
        self.source.access = PRIVATE
        self.source.save()
        data = self.client_for(self.other).get(reverse("podcast-list")).json()
        self.assertEqual(data["sources"], [])
        self.assertEqual(self.client_for(self.other).post(
            reverse("podcast-request-access", args=["dhochd"])).status_code, 404)
        self.source.allowed_users.add(self.other)
        self.assertEqual(self.episode_ids(self.other), {self.ep.id, self.ep2.id})

    def test_anonymous_gets_nothing(self):
        for name in ("podcast-list", "podcast-summary"):
            self.assertEqual(APIClient().get(reverse(name)).status_code, 401)
        self.assertEqual(APIClient().get(reverse("podcast-episode", args=[self.ep.id])).status_code, 401)
        self.assertEqual(APIClient().post(reverse("podcast-request-access", args=["dhochd"])).status_code, 401)

    # --- takedown ----------------------------------------------------------

    def test_unpublishing_an_episode_takes_it_down_everywhere(self):
        token = media_token(self.member.id, self.ep.id, "audio")
        self.ep.is_published = False
        self.ep.save()
        self.assertEqual(self.episode_ids(self.member), {self.ep2.id})
        self.assertEqual(self.episode_ids(self.staff), {self.ep2.id})
        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        self.assertEqual(APIClient().get(url, {"t": token}).status_code, 404)

    def test_unpublishing_the_source_takes_everything_down(self):
        self.source.is_published = False
        self.source.save()
        for user in (self.member, self.staff):
            data = self.client_for(user).get(reverse("podcast-list")).json()
            self.assertEqual((data["sources"], data["episodes"]), ([], []))

    # --- report / request removal --------------------------------------------

    @patch("apps.podcasts.notifications.notify_report")
    def test_report_an_episode(self, alert):
        r = self.client_for(self.member).post(
            reverse("podcast-report"), {"source": "dhochd", "episode": self.ep.id, "message": "mine"}, format="json"
        )
        self.assertEqual(r.status_code, 201)
        report = PodcastReport.objects.get()
        self.assertEqual((report.episode, report.message, report.user), (self.ep, "mine", self.member))
        alert.assert_called_once()

    @patch("apps.podcasts.notifications.notify_report")
    def test_report_needs_a_visible_source_and_episode(self, alert):
        c = self.client_for(self.other)
        # The card is visible, so the source can be reported…
        self.assertEqual(c.post(reverse("podcast-report"), {"source": "dhochd"}, format="json").status_code, 201)
        # …but not an episode they can't see, nor an unknown source.
        self.assertEqual(c.post(reverse("podcast-report"), {"source": "dhochd", "episode": self.ep.id},
                                format="json").status_code, 404)
        self.assertEqual(c.post(reverse("podcast-report"), {"source": "nope"}, format="json").status_code, 404)

    def test_report_alert_names_the_episode(self):
        from . import notifications

        report = PodcastReport.objects.create(user=self.member, source=self.source, episode=self.ep, message="x")
        with patch("core.telegram.send_telegram_message") as send:
            notifications.notify_report(report, RequestFactory().get("/"))
        text = send.call_args[0][0]
        self.assertIn(f"Episode #{self.ep.id}", text)
        self.assertIn(self.ep.title, text)
        self.assertIn(f"/admin/podcasts/episode/{self.ep.id}/change/", text)

    def test_access_request_alert_links_to_admin(self):
        from . import notifications

        req = PodcastAccessRequest.objects.create(user=self.other, source=self.source)
        with patch("core.telegram.send_telegram_message") as send:
            notifications.notify_access_request(req, RequestFactory().get("/"))
        text = send.call_args[0][0]
        self.assertIn("other@example.com", text)
        self.assertIn(f"/admin/podcasts/podcastaccessrequest/{req.id}/change/", text)

    # --- credit ------------------------------------------------------------

    def test_detail_carries_credit_links(self):
        data = self.client_for(self.member).get(reverse("podcast-episode", args=[self.ep.id])).json()
        self.assertEqual(data["source_post_url"], "https://t.me/dhochd/69")
        self.assertEqual(data["source_info"]["handle"], "@dhochd")
        self.assertEqual(data["source_info"]["url"], "https://t.me/dhochd")

    # --- media ---------------------------------------------------------------

    def test_detail_hides_storage_paths(self):
        data = self.client_for(self.member).get(reverse("podcast-episode", args=[self.ep.id])).json()
        self.assertTrue(data["audio_url"].startswith("/api/podcasts/episodes/"))
        self.assertIn("?t=", data["audio_url"])
        self.assertNotIn(self.ep.audio.name, data["audio_url"])
        self.assertIsNone(data["pdf_url"])

    def test_media_streams_with_valid_token_and_supports_range(self):
        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        t = media_token(self.member.id, self.ep.id, "audio")
        r = APIClient().get(url, {"t": t})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), AUDIO)
        r = APIClient().get(url, {"t": t}, HTTP_RANGE="bytes=10-19")
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r["Content-Range"], f"bytes 10-19/{len(AUDIO)}")
        self.assertEqual(b"".join(r.streaming_content), AUDIO[10:20])
        r = APIClient().get(url, {"t": t}, HTTP_RANGE="bytes=-5")
        self.assertEqual(b"".join(r.streaming_content), AUDIO[-5:])
        r = APIClient().get(url, {"t": t}, HTTP_RANGE=f"bytes={len(AUDIO)}-")
        self.assertEqual(r.status_code, 416)

    def test_open_ended_range_is_capped(self):
        from . import views

        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        t = media_token(self.member.id, self.ep.id, "audio")
        with patch.object(views, "MAX_RANGE", 1000):
            r = APIClient().get(url, {"t": t}, HTTP_RANGE="bytes=100-")
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r["Content-Range"], f"bytes 100-1099/{len(AUDIO)}")
        self.assertEqual(b"".join(r.streaming_content), AUDIO[100:1100])

    def test_media_redirects_to_short_lived_signed_url_on_r2(self):
        from storages.backends.s3 import S3Storage

        from .storage import private_storage

        r2 = S3Storage(
            bucket_name="b",
            access_key="k",
            secret_key="s",
            endpoint_url="https://acct.r2.cloudflarestorage.com",
            region_name="auto",
            custom_domain=None,
            location="private/podcasts",
            querystring_auth=True,
        )
        private_storage._setup()
        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        t = media_token(self.member.id, self.ep.id, "audio")
        with patch.object(private_storage, "_wrapped", r2):
            r = APIClient().get(url, {"t": t}, HTTP_RANGE="bytes=0-99")
            self.assertEqual(r.status_code, 302)
            loc = r["Location"]
            self.assertTrue(loc.startswith("https://acct.r2.cloudflarestorage.com/b/private/podcasts/"))
            self.assertIn("X-Amz-Expires=300", loc)
            self.assertIn("response-content-type=audio%2Fmpeg", loc)
            self.assertIn("no-store", r["Cache-Control"])
            # Every request re-checks access: once revoked, no new link.
            PodcastAccessRequest.objects.filter(user=self.member, source=self.source).update(status=REVOKED)
            self.assertEqual(APIClient().get(url, {"t": t}).status_code, 404)

    def test_media_rejects_bad_or_foreign_tokens(self):
        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        self.assertEqual(APIClient().get(url, {"t": "nope"}).status_code, 403)
        other_ep = media_token(self.member.id, self.ep2.id, "audio")
        self.assertEqual(APIClient().get(url, {"t": other_ep}).status_code, 403)
        # A validly signed token for a user without access still gets nothing.
        outsider = media_token(self.other.id, self.ep.id, "audio")
        self.assertEqual(APIClient().get(url, {"t": outsider}).status_code, 404)

    # --- progress ------------------------------------------------------------

    def test_progress_and_listened_tick(self):
        c = self.client_for(self.member)
        url = reverse("podcast-progress", args=[self.ep.id])
        self.assertEqual(c.post(url, {"position": 42.5}, format="json").json()["listened"], False)
        r = c.post(url, {"listened": True}, format="json").json()
        self.assertTrue(r["listened"])
        self.assertEqual(r["position"], 42.5)
        listed = {e["id"]: e for e in c.get(reverse("podcast-list")).json()["episodes"]}
        self.assertTrue(listed[self.ep.id]["listened"])
        self.assertFalse(listed[self.ep2.id]["listened"])
        self.assertEqual(c.get(reverse("podcast-summary")).json(), {"sources": 1, "episodes": 2, "listened": 1})
        c.post(url, {"listened": False}, format="json")
        self.assertIsNone(EpisodeProgress.objects.get(user=self.member, episode=self.ep).listened_at)

    def test_progress_needs_access(self):
        url = reverse("podcast-progress", args=[self.ep.id])
        self.assertEqual(self.client_for(self.other).post(url, {"listened": True}, format="json").status_code, 404)

    def test_level_filter_matches_spans(self):
        c = self.client_for(self.member)
        ids = lambda lvl: {e["id"] for e in c.get(reverse("podcast-list"), {"level": lvl}).json()["episodes"]}
        self.assertEqual(ids("B1"), {self.ep2.id})
        self.assertEqual(ids("B2"), {self.ep.id})
