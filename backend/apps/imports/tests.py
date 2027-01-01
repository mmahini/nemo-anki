import base64
import io
import socket
from unittest.mock import MagicMock, Mock, patch

import requests
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.subscriptions.models import AiUsage
from apps.subscriptions.plans import TRIAL_DAILY_AI_LIMIT

from .gemini import _clean_conjugations, enrich_card, extract_text_from_image, transcribe_audio
from .safe_fetch import ImageFetchError, ImageTooLargeError, UnsafeUrlError, fetch_image_safely, normalize_image

User = get_user_model()


def _gemini_response(text):
    return Mock(status_code=200, json=lambda: {"candidates": [{"content": {"parts": [{"text": text}]}}]})


@override_settings(GEMINI_API_KEY="test-key")
class TranscribeAudioTests(TestCase):
    """transcribe_audio: audio bytes are sent to Gemini via inline_data (no
    ffmpeg/transcoding step) and the parsed text/kind drive the Telegram voice
    lookup; every failure mode degrades to {"text": "", "kind": "word"}."""

    @patch("requests.post")
    def test_posts_inline_audio_and_parses_word(self, mock_post):
        mock_post.return_value = _gemini_response('{"text": "Haus", "kind": "word"}')

        result = transcribe_audio(b"\x00audio", mime_type="audio/ogg", language="de")

        self.assertEqual(result, {"text": "Haus", "kind": "word"})
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("test-key", args[0])
        parts = kwargs["json"]["contents"][0]["parts"]
        self.assertIn("German", parts[0]["text"])
        self.assertEqual(parts[1]["inline_data"]["mime_type"], "audio/ogg")
        self.assertEqual(
            parts[1]["inline_data"]["data"], base64.b64encode(b"\x00audio").decode("ascii")
        )

    @patch("requests.post")
    def test_parses_sentence_kind(self, mock_post):
        mock_post.return_value = _gemini_response('{"text": "Ich gehe ins Kino.", "kind": "sentence"}')

        result = transcribe_audio(b"audio", mime_type="audio/ogg")

        self.assertEqual(result, {"text": "Ich gehe ins Kino.", "kind": "sentence"})

    @patch("requests.post")
    def test_skips_the_call_when_unconfigured(self, mock_post):
        with self.settings(GEMINI_API_KEY=""):
            self.assertEqual(transcribe_audio(b"audio"), {"text": "", "kind": "word"})
        mock_post.assert_not_called()

    @patch("requests.post")
    def test_skips_the_call_without_audio(self, mock_post):
        self.assertEqual(transcribe_audio(b""), {"text": "", "kind": "word"})
        mock_post.assert_not_called()

    @patch("requests.post")
    def test_network_failure_degrades_to_empty(self, mock_post):
        mock_post.side_effect = Exception("timeout")

        self.assertEqual(transcribe_audio(b"audio"), {"text": "", "kind": "word"})

    @patch("requests.post")
    def test_missing_text_field_degrades_to_empty(self, mock_post):
        mock_post.return_value = _gemini_response("not json at all")

        self.assertEqual(transcribe_audio(b"audio"), {"text": "", "kind": "word"})


class EnrichVoiceViewTests(APITestCase):
    """POST /api/import/enrich-voice/ — transcribe an uploaded recording, then
    enrich it through the same pipeline as typed/selected text. Mirrors the
    Telegram bot's voice flow (apps.notifications.management.commands
    .poll_telegram_updates._handle_voice_message) over HTTP instead of
    Telegram's own transport — see that module's tests, especially
    test_voice_consumes_quota_exactly_once, for the precedent this preserves."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)
        self.url = reverse("import-enrich-voice")

    def _audio(self, size=10, content_type="audio/webm"):
        return SimpleUploadedFile("voice.webm", b"x" * size, content_type=content_type)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        res = self.client.post(self.url, {"audio": self._audio()}, format="multipart")
        self.assertEqual(res.status_code, 401)

    @patch("apps.imports.views.transcribe_audio")
    def test_oversized_audio_is_rejected(self, mock_transcribe):
        oversized = SimpleUploadedFile(
            "voice.webm", b"x" * (10 * 1024 * 1024 + 1), content_type="audio/webm"
        )
        res = self.client.post(self.url, {"audio": oversized}, format="multipart")
        self.assertEqual(res.status_code, 413)
        mock_transcribe.assert_not_called()

    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.transcribe_audio")
    def test_empty_transcription_returns_empty_proposal(self, mock_transcribe, mock_enrich):
        mock_transcribe.return_value = {"text": "", "kind": "word"}

        res = self.client.post(self.url, {"audio": self._audio(), "language": "de"}, format="multipart")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.data,
            {
                "front": "", "card_type": "vocab", "back": "", "reading": "",
                "article": "none", "plural": "", "example": "",
            },
        )
        mock_enrich.assert_not_called()

    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.transcribe_audio")
    def test_successful_transcription_flows_into_enrichment(self, mock_transcribe, mock_enrich):
        mock_transcribe.return_value = {"text": "Haus", "kind": "word"}
        mock_enrich.return_value = {
            "card_type": "vocab", "back": "house", "reading": "haus",
            "article": "das", "plural": "Häuser", "example": "Das ist mein Haus.",
        }

        res = self.client.post(
            self.url,
            {"audio": self._audio(), "language": "de", "back_language": "English"},
            format="multipart",
        )

        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.data,
            {
                "front": "Haus", "card_type": "vocab", "back": "house", "reading": "haus",
                "article": "das", "plural": "Häuser", "example": "Das ist mein Haus.",
            },
        )

    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.transcribe_audio")
    def test_transcribe_audio_receives_the_uploaded_bytes(self, mock_transcribe, mock_enrich):
        mock_transcribe.return_value = {"text": "Haus", "kind": "word"}
        mock_enrich.return_value = {
            "card_type": "vocab", "back": "house", "reading": "", "article": "none",
            "plural": "", "example": "",
        }
        # Django's multipart parser strips MIME parameters from
        # UploadedFile.content_type, so a browser-recorded
        # "audio/webm;codecs=opus" blob arrives server-side as bare
        # "audio/webm" — assert what the view actually receives and forwards.
        audio = SimpleUploadedFile("voice.webm", b"real-bytes", content_type="audio/webm")

        self.client.post(self.url, {"audio": audio, "language": "de"}, format="multipart")

        mock_transcribe.assert_called_once_with(b"real-bytes", mime_type="audio/webm", language="de")

    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.transcribe_audio")
    def test_enrich_card_receives_the_transcript(self, mock_transcribe, mock_enrich):
        mock_transcribe.return_value = {"text": "Ich gehe ins Kino.", "kind": "sentence"}
        mock_enrich.return_value = {
            "card_type": "sentence", "back": "I am going to the cinema.", "reading": "",
            "article": "none", "plural": "", "example": "",
        }

        self.client.post(
            self.url,
            {"audio": self._audio(), "language": "de", "back_language": "English"},
            format="multipart",
        )

        mock_enrich.assert_called_once_with("Ich gehe ins Kino.", "de", "sentence", "English")

    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.transcribe_audio")
    def test_quota_consumed_exactly_once(self, mock_transcribe, mock_enrich):
        # Transcription + enrichment are two Gemini calls but one logical
        # lookup — mirrors apps.notifications.tests
        # .test_voice_consumes_quota_exactly_once for the Telegram bot.
        mock_transcribe.return_value = {"text": "Haus", "kind": "word"}
        mock_enrich.return_value = {
            "card_type": "vocab", "back": "house", "reading": "", "article": "none",
            "plural": "", "example": "",
        }

        res = self.client.post(self.url, {"audio": self._audio(), "language": "de"}, format="multipart")

        self.assertEqual(res.status_code, 200)
        usage = AiUsage.objects.get(user=self.user, day=timezone.now().date())
        self.assertEqual(usage.count, 1)

    @patch("apps.imports.views.transcribe_audio")
    def test_returns_429_once_quota_exhausted(self, mock_transcribe):
        AiUsage.objects.create(user=self.user, day=timezone.now().date(), count=TRIAL_DAILY_AI_LIMIT)

        res = self.client.post(self.url, {"audio": self._audio(), "language": "de"}, format="multipart")

        self.assertEqual(res.status_code, 429)
        mock_transcribe.assert_not_called()


def _addrinfo(ip: str):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    sockaddr = (ip, 0, 0, 0) if family == socket.AF_INET6 else (ip, 0)
    return [(family, socket.SOCK_STREAM, 6, "", sockaddr)]


def _mock_response(*, status_code=200, is_redirect=False, headers=None, chunks=None):
    resp = MagicMock()
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    resp.status_code = status_code
    resp.is_redirect = is_redirect
    resp.ok = 200 <= status_code < 400
    resp.headers = headers or {}
    resp.iter_content = lambda chunk_size=None: iter(chunks or [])
    return resp


class FetchImageSafelyTests(TestCase):
    """fetch_image_safely: the SSRF checks a trusted-source fetch (apps.cards
    .image_search, which only ever fetches Openverse's own API results)
    doesn't need, since this one downloads whatever URL the Chrome
    extension's user right-clicked on some arbitrary webpage."""

    def test_rejects_non_http_scheme(self):
        with self.assertRaises(UnsafeUrlError):
            fetch_image_safely("file:///etc/passwd", max_bytes=1000)

    def test_rejects_url_with_no_host(self):
        with self.assertRaises(UnsafeUrlError):
            fetch_image_safely("http:///path", max_bytes=1000)

    @patch("apps.imports.safe_fetch.socket.getaddrinfo")
    def test_rejects_loopback_address(self, mock_getaddrinfo):
        mock_getaddrinfo.return_value = _addrinfo("127.0.0.1")
        with self.assertRaises(UnsafeUrlError):
            fetch_image_safely("http://localhost/image.jpg", max_bytes=1000)

    @patch("apps.imports.safe_fetch.socket.getaddrinfo")
    def test_rejects_link_local_metadata_address(self, mock_getaddrinfo):
        mock_getaddrinfo.return_value = _addrinfo("169.254.169.254")
        with self.assertRaises(UnsafeUrlError):
            fetch_image_safely("http://169.254.169.254/latest/meta-data/", max_bytes=1000)

    @patch("apps.imports.safe_fetch.socket.getaddrinfo")
    def test_rejects_private_rfc1918_address(self, mock_getaddrinfo):
        mock_getaddrinfo.return_value = _addrinfo("10.0.0.5")
        with self.assertRaises(UnsafeUrlError):
            fetch_image_safely("http://internal.example/x.jpg", max_bytes=1000)

    @patch("apps.imports.safe_fetch.socket.getaddrinfo")
    def test_unresolvable_host_is_rejected(self, mock_getaddrinfo):
        mock_getaddrinfo.side_effect = socket.gaierror("no such host")
        with self.assertRaises(UnsafeUrlError):
            fetch_image_safely("http://does-not-exist.invalid/x.jpg", max_bytes=1000)

    @patch("apps.imports.safe_fetch.requests.get")
    @patch("apps.imports.safe_fetch.socket.getaddrinfo")
    def test_rejects_redirect_to_private_address(self, mock_getaddrinfo, mock_get):
        # First hop resolves public; the redirect target resolves internal —
        # both hops must be checked, not just the URL the caller passed in.
        mock_getaddrinfo.side_effect = [_addrinfo("93.184.216.34"), _addrinfo("127.0.0.1")]
        mock_get.return_value = _mock_response(
            status_code=302, is_redirect=True, headers={"Location": "http://internal.example/x.jpg"}
        )
        with self.assertRaises(UnsafeUrlError):
            fetch_image_safely("http://public.example/x.jpg", max_bytes=1000)

    @patch("apps.imports.safe_fetch.requests.get")
    @patch("apps.imports.safe_fetch.socket.getaddrinfo")
    def test_follows_redirect_to_public_address(self, mock_getaddrinfo, mock_get):
        mock_getaddrinfo.side_effect = [_addrinfo("93.184.216.34"), _addrinfo("93.184.216.35")]
        redirect = _mock_response(
            status_code=302, is_redirect=True, headers={"Location": "http://public2.example/x.jpg"}
        )
        final = _mock_response(status_code=200, chunks=[b"abc"])
        mock_get.side_effect = [redirect, final]

        data = fetch_image_safely("http://public.example/x.jpg", max_bytes=1000)

        self.assertEqual(data, b"abc")

    @patch("apps.imports.safe_fetch.requests.get")
    @patch("apps.imports.safe_fetch.socket.getaddrinfo")
    def test_oversized_download_is_rejected(self, mock_getaddrinfo, mock_get):
        mock_getaddrinfo.return_value = _addrinfo("93.184.216.34")
        mock_get.return_value = _mock_response(status_code=200, chunks=[b"x" * 2000])

        with self.assertRaises(ImageTooLargeError):
            fetch_image_safely("http://public.example/x.jpg", max_bytes=1000)

    def test_normalize_rejects_non_image_bytes(self):
        with self.assertRaises(ImageFetchError):
            normalize_image(b"not an image")

    def test_normalize_returns_a_capped_jpeg(self):
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (10, 10), "red").save(buf, "PNG")

        data, mime_type = normalize_image(buf.getvalue())

        self.assertEqual(mime_type, "image/jpeg")
        self.assertTrue(data.startswith(b"\xff\xd8"))  # JPEG magic bytes


class EnrichImageViewTests(APITestCase):
    """POST /api/import/enrich-image/ — download a webpage image, OCR it,
    then enrich it through the same pipeline as typed/selected text. Mirrors
    EnrichVoiceViewTests' structure. The SSRF/format checks themselves are
    covered by FetchImageSafelyTests above — this class only checks the
    view's own composition (quota, error-status mapping, response shape)."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)
        self.url = reverse("import-enrich-image")

    def _post(self, **overrides):
        payload = {"image_url": "https://example.com/photo.jpg", "language": "de"}
        payload.update(overrides)
        return self.client.post(self.url, payload, format="json")

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        res = self._post()
        self.assertEqual(res.status_code, 401)

    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_unsafe_url_returns_400(self, mock_fetch, mock_normalize):
        mock_fetch.side_effect = UnsafeUrlError("blocked host")

        res = self._post()

        self.assertEqual(res.status_code, 400)
        mock_normalize.assert_not_called()

    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_oversized_image_returns_413(self, mock_fetch, mock_normalize):
        mock_fetch.side_effect = ImageTooLargeError("too big")

        res = self._post()

        self.assertEqual(res.status_code, 413)
        mock_normalize.assert_not_called()

    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_invalid_image_bytes_returns_400(self, mock_fetch, mock_normalize):
        mock_fetch.return_value = b"raw"
        mock_normalize.side_effect = ImageFetchError("not an image")

        res = self._post()

        self.assertEqual(res.status_code, 400)

    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.extract_text_from_image")
    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_empty_ocr_returns_empty_proposal_with_image(
        self, mock_fetch, mock_normalize, mock_extract, mock_enrich
    ):
        mock_fetch.return_value = b"raw-bytes"
        mock_normalize.return_value = (b"jpeg-bytes", "image/jpeg")
        mock_extract.return_value = {"text": "", "kind": "word", "ok": True, "status_code": 200}

        res = self._post()

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["front"], "")
        self.assertEqual(
            res.data["image_data_url"],
            f"data:image/jpeg;base64,{base64.b64encode(b'jpeg-bytes').decode('ascii')}",
        )
        # Gemini genuinely ran and reported no text — not a service failure.
        self.assertFalse(res.data["ocr_failed"])
        mock_enrich.assert_not_called()

    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.extract_text_from_image")
    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_successful_ocr_flows_into_enrichment(
        self, mock_fetch, mock_normalize, mock_extract, mock_enrich
    ):
        mock_fetch.return_value = b"raw-bytes"
        mock_normalize.return_value = (b"jpeg-bytes", "image/jpeg")
        mock_extract.return_value = {"text": "Haus", "kind": "word", "ok": True, "status_code": 200}
        mock_enrich.return_value = {
            "card_type": "vocab", "back": "house", "reading": "", "article": "das",
            "plural": "Häuser", "example": "Das ist mein Haus.",
        }

        res = self._post(language="de", back_language="English")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["front"], "Haus")
        self.assertEqual(res.data["back"], "house")
        self.assertIn("image_data_url", res.data)
        self.assertFalse(res.data["ocr_failed"])
        # OCR runs on the normalized (already size-capped) bytes, the same
        # ones returned/stored — not the raw download.
        mock_extract.assert_called_once_with(b"jpeg-bytes", mime_type="image/jpeg", language="de")
        # kind falls back to the request's card_type ("vocab", the default)
        # when OCR's own "kind" isn't "sentence" — same as EnrichVoiceView.
        mock_enrich.assert_called_once_with("Haus", "de", "vocab", "English")

    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.extract_text_from_image")
    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_quota_consumed_exactly_once(self, mock_fetch, mock_normalize, mock_extract, mock_enrich):
        mock_fetch.return_value = b"raw-bytes"
        mock_normalize.return_value = (b"jpeg-bytes", "image/jpeg")
        mock_extract.return_value = {"text": "Haus", "kind": "word", "ok": True, "status_code": 200}
        mock_enrich.return_value = {
            "card_type": "vocab", "back": "house", "reading": "", "article": "none",
            "plural": "", "example": "",
        }

        res = self._post()

        self.assertEqual(res.status_code, 200)
        usage = AiUsage.objects.get(user=self.user, day=timezone.now().date())
        self.assertEqual(usage.count, 1)

    @patch("apps.imports.views.fetch_image_safely")
    def test_quota_still_consumed_when_url_is_blocked(self, mock_fetch):
        # AiQuotaMixin.initial() fires before post()'s body runs — matches
        # EnrichVoiceView's existing oversized-audio precedent, not a new
        # behavior introduced here.
        mock_fetch.side_effect = UnsafeUrlError("blocked host")

        self._post()

        usage = AiUsage.objects.get(user=self.user, day=timezone.now().date())
        self.assertEqual(usage.count, 1)

    @patch("apps.imports.views.fetch_image_safely")
    def test_returns_429_once_quota_exhausted(self, mock_fetch):
        AiUsage.objects.create(user=self.user, day=timezone.now().date(), count=TRIAL_DAILY_AI_LIMIT)

        res = self._post()

        self.assertEqual(res.status_code, 429)
        mock_fetch.assert_not_called()

    @patch("apps.imports.views.time.sleep")
    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.extract_text_from_image")
    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_ocr_retries_on_503_and_succeeds(
        self, mock_fetch, mock_normalize, mock_extract, mock_enrich, mock_sleep
    ):
        mock_fetch.return_value = b"raw-bytes"
        mock_normalize.return_value = (b"jpeg-bytes", "image/jpeg")
        mock_extract.side_effect = [
            {"text": "", "kind": "word", "ok": False, "status_code": 503},
            {"text": "Haus", "kind": "word", "ok": True, "status_code": 200},
        ]
        mock_enrich.return_value = {
            "card_type": "vocab", "back": "house", "reading": "", "article": "none",
            "plural": "", "example": "",
        }

        res = self._post()

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["front"], "Haus")
        self.assertFalse(res.data["ocr_failed"])
        self.assertEqual(mock_extract.call_count, 2)
        mock_sleep.assert_called_once_with(0.5)

    @patch("apps.imports.views.time.sleep")
    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.extract_text_from_image")
    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_ocr_gives_up_after_exhausting_retries(
        self, mock_fetch, mock_normalize, mock_extract, mock_enrich, mock_sleep
    ):
        mock_fetch.return_value = b"raw-bytes"
        mock_normalize.return_value = (b"jpeg-bytes", "image/jpeg")
        mock_extract.return_value = {"text": "", "kind": "word", "ok": False, "status_code": 503}

        res = self._post()

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["front"], "")
        # Distinguishes "Gemini said there's no text" from "Gemini's call
        # kept failing" — same graceful, still-200, image-still-attached
        # shape either way, just an honest flag for the caption.
        self.assertTrue(res.data["ocr_failed"])
        # 3 attempts total (1 original + 2 retries), matching the two-entry
        # backoff schedule.
        self.assertEqual(mock_extract.call_count, 3)
        self.assertEqual([c.args[0] for c in mock_sleep.call_args_list], [0.5, 1.5])
        mock_enrich.assert_not_called()

    @patch("apps.imports.views.time.sleep")
    @patch("apps.imports.views.enrich_card")
    @patch("apps.imports.views.extract_text_from_image")
    @patch("apps.imports.views.normalize_image")
    @patch("apps.imports.views.fetch_image_safely")
    def test_ocr_429_is_not_retried(self, mock_fetch, mock_normalize, mock_extract, mock_enrich, mock_sleep):
        mock_fetch.return_value = b"raw-bytes"
        mock_normalize.return_value = (b"jpeg-bytes", "image/jpeg")
        mock_extract.return_value = {"text": "", "kind": "word", "ok": False, "status_code": 429}

        res = self._post()

        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["ocr_failed"])
        # 429 means "slow down," not "try again in half a second" — a
        # single attempt, no sleep, no retry.
        mock_extract.assert_called_once()
        mock_sleep.assert_not_called()
        mock_enrich.assert_not_called()


@override_settings(GEMINI_API_KEY="test-key")
class ExtractTextFromImageTests(TestCase):
    """extract_text_from_image: photo bytes are sent to Gemini via inline_data
    (no separate OCR service or preprocessing step) and the parsed text/kind
    drive the Telegram photo lookup; every failure mode degrades "text"/
    "kind" to ""/"word" exactly as before. "ok"/"status_code" are additive —
    Telegram's own callers only read "text"/"kind" and are unaffected; they
    exist so a caller like EnrichImageView can tell a genuine "no text found"
    apart from "the Gemini call itself failed" and decide whether to retry."""

    @patch("requests.post")
    def test_posts_inline_image_and_parses_word(self, mock_post):
        mock_post.return_value = _gemini_response('{"text": "Haus", "kind": "word"}')

        result = extract_text_from_image(b"\x00image", mime_type="image/jpeg", language="de")

        self.assertEqual(result, {"text": "Haus", "kind": "word", "ok": True, "status_code": 200})
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("test-key", args[0])
        parts = kwargs["json"]["contents"][0]["parts"]
        self.assertIn("German", parts[0]["text"])
        self.assertEqual(parts[1]["inline_data"]["mime_type"], "image/jpeg")
        self.assertEqual(
            parts[1]["inline_data"]["data"], base64.b64encode(b"\x00image").decode("ascii")
        )

    @patch("requests.post")
    def test_parses_sentence_kind(self, mock_post):
        mock_post.return_value = _gemini_response('{"text": "Ich gehe ins Kino.", "kind": "sentence"}')

        result = extract_text_from_image(b"image", mime_type="image/jpeg")

        self.assertEqual(
            result, {"text": "Ich gehe ins Kino.", "kind": "sentence", "ok": True, "status_code": 200}
        )

    @patch("requests.post")
    def test_skips_the_call_when_unconfigured(self, mock_post):
        with self.settings(GEMINI_API_KEY=""):
            self.assertEqual(
                extract_text_from_image(b"image"),
                {"text": "", "kind": "word", "ok": False, "status_code": None},
            )
        mock_post.assert_not_called()

    @patch("requests.post")
    def test_skips_the_call_without_image(self, mock_post):
        self.assertEqual(
            extract_text_from_image(b""), {"text": "", "kind": "word", "ok": False, "status_code": None}
        )
        mock_post.assert_not_called()

    @patch("requests.post")
    def test_network_failure_degrades_to_empty(self, mock_post):
        mock_post.side_effect = Exception("timeout")

        self.assertEqual(
            extract_text_from_image(b"image"), {"text": "", "kind": "word", "ok": False, "status_code": None}
        )

    @patch("requests.post")
    def test_missing_text_field_degrades_to_empty(self, mock_post):
        # _extract_json_object degrades unparseable content to {} rather than
        # raising, so this is Gemini genuinely answering with nothing usable
        # — "ok" is True (a completed round-trip), not a call failure.
        mock_post.return_value = _gemini_response("not json at all")

        self.assertEqual(
            extract_text_from_image(b"image"), {"text": "", "kind": "word", "ok": True, "status_code": 200}
        )

    @patch("requests.post")
    def test_http_error_reports_status_code(self, mock_post):
        # A real HTTPError (e.g. from res.raise_for_status()) carries its
        # response's status code through — this is what a caller like
        # EnrichImageView's retry loop keys its retry-or-not decision on.
        response = Mock(status_code=503)
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
        mock_post.return_value = response

        result = extract_text_from_image(b"image")

        self.assertEqual(result, {"text": "", "kind": "word", "ok": False, "status_code": 503})

    @patch("requests.post")
    def test_http_error_429_reports_status_code(self, mock_post):
        response = Mock(status_code=429)
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
        mock_post.return_value = response

        result = extract_text_from_image(b"image")

        self.assertEqual(result, {"text": "", "kind": "word", "ok": False, "status_code": 429})


class CleanConjugationsTests(TestCase):
    """German tense labels drift ("Präsens (er/sie/es)", "Partizip II"), which
    makes every verb card look slightly different. _clean_conjugations maps them
    onto a canonical ladder; other languages are passed through untouched."""

    def _rows(self, *tenses):
        return [{"tense": t, "form": "f", "meaning": "m"} for t in tenses]

    def test_normalises_and_orders_german_labels(self):
        rows = _clean_conjugations(self._rows("Partizip II", "Präsens (er/sie/es)", "Infinitiv"), "de")

        self.assertEqual([r["tense"] for r in rows], ["Infinitiv", "Präsens", "Perfekt"])

    def test_drops_duplicates_keeping_the_first(self):
        rows = [
            {"tense": "Präsens", "form": "er macht", "meaning": "he makes"},
            {"tense": "Präsens - 3rd person", "form": "er tut", "meaning": "he does"},
        ]

        self.assertEqual(_clean_conjugations(rows, "de"), [rows[0]])

    def test_keeps_an_unrecognised_label_after_the_canonical_ones(self):
        rows = _clean_conjugations(self._rows("Plusquamperfekt", "Präsens"), "de")

        self.assertEqual([r["tense"] for r in rows], ["Präsens", "Plusquamperfekt"])

    def test_leaves_other_languages_alone(self):
        rows = self._rows("past participle", "base form")

        self.assertEqual(_clean_conjugations(rows, "en"), rows)

    def test_drops_fully_empty_rows_and_non_dicts(self):
        rows = [{"tense": "", "form": "", "meaning": ""}, "nope", {"tense": "Präsens", "form": "er macht", "meaning": "x"}]

        self.assertEqual([r["tense"] for r in _clean_conjugations(rows, "de")], ["Präsens"])


@override_settings(GEMINI_API_KEY="test-key")
class EnrichCardTypeDetectionTests(TestCase):
    """enrich_card classifies the word itself — the card_type the caller sends
    is only a hint, so "kompliziert" comes back as an adjective, not vocab."""

    @patch("requests.post")
    def test_returns_the_detected_part_of_speech(self, mock_post):
        mock_post.return_value = _gemini_response(
            '{"card_type": "adjective", "back": "complicated", "reading": "", '
            '"article": "none", "plural": "", "example": ""}'
        )

        result = enrich_card("kompliziert", "de", "vocab")

        self.assertEqual(result["card_type"], "adjective")

    @patch("requests.post")
    def test_falls_back_to_the_callers_type_when_the_answer_is_unusable(self, mock_post):
        mock_post.return_value = _gemini_response(
            '{"card_type": "Adjektiv", "back": "complicated", "reading": "", '
            '"article": "none", "plural": "", "example": ""}'
        )

        result = enrich_card("kompliziert", "de", "sentence")

        self.assertEqual(result["card_type"], "sentence")


class ParseSynonymsTests(APITestCase):
    """"=" in pasted import text joins synonyms of one term."""

    def test_fallback_splits_synonyms_and_back(self):
        from .gemini import _parse_fallback

        cards = _parse_fallback(
            "anfangen = beginnen = starten : شروع کردن\nder Tisch - table = desk\nHaus",
            "de",
        )
        self.assertEqual(len(cards), 3)
        self.assertEqual(cards[0]["front"], "anfangen")
        self.assertEqual(cards[0]["synonyms"], ["beginnen", "starten"])
        self.assertEqual(cards[0]["back"], "شروع کردن")
        self.assertEqual(cards[0]["language"], "de")
        self.assertEqual(cards[1]["back"], "table, desk")
        self.assertEqual((cards[1]["front"], cards[1]["article"]), ("Tisch", "der"))
        self.assertEqual(cards[1]["synonyms"], [])
        self.assertEqual(cards[2]["front"], "Haus")

    def test_normalise_splits_leftover_equals_and_strips_articles(self):
        from .gemini import _normalise

        card = _normalise(
            {"front": "Anfang = der Beginn", "synonyms": ["der Start", "Anfang"], "back": "start = beginning"},
            "de",
        )
        self.assertEqual(card["front"], "Anfang")
        self.assertEqual(card["synonyms"], ["der Beginn", "der Start"])
        self.assertEqual(card["back"], "start, beginning")
        self.assertEqual(card["card_type"], "vocab")

    @override_settings(GEMINI_API_KEY="")
    def test_view_passes_back_language_and_returns_synonyms(self):
        user = User.objects.create_user(email="parse-syn@example.com")
        self.client.force_authenticate(user)
        res = self.client.post(
            "/api/import/parse/",
            {"text": "schnell = rasch : تند", "language": "de", "back_language": "Persian"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.data["cards"][0]["synonyms"], ["rasch"])


class ParseGeminiFailureTests(TestCase):
    """A rejected key (403) must fall back visibly: logged, and flagged in
    `source` so the import page can warn instead of silently leaving backs empty."""

    WORDS = (
        "programmieren\nProgrammierer/in\n"
        "überhaupt nicht = auf keinen Fall : به هیچ وجه / هرگز\n"
        "wir versuchen : we try\nGartenarbeit\nHolzschnitzerei\nSchnitzen \n"
        "Tischler/in\nHolzhandwerk\ndie Werkstatt\n"
    )

    @override_settings(GEMINI_API_KEY="k")
    @patch("apps.imports.gemini.requests.post")
    def test_forbidden_key_falls_back_and_logs(self, mock_post):
        from .gemini import parse_text

        resp = Mock(status_code=403)
        resp.json.return_value = {"error": {"status": "PERMISSION_DENIED", "message": "Permission denied on the service."}}
        resp.raise_for_status.side_effect = requests.HTTPError("403", response=resp)
        mock_post.return_value = resp

        with self.assertLogs("apps.imports.gemini", level="WARNING") as logs:
            result = parse_text(self.WORDS, "de", "Persian")
        self.assertEqual(result["source"], "fallback:HTTPError")
        self.assertIn("PERMISSION_DENIED", logs.output[0])
        cards = result["cards"]
        self.assertEqual(len(cards), 10)
        self.assertEqual(cards[2]["front"], "überhaupt nicht")
        self.assertEqual(cards[2]["synonyms"], ["auf keinen Fall"])
        self.assertEqual(cards[2]["back"], "به هیچ وجه / هرگز")
        self.assertEqual((cards[9]["front"], cards[9]["article"]), ("Werkstatt", "die"))


class SynonymGenderTests(TestCase):
    """Noun synonyms keep their own article; ",-en" is plural notation."""

    LINE = "die Besprechung,-en = die Sitzung,-en = das meeting"

    def test_fallback_keeps_each_synonyms_article(self):
        from .gemini import _parse_fallback

        card = _parse_fallback(self.LINE, "de")[0]
        self.assertEqual((card["article"], card["front"]), ("die", "Besprechung"))
        self.assertEqual(card["plural"], "die Besprechungen")
        self.assertEqual(card["synonyms"], ["die Sitzung", "das meeting"])

    def test_normalise_strips_notation_and_lowercases_articles(self):
        from .gemini import _normalise

        card = _normalise(
            {"front": "die Besprechung,-en", "synonyms": ["Die Sitzung,-en", "das Meeting", "Besprechung"]},
            "de",
        )
        self.assertEqual((card["article"], card["front"]), ("die", "Besprechung"))
        self.assertEqual(card["plural"], "die Besprechungen")
        self.assertEqual(card["synonyms"], ["die Sitzung", "das Meeting"])

    def test_plural_notation(self):
        from .gemini import split_plural_notation

        self.assertEqual(split_plural_notation("Tisch, -e"), ("Tisch", "Tische"))
        self.assertEqual(split_plural_notation("Haus, ¨-er"), ("Haus", "Häuser"))
        self.assertEqual(split_plural_notation("Lehrer,-"), ("Lehrer", "Lehrer"))
        self.assertEqual(split_plural_notation("Mutter,¨"), ("Mutter", "Mütter"))
        self.assertEqual(split_plural_notation("Werkstatt"), ("Werkstatt", ""))


class SentenceGendersParseTests(TestCase):
    """German sentence cards come out of the import already coloured: the
    parse call returns per-noun genders (same shape as analyze_german)."""

    def test_sentence_keeps_noun_genders_and_vocab_does_not(self):
        from .gemini import _normalise

        nouns = [
            {"noun": "Deutsch", "gender": "das", "article": "", "case": "Akkusativ",
             "reason": "Direct object of lernen", "trigger": "lernen"},
            {"noun": "Behördengänge", "gender": "plural", "case": "Akkusativ"},
            {"noun": "Quatsch", "gender": "den"},  # not a dictionary gender -> dropped
        ]
        sent = _normalise({
            "card_type": "sentence",
            "front": "Ich muss Deutsch lernen, um Behördengänge zu erledigen.",
            "genders": nouns,
        }, "de")
        self.assertEqual([g["noun"] for g in sent["genders"]], ["Deutsch", "Behördengänge"])
        self.assertEqual(sent["genders"][0]["case"], "Akkusativ")
        self.assertEqual(sent["genders"][1]["gender"], "plural")

        vocab = _normalise({"card_type": "vocab", "front": "Werkstatt", "genders": nouns}, "de")
        self.assertEqual(vocab["genders"], [])
        english = _normalise({"card_type": "sentence", "front": "I go home.", "genders": nouns}, "en")
        self.assertEqual(english["genders"], [])


class ParseLanguageAwareTests(TestCase):
    """An English deck must never get German articles / plurals / genders."""

    def test_english_cards_drop_german_fields_even_if_model_returns_them(self):
        from .gemini import _normalise

        card = _normalise(
            {"front": "table", "back": "میز", "article": "der", "plural": "die Tische",
             "synonyms": ["der desk"], "genders": [{"noun": "table", "gender": "der"}]},
            "en",
        )
        self.assertEqual(card["language"], "en")
        self.assertEqual(card["article"], "none")
        self.assertEqual(card["plural"], "")
        self.assertEqual(card["genders"], [])
        self.assertEqual(card["front"], "table")

    def test_unknown_deck_language_uses_per_card_language(self):
        from .gemini import _normalise

        de = _normalise({"language": "de", "front": "Tisch", "article": "der"}, "")
        en = _normalise({"language": "en", "front": "table", "article": "der"}, "")
        self.assertEqual((de["language"], de["article"]), ("de", "der"))
        self.assertEqual((en["language"], en["article"]), ("en", "none"))

    def test_english_prompt_has_no_german_noun_rules(self):
        from .gemini import _parse_prompt

        en = _parse_prompt("table", "en", "Persian")
        self.assertIn('"article": always "none"', en)
        self.assertNotIn("Besprechung", en)
        self.assertNotIn('"language":', en)
        de = _parse_prompt("Tisch", "de", "Persian")
        self.assertIn('"der","die","das","plural"', de)
        auto = _parse_prompt("Tisch", "", "Persian")
        self.assertIn('"language": the language of the front', auto)


class PerfektCardTests(TestCase):
    """"kaufen — habe…gekauft" lines become Perfekt cards: front = the verb,
    back = its normalised Perfekt form."""

    LIST = (
        "trinken — habe…getrunken\n"
        "an.rufen — habe…angerufen\n"
        "gehen — bin … gegangen\n"
        "der Tisch — table\n"
        "kaufen — to buy\n"
    )

    def test_format_perfekt(self):
        from .gemini import format_perfekt

        self.assertEqual(format_perfekt("habe…getrunken"), "habe … getrunken")
        self.assertEqual(format_perfekt("bin ... gegangen"), "bin … gegangen")
        self.assertEqual(format_perfekt("Hat gemacht."), "hat … gemacht")
        self.assertEqual(format_perfekt("to buy"), "")
        self.assertEqual(format_perfekt("has bought"), "")
        self.assertEqual(format_perfekt("habe"), "")

    @override_settings(GEMINI_API_KEY="")
    def test_offline_parser_detects_perfekt_lines(self):
        from .gemini import parse_text

        cards = parse_text(self.LIST, "de")["cards"]
        self.assertEqual(
            [(c["card_type"], c["front"], c["back"]) for c in cards],
            [
                ("perfekt", "trinken", "habe … getrunken"),
                ("perfekt", "an.rufen", "habe … angerufen"),
                ("perfekt", "gehen", "bin … gegangen"),
                ("vocab", "Tisch", "table"),
                ("vocab", "kaufen", "to buy"),
            ],
        )

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post")
    def test_gemini_verb_with_perfekt_back_becomes_perfekt(self, mock_post):
        from .gemini import parse_text

        mock_post.return_value = _gemini_response(
            '[{"card_type": "verb", "front": "kaufen", "back": "habe...gekauft", '
            '"reading": "ˈkaʊ̯fn̩", "article": "none", "plural": "", '
            '"example": "Ich habe Brot gekauft.", "notes": "to buy", "tags": []}]'
        )
        [card] = parse_text("kaufen — habe…gekauft", "de")["cards"]
        self.assertEqual(card["card_type"], "perfekt")
        self.assertEqual(card["back"], "habe … gekauft")
        self.assertEqual(card["reading"], "")
        self.assertEqual(card["example"], "Ich habe Brot gekauft.")
        self.assertEqual(card["notes"], "to buy")

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post")
    def test_enrich_perfekt_returns_the_perfekt_form(self, mock_post):
        mock_post.return_value = _gemini_response(
            '{"back": "bin…gefahren", "example": "Ich bin nach Berlin gefahren.", "notes": "to drive"}'
        )
        result = enrich_card("fahren", "de", "perfekt")
        self.assertEqual(result["card_type"], "perfekt")
        self.assertEqual(result["back"], "bin … gefahren")
        self.assertEqual(result["notes"], "to drive")

    def test_perfekt_card_has_no_reverse(self):
        from apps.cards.models import Card, CardType

        self.assertFalse(Card(card_type=CardType.PERFEKT).wants_reverse())


class GrammarHintTests(APITestCase):
    """"Ich komme zu dir. (zu + Person)": the parenthetical is a grammar hint —
    moved off the front onto the card's grammar_hints with an explanation."""

    def test_split_grammar_hints(self):
        from .gemini import split_grammar_hints

        self.assertEqual(
            split_grammar_hints("Ich komme zu dir. (zu + Person)"),
            ("Ich komme zu dir.", ["zu + Person"]),
        )
        # No whitespace before "(" -> part of the word, not a hint.
        self.assertEqual(split_grammar_hints("Programmierer(in)"), ("Programmierer(in)", []))

    @override_settings(GEMINI_API_KEY="")
    def test_offline_parser_moves_hints_to_the_back(self):
        from .gemini import parse_text

        cards = parse_text(
            "Ich komme zu dir. (zu + Person)\n"
            "Ich gehe zum Arzt. (Dativ: zu + dem) — I go to the doctor\n",
            "de",
        )["cards"]
        self.assertEqual(cards[0]["front"], "Ich komme zu dir.")
        self.assertEqual(cards[0]["card_type"], "sentence")
        self.assertEqual(cards[0]["grammar_hints"], [{"pattern": "zu + Person", "explanation": ""}])
        # The ":" inside the parentheses is not a front/back separator.
        self.assertEqual(cards[1]["front"], "Ich gehe zum Arzt.")
        self.assertEqual(cards[1]["back"], "I go to the doctor")
        self.assertEqual(cards[1]["grammar_hints"][0]["pattern"], "Dativ: zu + dem")

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post")
    def test_gemini_hints_kept_and_leftovers_moved(self, mock_post):
        from .gemini import parse_text

        mock_post.return_value = _gemini_response(
            '[{"card_type": "sentence", "front": "Ich komme zu dir. (zu + Person)", '
            '"back": "I am coming to you.", "grammar_hints": [{"pattern": "zu + Person", '
            '"explanation": "zu + a person: going to someone; zu takes the Dativ."}]}]'
        )
        [card] = parse_text("Ich komme zu dir. (zu + Person)", "de")["cards"]
        self.assertEqual(card["front"], "Ich komme zu dir.")
        self.assertEqual(
            card["grammar_hints"],
            [{"pattern": "zu + Person", "explanation": "zu + a person: going to someone; zu takes the Dativ."}],
        )

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post")
    def test_enrich_view_explains_hints(self, mock_post):
        mock_post.side_effect = [
            _gemini_response('{"card_type": "sentence", "back": "I am coming to you.", "reading": "", '
                             '"article": "none", "plural": "", "example": ""}'),
            _gemini_response('{"explanations": ["zu + a person = to someone (Dativ)"]}'),
        ]
        user = get_user_model().objects.create_user(email="hint@example.test")
        self.client.force_authenticate(user)
        res = self.client.post(
            "/api/import/enrich/",
            {"front": "Ich komme zu dir. (zu + Person)", "language": "de", "card_type": "sentence"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["front"], "Ich komme zu dir.")
        self.assertEqual(
            res.data["grammar_hints"], [{"pattern": "zu + Person", "explanation": "zu + a person = to someone (Dativ)"}]
        )

    def test_bulk_create_saves_hints(self):
        from apps.cards.models import Card
        from apps.decks.models import Deck, DeckConfig

        user = get_user_model().objects.create_user(email="bulk@example.test")
        config = DeckConfig.objects.create(user=user, name="Default")
        deck = Deck.objects.create(user=user, name="D", language="de", config=config)
        self.client.force_authenticate(user)
        res = self.client.post("/api/cards/bulk/", {"deck": deck.id, "cards": [{
            "card_type": "sentence", "front": "Ich komme zu dir.", "back": "I come to you.",
            "grammar_hints": [{"pattern": "zu + Person", "explanation": "x"}, "junk"],
        }]}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(Card.objects.get(deck=deck).grammar_hints, [{"pattern": "zu + Person", "explanation": "x"}])


class ZuInfinitiveTests(APITestCase):
    """"Es ist wichtig, regelmäßig zu üben.": the import names the
    zu + Infinitiv structure on the card's back, hint in the text or not."""

    def test_finds_the_structure(self):
        from .zu_infinitive import find_zu_infinitive

        cases = {
            "Es ist wichtig, regelmäßig zu üben.": ("", "", "üben"),
            "Ich habe vergessen, dich anzurufen.": ("", "an", "rufen"),
            "Ich versuche, früher aufzustehen.": ("", "auf", "stehen"),
            "Hast du Lust, mir zuzuhören?": ("", "zu", "hören"),
            "Ich lerne Deutsch, um in Berlin zu arbeiten.": ("um", "", "arbeiten"),
            "Er geht, ohne etwas zu sagen.": ("ohne", "", "sagen"),
            "Statt zu lernen, schläft er.": ("statt", "", "lernen"),
            "Ich habe viel zu tun.": ("", "", "tun"),
            "Deutsch zu lernen ist nicht schwer.": ("", "", "lernen"),
            "Ich versuche, um acht Uhr aufzustehen.": ("", "auf", "stehen"),
            "Ich habe vor, um sechs Uhr aufzustehen.": ("", "auf", "stehen"),
            "Es ist schön, ohne Stress zu leben.": ("ohne", "", "leben"),
        }
        for sentence, (opener, prefix, verb) in cases.items():
            with self.subTest(sentence):
                self.assertEqual(
                    find_zu_infinitive(sentence), {"opener": opener, "prefix": prefix, "verb": verb}
                )

    def test_leaves_other_uses_of_zu_alone(self):
        from .zu_infinitive import find_zu_infinitive

        for sentence in (
            "Ich komme zu dir.", "Ich gehe zu ihnen.", "Ich bin zu Hause.", "Du kommst zu selten.",
            "Er spricht zu den Kindern.", "Mach bitte die Tür zu.", "Das ist zu teuer.",
            "Ich muss heute lernen.", "Ich will Zucker hinzufügen.", "Sie ist nett zu kleinen Kindern.",
        ):
            with self.subTest(sentence):
                self.assertIsNone(find_zu_infinitive(sentence))

    @override_settings(GEMINI_API_KEY="")
    def test_import_names_the_structure_without_a_hint(self):
        from .gemini import parse_text

        plain, sep, purpose, other = parse_text(
            "Es ist wichtig, regelmäßig zu üben.\n"
            "Ich habe vergessen, dich anzurufen.\n"
            "Ich lerne Deutsch, um in Berlin zu arbeiten.\n"
            "Ich muss regelmäßig üben.\n",
            "de", "Persian",
        )["cards"]
        self.assertEqual(plain["grammar_hints"][0]["pattern"], "zu + Infinitiv")
        self.assertIn("آخر جمله", plain["grammar_hints"][0]["explanation"])
        self.assertIn("an + zu + rufen", sep["grammar_hints"][0]["explanation"])
        self.assertEqual(purpose["grammar_hints"][0]["pattern"], "um … zu + Infinitiv")
        self.assertEqual(other["grammar_hints"], [])
        # A deck whose language is left on "detect automatically".
        [auto] = parse_text("Es ist wichtig, regelmäßig zu üben.", "")["cards"]
        self.assertEqual(auto["grammar_hints"][0]["pattern"], "zu + Infinitiv")
        [english] = parse_text("I want to learn German, too.", "en")["cards"]
        self.assertEqual(english["grammar_hints"], [])

    @override_settings(GEMINI_API_KEY="")
    def test_learners_own_hint_wins(self):
        from .gemini import parse_text

        [card] = parse_text("Es ist wichtig, regelmäßig zu üben. (es ist + Adjektiv + zu + Infinitiv)", "de")["cards"]
        self.assertEqual([h["pattern"] for h in card["grammar_hints"]], ["es ist + Adjektiv + zu + Infinitiv"])
        self.assertTrue(card["grammar_hints"][0]["explanation"])

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post")
    def test_gemini_import_and_translate_button(self, mock_post):
        from .gemini import parse_text

        mock_post.return_value = _gemini_response(
            '[{"card_type": "sentence", "front": "Er geht, ohne etwas zu sagen.", "back": "He leaves.", '
            '"grammar_hints": []}]'
        )
        [card] = parse_text("Er geht, ohne etwas zu sagen.", "de")["cards"]
        self.assertEqual(card["grammar_hints"][0]["pattern"], "ohne … zu + Infinitiv")

        mock_post.return_value = _gemini_response('{"card_type": "sentence", "back": "I forgot to call you."}')
        user = get_user_model().objects.create_user(email="zu@example.test")
        self.client.force_authenticate(user)
        res = self.client.post(
            "/api/import/enrich/",
            {"front": "Ich habe vergessen, dich anzurufen.", "language": "de", "card_type": "sentence"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["grammar_hints"][0]["pattern"], "zu + Infinitiv")


class ConnectorCardTests(APITestCase):
    """"Ich bin müde. Deshalb gehe ich früh schlafen. (deshalb = Position 1,
    Verb gehe = Position 2)": a word-order annotation makes a connector card
    whose front asks to join the two clauses."""

    TEXT = (
        "Ich bin müde, aber ich gehe trotzdem ins Fitnessstudio. (aber = Position 0, Verb gehe = Position 2)\n"
        "Ich bin müde. Deshalb gehe ich früh schlafen. (deshalb = Position 1, Verb gehe = Position 2)\n"
        "Ich frühstücke und dann gehe ich zur Arbeit. (dann = Position 1, Verb gehe = Position 2)\n"
        "Wenn ich Zeit habe, besuche ich meine Freunde. (wenn = Nebensatz, Verb habe am Ende)\n"
        "Ich bin glücklich, wenn die Sonne scheint. (wenn = Nebensatz, Verb scheint am Ende)\n"
        "Ich komme zu dir. (zu + Person)\n"
    )

    def test_parse_annotation(self):
        from apps.cards.word_order import parse_annotation

        self.assertEqual(
            parse_annotation("aber = Position 0, Verb gehe = Position 2"),
            {"group": "pos0", "connector": "aber", "verb": "gehe"},
        )
        self.assertEqual(
            parse_annotation("weil = Nebensatz, Verb bin am Ende"),
            {"group": "sub", "connector": "weil", "verb": "bin"},
        )
        self.assertEqual(parse_annotation("deshalb = Pos. 1")["group"], "pos1")
        self.assertIsNone(parse_annotation("zu + Person"))
        self.assertIsNone(parse_annotation("Dativ: zu + dem"))

    @override_settings(GEMINI_API_KEY="")
    def test_offline_parser_builds_connector_cards(self):
        from .gemini import parse_text

        cards = parse_text(self.TEXT, "de")["cards"]
        self.assertEqual([c["card_type"] for c in cards], ["connector"] * 5 + ["sentence"])
        aber, deshalb, dann, wenn1, wenn2, plain = cards
        self.assertEqual(aber["front"], "Ich bin müde, aber ich gehe trotzdem ins Fitnessstudio.")
        self.assertEqual(aber["grammar_hints"], [])
        self.assertEqual(
            aber["word_order"],
            {"group": "pos0", "connector": "aber", "verb": "gehe", "clause1": "Ich bin müde.",
             "clause2": "Ich gehe trotzdem ins Fitnessstudio.", "join": "aber"},
        )
        # Position 1 / Nebensatz clauses are put back into plain word order.
        self.assertEqual(deshalb["word_order"]["clause2"], "Ich gehe früh schlafen.")
        self.assertEqual(
            (dann["word_order"]["clause1"], dann["word_order"]["join"], dann["word_order"]["clause2"]),
            ("Ich frühstücke.", "und dann", "Ich gehe zur Arbeit."),
        )
        self.assertEqual(
            (wenn1["word_order"]["clause1"], wenn1["word_order"]["clause2"]),
            ("Ich besuche meine Freunde.", "Ich habe Zeit."),
        )
        self.assertEqual(wenn2["word_order"]["clause2"], "Die Sonne scheint.")
        # An ordinary hint stays a grammar hint.
        self.assertEqual(plain["grammar_hints"], [{"pattern": "zu + Person", "explanation": ""}])
        self.assertEqual(plain["word_order"], {})

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post")
    def test_gemini_clauses_kept_and_annotation_wins(self, mock_post):
        from .gemini import parse_text

        # The model typed it as a plain sentence and dropped the annotation
        # into grammar_hints with a wrong verb in its own word_order.
        mock_post.return_value = _gemini_response(
            '[{"card_type": "connector", "front": "Ich bin müde. Deshalb gehe ich früh schlafen.", '
            '"back": "خسته‌ام. برای همین زود می‌خوابم.", "grammar_hints": [], '
            '"word_order": {"group": "pos0", "connector": "deshalb", "verb": "ich", '
            '"clause1": "Ich bin müde.", "clause2": "Ich gehe früh ins Bett."}},'
            '{"card_type": "sentence", "front": "Es regnet. Deshalb nehme ich einen Regenschirm mit.", '
            '"back": "باران می‌آید.", "grammar_hints": [{"pattern": '
            '"deshalb = Position 1, Verb nehme = Position 2", "explanation": "…"}]}]'
        )
        text = (
            "Ich bin müde. Deshalb gehe ich früh schlafen. (deshalb = Position 1, Verb gehe = Position 2)\n"
            "Es regnet. Deshalb nehme ich einen Regenschirm mit. (deshalb = Position 1, Verb nehme = Position 2)\n"
        )
        first, second = parse_text(text, "de", "Persian")["cards"]
        self.assertEqual(first["card_type"], "connector")
        self.assertEqual(first["word_order"]["group"], "pos1")
        self.assertEqual(first["word_order"]["verb"], "gehe")
        self.assertEqual(first["word_order"]["clause2"], "Ich gehe früh ins Bett.")  # the AI's clause
        self.assertEqual(second["card_type"], "connector")
        # The word-order annotation is gone; "mitnehmen" is explained instead.
        self.assertEqual([h["pattern"] for h in second["grammar_hints"]], ["mit + nehmen"])
        self.assertEqual(second["word_order"]["clause2"], "Ich nehme einen Regenschirm mit.")

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post")
    def test_connector_without_word_order_falls_back_to_sentence(self, mock_post):
        from .gemini import parse_text

        mock_post.return_value = _gemini_response(
            '[{"card_type": "connector", "front": "Ich weiß es nicht.", "back": "نمی‌دانم."}]'
        )
        [card] = parse_text("Ich weiß es nicht.", "de")["cards"]
        self.assertEqual(card["card_type"], "sentence")
        self.assertEqual(card["word_order"], {})

    def test_bulk_create_keeps_and_completes_word_order(self):
        from apps.cards.models import Card
        from apps.decks.models import Deck, DeckConfig

        user = get_user_model().objects.create_user(email="conn@example.com")
        cfg, _ = DeckConfig.objects.get_or_create(user=user, name="Default")
        deck = Deck.objects.create(user=user, name="K", config=cfg, language="de")
        self.client.force_authenticate(user)
        res = self.client.post(
            "/api/cards/bulk/",
            {"deck": deck.id, "cards": [{
                "card_type": "connector", "front": "Ich bleibe zu Hause, weil ich krank bin.",
                "back": "در خانه می‌مانم، چون مریضم.",
                "word_order": {"group": "sub", "connector": "weil", "verb": "bin"},
            }]},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        card = Card.objects.get(deck=deck)
        self.assertEqual(card.card_type, "connector")
        self.assertEqual(card.word_order["clause1"], "Ich bleibe zu Hause.")
        self.assertEqual(card.word_order["clause2"], "Ich bin krank.")


class AnkiRepeatTests(APITestCase):
    """Uploading a package again skips the notes a deck already has and leaves
    their progress alone."""

    def _upload(self, *notes):
        from django.core.files.uploadedfile import SimpleUploadedFile

        base = {"deck": "Deutsch", "kind": "basic", "two_sided": False, "back": "x", "tags": [], "cards": [{}]}
        parsed = {"crt": 0, "truncated": False, "notes": [{**base, **n} for n in notes]}
        with patch("apps.imports.views.anki.parse_apkg", return_value=parsed):
            res = self.client.post(
                "/api/import/anki/", {"file": SimpleUploadedFile("d.apkg", b"x")}, format="multipart"
            )
        self.assertEqual(res.status_code, 201, res.content)
        return res.data["notes"], res.data["repeated"]

    def setUp(self):
        self.user = get_user_model().objects.create_user(email="anki-repeat@example.com")
        self.client.force_authenticate(self.user)

    def test_known_notes_are_skipped_and_keep_their_progress(self):
        from apps.cards.models import Card

        tisch = {"front": "der Tisch", "two_sided": True, "cards": [{}, {}]}
        self.assertEqual(self._upload(tisch), (1, 0))
        Card.objects.update(state="review", interval_days=30, reps=5)
        self.assertEqual(self._upload(tisch, {"front": "der Stuhl"}), (1, 1))
        cards = Card.objects.filter(deck__user=self.user, front="der Tisch")
        self.assertEqual(
            list(cards.values_list("state", "interval_days", "lapses")), [("review", 30, 0)] * 2
        )
        self.assertEqual(self._upload({**tisch, "deck": "Other"}), (1, 0))

    def test_same_front_inside_a_package_and_picture_notes(self):
        self.assertEqual(self._upload({"front": "Bank", "back": "a"}, {"front": "Bank", "back": "b"}), (2, 0))
        self.assertEqual(self._upload({"front": "(image)", "back": "Hund"}), (1, 0))
        self.assertEqual(
            self._upload({"front": "(image)", "back": "Hund"}, {"front": "(image)", "back": "Katze"}), (1, 1)
        )


class SeparableVerbTests(APITestCase):
    """"aufmachen" / "Mach das Fenster auf.": the card's back shows the two
    halves of the verb and what the prefix adds."""

    def test_finds_the_verb(self):
        from .separable_verbs import find_separable_verb

        cases = {
            "Mach bitte das Fenster auf!": "auf machen",
            "Er hat das Fenster aufgemacht.": "auf machen",
            "Vergiss nicht, das Licht anzumachen.": "an machen",
            "Ich weiß, dass der Zug um acht ankommt.": "an kommen",
            "Wann fängt der Film an?": "an fangen",
            "Ich nehme an einem Kurs teil.": "teil nehmen",
            "Wir haben uns in Wien kennengelernt.": "kennen lernen",
            "Ich muss den Termin absagen.": "ab sagen",
            "Er schließt die Tür ab.": "ab schließen",
            "Er geht nach Hause und schläft ein.": "ein schlafen",
            "Ich kaufe Brot und Milch ein.": "ein kaufen",
            "Aufstehen!": "auf stehen",
            "Komm rein, die Tür ist offen!": "rein kommen",
        }
        for text, halves in cases.items():
            with self.subTest(text):
                prefix, base = halves.split()
                self.assertEqual(find_separable_verb(text), {"prefix": prefix, "base": base})
        for text in ("sich anziehen", "anmachen", "das Licht anmachen", "Anmachen", "an|machen", "anziehen (etw.)"):
            with self.subTest(text):
                self.assertEqual(find_separable_verb(text, sentence=False)["prefix"], "an")

    def test_leaves_other_words_alone(self):
        from .separable_verbs import find_separable_verb

        for text in (
            "Sie übersetzt den Text.", "Ich wiederhole den Satz.", "Ich verstehe dich.", "Ich antworte dir.",
            "Die Tür ist zu.", "Das Licht ist an.", "Ich warte auf dich.", "Wir essen zusammen.",
            "Der Anfang war schwer.", "Der Vorstand kommt.", "Ich gehe zu Fuß.", "Das ist ein Zufall.",
            "Ich lebe da.", "Er hat eine Einladung bekommen.", "Der Aufzug ist kaputt.",
        ):
            with self.subTest(text):
                self.assertIsNone(find_separable_verb(text))
        for text in ("übersetzen", "wiederholen", "antworten", "danken", "teilen", "heiraten", "Vorstellung", "umgeben"):
            with self.subTest(text):
                self.assertIsNone(find_separable_verb(text, sentence=False))

    @override_settings(GEMINI_API_KEY="")
    def test_import_explains_the_halves(self):
        from .gemini import parse_text

        listed, other, both = parse_text(
            "aufmachen — باز کردن\nanzeigen — نشان دادن\nIch habe vergessen, dich anzurufen.", "de", "Persian"
        )["cards"]
        self.assertEqual(listed["grammar_hints"][0]["pattern"], "auf + machen")
        self.assertIn("برعکسِ zumachen", listed["grammar_hints"][0]["explanation"])
        self.assertEqual(other["grammar_hints"][0]["pattern"], "an + zeigen")
        self.assertIn("zeigen = نشان دادن", other["grammar_hints"][0]["explanation"])
        self.assertEqual([h["pattern"] for h in both["grammar_hints"]], ["zu + Infinitiv", "an + rufen"])

    def test_learners_own_hint_wins(self):
        from .separable_verbs import add_separable_hint

        [kept] = add_separable_hint([{"pattern": "auf+machen", "explanation": "mine"}], "aufmachen", "verb")
        self.assertEqual(kept["explanation"], "mine")

    def test_topic_explanation_replaces_the_side_by_side_text(self):
        from .separable_verbs import VERBS, _halves, add_separable_hint

        old = [{"pattern": "ab + schließen", "explanation": _halves("ab", "schließen", "Persian")}]
        [new] = add_separable_hint(old, "abschließen", "verb", "Persian")
        self.assertEqual(new["explanation"], VERBS["abschließen"]["Persian"])

    def test_backfill_updates_existing_german_cards_once(self):
        from django.contrib.auth import get_user_model

        from apps.cards.models import Card
        from apps.decks.models import Deck, DeckConfig

        from .separable_verbs import backfill

        user = get_user_model().objects.create_user(email="sep@example.com")
        cfg = DeckConfig.objects.create(user=user, name="Sep")
        de = Deck.objects.create(user=user, name="A1", language="de", config=cfg)
        en = Deck.objects.create(user=user, name="Oxford", language="en", config=cfg)
        own = [{"pattern": "Akk", "explanation": "x"}]
        verb = Card.objects.create(deck=de, language="de", card_type="verb", front="anmachen", back="روشن کردن", grammar_hints=own)
        plain = Card.objects.create(deck=de, language="de", front="Tisch", back="میز")
        other = Card.objects.create(deck=en, language="en", front="anmachen", back="x")
        before = verb.updated_at
        self.assertEqual(backfill(Card), 1)
        self.assertEqual(backfill(Card), 0)
        for c in (verb, plain, other):
            c.refresh_from_db()
        self.assertEqual([h["pattern"] for h in verb.grammar_hints], ["Akk", "an + machen"])
        self.assertIn("روشن", verb.grammar_hints[1]["explanation"])
        self.assertEqual(verb.updated_at, before)
        self.assertEqual((plain.grammar_hints, other.grammar_hints), ([], []))


class GrammarPhraseTests(TestCase):
    """"die Tür der Klasse (Genitiv für Nomen)" is a phrase to learn whole,
    not the noun "Tür"."""

    @override_settings(GEMINI_API_KEY="")
    def test_offline_keeps_the_phrase_and_its_hint(self):
        from .gemini import parse_text

        for language in ("de", ""):
            [card] = parse_text("die Tür der Klasse (Genitiv für Nomen)", language)["cards"]
            self.assertEqual((card["card_type"], card["front"]), ("sentence", "die Tür der Klasse"))
            self.assertEqual(card["article"], "none")
            self.assertEqual(card["grammar_hints"][0]["pattern"], "Genitiv für Nomen")

    def test_gemini_answer_that_treats_it_as_a_noun_is_repaired(self):
        from .gemini import _normalise

        card = _normalise(
            {"card_type": "vocab", "front": "Tür des Hauses", "article": "die", "plural": "die Türen",
             "back": "door of the house", "grammar_hints": [{"pattern": "Genitiv", "explanation": "x"}]},
            "de",
        )
        self.assertEqual((card["card_type"], card["front"]), ("sentence", "die Tür des Hauses"))
        self.assertEqual((card["article"], card["plural"]), ("none", ""))

    def test_a_sentence_keeps_its_first_article_and_a_noun_does_not(self):
        from .gemini import _normalise

        sentence = _normalise({"card_type": "sentence", "front": "Die Tür ist offen."}, "de")
        self.assertEqual((sentence["front"], sentence["article"]), ("Die Tür ist offen.", "none"))
        noun = _normalise({"card_type": "vocab", "front": "die Tür (Nomen)"}, "de")
        self.assertEqual((noun["front"], noun["article"]), ("Tür", "die"))


class FormGroupTests(APITestCase):
    """"-- title" … "--" in the import text is one card with several forms."""

    TEXT = (
        "-- Genitiv für Nomen\n"
        "die Tür der Klasse \n"
        "die Tür des Hauses — door of the house\n"
        "--\n"
    )

    def test_extract_groups(self):
        from .form_groups import extract_groups

        groups, rest = extract_groups("Haus\n" + self.TEXT + "Baum\n-- B\nx\n-- C\ny")
        self.assertEqual([g["title"] for g in groups], ["Genitiv für Nomen", "B", "C"])
        self.assertEqual(rest, "Haus\nBaum")
        # Phones autocorrect "--" to a long dash.
        self.assertEqual(extract_groups("— Genitiv\na\n—")[0], [{"title": "Genitiv", "lines": ["a"]}])
        # A dash bullet list is not a group, and a title alone isn't either.
        self.assertEqual(extract_groups("– Haus\n– Baum"), ([], "– Haus\n– Baum"))
        self.assertEqual(extract_groups("-- alone\n--"), ([], "-- alone"))

    def test_long_group_is_split_not_cut(self):
        from .form_groups import extract_groups

        groups, _ = extract_groups("-- T\n" + "\n".join(f"f{i}" for i in range(25)) + "\n--")
        self.assertEqual([len(g["lines"]) for g in groups], [20, 5])

    @override_settings(GEMINI_API_KEY="")
    def test_offline(self):
        from .gemini import parse_text

        result = parse_text("der Tisch — table\n" + self.TEXT, "de")
        word, card = result["cards"]
        self.assertEqual(word["front"], "Tisch")
        self.assertEqual((card["card_type"], card["front"]), ("grammar", "Genitiv für Nomen"))
        self.assertEqual(
            card["table"]["rows"],
            [["die Tür der Klasse", "", ""], ["die Tür des Hauses", "door of the house", ""]],
        )

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post")
    def test_gemini_fills_in_around_the_forms(self, mock_post):
        from .gemini import parse_text

        mock_post.return_value = _gemini_response(
            '[{"language": "de", "rule": "the owner takes the Genitiv", "items": ['
            '{"meaning": "door of the class", "note": "feminine", "genders": [{"noun": "Tür", "gender": "die"}]},'
            '{"meaning": "ignored", "note": "neuter", "genders": []}]}]'
        )
        result = parse_text(self.TEXT, "", "English")
        mock_post.assert_called_once()
        [card] = result["cards"]
        self.assertEqual(result["source"], "gemini")
        self.assertEqual((card["language"], card["back"]), ("de", "the owner takes the Genitiv"))
        self.assertEqual(
            card["table"]["rows"],
            [["die Tür der Klasse", "door of the class", "feminine"],
             ["die Tür des Hauses", "door of the house", "neuter"]],
        )
        self.assertEqual(card["table"]["genders"][0][0]["gender"], "die")

    @override_settings(GEMINI_API_KEY="k")
    @patch("requests.post", side_effect=requests.ConnectionError)
    def test_ai_failure_keeps_every_form(self, _post):
        from .gemini import parse_text

        result = parse_text(self.TEXT, "de")
        self.assertTrue(result["source"].startswith("fallback"))
        self.assertEqual(len(result["cards"][0]["table"]["rows"]), 2)

    @override_settings(GEMINI_API_KEY="")
    def test_saved_once_per_set_of_forms(self):
        from apps.cards.models import Card
        from apps.decks.models import Deck, DeckConfig

        from .gemini import parse_text

        user = User.objects.create_user(email="forms@example.com")
        config = DeckConfig.objects.create(user=user, name="Default")
        deck = Deck.objects.create(user=user, name="D", language="de", config=config)
        self.client.force_authenticate(user)

        def add(text):
            cards = parse_text(text, "de")["cards"]
            res = self.client.post("/api/cards/bulk/", {"deck": deck.id, "cards": cards}, format="json")
            self.assertEqual(res.status_code, 201, res.content)
            return res.data["created"], res.data["repeated"]

        self.assertEqual(add(self.TEXT), (1, 0))
        self.assertEqual(add(self.TEXT), (0, 1))
        # Same title, other forms: another card.
        self.assertEqual(add("-- Genitiv für Nomen\ndas Auto des Mannes\n--"), (1, 0))
        self.assertEqual(Card.objects.filter(deck=deck).count(), 2)
        # "Colourise German" leaves the title alone.
        from apps.decks.views import DeckColourizeView

        self.assertEqual(DeckColourizeView()._eligible(deck).count(), 0)
