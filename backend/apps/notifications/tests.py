import json
from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from pywebpush import WebPushException
from rest_framework.test import APITestCase

from apps.accounts.languages import UI_LANGUAGES
from apps.cards.models import Card, CardState, ReviewLog
from apps.decks.models import Deck, DeckConfig

from .management.commands.poll_telegram_updates import (
    _process_update_safely,
    _proposal_keyboard,
    process_telegram_update,
)
from .models import PendingTelegramCard, PushSubscription, TelegramLink, TelegramPollerState
from .reminder_text import DIGESTS, REMINDERS, digest_text, reminder_text
from .tasks import (
    _weekly_stats,
    check_study_reminders,
    check_weekly_digests,
    find_and_attach_proposal_image,
    send_digest_push,
    send_digest_telegram,
    send_reminder_push,
    send_reminder_telegram,
)

User = get_user_model()


class _SyncExecutor:
    """Runs the poller's fire-and-forget Telegram calls inline, so tests
    observe them deterministically instead of racing the worker threads."""

    def submit(self, fn, *args, **kwargs):
        return fn(*args, **kwargs)


class PushSubscribeTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)

    def test_creates_subscription(self):
        res = self.client.post(
            reverse("push-subscribe"),
            {"endpoint": "https://push.example.com/abc", "p256dh": "key1", "auth": "auth1"},
        )
        self.assertEqual(res.status_code, 201)
        sub = PushSubscription.objects.get(endpoint="https://push.example.com/abc")
        self.assertEqual(sub.user, self.user)

    def test_resubscribing_same_endpoint_updates_not_duplicates(self):
        endpoint = "https://push.example.com/abc"
        self.client.post(reverse("push-subscribe"), {"endpoint": endpoint, "p256dh": "key1", "auth": "auth1"})
        res = self.client.post(reverse("push-subscribe"), {"endpoint": endpoint, "p256dh": "key2", "auth": "auth2"})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(PushSubscription.objects.filter(endpoint=endpoint).count(), 1)
        self.assertEqual(PushSubscription.objects.get(endpoint=endpoint).p256dh, "key2")

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        res = self.client.post(
            reverse("push-subscribe"),
            {"endpoint": "https://push.example.com/abc", "p256dh": "key1", "auth": "auth1"},
        )
        self.assertEqual(res.status_code, 401)

    def test_second_user_subscribing_same_endpoint_transfers_not_duplicates(self):
        # A shared/reused browser can hand the same push endpoint to a
        # different account. The old owner's row must be replaced outright
        # — not left behind as an orphaned duplicate, and not silently kept
        # readable/writable by the first user.
        endpoint = "https://push.example.com/shared"
        other_user = User.objects.create_user(email="other@example.com")
        PushSubscription.objects.create(user=other_user, endpoint=endpoint, p256dh="old", auth="old")

        res = self.client.post(
            reverse("push-subscribe"), {"endpoint": endpoint, "p256dh": "new", "auth": "new"},
        )

        self.assertEqual(res.status_code, 201)
        self.assertEqual(PushSubscription.objects.filter(endpoint=endpoint).count(), 1)
        sub = PushSubscription.objects.get(endpoint=endpoint)
        self.assertEqual(sub.user, self.user)
        self.assertEqual(sub.p256dh, "new")
        self.assertFalse(PushSubscription.objects.filter(user=other_user, endpoint=endpoint).exists())

    def test_unsubscribe_deletes_row(self):
        endpoint = "https://push.example.com/abc"
        PushSubscription.objects.create(user=self.user, endpoint=endpoint, p256dh="k", auth="a")
        res = self.client.post(reverse("push-unsubscribe"), {"endpoint": endpoint})
        self.assertEqual(res.status_code, 204)
        self.assertFalse(PushSubscription.objects.filter(endpoint=endpoint).exists())


class CheckStudyRemindersTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="learner@example.com",
            study_reminder_time=time(9, 0),
            study_reminder_timezone="Europe/Berlin",
        )
        PushSubscription.objects.create(user=self.user, endpoint="https://push.example.com/1", p256dh="k", auth="a")

    def _at_berlin_9am(self):
        # 09:00 in Europe/Berlin (CEST, UTC+2 in August).
        return datetime(2026, 8, 1, 7, 0, tzinfo=dt_timezone.utc)

    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_dispatches_when_time_matches(self, mock_delay):
        check_study_reminders(now=self._at_berlin_9am())
        mock_delay.assert_called_once_with(self.user.id, "2026-08-01")

    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_skips_when_already_sent_today(self, mock_delay):
        self.user.study_reminder_last_sent = date(2026, 8, 1)
        self.user.save(update_fields=["study_reminder_last_sent"])
        check_study_reminders(now=self._at_berlin_9am())
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_skips_when_time_does_not_match(self, mock_delay):
        check_study_reminders(now=datetime(2026, 8, 1, 12, 0, tzinfo=dt_timezone.utc))
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_catches_up_within_the_window(self, mock_delay):
        # 09:40 Berlin — the instance slept through 09:00 (hourly keep-alive),
        # so the first tick after waking must still deliver today's reminder.
        check_study_reminders(now=datetime(2026, 8, 1, 7, 40, tzinfo=dt_timezone.utc))
        mock_delay.assert_called_once_with(self.user.id, "2026-08-01")

    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_skips_beyond_the_catchup_window(self, mock_delay):
        # 10:30 Berlin — 90 minutes past a 09:00 reminder is stale, not late.
        check_study_reminders(now=datetime(2026, 8, 1, 8, 30, tzinfo=dt_timezone.utc))
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_never_fires_before_the_reminder_time(self, mock_delay):
        # 08:59 Berlin — the window opens at the reminder time, not before.
        check_study_reminders(now=datetime(2026, 8, 1, 6, 59, tzinfo=dt_timezone.utc))
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_skips_users_without_subscription(self, mock_delay):
        PushSubscription.objects.all().delete()
        check_study_reminders(now=self._at_berlin_9am())
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_skips_users_without_reminder_time(self, mock_delay):
        self.user.study_reminder_time = None
        self.user.save(update_fields=["study_reminder_time"])
        check_study_reminders(now=self._at_berlin_9am())
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_reminder_telegram.delay")
    @patch("apps.notifications.tasks.send_reminder_push.delay")
    def test_dispatches_telegram_instead_of_push_for_telegram_channel(self, mock_push_delay, mock_telegram_delay):
        self.user.study_reminder_channel = "telegram"
        self.user.save(update_fields=["study_reminder_channel"])
        TelegramLink.objects.create(user=self.user, chat_id=555)
        check_study_reminders(now=self._at_berlin_9am())
        mock_telegram_delay.assert_called_once_with(self.user.id, "2026-08-01")
        mock_push_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_reminder_telegram.delay")
    def test_skips_telegram_channel_without_linked_chat_id(self, mock_delay):
        self.user.study_reminder_channel = "telegram"
        self.user.save(update_fields=["study_reminder_channel"])
        check_study_reminders(now=self._at_berlin_9am())
        mock_delay.assert_not_called()


class CheckWeeklyDigestsTests(APITestCase):
    """Same tick, same candidates as CheckStudyRemindersTests — gated to
    Monday + once every >=7 days via study_digest_last_sent."""

    def setUp(self):
        self.user = User.objects.create_user(
            email="learner@example.com",
            study_reminder_time=time(9, 0),
            study_reminder_timezone="Europe/Berlin",
        )
        PushSubscription.objects.create(user=self.user, endpoint="https://push.example.com/1", p256dh="k", auth="a")

    def _at_berlin_9am_on(self, year, month, day):
        # 09:00 Europe/Berlin (CEST, UTC+2) on the given date.
        return datetime(year, month, day, 7, 0, tzinfo=dt_timezone.utc)

    def _monday_9am(self):
        # 2026-08-03 is a Monday.
        return self._at_berlin_9am_on(2026, 8, 3)

    @patch("apps.notifications.tasks.send_digest_push.delay")
    def test_dispatches_on_monday_at_reminder_time(self, mock_delay):
        check_weekly_digests(now=self._monday_9am())
        mock_delay.assert_called_once_with(self.user.id, "2026-08-03")

    @patch("apps.notifications.tasks.send_digest_push.delay")
    def test_skips_on_other_weekdays(self, mock_delay):
        # 2026-08-04 is a Tuesday.
        check_weekly_digests(now=self._at_berlin_9am_on(2026, 8, 4))
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_digest_push.delay")
    def test_skips_when_sent_within_the_last_week(self, mock_delay):
        self.user.study_digest_last_sent = date(2026, 7, 30)  # 4 days before
        self.user.save(update_fields=["study_digest_last_sent"])
        check_weekly_digests(now=self._monday_9am())
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_digest_push.delay")
    def test_fires_again_after_a_full_week(self, mock_delay):
        self.user.study_digest_last_sent = date(2026, 7, 27)  # 7 days before
        self.user.save(update_fields=["study_digest_last_sent"])
        check_weekly_digests(now=self._monday_9am())
        mock_delay.assert_called_once_with(self.user.id, "2026-08-03")

    @patch("apps.notifications.tasks.send_digest_push.delay")
    def test_catches_up_within_the_window(self, mock_delay):
        check_weekly_digests(now=self._monday_9am() + timedelta(minutes=40))
        mock_delay.assert_called_once_with(self.user.id, "2026-08-03")

    @patch("apps.notifications.tasks.send_digest_push.delay")
    def test_skips_users_without_subscription(self, mock_delay):
        PushSubscription.objects.all().delete()
        check_weekly_digests(now=self._monday_9am())
        mock_delay.assert_not_called()

    @patch("apps.notifications.tasks.send_digest_telegram.delay")
    @patch("apps.notifications.tasks.send_digest_push.delay")
    def test_dispatches_telegram_instead_of_push_for_telegram_channel(self, mock_push_delay, mock_telegram_delay):
        self.user.study_reminder_channel = "telegram"
        self.user.save(update_fields=["study_reminder_channel"])
        TelegramLink.objects.create(user=self.user, chat_id=555)
        check_weekly_digests(now=self._monday_9am())
        mock_telegram_delay.assert_called_once_with(self.user.id, "2026-08-03")
        mock_push_delay.assert_not_called()


class WeeklyStatsTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.config = DeckConfig.objects.create(user=self.user)
        self.deck = Deck.objects.create(user=self.user, name="German", config=self.config)
        self.card = Card.objects.create(deck=self.deck, front="Tisch")
        self.since = date(2026, 8, 1)

    def _log(self, rating, state_before="review"):
        log = ReviewLog.objects.create(
            card=self.card, user=self.user, rating=rating,
            state_before=state_before, state_after="review", prev_snapshot={},
        )
        # Land it inside the [since, since+7) window regardless of when the
        # test actually runs.
        ReviewLog.objects.filter(pk=log.pk).update(
            reviewed_at=datetime(2026, 8, 2, 12, 0, tzinfo=dt_timezone.utc)
        )
        return log

    def test_no_reviews_returns_none_retention(self):
        stats = _weekly_stats(self.user, self.since)
        self.assertEqual(stats, {"words": 0, "reviews": 0, "retention": None, "leeches": 0})
        self.assertIn("quiet week", digest_text(self.user, stats)[1])

    def test_counts_reviews_and_computes_retention(self):
        self._log(rating=3, state_before=CardState.REVIEW)  # pass
        self._log(rating=1, state_before=CardState.REVIEW)  # again — not a pass
        self._log(rating=4, state_before=CardState.NEW)      # new-card answer, excluded from retention
        stats = _weekly_stats(self.user, self.since)
        self.assertEqual(stats["reviews"], 3)
        self.assertEqual(stats["retention"], 0.5)
        self.assertEqual(stats["words"], 1)
        text = digest_text(self.user, stats)[1]
        self.assertIn("Words: 1 · Reviews: 3", text)
        self.assertIn("50%", text)

    def test_counts_leeches(self):
        self.card.is_leech = True
        self.card.save(update_fields=["is_leech"])
        self._log(rating=3, state_before=CardState.REVIEW)
        stats = _weekly_stats(self.user, self.since)
        self.assertEqual(stats["leeches"], 1)
        self.assertIn("Tricky cards: 1", digest_text(self.user, stats)[1])

    def test_no_reviews_omits_leech_mention(self):
        # A quiet week — even with a leech sitting around, lead with "come
        # back", not a stat about a card the user hasn't touched.
        self.card.is_leech = True
        self.card.save(update_fields=["is_leech"])
        stats = _weekly_stats(self.user, self.since)
        self.assertEqual(stats["reviews"], 0)
        self.assertNotIn("Tricky", digest_text(self.user, stats)[1])


class SendReminderPushTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.sub = PushSubscription.objects.create(
            user=self.user, endpoint="https://push.example.com/1", p256dh="k", auth="a"
        )

    @patch("apps.notifications.tasks.webpush")
    def test_sends_to_each_subscription(self, mock_webpush):
        send_reminder_push(self.user.id, "2026-08-01")
        mock_webpush.assert_called_once()
        _, kwargs = mock_webpush.call_args
        self.assertEqual(kwargs["subscription_info"]["endpoint"], self.sub.endpoint)
        self.user.refresh_from_db()
        self.assertEqual(self.user.study_reminder_last_sent, date(2026, 8, 1))

    @patch("apps.notifications.tasks.webpush")
    def test_deletes_subscription_on_expired_response(self, mock_webpush):
        exc = WebPushException("gone")
        exc.response = Mock(status_code=410)
        mock_webpush.side_effect = exc
        send_reminder_push(self.user.id, "2026-08-01")
        self.assertFalse(PushSubscription.objects.filter(id=self.sub.id).exists())


class SendDigestPushTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.sub = PushSubscription.objects.create(
            user=self.user, endpoint="https://push.example.com/1", p256dh="k", auth="a"
        )

    @patch("apps.notifications.tasks.webpush")
    def test_sends_to_each_subscription_and_stamps_last_sent(self, mock_webpush):
        send_digest_push(self.user.id, "2026-08-03")
        mock_webpush.assert_called_once()
        _, kwargs = mock_webpush.call_args
        self.assertEqual(kwargs["subscription_info"]["endpoint"], self.sub.endpoint)
        self.assertIn("Your week in review", json.loads(kwargs["data"])["title"])
        self.user.refresh_from_db()
        self.assertEqual(self.user.study_digest_last_sent, date(2026, 8, 3))
        # The daily-reminder stamp is untouched — these are independent.
        self.assertIsNone(self.user.study_reminder_last_sent)

    @patch("apps.notifications.tasks.webpush")
    def test_deletes_subscription_on_expired_response(self, mock_webpush):
        exc = WebPushException("gone")
        exc.response = Mock(status_code=410)
        mock_webpush.side_effect = exc
        send_digest_push(self.user.id, "2026-08-03")
        self.assertFalse(PushSubscription.objects.filter(id=self.sub.id).exists())


@override_settings(TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_BOT_USERNAME="nemo_anki_bot")
class TelegramConnectViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)

    def test_returns_deep_link(self):
        res = self.client.post(reverse("telegram-connect"))
        self.assertEqual(res.status_code, 200)
        link = TelegramLink.objects.get(user=self.user)
        self.assertEqual(res.data["deep_link"], f"https://t.me/nemo_anki_bot?start={link.connect_token}")

    def test_rotates_token_on_repeated_calls_while_unconnected(self):
        first = self.client.post(reverse("telegram-connect")).data["deep_link"]
        second = self.client.post(reverse("telegram-connect")).data["deep_link"]
        self.assertNotEqual(first, second)

    def test_does_not_rotate_once_connected(self):
        self.client.post(reverse("telegram-connect"))
        link = TelegramLink.objects.get(user=self.user)
        link.chat_id = 42
        link.save(update_fields=["chat_id"])
        res = self.client.post(reverse("telegram-connect"))
        self.assertEqual(res.data["deep_link"], f"https://t.me/nemo_anki_bot?start={link.connect_token}")

    @override_settings(TELEGRAM_BOT_TOKEN="", TELEGRAM_BOT_USERNAME="")
    def test_returns_503_when_unconfigured(self):
        res = self.client.post(reverse("telegram-connect"))
        self.assertEqual(res.status_code, 503)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        res = self.client.post(reverse("telegram-connect"))
        self.assertEqual(res.status_code, 401)


class TelegramStatusViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)

    def test_not_connected_without_link(self):
        res = self.client.get(reverse("telegram-status"))
        self.assertEqual(res.data, {"connected": False})

    def test_not_connected_before_chat_id(self):
        TelegramLink.objects.create(user=self.user)
        res = self.client.get(reverse("telegram-status"))
        self.assertEqual(res.data, {"connected": False})

    def test_connected_once_chat_id_set(self):
        TelegramLink.objects.create(user=self.user, chat_id=123)
        res = self.client.get(reverse("telegram-status"))
        self.assertEqual(res.data, {"connected": True})


class TelegramDisconnectViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)

    def test_clears_chat_id_but_keeps_the_link_row(self):
        link = TelegramLink.objects.create(user=self.user, chat_id=123, default_language="de")
        res = self.client.post(reverse("telegram-disconnect"))
        self.assertEqual(res.status_code, 204)
        link.refresh_from_db()
        self.assertIsNone(link.chat_id)
        self.assertEqual(link.default_language, "de")

    def test_status_reports_disconnected_afterwards(self):
        TelegramLink.objects.create(user=self.user, chat_id=123)
        self.client.post(reverse("telegram-disconnect"))
        res = self.client.get(reverse("telegram-status"))
        self.assertEqual(res.data, {"connected": False})

    def test_study_reminder_channel_stays_telegram_after_disconnect(self):
        # The user picked Telegram intentionally — disconnecting only drops
        # the chat link, it must never fall back to "push" on its own.
        self.user.study_reminder_channel = "telegram"
        self.user.save(update_fields=["study_reminder_channel"])
        TelegramLink.objects.create(user=self.user, chat_id=123)
        res = self.client.post(reverse("telegram-disconnect"))
        self.assertEqual(res.status_code, 204)
        self.user.refresh_from_db()
        self.assertEqual(self.user.study_reminder_channel, "telegram")

    def test_noop_without_a_link(self):
        res = self.client.post(reverse("telegram-disconnect"))
        self.assertEqual(res.status_code, 204)
        self.assertFalse(TelegramLink.objects.filter(user=self.user).exists())

    def test_noop_when_already_disconnected(self):
        TelegramLink.objects.create(user=self.user)
        res = self.client.post(reverse("telegram-disconnect"))
        self.assertEqual(res.status_code, 204)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        res = self.client.post(reverse("telegram-disconnect"))
        self.assertEqual(res.status_code, 401)


@override_settings(TELEGRAM_BOT_TOKEN="test-token")
class SendReminderTelegramTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        TelegramLink.objects.create(user=self.user, chat_id=999)

    @patch("apps.notifications.tasks.requests.post")
    def test_sends_message_to_chat_id(self, mock_post):
        send_reminder_telegram(self.user.id, "2026-08-01")
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("test-token", args[0])
        self.assertEqual(kwargs["json"]["chat_id"], 999)
        self.user.refresh_from_db()
        self.assertEqual(self.user.study_reminder_last_sent, date(2026, 8, 1))

    @patch("apps.notifications.tasks.requests.post")
    def test_noop_without_linked_chat_id(self, mock_post):
        self.user.telegram_link.delete()
        send_reminder_telegram(self.user.id, "2026-08-01")
        mock_post.assert_not_called()

    @patch("apps.notifications.tasks.requests.post")
    def test_includes_main_menu_keyboard(self, mock_post):
        send_reminder_telegram(self.user.id, "2026-08-01")
        _, kwargs = mock_post.call_args
        self.assertIn("reply_markup", kwargs["json"])
        button_texts = [
            button["text"]
            for row in kwargs["json"]["reply_markup"]["inline_keyboard"]
            for button in row
        ]
        self.assertIn("🔎 Lookup word", button_texts)
        self.assertIn("📝 Sentence", button_texts)
        self.assertIn("📚 Study", button_texts)
        self.assertIn("⚙️ Settings", button_texts)
        self.assertIn("❓ Help", button_texts)

    @patch("apps.notifications.tasks.requests.post")
    def test_speaks_the_interface_language(self, mock_post):
        self.user.ui_language = "fa"
        self.user.save(update_fields=["ui_language"])
        send_reminder_telegram(self.user.id, "2026-08-01")
        title, body = REMINDERS["fa"]["fresh"][0]
        self.assertEqual(mock_post.call_args.kwargs["json"]["text"], f"{title}\n{body}")


class ReminderTextTests(APITestCase):
    """What the daily reminder says, for different ways of having studied."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.deck = Deck.objects.create(
            user=self.user, name="German", config=DeckConfig.objects.create(user=self.user)
        )
        self.now = datetime(2026, 8, 20, 12, 0, tzinfo=dt_timezone.utc)

    def _study(self, days_ago, words=1):
        cards = Card.objects.bulk_create(Card(deck=self.deck, front=f"w{days_ago}-{i}") for i in range(words))
        ReviewLog.objects.bulk_create(
            ReviewLog(card=c, user=self.user, rating=3, state_before="new", state_after="review", prev_snapshot={})
            for c in cards
        )
        ReviewLog.objects.filter(card__in=cards).update(reviewed_at=self.now - timedelta(days=days_ago))
        return cards

    def _on(self, days_later=0, **kwargs):
        with patch("django.utils.timezone.now", return_value=self.now + timedelta(days=days_later)):
            return reminder_text(self.user, **kwargs)

    def _kind(self, days_later=0, **kwargs):
        """Which kind of text it was, by its fixed parts."""
        title, body = self._on(days_later, **kwargs)
        for kind, texts in REMINDERS["en"].items():
            for t, b in texts:
                if title.startswith(t.split("{")[0]) and title.endswith(t.split("}")[-1]) and body[:12] == b[:12]:
                    return kind
        self.fail(f"unknown text: {title} / {body}")

    def test_every_language_has_every_text(self):
        self.assertEqual(set(REMINDERS), set(UI_LANGUAGES))
        self.assertEqual(set(DIGESTS), set(UI_LANGUAGES))
        shape = {kind: len(texts) for kind, texts in REMINDERS["en"].items()}
        numbers = dict(today=5, streak=5, next=6, week=5, month=5)
        for language, kinds in REMINDERS.items():
            self.assertEqual({k: len(v) for k, v in kinds.items()}, shape, language)
            self.assertEqual(set(DIGESTS[language]), set(DIGESTS["en"]), language)
            for title, body in (pair for texts in kinds.values() for pair in texts):
                # Phones cut longer ones off.
                self.assertLessEqual(len(title.format(**numbers)), 48, title)
                self.assertLessEqual(len(body.format(**numbers)), 110, body)

    def test_never_studied(self):
        self.assertEqual(self._kind(), "fresh")

    def test_already_studied_today(self):
        self._study(0, words=3)
        self.assertIn("3 reviews today", self._on()[0])

    def test_running_streak(self):
        for day in (1, 2, 3):
            self._study(day)
        self.assertEqual(self._kind(), "streak")
        self.assertIn("3", " ".join(self._on()))

    def test_missed_yesterday_puts_the_streak_first(self):
        for day in (2, 3, 4):
            self._study(day, words=20)
        self.assertEqual(self._kind(), "frozen")
        self.assertIn("3-day streak", self._on()[0])

    def test_streak_week_and_month_take_turns(self):
        self._study(15, words=30)
        for day in (1, 2):
            self._study(day, words=10)
        texts = set()
        kinds = set()
        for day in range(3):
            # Keep yesterday studied as the days go by.
            if day:
                self._study(-day + 1)
            kinds.add(self._kind(day))
            texts.add(self._on(day))
        self.assertEqual(kinds, {"streak", "week", "month"})
        self.assertEqual(len(texts), 3)

    def test_week_is_left_to_the_summary_on_its_day(self):
        self._study(1, words=12)
        self.assertEqual(self._kind(), "week")
        self.assertEqual(self._kind(digest_day=True), "nudge")

    def test_away_for_long(self):
        self._study(200, words=30)
        self.assertEqual(self._kind(), "comeback")

    def test_two_directions_of_a_card_are_one_word(self):
        cards = self._study(1, words=12)
        Card.objects.filter(pk=cards[1].pk).update(reverse_of=cards[0])
        self.assertIn("11 words", self._on()[0])


@override_settings(TELEGRAM_BOT_TOKEN="test-token")
class SendDigestTelegramTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        TelegramLink.objects.create(user=self.user, chat_id=999)
        config = DeckConfig.objects.create(user=self.user)
        deck = Deck.objects.create(user=self.user, name="German", config=config)
        card = Card.objects.create(deck=deck, front="Tisch")
        log = ReviewLog.objects.create(
            card=card, user=self.user, rating=3,
            state_before=CardState.REVIEW, state_after=CardState.REVIEW, prev_snapshot={},
        )
        ReviewLog.objects.filter(pk=log.pk).update(reviewed_at=datetime(2026, 8, 2, 12, 0, tzinfo=dt_timezone.utc))

    @patch("apps.notifications.tasks.requests.post")
    def test_sends_message_and_stamps_last_sent(self, mock_post):
        send_digest_telegram(self.user.id, "2026-08-03")
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("test-token", args[0])
        self.assertEqual(kwargs["json"]["chat_id"], 999)
        self.assertIn("Reviews: 1 · Remembered: 100%", kwargs["json"]["text"])
        self.assertIn("reply_markup", kwargs["json"])
        self.user.refresh_from_db()
        self.assertEqual(self.user.study_digest_last_sent, date(2026, 8, 3))

    @patch("apps.notifications.tasks.requests.post")
    def test_noop_without_linked_chat_id(self, mock_post):
        self.user.telegram_link.delete()
        send_digest_telegram(self.user.id, "2026-08-03")
        mock_post.assert_not_called()


class ProcessTelegramUpdateTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user)

    def _start_update(self, token, chat_id=777):
        return {"update_id": 1, "message": {"text": f"/start {token}", "chat": {"id": chat_id}}}

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_links_chat_id_on_matching_token(self, mock_post):
        process_telegram_update(self._start_update(self.link.connect_token), "https://api.telegram.org/botX")
        self.link.refresh_from_db()
        self.assertEqual(self.link.chat_id, 777)
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("Connected!", kwargs["json"]["text"])
        self.assertIn("Welcome to Nemo Anki", kwargs["json"]["text"])
        # Voice/image have no dedicated menu button — the welcome text is
        # where a first-time user learns they exist at all.
        self.assertIn("voice message", kwargs["json"]["text"])
        self.assertIn("image", kwargs["json"]["text"])
        self.assertIn("reply_markup", kwargs["json"])
        button_texts = [
            button["text"]
            for row in kwargs["json"]["reply_markup"]["inline_keyboard"]
            for button in row
        ]
        self.assertIn("🔎 Lookup word", button_texts)
        self.assertIn("📝 Sentence", button_texts)
        self.assertIn("📚 Study", button_texts)
        self.assertIn("⚙️ Settings", button_texts)
        self.assertIn("❓ Help", button_texts)

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_unmatched_token_does_not_link_and_prompts_connect(self, mock_post):
        # chat 777 has no TelegramLink of its own, so a bad token still
        # can't be mistaken for "already connected" (see PR#7).
        process_telegram_update(self._start_update("not-a-real-token"), "https://api.telegram.org/botX")
        self.link.refresh_from_db()
        self.assertIsNone(self.link.chat_id)
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("Connect", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_reused_token_does_not_relink_but_this_chat_is_unknown(self, mock_post):
        self.link.chat_id = 111
        self.link.save(update_fields=["chat_id"])
        process_telegram_update(self._start_update(self.link.connect_token, chat_id=222), "https://api.telegram.org/botX")
        self.link.refresh_from_db()
        self.assertEqual(self.link.chat_id, 111)  # unchanged — token was already claimed
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("Connect", kwargs["json"]["text"])  # chat 222 itself isn't linked to anything

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_reused_token_from_the_already_linked_chat_gets_welcome_back(self, mock_post):
        self.link.chat_id = 111
        self.link.save(update_fields=["chat_id"])
        process_telegram_update(self._start_update(self.link.connect_token, chat_id=111), "https://api.telegram.org/botX")
        _, kwargs = mock_post.call_args
        self.assertIn("Welcome back", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_unlinked_chat_gets_connect_prompt(self, mock_post):
        update = {"update_id": 2, "message": {"text": "hello", "chat": {"id": 12345}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("Connect", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_bare_start_when_unlinked_prompts_connect(self, mock_post):
        update = {"update_id": 3, "message": {"text": "/start", "chat": {"id": 54321}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("Connect", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_bare_start_when_already_linked_shows_welcome_back(self, mock_post):
        self.link.chat_id = 999
        self.link.save(update_fields=["chat_id"])
        update = {"update_id": 4, "message": {"text": "/start", "chat": {"id": 999}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("Welcome back", kwargs["json"]["text"])
        # Voice/image have no dedicated menu button — a returning user's only
        # other reminder is ❓ Help, so this text repeats it every time.
        self.assertIn("voice message", kwargs["json"]["text"])
        self.assertIn("image", kwargs["json"]["text"])
        self.assertIn("reply_markup", kwargs["json"])
        button_texts = [
            button["text"]
            for row in kwargs["json"]["reply_markup"]["inline_keyboard"]
            for button in row
        ]
        # The main menu keyboard itself is unchanged by this reminder.
        self.assertIn("🔎 Lookup word", button_texts)
        self.assertIn("📝 Sentence", button_texts)
        self.assertIn("📚 Study", button_texts)
        self.assertIn("⚙️ Settings", button_texts)
        self.assertIn("❓ Help", button_texts)

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_bare_start_never_triggers_word_lookup(self, mock_post, mock_enrich):
        # Previously "/start" with no token matched nothing and fell through
        # to word lookup, asking Gemini to "translate" the literal text
        # "/start" — see PR#7.
        self.link.chat_id = 999
        self.link.save(update_fields=["chat_id"])
        update = {"update_id": 5, "message": {"text": "/start", "chat": {"id": 999}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_enrich.assert_not_called()

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_slashless_start_is_treated_as_the_start_command(self, mock_post, mock_enrich):
        # Typing "start" (or "Start") without the leading slash — e.g. a typo
        # or a client that dropped it — used to fall through to word lookup.
        self.link.chat_id = 999
        self.link.save(update_fields=["chat_id"])
        update = {"update_id": 5, "message": {"text": "Start", "chat": {"id": 999}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_enrich.assert_not_called()
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("Welcome back", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_help_returns_onboarding_text(self, mock_post):
        self.link.chat_id = 999
        self.link.default_language = "de"
        self.link.save(update_fields=["chat_id", "default_language"])
        update = {"update_id": 6, "message": {"text": "/help", "chat": {"id": 999}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        text = kwargs["json"]["text"]
        self.assertIn("/lang", text)
        self.assertIn("/sentence", text)
        # Voice/image have no dedicated menu button — /help is where a user
        # who hasn't found them yet learns they exist, in friendly terms
        # (never the implementation names OCR/Speech-to-Text).
        self.assertIn("voice message", text)
        self.assertIn("image", text)
        self.assertNotIn("ocr", text.lower())
        self.assertNotIn("speech-to-text", text.lower())
        # Limits are stated up front so a user doesn't have to hit them to
        # learn about them.
        self.assertIn("under 30s", text)
        self.assertIn("up to 10MB", text)
        # Help hands the menu straight back — no need to type /menu next.
        self.assertIn("reply_markup", kwargs["json"])
        button_texts = [
            button["text"] for row in kwargs["json"]["reply_markup"]["inline_keyboard"] for button in row
        ]
        self.assertIn("🔎 Lookup word", button_texts)
        self.assertIn("📚 Study", button_texts)
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_slashless_help_is_treated_as_the_help_command(self, mock_post, mock_enrich):
        self.link.chat_id = 999
        self.link.default_language = "de"
        self.link.save(update_fields=["chat_id", "default_language"])
        update = {"update_id": 6, "message": {"text": "HELP", "chat": {"id": 999}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_enrich.assert_not_called()
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("/lang", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_command_returns_main_menu_keyboard(self, mock_post):
        self.link.chat_id = 999
        self.link.save(update_fields=["chat_id"])
        update = {"update_id": 7, "message": {"text": "/menu", "chat": {"id": 999}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("reply_markup", kwargs["json"])
        button_texts = [
            button["text"]
            for row in kwargs["json"]["reply_markup"]["inline_keyboard"]
            for button in row
        ]
        self.assertIn("🔎 Lookup word", button_texts)
        self.assertIn("📝 Sentence", button_texts)
        self.assertIn("📚 Study", button_texts)
        self.assertIn("⚙️ Settings", button_texts)
        self.assertIn("❓ Help", button_texts)
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_slashless_menu_is_treated_as_the_menu_command(self, mock_post, mock_enrich):
        self.link.chat_id = 999
        self.link.save(update_fields=["chat_id"])
        update = {"update_id": 7, "message": {"text": "Menu", "chat": {"id": 999}}}
        process_telegram_update(update, "https://api.telegram.org/botX")
        mock_enrich.assert_not_called()
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("reply_markup", kwargs["json"])

    def test_word_lookup_for_a_word_that_only_partially_matches_a_command(self):
        # "started"/"helping"/"menus" must still go to word lookup — only an
        # exact (case-insensitive) match is treated as the bare command.
        self.link.chat_id = 999
        self.link.default_language = "de"
        self.link.save(update_fields=["chat_id", "default_language"])
        with patch(
            "apps.notifications.management.commands.poll_telegram_updates._handle_word_lookup"
        ) as mock_lookup:
            update = {"update_id": 8, "message": {"text": "started", "chat": {"id": 999}}}
            process_telegram_update(update, "https://api.telegram.org/botX")
        mock_lookup.assert_called_once()


class ProcessUpdateSafelyTests(APITestCase):
    """_process_update_safely wraps process_telegram_update for the poll
    loop (see Command.handle) — a single bad update must never crash the
    whole long-running poller process."""

    def test_survives_and_swallows_an_unexpected_exception(self):
        update = {"update_id": 42, "message": {"text": "hi", "chat": {"id": 1}}}
        with patch(
            "apps.notifications.management.commands.poll_telegram_updates.process_telegram_update",
            side_effect=RuntimeError("boom"),
        ):
            _process_update_safely(update, "https://api.telegram.org/botX")  # must not raise

    def test_still_processes_a_good_update_normally(self):
        user = User.objects.create_user(email="learner@example.com")
        TelegramLink.objects.create(user=user, chat_id=321)
        with patch("apps.notifications.management.commands.poll_telegram_updates.requests.post") as mock_post:
            update = {"update_id": 1, "message": {"text": "/menu", "chat": {"id": 321}}}
            _process_update_safely(update, "https://api.telegram.org/botX")
        mock_post.assert_called_once()

    def test_does_not_leak_the_bot_token_when_logging_a_failure(self):
        update = {"update_id": 7, "message": {"text": "hi", "chat": {"id": 1}}}
        with override_settings(TELEGRAM_BOT_TOKEN="super-secret-token"):
            with patch(
                "apps.notifications.management.commands.poll_telegram_updates.process_telegram_update",
                side_effect=RuntimeError("failed calling https://api.telegram.org/botsuper-secret-token/sendMessage"),
            ):
                with self.assertLogs(
                    "apps.notifications.management.commands.poll_telegram_updates", level="WARNING"
                ) as logs:
                    _process_update_safely(update, "https://api.telegram.org/botsuper-secret-token")
        self.assertNotIn("super-secret-token", "\n".join(logs.output))


class TelegramPollerStateTests(APITestCase):
    def test_load_creates_and_reuses_a_singleton_row(self):
        state = TelegramPollerState.load()
        self.assertEqual(state.offset, 0)
        state.offset = 555
        state.save(update_fields=["offset"])

        reloaded = TelegramPollerState.load()
        self.assertEqual(reloaded.offset, 555)
        self.assertEqual(TelegramPollerState.objects.count(), 1)


class TelegramApiFailureHandlingTests(APITestCase):
    """Telegram returns HTTP 200 with {"ok": false} for plenty of
    rejections (blocked bot, bad chat_id, message too long) — these must be
    detected and handled, not treated as a silent success."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=999, default_language="de")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_reply_returns_false_when_telegram_rejects_the_call(self, mock_post):
        mock_post.return_value = Mock(json=lambda: {"ok": False, "description": "Forbidden: bot was blocked"})
        from apps.notifications.management.commands.poll_telegram_updates import _reply

        result = _reply("https://api.telegram.org/botX", 999, "hello")
        self.assertFalse(result)

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_reply_returns_true_when_telegram_accepts_the_call(self, mock_post):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {}})
        from apps.notifications.management.commands.poll_telegram_updates import _reply

        result = _reply("https://api.telegram.org/botX", 999, "hello")
        self.assertTrue(result)

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_reply_returns_false_on_request_exception(self, mock_post):
        import requests

        mock_post.side_effect = requests.ConnectionError("network down")
        from apps.notifications.management.commands.poll_telegram_updates import _reply

        result = _reply("https://api.telegram.org/botX", 999, "hello")
        self.assertFalse(result)

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_finalize_falls_back_to_text_when_sendphoto_is_rejected(self, mock_post):
        pending = PendingTelegramCard.objects.create(
            user=self.user, card_type="vocab", language="de", front="Haus",
            back="house", awaiting_field="",
        )
        # The Create tap below triggers _finalize; attach a fake image so
        # its sendPhoto branch runs and rejects, forcing the plain-text
        # fallback.
        with patch(
            "apps.notifications.management.commands.poll_telegram_updates.attach_thumbnail_from_url"
        ) as mock_attach:
            mock_attach.return_value = (Mock(), b"fake-jpeg-bytes")
            pending.image_url = "https://example.com/house.jpg"
            pending.save(update_fields=["image_url"])
            mock_post.return_value = Mock(json=lambda: {"ok": False, "description": "PHOTO_INVALID_DIMENSIONS"})

            update = {
                "update_id": 1,
                "callback_query": {
                    "id": "cb1", "data": f"create:{pending.id}", "message": {"chat": {"id": 999}},
                },
            }
            process_telegram_update(update, "https://api.telegram.org/botX")

        methods_called = [call.args[0] for call in mock_post.call_args_list]
        self.assertTrue(any(url.endswith("/sendPhoto") for url in methods_called))
        self.assertTrue(any(url.endswith("/sendMessage") for url in methods_called))


class TelegramTypingIndicatorTests(APITestCase):
    """A "typing…" cue is sent before each multi-second Gemini call, so the
    user gets some feedback instead of a silent wait — see _send_typing."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(
            user=self.user, chat_id=777, default_language="de", default_back_language="English",
        )

    def _update(self, text):
        return {"update_id": 1, "message": {"text": text, "chat": {"id": 777}}}

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_word_lookup_sends_typing_before_enrich(self, mock_post, mock_enrich):
        mock_enrich.return_value = {"translations": [], "pronunciations": [], "article": "none", "plural": "", "example": ""}
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")

        first_call_args, first_call_kwargs = mock_post.call_args_list[0]
        self.assertIn("sendChatAction", first_call_args[0])
        self.assertEqual(first_call_kwargs["json"]["action"], "typing")

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_sentence_input_sends_typing_before_enrich(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {"back": "", "reading": "", "article": "none", "plural": "", "example": ""}
        process_telegram_update(self._update("/sentence Ich gehe."), "https://api.telegram.org/botX")

        first_call_args, first_call_kwargs = mock_post.call_args_list[0]
        self.assertIn("sendChatAction", first_call_args[0])
        self.assertEqual(first_call_kwargs["json"]["action"], "typing")

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_regenerate_sends_typing_before_enrich(self, mock_post, mock_enrich, mock_delay):
        pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", back="house", awaiting_field="",
        )
        mock_enrich.return_value = {"back": "home", "reading": "", "article": "none", "plural": "", "example": ""}
        update = {
            "update_id": 1,
            "callback_query": {"id": "cb1", "data": f"regenerate:{pending.id}", "message": {"chat": {"id": 777}}},
        }
        process_telegram_update(update, "https://api.telegram.org/botX")

        # answerCallbackQuery fires first (unconditionally, before any AI work);
        # the typing cue is the next call, ahead of enrich_card's proposal reply.
        second_call_args, second_call_kwargs = mock_post.call_args_list[1]
        self.assertIn("sendChatAction", second_call_args[0])
        self.assertEqual(second_call_kwargs["json"]["action"], "typing")


class TelegramLangCommandTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=777)

    def _update(self, text):
        return {"update_id": 1, "message": {"text": text, "chat": {"id": 777}}}

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_sets_default_language(self, mock_post):
        process_telegram_update(self._update("/lang de"), "https://api.telegram.org/botX")
        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "de")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_sets_default_language_to_english(self, mock_post):
        process_telegram_update(self._update("/lang en"), "https://api.telegram.org/botX")
        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "en")
        _, kwargs = mock_post.call_args
        self.assertIn("English", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_case_insensitive(self, mock_post):
        process_telegram_update(self._update("/lang DE"), "https://api.telegram.org/botX")
        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "de")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_rejects_unsupported_language(self, mock_post):
        process_telegram_update(self._update("/lang fr"), "https://api.telegram.org/botX")
        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "")
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("Usage", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_invalid_lang_code_shows_the_current_language(self, mock_post):
        self.link.default_language = "de"
        self.link.save(update_fields=["default_language"])

        process_telegram_update(self._update("/lang fr"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "de")
        _, kwargs = mock_post.call_args
        self.assertIn("Currently set to German", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_valid_lang_reply_restores_the_main_menu(self, mock_post):
        process_telegram_update(self._update("/lang de"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "de")
        _, kwargs = mock_post.call_args
        self.assertIn("Got it", kwargs["json"]["text"])
        buttons = kwargs["json"]["reply_markup"]["inline_keyboard"]
        callback_data = [b["callback_data"] for row in buttons for b in row]
        self.assertIn("menu:lookup", callback_data)
        self.assertIn("menu:settings", callback_data)


class TelegramPendingLookupTests(APITestCase):
    """A word/sentence sent before /lang is set is remembered on
    TelegramLink (not PendingTelegramCard, not a new model) and resumed
    automatically once /lang succeeds — see poll_telegram_updates
    ._stash_pending_lookup / ._handle_lang."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=777)

    def _update(self, text):
        return {"update_id": 1, "message": {"text": text, "chat": {"id": 777}}}

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_word_before_lang_is_stashed_on_the_link(self, mock_post, mock_enrich):
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.pending_lookup_text, "Haus")
        self.assertEqual(self.link.pending_lookup_card_type, "vocab")
        self.assertIsNotNone(self.link.pending_lookup_expires_at)
        mock_enrich.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn('"Haus"', kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_oversized_input_is_truncated_before_stashing(self, mock_post, mock_enrich):
        # pending_lookup_text is max_length=200 — an untruncated write would
        # raise a DataError and crash the whole poller (see PR#8 review).
        long_sentence = "Ich gehe " * 40  # well over 200 characters
        process_telegram_update(
            self._update(f"/sentence {long_sentence}"), "https://api.telegram.org/botX"
        )

        self.link.refresh_from_db()
        self.assertEqual(len(self.link.pending_lookup_text), 200)
        self.assertEqual(self.link.pending_lookup_text, long_sentence.strip()[:200])
        mock_enrich.assert_not_called()

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_sentence_before_lang_is_stashed_on_the_link(self, mock_post, mock_enrich):
        process_telegram_update(
            self._update("/sentence Ich gehe heute ins Kino."), "https://api.telegram.org/botX"
        )

        self.link.refresh_from_db()
        self.assertEqual(self.link.pending_lookup_text, "Ich gehe heute ins Kino.")
        self.assertEqual(self.link.pending_lookup_card_type, "sentence")
        mock_enrich.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_lang_automatically_resumes_a_fresh_vocab_stash(self, mock_post, mock_enrich, mock_delay):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_enrich.return_value = {
            "translations": ["house"], "pronunciations": [], "article": "das", "plural": "", "example": "",
        }
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")
        mock_post.reset_mock()

        process_telegram_update(self._update("/lang de"), "https://api.telegram.org/botX")

        mock_enrich.assert_called_once_with("Haus", "de", "vocab", "English")
        self.link.refresh_from_db()
        self.assertEqual(self.link.pending_lookup_text, "")
        self.assertIsNone(self.link.pending_lookup_expires_at)
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.front, "Haus")
        self.assertEqual(pending.back, "house")  # top translation auto-picked on resume too
        self.assertEqual(pending.awaiting_field, "")  # straight to the full proposal, no picker
        # "Got it" confirmation, then the resumed proposal — both real (synchronous)
        # sendMessage calls. The typing cue is now backgrounded on a thread pool, so
        # its timing isn't deterministic here and is deliberately not counted.
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 2)
        self.assertIn("Got it", sendmessage_calls[0].kwargs["json"]["text"])
        self.assertIn("Meaning: house", sendmessage_calls[1].kwargs["json"]["text"])

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_lang_automatically_resumes_a_fresh_sentence_stash(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {
            "back": "I am going to the cinema today.", "reading": "", "article": "none",
            "plural": "", "example": "",
        }
        process_telegram_update(
            self._update("/sentence Ich gehe heute ins Kino."), "https://api.telegram.org/botX"
        )
        mock_post.reset_mock()

        process_telegram_update(self._update("/lang de"), "https://api.telegram.org/botX")

        mock_enrich.assert_called_with("Ich gehe heute ins Kino.", "de", "sentence", "English")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.card_type, "sentence")
        self.assertEqual(pending.awaiting_field, "")  # straight to proposal, no picker

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_expired_stash_is_cleared_and_not_resumed(self, mock_post, mock_enrich):
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")
        self.link.refresh_from_db()
        self.link.pending_lookup_expires_at = timezone.now() - timedelta(minutes=1)
        self.link.save(update_fields=["pending_lookup_expires_at"])
        mock_post.reset_mock()

        process_telegram_update(self._update("/lang de"), "https://api.telegram.org/botX")

        mock_enrich.assert_not_called()
        self.link.refresh_from_db()
        self.assertEqual(self.link.pending_lookup_text, "")
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        mock_post.assert_called_once()  # only the "Got it" confirmation, no resumed prompt

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_invalid_lang_code_keeps_the_stash(self, mock_post, mock_enrich):
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")

        process_telegram_update(self._update("/lang fr"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.pending_lookup_text, "Haus")
        mock_enrich.assert_not_called()

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_newest_stash_replaces_the_older_one(self, mock_post, mock_enrich):
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")
        process_telegram_update(self._update("Baum"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.pending_lookup_text, "Baum")

    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_quota_exceeded_at_resume_time_replies_with_quota_message(self, mock_post, mock_quota):
        from rest_framework.exceptions import Throttled

        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")
        mock_quota.side_effect = Throttled(detail="You've reached today's AI limit (40).")
        mock_post.reset_mock()

        process_telegram_update(self._update("/lang de"), "https://api.telegram.org/botX")

        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("AI limit", kwargs["json"]["text"])


class TelegramInputLengthTests(APITestCase):
    """A word/sentence over MAX_LOOKUP_TEXT_LENGTH must never reach the
    database unclipped — PendingTelegramCard.front and TelegramLink
    .pending_lookup_text are both max_length=200, and an unclipped write
    would raise a DataError and crash the poller (see PR#9)."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=777, default_language="de")

    def _update(self, text):
        return {"update_id": 1, "message": {"text": text, "chat": {"id": 777}}}

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_oversized_word_is_truncated_when_language_already_set(self, mock_post, mock_enrich):
        mock_enrich.return_value = {
            "translations": [], "pronunciations": [], "article": "none", "plural": "", "example": "",
        }
        long_word = "Donaudampfschifffahrt" * 15  # well over 200 characters

        process_telegram_update(self._update(long_word), "https://api.telegram.org/botX")

        expected = long_word[:200]
        mock_enrich.assert_called_once_with(expected, "de", "vocab", "English")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.front, expected)
        self.assertEqual(len(pending.front), 200)

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_oversized_sentence_is_truncated_when_language_already_set(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {
            "back": "...", "reading": "", "article": "none", "plural": "", "example": "",
        }
        long_sentence = "Ich gehe heute ins Kino " * 15  # well over 200 characters

        process_telegram_update(
            self._update(f"/sentence {long_sentence}"), "https://api.telegram.org/botX"
        )

        expected = long_sentence.strip()[:200]
        mock_enrich.assert_called_once_with(expected, "de", "sentence", "English")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.front, expected)
        self.assertEqual(len(pending.front), 200)

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_oversized_word_is_truncated_before_stashing_when_language_unset(self, mock_post, mock_enrich):
        self.link.default_language = ""
        self.link.save(update_fields=["default_language"])
        long_word = "Donaudampfschifffahrt" * 15

        process_telegram_update(self._update(long_word), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.pending_lookup_text, long_word[:200])
        self.assertEqual(len(self.link.pending_lookup_text), 200)
        mock_enrich.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())


class TelegramWordLookupTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=777)

    def _update(self, text):
        return {"update_id": 1, "message": {"text": text, "chat": {"id": 777}}}

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_prompts_for_lang_when_unset(self, mock_post, mock_enrich):
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")
        mock_enrich.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("/lang", kwargs["json"]["text"])

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_top_translation_and_pronunciation_are_auto_picked(self, mock_post, mock_enrich, mock_delay):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        self.link.default_language = "de"
        self.link.save(update_fields=["default_language"])
        mock_enrich.return_value = {
            "translations": ["house", "home", "building"], "pronunciations": ["howss"],
            "article": "das", "plural": "Häuser", "example": "Das ist mein Haus.",
        }
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.front, "Haus")
        # enrich_card_options ranks its candidates by likely correctness — the
        # top translation/pronunciation are taken directly, no picker screen.
        self.assertEqual(pending.back, "house")
        self.assertEqual(pending.reading, "howss")
        self.assertEqual(pending.translation_options, ["house", "home", "building"])
        self.assertEqual(pending.pronunciation_options, ["howss"])
        self.assertEqual(pending.awaiting_field, "")
        # The message sent is the full proposal (Create/Edit/Regenerate), not a
        # translation picker. The typing cue is backgrounded on a thread pool now,
        # so it's deliberately excluded from this assertion (non-deterministic timing).
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        kwargs = sendmessage_calls[0].kwargs
        self.assertIn("Meaning: house", kwargs["json"]["text"])
        self.assertIn("Reading: howss", kwargs["json"]["text"])
        buttons = kwargs["json"]["reply_markup"]["inline_keyboard"]
        self.assertEqual(buttons[0][0]["callback_data"], f"create:{pending.id}")
        self.assertEqual(buttons[2][0]["callback_data"], f"edit:{pending.id}")
        # No card written yet — only after Create is tapped.
        self.assertEqual(Card.objects.count(), 0)

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_no_options_falls_back_to_manual_prompt(self, mock_post, mock_enrich):
        self.link.default_language = "de"
        self.link.save(update_fields=["default_language"])
        mock_enrich.return_value = {"translations": [], "pronunciations": [], "article": "none", "plural": "", "example": ""}
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")
        _, kwargs = mock_post.call_args
        self.assertIn("translation", kwargs["json"]["text"])
        # The type-it-yourself prompt still offers the Cancel escape — the
        # same one the options pickers get, so an abandoned card isn't a
        # dead end.
        buttons = kwargs["json"]["reply_markup"]["inline_keyboard"]
        self.assertEqual(buttons[0][0]["callback_data"], f"cancel:{PendingTelegramCard.objects.get(user=self.user).id}")

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_lookup_upserts_a_single_pending_card_per_user(self, mock_post, mock_enrich):
        # A second lookup only happens once the wizard has fully finished
        # (the pending row is gone) — process_telegram_update always routes
        # to the wizard reply while awaiting_field is set (see
        # test_lookup_upserts... in TelegramWizardFlowTests for that
        # routing). This exercises _handle_word_lookup's update_or_create
        # directly to prove it replaces rather than duplicates.
        from apps.notifications.management.commands.poll_telegram_updates import _handle_word_lookup

        self.link.default_language = "de"
        self.link.save(update_fields=["default_language"])
        mock_enrich.return_value = {"translations": [], "pronunciations": [], "article": "none", "plural": "", "example": ""}
        _handle_word_lookup(self.link, "https://api.telegram.org/botX", 777, "Haus")
        _handle_word_lookup(self.link, "https://api.telegram.org/botX", 777, "Baum")
        self.assertEqual(PendingTelegramCard.objects.filter(user=self.user).count(), 1)
        self.assertEqual(PendingTelegramCard.objects.get(user=self.user).front, "Baum")

    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_quota_exceeded_replies_with_message(self, mock_post, mock_quota):
        from rest_framework.exceptions import Throttled

        self.link.default_language = "de"
        self.link.save(update_fields=["default_language"])
        mock_quota.side_effect = Throttled(detail="You've reached today's AI limit (40).")
        process_telegram_update(self._update("Haus"), "https://api.telegram.org/botX")
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertIn("AI limit", kwargs["json"]["text"])


class TelegramWizardFlowTests(APITestCase):
    """The translate -> pronunciation -> Create/Edit proposal wizard, once a
    PendingTelegramCard already exists (as it would after a word lookup)."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=777, default_language="de")
        self.pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus",
            article="das", plural="Häuser", example="Das ist mein Haus.",
            translation_options=["house", "home"], pronunciation_options=["howss"],
            awaiting_field="back",
        )

    def _update(self, text):
        return {"update_id": 1, "message": {"text": text, "chat": {"id": 777}}}

    def _callback(self, data):
        return {"update_id": 1, "callback_query": {"id": "cb1", "data": data, "message": {"chat": {"id": 777}}}}

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_choose_back_advances_to_pronunciation_options(self, mock_post):
        process_telegram_update(self._callback(f"choose_back:{self.pending.id}:1"), "https://api.telegram.org/botX")
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.back, "home")
        self.assertEqual(self.pending.awaiting_field, "reading")
        self.assertEqual(Card.objects.count(), 0)
        _, kwargs = mock_post.call_args
        rows = kwargs["json"]["reply_markup"]["inline_keyboard"]
        self.assertEqual(rows[0][0]["callback_data"], f"choose_reading:{self.pending.id}:0")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_typed_translation_behaves_like_choosing_an_option(self, mock_post):
        process_telegram_update(self._update("apartment"), "https://api.telegram.org/botX")
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.back, "apartment")
        self.assertEqual(self.pending.awaiting_field, "reading")
        self.assertEqual(Card.objects.count(), 0)

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_choose_reading_shows_proposal_without_creating_a_card(self, mock_post, mock_delay):
        self.pending.back = "house"
        self.pending.awaiting_field = "reading"
        self.pending.save(update_fields=["back", "awaiting_field"])
        process_telegram_update(self._callback(f"choose_reading:{self.pending.id}:0"), "https://api.telegram.org/botX")

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.reading, "howss")
        self.assertEqual(self.pending.awaiting_field, "")
        self.assertEqual(Card.objects.count(), 0)
        self.assertTrue(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        args, kwargs = mock_post.call_args
        self.assertIn("sendMessage", args[0])
        self.assertIn("Meaning: house", kwargs["json"]["text"])
        buttons = kwargs["json"]["reply_markup"]["inline_keyboard"]
        self.assertEqual(buttons[0][0]["callback_data"], f"create:{self.pending.id}")
        self.assertEqual(buttons[2][0]["callback_data"], f"edit:{self.pending.id}")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_create_button_finalizes_and_saves_exactly_one_card(self, mock_post):
        self.pending.back = "house"
        self.pending.reading = "howss"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["back", "reading", "awaiting_field"])

        process_telegram_update(self._callback(f"create:{self.pending.id}"), "https://api.telegram.org/botX")

        card = Card.objects.get(front="Haus", deck__user=self.user)
        self.assertEqual(card.back, "house")
        self.assertEqual(card.reading, "howss")
        self.assertFalse(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        self.assertEqual(Card.objects.count(), 1)

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_double_tapping_create_only_saves_one_card(self, mock_post):
        # Two Create taps on the same proposal — Telegram delivers each as
        # its own callback_query update, so this is two separate calls to
        # process_telegram_update for the same pending id, exactly as a
        # real double-tap (or a retry after a dropped confirmation) would
        # produce. _finalize claims (deletes) the row before creating the
        # card specifically so the second call has nothing left to act on.
        self.pending.back = "house"
        self.pending.reading = "howss"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["back", "reading", "awaiting_field"])

        process_telegram_update(self._callback(f"create:{self.pending.id}"), "https://api.telegram.org/botX")
        process_telegram_update(self._callback(f"create:{self.pending.id}"), "https://api.telegram.org/botX")

        self.assertEqual(Card.objects.count(), 1)
        self.assertFalse(PendingTelegramCard.objects.filter(id=self.pending.id).exists())

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_finalize_noops_if_the_row_was_already_claimed(self, mock_post):
        # Direct unit-level check of the claim-then-create ordering itself,
        # independent of the callback-routing path exercised above.
        from apps.notifications.management.commands.poll_telegram_updates import _finalize

        self.pending.back = "house"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["back", "awaiting_field"])

        _finalize("https://api.telegram.org/botX", 777, self.pending)
        _finalize("https://api.telegram.org/botX", 777, self.pending)

        self.assertEqual(Card.objects.count(), 1)

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_typed_pronunciation_shows_proposal_without_creating_a_card(self, mock_post, mock_delay):
        self.pending.back = "house"
        self.pending.awaiting_field = "reading"
        self.pending.save(update_fields=["back", "awaiting_field"])
        process_telegram_update(self._update("HOWSS"), "https://api.telegram.org/botX")

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.reading, "HOWSS")
        self.assertEqual(Card.objects.count(), 0)

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_skip_shows_proposal_with_blank_reading(self, mock_post, mock_delay):
        self.pending.back = "house"
        self.pending.awaiting_field = "reading"
        self.pending.save(update_fields=["back", "awaiting_field"])
        process_telegram_update(self._update("/skip"), "https://api.telegram.org/botX")

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.reading, "")
        self.assertEqual(Card.objects.count(), 0)

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_pick_own_back_reprompts_manually(self, mock_post):
        process_telegram_update(self._callback(f"pick_own_back:{self.pending.id}"), "https://api.telegram.org/botX")
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.awaiting_field, "back")
        _, kwargs = mock_post.call_args
        self.assertIn("translation", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_edit_button_reprompts_translation_and_keeps_pending(self, mock_post):
        self.pending.back = "house"
        self.pending.reading = "howss"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["back", "reading", "awaiting_field"])

        process_telegram_update(self._callback(f"edit:{self.pending.id}"), "https://api.telegram.org/botX")

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.awaiting_field, "back")
        self.assertTrue(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("translation", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_out_of_range_choose_back_index_is_noop(self, mock_post):
        process_telegram_update(self._callback(f"choose_back:{self.pending.id}:9"), "https://api.telegram.org/botX")
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.back, "")
        self.assertEqual(self.pending.awaiting_field, "back")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_out_of_range_choose_reading_index_is_noop(self, mock_post):
        self.pending.back = "house"
        self.pending.awaiting_field = "reading"
        self.pending.save(update_fields=["back", "awaiting_field"])
        process_telegram_update(self._callback(f"choose_reading:{self.pending.id}:9"), "https://api.telegram.org/botX")
        self.assertFalse(Card.objects.exists())
        self.assertTrue(PendingTelegramCard.objects.filter(id=self.pending.id).exists())

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_unknown_create_id_is_noop(self, mock_post):
        process_telegram_update(self._callback("create:999999"), "https://api.telegram.org/botX")
        self.assertFalse(Card.objects.exists())
        # A stale tap gets exactly one answerCallbackQuery — the alert
        # explaining the dead button, not a spinner dismiss plus an alert.
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["json"]["text"], "This card was already added.")
        self.assertTrue(kwargs["json"]["show_alert"])

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_stale_choose_back_shows_an_alert(self, mock_post):
        # The button belongs to a row that's gone (created or replaced by a
        # newer lookup) — the tap must explain itself instead of going quiet.
        pending_id = self.pending.id
        self.pending.delete()

        process_telegram_update(self._callback(f"choose_back:{pending_id}:1"), "https://api.telegram.org/botX")

        self.assertFalse(Card.objects.exists())
        # One answerCallbackQuery — the alert replaces the spinner dismiss.
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["json"]["text"], "This action is no longer available.")
        self.assertTrue(kwargs["json"]["show_alert"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_cancel_text_aborts_the_wizard_and_shows_menu(self, mock_post):
        # /cancel is the global escape: it works *mid-wizard*, where every
        # other command/text would be swallowed as a wizard answer.
        process_telegram_update(self._update("/cancel"), "https://api.telegram.org/botX")

        self.assertFalse(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        self.assertFalse(Card.objects.exists())
        _, kwargs = mock_post.call_args
        self.assertIn("OK, cancelled", kwargs["json"]["text"])
        callback_data = [
            b["callback_data"] for row in kwargs["json"]["reply_markup"]["inline_keyboard"] for b in row
        ]
        self.assertIn("menu:lookup", callback_data)

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_cancel_button_aborts_the_wizard_and_shows_menu(self, mock_post):
        process_telegram_update(self._callback(f"cancel:{self.pending.id}"), "https://api.telegram.org/botX")

        self.assertFalse(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        self.assertFalse(Card.objects.exists())
        _, kwargs = mock_post.call_args
        self.assertIn("OK, cancelled", kwargs["json"]["text"])
        self.assertIn("reply_markup", kwargs["json"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_cancel_works_from_a_finished_proposal(self, mock_post):
        # awaiting_field is "" once the proposal is on screen — the pending
        # row still exists, and /cancel should still discard it rather than
        # leave a stray Create button waiting.
        self.pending.back = "house"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["back", "awaiting_field"])

        process_telegram_update(self._update("cancel"), "https://api.telegram.org/botX")

        self.assertFalse(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("OK, cancelled", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_cancel_clears_the_stashed_pre_lang_lookup(self, mock_post):
        # The word/sentence stashed while waiting for /lang is part of the
        # in-progress state — the global escape clears it too.
        self.link.pending_lookup_text = "Haus"
        self.link.pending_lookup_card_type = "vocab"
        self.link.pending_lookup_expires_at = timezone.now() + timedelta(hours=1)
        self.link.save(
            update_fields=["pending_lookup_text", "pending_lookup_card_type", "pending_lookup_expires_at"]
        )

        process_telegram_update(self._update("/cancel"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.pending_lookup_text, "")
        self.assertIsNone(self.link.pending_lookup_expires_at)

    @patch("apps.notifications.management.commands.poll_telegram_updates.attach_thumbnail_from_url")
    @patch("apps.notifications.management.commands.poll_telegram_updates.create_vocab_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_finalize_creation_failure_replies_with_error_and_menu(self, mock_post, mock_create, mock_attach):
        # The row is claimed before creation, so a failure can't be retried
        # by re-tapping — the user must be told plainly that it failed and
        # shown the menu (see poll_telegram_updates._finalize).
        self.pending.back = "house"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["back", "awaiting_field"])
        mock_create.side_effect = RuntimeError("db hiccup")

        process_telegram_update(self._callback(f"create:{self.pending.id}"), "https://api.telegram.org/botX")

        self.assertFalse(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        self.assertEqual(Card.objects.count(), 0)
        mock_attach.assert_not_called()
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        self.assertIn("Something went wrong", sendmessage_calls[0].kwargs["json"]["text"])
        callback_data = [
            b["callback_data"]
            for row in sendmessage_calls[0].kwargs["json"]["reply_markup"]["inline_keyboard"]
            for b in row
        ]
        self.assertIn("menu:lookup", callback_data)


class CardImageSearchDisabledTests(APITestCase):
    """Automatic image lookup is off by default (CARD_IMAGE_SEARCH_ENABLED).
    The code stays in place behind the flag, but neither entry point fires."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        TelegramLink.objects.create(user=self.user, chat_id=777, default_language="de")
        self.pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", back="house",
            article="das", awaiting_field="reading",
        )

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_telegram_proposal_does_not_dispatch_an_image_search(self, mock_post, mock_delay):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})

        process_telegram_update(
            {"update_id": 1, "message": {"text": "/skip", "chat": {"id": 777}}},
            "https://api.telegram.org/botX",
        )

        mock_delay.assert_not_called()
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "")

    def test_find_image_endpoint_is_unavailable(self):
        config = DeckConfig.objects.create(user=self.user)
        deck = Deck.objects.create(user=self.user, name="D", language="de", config=config)
        card = Card.objects.create(deck=deck, language="de", front="Haus", back="house")
        self.client.force_authenticate(self.user)

        res = self.client.post(f"/api/cards/{card.id}/find-image/")

        self.assertEqual(res.status_code, 503)
        self.assertEqual(card.images.count(), 0)


class TelegramProposalImageTests(APITestCase):
    """The Create/Edit proposal is sent as text immediately; the picture (if
    any) is searched for in the background and edited into that same
    message afterward — see apps.notifications.tasks
    .find_and_attach_proposal_image. The actual download happens exactly
    once, if/when Create is tapped, via
    apps.cards.image_search.attach_thumbnail_from_url."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=777, default_language="de")
        self.pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", back="house",
            article="das", plural="Häuser", example="Das ist mein Haus.",
            awaiting_field="reading",
        )

    def _update(self, text):
        return {"update_id": 1, "message": {"text": text, "chat": {"id": 777}}}

    def _callback(self, data):
        return {"update_id": 1, "callback_query": {"id": "cb1", "data": data, "message": {"chat": {"id": 777}}}}

    @override_settings(CARD_IMAGE_SEARCH_ENABLED=True)
    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_proposal_is_sent_immediately_and_the_image_search_is_backgrounded(self, mock_post, mock_delay):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})

        process_telegram_update(self._update("/skip"), "https://api.telegram.org/botX")

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "")  # cleared, not searched for synchronously
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("sendMessage", args[0])
        self.assertIn("Word: Haus", kwargs["json"]["text"])
        mock_delay.assert_called_once_with(
            self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "", "Das ist mein Haus.",
        )

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_background_task_edits_the_message_when_an_image_is_found(self, mock_post):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {}})
        with patch(
            "apps.cards.image_search.find_thumbnail_url_for", return_value="https://images.example/apple.jpg"
        ):
            find_and_attach_proposal_image(
                self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "", "Das ist mein Haus.",
            )

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "https://images.example/apple.jpg")
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("editMessageMedia", args[0])
        self.assertEqual(kwargs["json"]["message_id"], 555)
        self.assertEqual(kwargs["json"]["media"]["media"], "https://images.example/apple.jpg")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_background_task_does_nothing_when_no_image_is_found(self, mock_post):
        with patch("apps.cards.image_search.find_thumbnail_url_for", return_value=""):
            find_and_attach_proposal_image(
                self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "", "Das ist mein Haus.",
            )

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "")
        mock_post.assert_not_called()

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_failed_search_releases_the_claim_for_a_later_attempt(self, mock_post):
        with patch("apps.cards.image_search.find_thumbnail_url_for", return_value=""):
            find_and_attach_proposal_image(
                self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "", "Das ist mein Haus.",
            )
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "")  # released, not stuck on the claim sentinel

        with patch(
            "apps.cards.image_search.find_thumbnail_url_for", return_value="https://images.example/apple.jpg",
        ):
            find_and_attach_proposal_image(
                self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "", "Das ist mein Haus.",
            )
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "https://images.example/apple.jpg")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_exception_during_search_releases_the_claim(self, mock_post):
        with patch("apps.cards.image_search.find_thumbnail_url_for", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                find_and_attach_proposal_image(
                    self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "", "Das ist mein Haus.",
                )
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "")  # released despite the failure

        with patch(
            "apps.cards.image_search.find_thumbnail_url_for", return_value="https://images.example/apple.jpg",
        ):
            find_and_attach_proposal_image(
                self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "", "Das ist mein Haus.",
            )
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "https://images.example/apple.jpg")

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_background_task_skips_editing_if_the_card_was_already_created(self, mock_post):
        pending_id = self.pending.id
        self.pending.delete()
        with patch(
            "apps.cards.image_search.find_thumbnail_url_for", return_value="https://images.example/apple.jpg"
        ):
            find_and_attach_proposal_image(
                pending_id, 777, 555, "Haus", "house", "de", "vocab", "", "Das ist mein Haus.",
            )

        mock_post.assert_not_called()

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_background_task_skips_editing_if_regenerated_in_the_meantime(self, mock_post):
        with patch(
            "apps.cards.image_search.find_thumbnail_url_for", return_value="https://images.example/apple.jpg"
        ):
            # A Regenerate changed the back after this task's snapshot was taken.
            find_and_attach_proposal_image(
                self.pending.id, 777, 555, "Haus", "a different meaning", "de", "vocab", "", "Das ist mein Haus.",
            )

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "")
        mock_post.assert_not_called()

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_background_task_skips_editing_if_only_reading_or_example_changed(self, mock_post):
        # The specific gap this staleness check exists for: a Regenerate can
        # keep the same translation while only changing the reading/example
        # — front/back alone wouldn't have caught this as stale.
        with patch(
            "apps.cards.image_search.find_thumbnail_url_for", return_value="https://images.example/apple.jpg"
        ):
            find_and_attach_proposal_image(
                self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "howss", "a different example",
            )

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "")
        mock_post.assert_not_called()

    @patch("apps.notifications.management.commands.poll_telegram_updates.attach_thumbnail_from_url")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_create_downloads_the_stored_url_exactly_once(self, mock_post, mock_attach):
        mock_attach.return_value = (Mock(), b"fake-jpeg-bytes")
        self.pending.image_url = "https://images.example/apple.jpg"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["image_url", "awaiting_field"])

        process_telegram_update(self._callback(f"create:{self.pending.id}"), "https://api.telegram.org/botX")

        card = Card.objects.get(front="Haus", deck__user=self.user)
        mock_attach.assert_called_once_with(card, "https://images.example/apple.jpg")
        self.assertEqual(mock_post.call_count, 2)  # answerCallbackQuery + sendPhoto
        args, _ = mock_post.call_args
        self.assertIn("sendPhoto", args[0])

    @patch("apps.notifications.management.commands.poll_telegram_updates.attach_thumbnail_from_url")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_create_skips_download_when_no_image_url_was_stored(self, mock_post, mock_attach):
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["awaiting_field"])

        process_telegram_update(self._callback(f"create:{self.pending.id}"), "https://api.telegram.org/botX")

        mock_attach.assert_not_called()
        self.assertEqual(mock_post.call_count, 2)  # answerCallbackQuery + sendMessage
        args, kwargs = mock_post.call_args
        self.assertIn("sendMessage", args[0])
        self.assertIn('Added "Haus"', kwargs["json"]["text"])
        self.assertIn("house", kwargs["json"]["text"])
        self.assertIn("To:", kwargs["json"]["text"])
        # The main menu comes back on the confirmation — without it,
        # PendingTelegramCard is already gone and the user has no guided
        # next step (see poll_telegram_updates._finalize).
        buttons = kwargs["json"]["reply_markup"]["inline_keyboard"]
        callback_data = [b["callback_data"] for row in buttons for b in row]
        self.assertIn("menu:lookup", callback_data)
        self.assertIn("menu:sentence", callback_data)
        self.assertIn("menu:settings", callback_data)

    @patch("apps.notifications.management.commands.poll_telegram_updates.attach_thumbnail_from_url")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_create_with_photo_also_restores_the_main_menu(self, mock_post, mock_attach):
        mock_attach.return_value = (Mock(), b"fake-jpeg-bytes")
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {}})
        self.pending.image_url = "https://images.example/apple.jpg"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["image_url", "awaiting_field"])

        process_telegram_update(self._callback(f"create:{self.pending.id}"), "https://api.telegram.org/botX")

        args, kwargs = mock_post.call_args
        self.assertIn("sendPhoto", args[0])
        # sendPhoto is multipart, so reply_markup travels as a JSON string.
        buttons = json.loads(kwargs["data"]["reply_markup"])["inline_keyboard"]
        callback_data = [b["callback_data"] for row in buttons for b in row]
        self.assertIn("menu:lookup", callback_data)

    @patch("apps.notifications.management.commands.poll_telegram_updates.attach_thumbnail_from_url")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_no_image_creates_card_without_attaching_even_when_an_image_was_found(
        self, mock_post, mock_attach
    ):
        # An image was already found and would normally be attached by
        # create: — no_image: must ignore it entirely, not just skip an
        # empty image_url.
        self.pending.image_url = "https://images.example/apple.jpg"
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["image_url", "awaiting_field"])

        process_telegram_update(self._callback(f"no_image:{self.pending.id}"), "https://api.telegram.org/botX")

        card = Card.objects.get(front="Haus", deck__user=self.user)
        self.assertFalse(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        mock_attach.assert_not_called()
        self.assertEqual(mock_post.call_count, 2)  # answerCallbackQuery + sendMessage
        args, kwargs = mock_post.call_args
        self.assertIn("sendMessage", args[0])
        self.assertIn('Added "Haus"', kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_no_image_double_tap_only_saves_one_card(self, mock_post):
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["awaiting_field"])

        process_telegram_update(self._callback(f"no_image:{self.pending.id}"), "https://api.telegram.org/botX")
        process_telegram_update(self._callback(f"no_image:{self.pending.id}"), "https://api.telegram.org/botX")

        # Inherited from _finalize's own claim-by-delete — no_image: adds no
        # claim of its own, so this only passes if that reuse is genuine.
        self.assertEqual(Card.objects.count(), 1)
        self.assertFalse(PendingTelegramCard.objects.filter(id=self.pending.id).exists())

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_create_and_no_image_race_only_saves_one_card(self, mock_post):
        # Whichever of the two taps wins the claim, exactly one card must
        # exist — proving the two buttons don't each carry their own claim.
        self.pending.awaiting_field = ""
        self.pending.save(update_fields=["awaiting_field"])

        process_telegram_update(self._callback(f"create:{self.pending.id}"), "https://api.telegram.org/botX")
        process_telegram_update(self._callback(f"no_image:{self.pending.id}"), "https://api.telegram.org/botX")

        self.assertEqual(Card.objects.count(), 1)

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_no_image_unknown_pending_id_is_noop(self, mock_post):
        process_telegram_update(self._callback("no_image:999999"), "https://api.telegram.org/botX")

        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["json"]["text"], "This card was already added.")
        self.assertTrue(kwargs["json"]["show_alert"])

    def test_proposal_keyboard_has_five_buttons_in_three_grouped_rows(self):
        keyboard = _proposal_keyboard(42)["inline_keyboard"]
        self.assertEqual(
            [[b["callback_data"] for b in row] for row in keyboard],
            [
                ["create:42", "no_image:42"],
                ["regenerate:42", "regenerate_image:42"],
                ["edit:42"],
            ],
        )


class TelegramSentenceInputTests(APITestCase):
    """/sentence <text> skips the translation/pronunciation picker entirely
    (unlike a plain word lookup) and lands directly on a proposal, using
    enrich_card the same way _regenerate does."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(
            user=self.user, chat_id=777, default_language="de", default_back_language="English",
        )

    def _update(self, text):
        return {"update_id": 1, "message": {"text": text, "chat": {"id": 777}}}

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_sentence_lands_directly_on_a_proposal(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {
            "back": "I am going to the cinema today.", "reading": "", "article": "none",
            "plural": "", "example": "",
        }
        process_telegram_update(self._update("/sentence Ich gehe heute ins Kino."), "https://api.telegram.org/botX")

        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.card_type, "sentence")
        self.assertEqual(pending.front, "Ich gehe heute ins Kino.")
        self.assertEqual(pending.back, "I am going to the cinema today.")
        self.assertEqual(pending.awaiting_field, "")
        self.assertEqual(Card.objects.count(), 0)
        mock_enrich.assert_called_once_with(
            "Ich gehe heute ins Kino.", "de", "sentence", "English",
        )
        # A typing cue, then a single message — no translation/pronunciation picker in between.
        self.assertEqual(mock_post.call_count, 2)
        _, kwargs = mock_post.call_args
        self.assertIn("Sentence: Ich gehe heute ins Kino.", kwargs["json"]["text"])
        self.assertNotIn("Which translation is correct?", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_requires_language_first(self, mock_post, mock_enrich):
        self.link.default_language = ""
        self.link.save(update_fields=["default_language"])
        process_telegram_update(self._update("/sentence Ich gehe heute ins Kino."), "https://api.telegram.org/botX")

        mock_enrich.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("/lang", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_bare_command_shows_usage(self, mock_post, mock_enrich):
        process_telegram_update(self._update("/sentence"), "https://api.telegram.org/botX")

        mock_enrich.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("Usage: /sentence", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_quota_exceeded_replies_with_message(self, mock_post, mock_quota):
        from rest_framework.exceptions import Throttled

        mock_quota.side_effect = Throttled(detail="You've reached today's AI limit (40).")
        process_telegram_update(self._update("/sentence Ich gehe heute ins Kino."), "https://api.telegram.org/botX")

        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("AI limit", kwargs["json"]["text"])

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_create_files_a_sentence_card_in_the_sentences_deck(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {"back": "I am going to the cinema.", "reading": "", "article": "none", "plural": "", "example": ""}
        process_telegram_update(self._update("/sentence Ich gehe ins Kino."), "https://api.telegram.org/botX")
        pending = PendingTelegramCard.objects.get(user=self.user)

        update = {"update_id": 2, "callback_query": {"id": "cb1", "data": f"create:{pending.id}", "message": {"chat": {"id": 777}}}}
        process_telegram_update(update, "https://api.telegram.org/botX")

        card = Card.objects.get(front="Ich gehe ins Kino.", deck__user=self.user)
        self.assertEqual(card.card_type, "sentence")
        self.assertEqual(card.deck.full_name, "Sentences (de)")
        self.assertFalse(PendingTelegramCard.objects.filter(id=pending.id).exists())

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_a_later_word_lookup_resets_card_type_back_to_vocab(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {"back": "I am going.", "reading": "", "article": "none", "plural": "", "example": ""}
        process_telegram_update(self._update("/sentence Ich gehe."), "https://api.telegram.org/botX")
        self.assertEqual(PendingTelegramCard.objects.get(user=self.user).card_type, "sentence")

        with patch(
            "apps.notifications.management.commands.poll_telegram_updates.enrich_card_options"
        ) as mock_options:
            mock_options.return_value = {"translations": [], "pronunciations": [], "article": "none", "plural": "", "example": ""}
            process_telegram_update(self._update("Baum"), "https://api.telegram.org/botX")

        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.card_type, "vocab")
        self.assertEqual(pending.front, "Baum")

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_sentence_input_clears_stale_options_from_a_previous_word_lookup(self, mock_post, mock_options, mock_delay):
        mock_options.return_value = {
            "translations": ["tree", "wood"], "pronunciations": ["baʊm"],
            "article": "der", "plural": "die Bäume", "example": "",
        }
        process_telegram_update(self._update("Baum"), "https://api.telegram.org/botX")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertTrue(pending.translation_options)

        # Finish the vocab wizard so awaiting_field is cleared, then switch to /sentence.
        pending.awaiting_field = ""
        pending.save(update_fields=["awaiting_field"])
        with patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card") as mock_enrich:
            mock_enrich.return_value = {"back": "I am going.", "reading": "", "article": "none", "plural": "", "example": ""}
            process_telegram_update(self._update("/sentence Ich gehe."), "https://api.telegram.org/botX")

        pending.refresh_from_db()
        self.assertEqual(pending.card_type, "sentence")
        self.assertEqual(pending.translation_options, [])
        self.assertEqual(pending.pronunciation_options, [])

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_regenerate_passes_sentence_card_type_to_enrich_card(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {"back": "I am going.", "reading": "", "article": "none", "plural": "", "example": ""}
        process_telegram_update(self._update("/sentence Ich gehe."), "https://api.telegram.org/botX")
        pending = PendingTelegramCard.objects.get(user=self.user)
        mock_enrich.reset_mock()
        mock_enrich.return_value = {"back": "I'm on my way.", "reading": "", "article": "none", "plural": "", "example": ""}

        update = {"update_id": 2, "callback_query": {"id": "cb1", "data": f"regenerate:{pending.id}", "message": {"chat": {"id": 777}}}}
        process_telegram_update(update, "https://api.telegram.org/botX")

        args, _ = mock_enrich.call_args
        self.assertEqual(args[2], "sentence")

    @override_settings(CARD_IMAGE_SEARCH_ENABLED=True)
    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_image_search_receives_sentence_card_type(self, mock_post, mock_enrich, mock_delay):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_enrich.return_value = {"back": "I am going.", "reading": "", "article": "none", "plural": "", "example": ""}
        process_telegram_update(self._update("/sentence Ich gehe."), "https://api.telegram.org/botX")

        pending = PendingTelegramCard.objects.get(user=self.user)
        mock_delay.assert_called_once_with(pending.id, 777, 555, "Ich gehe.", "I am going.", "de", "sentence", "", "")


class TelegramRegenerateTests(APITestCase):
    """Regenerate asks Gemini for a fresh take on the whole card — not a pick
    among candidates already fetched — and lands directly on a new proposal,
    with no intermediate translation/pronunciation prompt."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(
            user=self.user, chat_id=777, default_language="de", default_back_language="English",
        )
        self.pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", back="house", reading="haʊs",
            article="das", plural="die Häuser", example="Das ist mein Haus.",
            awaiting_field="",
        )

    def _callback(self, data, chat_id=777):
        return {"update_id": 1, "callback_query": {"id": "cb1", "data": data, "message": {"chat": {"id": chat_id}}}}

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_regenerate_lands_directly_on_a_new_proposal(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {
            "back": "home", "reading": "hoʊm", "article": "das",
            "plural": "die Häuser", "example": "Ich bin zu Hause.",
        }
        process_telegram_update(self._callback(f"regenerate:{self.pending.id}"), "https://api.telegram.org/botX")

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.back, "home")
        self.assertEqual(self.pending.reading, "hoʊm")
        self.assertEqual(self.pending.example, "Ich bin zu Hause.")
        self.assertEqual(Card.objects.count(), 0)
        # answerCallbackQuery + a typing cue + the new proposal — no picker screens in between.
        self.assertEqual(mock_post.call_count, 3)
        args, kwargs = mock_post.call_args
        self.assertIn("sendMessage", args[0])
        self.assertIn("Meaning: home", kwargs["json"]["text"])
        buttons = kwargs["json"]["reply_markup"]["inline_keyboard"]
        self.assertEqual(buttons[1][0]["callback_data"], f"regenerate:{self.pending.id}")

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_regenerate_passes_the_full_previous_proposal(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {"back": "home", "reading": "", "article": "das", "plural": "", "example": ""}
        process_telegram_update(self._callback(f"regenerate:{self.pending.id}"), "https://api.telegram.org/botX")

        mock_enrich.assert_called_once_with(
            "Haus", "de", "vocab", "English",
            previous_proposal={
                "back": "house", "reading": "haʊs", "article": "das",
                "plural": "die Häuser", "example": "Das ist mein Haus.",
            },
        )

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_blank_translation_keeps_the_previous_meaning(self, mock_post, mock_enrich, mock_delay):
        mock_enrich.return_value = {"back": "", "reading": "", "article": "none", "plural": "", "example": ""}
        process_telegram_update(self._callback(f"regenerate:{self.pending.id}"), "https://api.telegram.org/botX")

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.back, "house")  # unchanged — never blanked on a weak AI response
        self.assertEqual(self.pending.reading, "")     # other fields still take the fresh (blank) value

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_unknown_pending_id_is_noop(self, mock_post):
        process_telegram_update(self._callback("regenerate:999999"), "https://api.telegram.org/botX")
        # A stale regenerate tap gets exactly one answerCallbackQuery — the
        # alert explaining the dead button, replacing the plain dismiss.
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["json"]["text"], "This action is no longer available.")
        self.assertTrue(kwargs["json"]["show_alert"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_noop_while_wizard_still_in_progress(self, mock_post, mock_enrich):
        self.pending.awaiting_field = "reading"
        self.pending.save(update_fields=["awaiting_field"])
        process_telegram_update(self._callback(f"regenerate:{self.pending.id}"), "https://api.telegram.org/botX")
        mock_enrich.assert_not_called()
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.awaiting_field, "reading")

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_quota_exceeded_leaves_the_existing_proposal_untouched(self, mock_post, mock_quota):
        from rest_framework.exceptions import Throttled

        mock_quota.side_effect = Throttled(detail="You've reached today's AI limit (40).")
        process_telegram_update(self._callback(f"regenerate:{self.pending.id}"), "https://api.telegram.org/botX")

        self.pending.refresh_from_db()
        self.assertEqual(self.pending.back, "house")
        # The AI-limit warning is a sendMessage; the tap's answer is a
        # separate answerCallbackQuery with its own payload shape.
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        self.assertIn("AI limit", sendmessage_calls[0].kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_noop_for_pending_card_belonging_to_different_user(self, mock_post, mock_enrich):
        other_user = User.objects.create_user(email="other@example.com")
        TelegramLink.objects.create(user=other_user, chat_id=888)
        process_telegram_update(
            self._callback(f"regenerate:{self.pending.id}", chat_id=888), "https://api.telegram.org/botX"
        )
        mock_enrich.assert_not_called()
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.back, "house")


class TelegramRegenerateImageTests(APITestCase):
    """Regenerate Image only re-searches the picture — front/back/reading/
    example are never touched, unlike regenerate: (see TelegramRegenerateTests
    above). Edits the same proposal message instead of sending a new one."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(
            user=self.user, chat_id=777, default_language="de", default_back_language="English",
        )
        self.pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", back="house", reading="haʊs",
            article="das", plural="die Häuser", example="Das ist mein Haus.",
            awaiting_field="",
        )

    def _callback(self, data, chat_id=777, message_id=555):
        return {
            "update_id": 1,
            "callback_query": {
                "id": "cb1", "data": data, "message": {"chat": {"id": chat_id}, "message_id": message_id},
            },
        }

    @override_settings(CARD_IMAGE_SEARCH_ENABLED=True)
    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_dispatches_search_against_the_same_message_with_unchanged_content(
        self, mock_post, mock_enrich, mock_delay
    ):
        process_telegram_update(
            self._callback(f"regenerate_image:{self.pending.id}"), "https://api.telegram.org/botX"
        )

        mock_enrich.assert_not_called()  # text is never touched, unlike regenerate:
        mock_delay.assert_called_once_with(
            self.pending.id, 777, 555, "Haus", "house", "de", "vocab", "haʊs", "Das ist mein Haus.",
        )
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.back, "house")  # unchanged
        self.assertEqual(self.pending.image_url, "")  # reset, ready to be re-claimed

    @override_settings(CARD_IMAGE_SEARCH_ENABLED=True)
    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_consumes_no_ai_quota(self, mock_post, mock_quota, mock_delay):
        # Matches _send_proposal's own dispatch — the background image search
        # has never been quota-gated, only the word/sentence lookup is.
        process_telegram_update(
            self._callback(f"regenerate_image:{self.pending.id}"), "https://api.telegram.org/botX"
        )
        mock_quota.assert_not_called()

    @override_settings(CARD_IMAGE_SEARCH_ENABLED=True)
    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_resets_a_previously_found_image_before_redispatching(self, mock_post, mock_delay):
        self.pending.image_url = "https://images.example/old.jpg"
        self.pending.save(update_fields=["image_url"])

        process_telegram_update(
            self._callback(f"regenerate_image:{self.pending.id}"), "https://api.telegram.org/botX"
        )

        mock_delay.assert_called_once()
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, "")

    @override_settings(CARD_IMAGE_SEARCH_ENABLED=True)
    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_noops_while_a_search_is_already_in_flight(self, mock_post, mock_delay):
        # Regression test for the race this guard exists to close: a search
        # already claimed for this row (the sentinel find_and_attach_
        # proposal_image writes while running) must not be stomped back to ""
        # and redispatched — see _regenerate_image's docstring.
        from apps.notifications.tasks import _IMAGE_SEARCH_CLAIMED

        self.pending.image_url = _IMAGE_SEARCH_CLAIMED
        self.pending.save(update_fields=["image_url"])

        process_telegram_update(
            self._callback(f"regenerate_image:{self.pending.id}"), "https://api.telegram.org/botX"
        )

        mock_delay.assert_not_called()
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.image_url, _IMAGE_SEARCH_CLAIMED)  # untouched, not reset

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_shows_a_clear_message_when_image_search_is_disabled(self, mock_post, mock_delay):
        # CARD_IMAGE_SEARCH_ENABLED defaults to False — no override here.
        process_telegram_update(
            self._callback(f"regenerate_image:{self.pending.id}"), "https://api.telegram.org/botX"
        )

        mock_delay.assert_not_called()
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("answerCallbackQuery", args[0])
        self.assertIn("unavailable", kwargs["json"]["text"])
        self.assertTrue(kwargs["json"]["show_alert"])
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.awaiting_field, "")  # row untouched

    @override_settings(CARD_IMAGE_SEARCH_ENABLED=True)
    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_unknown_pending_id_is_noop(self, mock_post):
        process_telegram_update(self._callback("regenerate_image:999999"), "https://api.telegram.org/botX")

        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["json"]["text"], "This action is no longer available.")
        self.assertTrue(kwargs["json"]["show_alert"])

    @override_settings(CARD_IMAGE_SEARCH_ENABLED=True)
    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_noop_while_wizard_still_in_progress(self, mock_post, mock_delay):
        self.pending.awaiting_field = "reading"
        self.pending.save(update_fields=["awaiting_field"])

        process_telegram_update(
            self._callback(f"regenerate_image:{self.pending.id}"), "https://api.telegram.org/botX"
        )

        mock_delay.assert_not_called()
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.awaiting_field, "reading")


class TelegramMainMenuCallbackTests(APITestCase):
    """The /start menu's buttons (see _main_menu_keyboard) — each is a plain
    prompt with no side effects; the user's next message continues through
    the existing word-lookup/sentence/lang flows unchanged."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=777)

    def _callback(self, data):
        return {"update_id": 1, "callback_query": {"id": "cb1", "data": data, "message": {"chat": {"id": 777}}}}

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_lookup_prompts_without_creating_any_state(self, mock_post):
        process_telegram_update(self._callback("menu:lookup"), "https://api.telegram.org/botX")

        self.assertEqual(mock_post.call_count, 2)  # answerCallbackQuery + the prompt
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["json"]["text"], "Send me a word to look up.")
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_sentence_prompts_without_creating_any_state(self, mock_post):
        process_telegram_update(self._callback("menu:sentence"), "https://api.telegram.org/botX")

        self.assertEqual(mock_post.call_count, 2)
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["json"]["text"], "Send me a sentence.")
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_settings_shows_language_buttons(self, mock_post):
        process_telegram_update(self._callback("menu:settings"), "https://api.telegram.org/botX")

        # The tap is answered exactly once, and the language prompt is a
        # single reply — the menu is not a separate second sendMessage.
        answer_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/answerCallbackQuery")]
        self.assertEqual(len(answer_calls), 1)
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        kwargs = sendmessage_calls[0].kwargs
        self.assertIn("No language set yet", kwargs["json"]["text"])
        buttons = kwargs["json"]["reply_markup"]["inline_keyboard"]
        button_texts = [b["text"] for row in buttons for b in row]
        callback_data = [b["callback_data"] for row in buttons for b in row]
        self.assertIn("🇬🇧 English", button_texts)
        self.assertIn("🇩🇪 Deutsch", button_texts)
        self.assertIn("lang:en", callback_data)
        self.assertIn("lang:de", callback_data)
        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "")

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_settings_shows_the_current_language_when_already_set(self, mock_post):
        self.link.default_language = "de"
        self.link.save(update_fields=["default_language"])

        process_telegram_update(self._callback("menu:settings"), "https://api.telegram.org/botX")

        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        self.assertIn("currently set to German", sendmessage_calls[0].kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_lang_en_callback_sets_language_and_shows_main_menu(self, mock_post):
        process_telegram_update(self._callback("lang:en"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "en")
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        kwargs = sendmessage_calls[0].kwargs
        self.assertIn("English", kwargs["json"]["text"])
        # The main menu comes back — not the Settings keyboard — same as
        # every other successful /lang change (see _apply_language).
        buttons = kwargs["json"]["reply_markup"]["inline_keyboard"]
        callback_data = [b["callback_data"] for row in buttons for b in row]
        self.assertIn("menu:lookup", callback_data)

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_lang_de_callback_sets_language_and_shows_main_menu(self, mock_post):
        process_telegram_update(self._callback("lang:de"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "de")
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        self.assertIn("German", sendmessage_calls[0].kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_lang_callback_with_unrecognized_code_is_acknowledged_without_change(self, mock_post):
        # Can't come from our own keyboard (see _settings_keyboard) — a
        # stale/tampered button must still be a safe no-op, not a crash.
        process_telegram_update(self._callback("lang:fr"), "https://api.telegram.org/botX")

        self.link.refresh_from_db()
        self.assertEqual(self.link.default_language, "")
        mock_post.assert_called_once()
        args, _ = mock_post.call_args
        self.assertIn("answerCallbackQuery", args[0])

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_study_points_to_the_app_and_shows_menu(self, mock_post):
        # No in-bot study flow exists — this is purely a pointer to where
        # studying/reviewing actually happens, and the menu comes right
        # back so the tap doesn't dead-end the conversation.
        process_telegram_update(self._callback("menu:study"), "https://api.telegram.org/botX")

        self.assertEqual(mock_post.call_count, 2)  # answerCallbackQuery + the pointer text
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        kwargs = sendmessage_calls[0].kwargs
        self.assertIn("Nemo Anki app", kwargs["json"]["text"])
        self.assertIn("reply_markup", kwargs["json"])
        button_texts = [
            b["text"] for row in kwargs["json"]["reply_markup"]["inline_keyboard"] for b in row
        ]
        self.assertIn("🔎 Lookup word", button_texts)

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_help_shows_help_text_and_menu(self, mock_post):
        process_telegram_update(self._callback("menu:help"), "https://api.telegram.org/botX")

        self.assertEqual(mock_post.call_count, 2)  # answerCallbackQuery + the help text
        sendmessage_calls = [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]
        self.assertEqual(len(sendmessage_calls), 1)
        kwargs = sendmessage_calls[0].kwargs
        text = kwargs["json"]["text"]
        # Voice/image have no dedicated menu button — this is where a user
        # who taps ❓ Help learns they exist, in friendly terms.
        self.assertIn("voice message", text)
        self.assertIn("image", text)
        self.assertNotIn("ocr", text.lower())
        self.assertIn("under 30s", text)
        self.assertIn("up to 10MB", text)
        self.assertIn("reply_markup", kwargs["json"])
        button_texts = [
            b["text"] for row in kwargs["json"]["reply_markup"]["inline_keyboard"] for b in row
        ]
        self.assertIn("📚 Study", button_texts)

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_unrecognized_callback_data_is_still_acknowledged(self, mock_post):
        # Anything that matches no known prefix — a typo, a future client
        # sending something unexpected — must still dismiss the tapped
        # button's loading spinner instead of leaving it stuck forever.
        process_telegram_update(self._callback("menu:bogus"), "https://api.telegram.org/botX")

        mock_post.assert_called_once()
        args, _ = mock_post.call_args
        self.assertIn("answerCallbackQuery", args[0])

    @patch("apps.notifications.management.commands.poll_telegram_updates._FIRE_AND_FORGET", new=_SyncExecutor())
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_stale_pre_redesign_menu_lang_callback_is_still_acknowledged(self, mock_post):
        # This redesign renamed menu:lang to menu:settings. A keyboard sent
        # to a user just before deploy still carries the old callback_data
        # — tapping it must not hang, even though nothing handles it by name
        # anymore (see the fallback in _handle_callback_query).
        process_telegram_update(self._callback("menu:lang"), "https://api.telegram.org/botX")

        mock_post.assert_called_once()
        args, _ = mock_post.call_args
        self.assertIn("answerCallbackQuery", args[0])

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_lookup_then_word_continues_through_existing_flow(self, mock_post, mock_enrich):
        self.link.default_language = "de"
        self.link.save(update_fields=["default_language"])
        mock_enrich.return_value = {
            "translations": [], "pronunciations": [], "article": "none", "plural": "", "example": "",
        }

        process_telegram_update(self._callback("menu:lookup"), "https://api.telegram.org/botX")
        mock_enrich.assert_not_called()

        update = {"update_id": 2, "message": {"text": "Haus", "chat": {"id": 777}}}
        process_telegram_update(update, "https://api.telegram.org/botX")

        mock_enrich.assert_called_once_with("Haus", "de", "vocab", "English")
        self.assertTrue(PendingTelegramCard.objects.filter(user=self.user, front="Haus").exists())

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_lookup_during_wizard_guides_instead_of_swallowing(self, mock_post):
        # A menu prompt mid-wizard must not send the user's next message
        # into the wizard as a translation — point them at the escape instead
        # and leave the in-progress card intact.
        pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", awaiting_field="back",
        )

        process_telegram_update(self._callback("menu:lookup"), "https://api.telegram.org/botX")

        self.assertTrue(PendingTelegramCard.objects.filter(id=pending.id).exists())
        self.assertFalse(Card.objects.exists())
        _, kwargs = mock_post.call_args
        self.assertIn("middle of a card", kwargs["json"]["text"])
        self.assertIn("/cancel", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_menu_sentence_during_wizard_guides_instead_of_swallowing(self, mock_post):
        pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", awaiting_field="reading",
        )

        process_telegram_update(self._callback("menu:sentence"), "https://api.telegram.org/botX")

        self.assertTrue(PendingTelegramCard.objects.filter(id=pending.id).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("middle of a card", kwargs["json"]["text"])


class TelegramCallbackQueryEdgeCaseTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.link = TelegramLink.objects.create(user=self.user, chat_id=777)
        self.pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", back="house",
            article="das", plural="Häuser", example="Das ist mein Haus.",
            awaiting_field="reading",
        )

    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_noop_for_pending_card_belonging_to_different_user(self, mock_post):
        other_user = User.objects.create_user(email="other@example.com")
        TelegramLink.objects.create(user=other_user, chat_id=888)
        update = {
            "update_id": 1,
            "callback_query": {
                "id": "cb1", "data": f"choose_reading:{self.pending.id}:0",
                "message": {"chat": {"id": 888}},
            },
        }
        process_telegram_update(update, "https://api.telegram.org/botX")
        self.assertTrue(PendingTelegramCard.objects.filter(id=self.pending.id).exists())
        self.assertFalse(Card.objects.filter(front="Haus").exists())


@override_settings(TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_WEBHOOK_SECRET="hook-secret")
class TelegramWebhookTests(APITestCase):
    """The webhook endpoint is the production delivery path for bot updates
    (no poller worker) — its secret gate and dispatch are worth pinning."""

    URL = "/api/notifications/telegram/webhook"
    UPDATE = {"update_id": 7, "message": {"chat": {"id": 123}, "text": "/help"}}

    def _post(self, secret: str | None):
        headers = {"HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN": secret} if secret else {}
        return self.client.post(self.URL, self.UPDATE, format="json", **headers)

    @patch("apps.notifications.management.commands.poll_telegram_updates._process_update_safely")
    def test_valid_secret_dispatches_the_update(self, mock_process):
        res = self._post("hook-secret")
        self.assertEqual(res.status_code, 200)
        # Processing happens on a short-lived thread; give it a moment.
        for _ in range(50):
            if mock_process.called:
                break
            import time as _time

            _time.sleep(0.02)
        mock_process.assert_called_once()
        update, api = mock_process.call_args.args
        self.assertEqual(update["update_id"], 7)
        self.assertIn("test-token", api)

    @patch("apps.notifications.management.commands.poll_telegram_updates._process_update_safely")
    def test_wrong_secret_is_rejected(self, mock_process):
        self.assertEqual(self._post("nope").status_code, 403)
        self.assertEqual(self._post(None).status_code, 403)
        mock_process.assert_not_called()

    @patch("apps.notifications.management.commands.poll_telegram_updates._process_update_safely")
    def test_unconfigured_secret_rejects_everything(self, mock_process):
        with override_settings(TELEGRAM_WEBHOOK_SECRET=""):
            self.assertEqual(self._post("").status_code, 403)
            self.assertEqual(self._post("hook-secret").status_code, 403)
        mock_process.assert_not_called()


class TelegramVoiceMessageTests(APITestCase):
    """Voice messages are an *input method*, not a separate premium AI
    feature: the audio is transcribed (Gemini — one quota unit, the same
    logical lookup a typed word costs) and the result is routed through the
    exact same word/sentence card pipeline as typed text, via
    _propose_word/_propose_sentence."""

    def setUp(self):
        self.user = User.objects.create_user(email="voice@example.com")
        self.link = TelegramLink.objects.create(
            user=self.user, chat_id=777, default_language="de", default_back_language="English",
        )

    def _voice(self, file_id="voice1", duration=3, file_size=5000, mime="audio/ogg"):
        return {
            "update_id": 1,
            "message": {
                "voice": {
                    "file_id": file_id, "duration": duration, "file_size": file_size, "mime_type": mime,
                },
                "chat": {"id": 777},
            },
        }

    def _sendmessage_calls(self, mock_post):
        return [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.transcribe_audio")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_word_flows_into_the_existing_word_pipeline(
        self, mock_post, mock_download, mock_transcribe, mock_enrich, mock_delay
    ):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = b"oggdata"
        mock_transcribe.return_value = {"text": "Haus", "kind": "word"}
        mock_enrich.return_value = {
            "translations": ["house", "home"], "pronunciations": ["howss"],
            "article": "das", "plural": "Häuser", "example": "Das ist mein Haus.",
        }

        process_telegram_update(self._voice(), "https://api.telegram.org/botX")

        # The audio is downloaded from Telegram's file host, transcribed once,
        # then fed through the exact same _propose_word pipeline as typed text.
        mock_download.assert_called_once_with(
            "https://api.telegram.org/botX", "voice1", max_bytes=10 * 1024 * 1024
        )
        mock_transcribe.assert_called_once_with(b"oggdata", mime_type="audio/ogg", language="de")
        mock_enrich.assert_called_once_with("Haus", "de", "vocab", "English")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.card_type, "vocab")
        self.assertEqual(pending.front, "Haus")
        self.assertEqual(pending.back, "house")
        self.assertEqual(pending.reading, "howss")
        self.assertEqual(pending.awaiting_field, "")
        sendmessage_calls = self._sendmessage_calls(mock_post)
        # The transcription echo comes first, then the proposal built on it —
        # a misheard word is visible before a full proposal is read.
        self.assertEqual(len(sendmessage_calls), 2)
        self.assertIn('I heard: "Haus"', sendmessage_calls[0].kwargs["json"]["text"])
        self.assertIn("Meaning: house", sendmessage_calls[1].kwargs["json"]["text"])

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.transcribe_audio")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_sentence_flows_into_the_existing_sentence_pipeline(
        self, mock_post, mock_download, mock_transcribe, mock_enrich, mock_delay
    ):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = b"oggdata"
        mock_transcribe.return_value = {"text": "Ich gehe ins Kino.", "kind": "sentence"}
        mock_enrich.return_value = {
            "back": "I am going to the cinema.", "reading": "", "article": "none",
            "plural": "", "example": "",
        }

        process_telegram_update(self._voice(), "https://api.telegram.org/botX")

        mock_enrich.assert_called_once_with("Ich gehe ins Kino.", "de", "sentence", "English")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.card_type, "sentence")
        self.assertEqual(pending.front, "Ich gehe ins Kino.")
        self.assertEqual(pending.back, "I am going to the cinema.")
        self.assertEqual(pending.awaiting_field, "")
        sendmessage_calls = self._sendmessage_calls(mock_post)
        self.assertIn('I heard: "Ich gehe ins Kino."', sendmessage_calls[0].kwargs["json"]["text"])
        self.assertIn("Sentence: Ich gehe ins Kino.", sendmessage_calls[1].kwargs["json"]["text"])

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.transcribe_audio")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_consumes_quota_exactly_once(
        self, mock_post, mock_quota, mock_download, mock_transcribe, mock_enrich, mock_delay
    ):
        # Transcription + enrichment are two Gemini calls, but they are one
        # logical lookup — quota must be charged exactly once, up front.
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = b"oggdata"
        mock_transcribe.return_value = {"text": "Haus", "kind": "word"}
        mock_enrich.return_value = {
            "translations": ["house"], "pronunciations": [], "article": "das", "plural": "", "example": "",
        }

        process_telegram_update(self._voice(), "https://api.telegram.org/botX")

        mock_quota.assert_called_once_with(self.user)

    @patch("apps.notifications.management.commands.poll_telegram_updates.transcribe_audio")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_without_language_prompts_lang(self, mock_post, mock_quota, mock_download, mock_transcribe):
        self.link.default_language = ""
        self.link.save(update_fields=["default_language"])

        process_telegram_update(self._voice(), "https://api.telegram.org/botX")

        mock_quota.assert_not_called()
        mock_download.assert_not_called()
        mock_transcribe.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("/lang", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_too_long_is_rejected(self, mock_post, mock_quota, mock_download):
        process_telegram_update(self._voice(duration=60), "https://api.telegram.org/botX")

        mock_quota.assert_not_called()
        mock_download.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("under 30s", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_too_large_is_rejected(self, mock_post, mock_quota, mock_download):
        process_telegram_update(
            self._voice(file_size=10 * 1024 * 1024 + 1), "https://api.telegram.org/botX"
        )

        mock_quota.assert_not_called()
        mock_download.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("too large", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.transcribe_audio")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_download_failure_degrades_to_text_prompt(self, mock_post, mock_download, mock_transcribe):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = None

        process_telegram_update(self._voice(), "https://api.telegram.org/botX")

        mock_transcribe.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        sendmessage_calls = self._sendmessage_calls(mock_post)
        self.assertEqual(len(sendmessage_calls), 1)
        self.assertIn("couldn't download", sendmessage_calls[0].kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.transcribe_audio")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_transcription_failure_degrades_to_text_prompt(
        self, mock_post, mock_download, mock_transcribe, mock_enrich
    ):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = b"oggdata"
        mock_transcribe.return_value = {"text": "", "kind": "word"}

        process_telegram_update(self._voice(), "https://api.telegram.org/botX")

        mock_enrich.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        sendmessage_calls = self._sendmessage_calls(mock_post)
        self.assertEqual(len(sendmessage_calls), 1)
        self.assertIn("couldn't make out", sendmessage_calls[0].kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_mid_wizard_is_rejected_not_parsed(self, mock_post, mock_download):
        pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", back="", awaiting_field="back",
        )

        process_telegram_update(self._voice(), "https://api.telegram.org/botX")

        mock_download.assert_not_called()
        pending.refresh_from_db()
        self.assertEqual(pending.awaiting_field, "back")
        _, kwargs = mock_post.call_args
        self.assertIn("as text", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_requires_connected_account(self, mock_post, mock_download):
        update = {
            "update_id": 1,
            "message": {
                "voice": {"file_id": "v1", "duration": 2, "file_size": 1000},
                "chat": {"id": 999},
            },
        }

        process_telegram_update(update, "https://api.telegram.org/botX")

        mock_download.assert_not_called()
        _, kwargs = mock_post.call_args
        self.assertIn("Connect your account", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_voice_quota_exceeded_replies_with_message(self, mock_post, mock_quota, mock_download):
        from rest_framework.exceptions import Throttled

        mock_quota.side_effect = Throttled(detail="You've reached today's AI limit (40).")

        process_telegram_update(self._voice(), "https://api.telegram.org/botX")

        mock_download.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("AI limit", kwargs["json"]["text"])


class TelegramPhotoMessageTests(APITestCase):
    """Photo messages are an *input method*, not a separate premium AI
    feature: the image is OCR'd (Gemini — one quota unit, the same logical
    lookup a typed word costs) and the result is routed through the exact
    same word/sentence card pipeline as typed text, via
    _propose_word/_propose_sentence."""

    def setUp(self):
        self.user = User.objects.create_user(email="photo@example.com")
        self.link = TelegramLink.objects.create(
            user=self.user, chat_id=777, default_language="de", default_back_language="English",
        )

    def _photo(self, sizes=None, chat_id=777):
        return {
            "update_id": 1,
            "message": {
                "photo": sizes or [
                    {"file_id": "small", "width": 320, "height": 240, "file_size": 2000},
                    {"file_id": "large", "width": 1280, "height": 960, "file_size": 5000},
                ],
                "chat": {"id": chat_id},
            },
        }

    def _sendmessage_calls(self, mock_post):
        return [c for c in mock_post.call_args_list if c.args[0].endswith("/sendMessage")]

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.extract_text_from_image")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_photo_word_flows_into_the_existing_word_pipeline(
        self, mock_post, mock_download, mock_ocr, mock_enrich, mock_delay
    ):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = b"jpegdata"
        mock_ocr.return_value = {"text": "Haus", "kind": "word"}
        mock_enrich.return_value = {
            "translations": ["house", "home"], "pronunciations": ["howss"],
            "article": "das", "plural": "Häuser", "example": "Das ist mein Haus.",
        }

        process_telegram_update(self._photo(), "https://api.telegram.org/botX")

        # The largest photo size is downloaded, OCR'd once, then fed through
        # the exact same _propose_word pipeline as typed text.
        mock_download.assert_called_once_with(
            "https://api.telegram.org/botX", "large", max_bytes=10 * 1024 * 1024
        )
        mock_ocr.assert_called_once_with(b"jpegdata", mime_type="image/jpeg", language="de")
        mock_enrich.assert_called_once_with("Haus", "de", "vocab", "English")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.card_type, "vocab")
        self.assertEqual(pending.front, "Haus")
        self.assertEqual(pending.back, "house")
        self.assertEqual(pending.reading, "howss")
        self.assertEqual(pending.awaiting_field, "")
        sendmessage_calls = self._sendmessage_calls(mock_post)
        # The OCR echo comes first, then the proposal built on it — a misread
        # photo is visible before a full proposal is read.
        self.assertEqual(len(sendmessage_calls), 2)
        self.assertIn('📷 I read: "Haus"', sendmessage_calls[0].kwargs["json"]["text"])
        self.assertIn("Meaning: house", sendmessage_calls[1].kwargs["json"]["text"])

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card")
    @patch("apps.notifications.management.commands.poll_telegram_updates.extract_text_from_image")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_photo_sentence_flows_into_the_existing_sentence_pipeline(
        self, mock_post, mock_download, mock_ocr, mock_enrich, mock_delay
    ):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = b"jpegdata"
        mock_ocr.return_value = {"text": "Ich gehe ins Kino.", "kind": "sentence"}
        mock_enrich.return_value = {
            "back": "I am going to the cinema.", "reading": "", "article": "none",
            "plural": "", "example": "",
        }

        process_telegram_update(self._photo(), "https://api.telegram.org/botX")

        mock_enrich.assert_called_once_with("Ich gehe ins Kino.", "de", "sentence", "English")
        pending = PendingTelegramCard.objects.get(user=self.user)
        self.assertEqual(pending.card_type, "sentence")
        self.assertEqual(pending.front, "Ich gehe ins Kino.")
        self.assertEqual(pending.back, "I am going to the cinema.")
        self.assertEqual(pending.awaiting_field, "")
        sendmessage_calls = self._sendmessage_calls(mock_post)
        self.assertIn('📷 I read: "Ich gehe ins Kino."', sendmessage_calls[0].kwargs["json"]["text"])
        self.assertIn("Sentence: Ich gehe ins Kino.", sendmessage_calls[1].kwargs["json"]["text"])

    @patch("apps.notifications.tasks.find_and_attach_proposal_image.delay")
    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.extract_text_from_image")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_photo_consumes_quota_exactly_once(
        self, mock_post, mock_quota, mock_download, mock_ocr, mock_enrich, mock_delay
    ):
        # OCR + enrichment are two Gemini calls, but they are one logical
        # lookup — quota must be charged exactly once, up front.
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = b"jpegdata"
        mock_ocr.return_value = {"text": "Haus", "kind": "word"}
        mock_enrich.return_value = {
            "translations": ["house"], "pronunciations": [], "article": "das", "plural": "", "example": "",
        }

        process_telegram_update(self._photo(), "https://api.telegram.org/botX")

        mock_quota.assert_called_once_with(self.user)

    @patch("apps.notifications.management.commands.poll_telegram_updates.extract_text_from_image")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_photo_without_language_prompts_lang(self, mock_post, mock_quota, mock_download, mock_ocr):
        self.link.default_language = ""
        self.link.save(update_fields=["default_language"])

        process_telegram_update(self._photo(), "https://api.telegram.org/botX")

        mock_quota.assert_not_called()
        mock_download.assert_not_called()
        mock_ocr.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("/lang", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_photo_too_large_is_rejected(self, mock_post, mock_quota, mock_download):
        process_telegram_update(
            self._photo(
                sizes=[{"file_id": "big", "width": 4000, "height": 3000, "file_size": 10 * 1024 * 1024 + 1}]
            ),
            "https://api.telegram.org/botX",
        )

        mock_quota.assert_not_called()
        mock_download.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("too large", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.extract_text_from_image")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_download_failure_degrades_to_text_prompt(self, mock_post, mock_download, mock_ocr):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = None

        process_telegram_update(self._photo(), "https://api.telegram.org/botX")

        mock_ocr.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        sendmessage_calls = self._sendmessage_calls(mock_post)
        self.assertEqual(len(sendmessage_calls), 1)
        self.assertIn("couldn't download", sendmessage_calls[0].kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.enrich_card_options")
    @patch("apps.notifications.management.commands.poll_telegram_updates.extract_text_from_image")
    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_ocr_failure_degrades_to_text_prompt(
        self, mock_post, mock_download, mock_ocr, mock_enrich
    ):
        mock_post.return_value = Mock(json=lambda: {"ok": True, "result": {"message_id": 555}})
        mock_download.return_value = b"jpegdata"
        mock_ocr.return_value = {"text": "", "kind": "word"}

        process_telegram_update(self._photo(), "https://api.telegram.org/botX")

        mock_enrich.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        sendmessage_calls = self._sendmessage_calls(mock_post)
        self.assertEqual(len(sendmessage_calls), 1)
        self.assertIn("couldn't make out", sendmessage_calls[0].kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_photo_mid_wizard_is_rejected_not_parsed(self, mock_post, mock_download):
        pending = PendingTelegramCard.objects.create(
            user=self.user, language="de", front="Haus", back="", awaiting_field="back",
        )

        process_telegram_update(self._photo(), "https://api.telegram.org/botX")

        mock_download.assert_not_called()
        pending.refresh_from_db()
        self.assertEqual(pending.awaiting_field, "back")
        _, kwargs = mock_post.call_args
        self.assertIn("as text", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_photo_requires_connected_account(self, mock_post, mock_download):
        process_telegram_update(self._photo(chat_id=999), "https://api.telegram.org/botX")

        mock_download.assert_not_called()
        _, kwargs = mock_post.call_args
        self.assertIn("Connect your account", kwargs["json"]["text"])

    @patch("apps.notifications.management.commands.poll_telegram_updates.download_telegram_file")
    @patch("apps.notifications.management.commands.poll_telegram_updates.consume_ai_quota")
    @patch("apps.notifications.management.commands.poll_telegram_updates.requests.post")
    def test_photo_quota_exceeded_replies_with_message(self, mock_post, mock_quota, mock_download):
        from rest_framework.exceptions import Throttled

        mock_quota.side_effect = Throttled(detail="You've reached today's AI limit (40).")

        process_telegram_update(self._photo(), "https://api.telegram.org/botX")

        mock_download.assert_not_called()
        self.assertFalse(PendingTelegramCard.objects.filter(user=self.user).exists())
        _, kwargs = mock_post.call_args
        self.assertIn("AI limit", kwargs["json"]["text"])
