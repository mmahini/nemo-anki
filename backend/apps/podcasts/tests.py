"""Podcasts: the parts where being wrong leaks private material or loses progress."""

import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .models import INHERIT, PRIVATE, PUBLIC, Episode, EpisodeProgress, PodcastSeries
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
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.other = User.objects.create_user(email="other@example.com", password="x")
        self.staff = User.objects.create_user(email="staff@example.com", password="x", is_staff=True)
        self.series = PodcastSeries.objects.create(slug="s", title="S", visibility=PRIVATE)
        self.series.allowed_users.add(self.owner)
        self.ep = self._episode("k:1", "B2")
        self.ep2 = self._episode("k:2", "A2-B1")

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

    # --- visibility -------------------------------------------------------

    def test_private_series_hidden_from_other_users(self):
        r = self.client_for(self.other).get(reverse("podcast-list"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["episodes"], [])
        r = self.client_for(self.other).get(reverse("podcast-episode", args=[self.ep.id]))
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.client_for(self.other).get(reverse("podcast-summary")).json()["episodes"], 0)

    def test_allowed_user_and_staff_see_private_series(self):
        for user in (self.owner, self.staff):
            r = self.client_for(user).get(reverse("podcast-list"))
            self.assertEqual(len(r.json()["episodes"]), 2, user.email)

    def test_episode_override_opens_one_episode(self):
        self.ep.visibility = PUBLIC
        self.ep.save()
        ids = [e["id"] for e in self.client_for(self.other).get(reverse("podcast-list")).json()["episodes"]]
        self.assertEqual(ids, [self.ep.id])

    def test_public_series_and_private_episode(self):
        self.series.visibility = PUBLIC
        self.series.save()
        self.ep2.visibility = PRIVATE
        self.ep2.save()
        ids = [e["id"] for e in self.client_for(self.other).get(reverse("podcast-list")).json()["episodes"]]
        self.assertEqual(ids, [self.ep.id])
        self.assertEqual(self.ep.visibility, INHERIT)

    def test_anonymous_gets_nothing(self):
        self.assertEqual(APIClient().get(reverse("podcast-list")).status_code, 401)

    def test_level_filter_matches_spans(self):
        c = self.client_for(self.owner)
        ids = lambda lvl: {e["id"] for e in c.get(reverse("podcast-list"), {"level": lvl}).json()["episodes"]}
        self.assertEqual(ids("B1"), {self.ep2.id})
        self.assertEqual(ids("B2"), {self.ep.id})
        self.assertEqual(ids("A2"), {self.ep2.id})

    # --- media ------------------------------------------------------------

    def test_detail_hides_storage_paths(self):
        data = self.client_for(self.owner).get(reverse("podcast-episode", args=[self.ep.id])).json()
        self.assertTrue(data["audio_url"].startswith("/api/podcasts/episodes/"))
        self.assertIn("?t=", data["audio_url"])
        self.assertNotIn(self.ep.audio.name, data["audio_url"])
        self.assertIsNone(data["pdf_url"])

    def test_media_streams_with_valid_token_and_supports_range(self):
        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        t = media_token(self.owner.id, self.ep.id, "audio")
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
        t = media_token(self.owner.id, self.ep.id, "audio")
        with self.settings():
            old = views.MAX_RANGE
            views.MAX_RANGE = 1000
            try:
                r = APIClient().get(url, {"t": t}, HTTP_RANGE="bytes=100-")
            finally:
                views.MAX_RANGE = old
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r["Content-Range"], f"bytes 100-1099/{len(AUDIO)}")
        self.assertEqual(b"".join(r.streaming_content), AUDIO[100:1100])

    def test_media_rejects_bad_or_foreign_tokens(self):
        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        self.assertEqual(APIClient().get(url, {"t": "nope"}).status_code, 403)
        # A token for another episode doesn't open this one.
        other_ep = media_token(self.owner.id, self.ep2.id, "audio")
        self.assertEqual(APIClient().get(url, {"t": other_ep}).status_code, 403)
        # A validly signed token for a user without access still gets nothing.
        outsider = media_token(self.other.id, self.ep.id, "audio")
        self.assertEqual(APIClient().get(url, {"t": outsider}).status_code, 404)

    def test_media_token_stops_working_when_access_is_revoked(self):
        t = media_token(self.owner.id, self.ep.id, "audio")
        self.series.allowed_users.remove(self.owner)
        url = reverse("podcast-media", args=[self.ep.id, "audio"])
        self.assertEqual(APIClient().get(url, {"t": t}).status_code, 404)

    # --- progress ---------------------------------------------------------

    def test_progress_and_listened_tick(self):
        c = self.client_for(self.owner)
        url = reverse("podcast-progress", args=[self.ep.id])
        self.assertEqual(c.post(url, {"position": 42.5}, format="json").json()["listened"], False)
        r = c.post(url, {"listened": True}, format="json").json()
        self.assertTrue(r["listened"])
        self.assertEqual(r["position"], 42.5)
        listed = {e["id"]: e for e in c.get(reverse("podcast-list")).json()["episodes"]}
        self.assertTrue(listed[self.ep.id]["listened"])
        self.assertFalse(listed[self.ep2.id]["listened"])
        self.assertEqual(c.get(reverse("podcast-summary")).json(), {"episodes": 2, "listened": 1})
        c.post(url, {"listened": False}, format="json")
        self.assertIsNone(EpisodeProgress.objects.get(user=self.owner, episode=self.ep).listened_at)

    def test_progress_needs_access(self):
        url = reverse("podcast-progress", args=[self.ep.id])
        self.assertEqual(self.client_for(self.other).post(url, {"listened": True}, format="json").status_code, 404)
