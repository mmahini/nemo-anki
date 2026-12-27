import datetime
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db.models import F
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.subscriptions.models import Subscription
from apps.subscriptions.plans import BASIC, REFERRAL_BONUS_DAYS

from .languages import UI_LANGUAGES
from .models import EmailOTP

User = get_user_model()


class MeOnboardingTests(APITestCase):
    """`onboarded` is the flag the client uses to route a fresh account into the
    welcome flow, so its read/write behaviour is worth pinning down."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)
        self.url = reverse("me")

    def test_new_account_is_not_onboarded(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["onboarded"])

    def test_completing_onboarding_stamps_the_time(self):
        res = self.client.patch(self.url, {"onboarded": True})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["onboarded"])
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.onboarded_at)

    def test_replaying_onboarding_keeps_the_original_time(self):
        self.client.patch(self.url, {"onboarded": True})
        self.user.refresh_from_db()
        first = self.user.onboarded_at
        self.client.patch(self.url, {"onboarded": True})
        self.user.refresh_from_db()
        self.assertEqual(self.user.onboarded_at, first)

    def test_onboarding_can_be_reset(self):
        self.client.patch(self.url, {"onboarded": True})
        res = self.client.patch(self.url, {"onboarded": False})
        self.assertFalse(res.data["onboarded"])
        self.user.refresh_from_db()
        self.assertIsNone(self.user.onboarded_at)

    def test_welcome_flow_saves_name_and_language_together(self):
        res = self.client.patch(
            self.url, {"display_name": "Mohammad", "ui_language": "fa", "onboarded": True}
        )
        self.assertEqual(res.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, "Mohammad")
        self.assertEqual(self.user.ui_language, "fa")
        self.assertIsNotNone(self.user.onboarded_at)

    def test_every_interface_language_can_be_saved(self):
        for code in UI_LANGUAGES:
            res = self.client.patch(self.url, {"ui_language": code})
            self.assertEqual((res.status_code, res.data["ui_language"]), (200, code))

    def test_unknown_interface_language_is_rejected(self):
        res = self.client.patch(self.url, {"ui_language": "xx"})
        self.assertEqual(res.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.ui_language, "en")

    def test_interface_language_leaves_content_languages_alone(self):
        self.client.patch(
            self.url, {"learning_languages": ["de"], "known_languages": ["en"]}, format="json"
        )
        res = self.client.patch(self.url, {"ui_language": "ar"})
        self.assertEqual(res.data["learning_languages"], ["de"])
        self.assertEqual(res.data["known_languages"], ["en"])

    def test_feature_flags_stay_read_only(self):
        # A user must not be able to grant themselves a gated capability.
        self.client.patch(self.url, {"feature_flags": ["book_upload"]})
        self.user.refresh_from_db()
        self.assertEqual(self.user.feature_flags, [])

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 401)


class OnboardingBackfillQueryTests(TestCase):
    """Migration 0006 resets the accounts migration 0005 had grandfathered, and
    tells them apart by `onboarded_at == date_joined` — the exact stamp 0005
    wrote. Getting that predicate wrong would either miss existing users or wipe
    a real completion, so it's pinned here rather than only living in a migration.
    """

    QUERY = {"onboarded_at": F("date_joined")}

    def _user(self, email, *, joined_days_ago, onboarded_at="same"):
        user = User.objects.create_user(email=email)
        joined = timezone.now() - datetime.timedelta(days=joined_days_ago)
        stamp = joined if onboarded_at == "same" else onboarded_at
        User.objects.filter(pk=user.pk).update(date_joined=joined, onboarded_at=stamp)
        return user

    def test_resets_only_the_grandfathered_accounts(self):
        # Stamped by 0005 with its own date_joined.
        grandfathered = self._user("old@example.com", joined_days_ago=30)
        # Actually walked the flow: stamped with "now", never equal to date_joined.
        completed = self._user("done@example.com", joined_days_ago=2, onboarded_at=timezone.now())
        # Signed up after 0005 and still waiting — already NULL.
        pending = self._user("new@example.com", joined_days_ago=0, onboarded_at=None)

        reset = User.objects.filter(**self.QUERY).update(onboarded_at=None)

        self.assertEqual(reset, 1)
        grandfathered.refresh_from_db()
        completed.refresh_from_db()
        pending.refresh_from_db()
        self.assertIsNone(grandfathered.onboarded_at, "existing user should see the intro")
        self.assertIsNotNone(completed.onboarded_at, "a real completion must survive")
        self.assertIsNone(pending.onboarded_at)

    def test_is_idempotent(self):
        self._user("old@example.com", joined_days_ago=30)
        self.assertEqual(User.objects.filter(**self.QUERY).update(onboarded_at=None), 1)
        # Re-running (a replayed migration, a re-deploy) must not reset anyone
        # who has since finished the flow.
        self.assertEqual(User.objects.filter(**self.QUERY).update(onboarded_at=None), 0)


class ReferralTests(APITestCase):
    """Signing up through an invite link records the inviter and gifts a month
    of Basic — but only on account creation, and never for a bad code."""

    def setUp(self):
        self.referrer = User.objects.create_user(email="inviter@example.com")
        self.url = reverse("auth-verify-otp")

    def _verify(self, email: str, referral_code: str = ""):
        otp = EmailOTP.issue(email=email)
        payload = {"otp_id": str(otp.id), "code": otp.code}
        if referral_code:
            payload["referral_code"] = referral_code
        return self.client.post(self.url, payload)

    def test_signup_with_invite_grants_a_month_of_basic(self):
        res = self._verify("invited@example.com", self.referrer.referral_code)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["referral_applied"])

        invited = User.objects.get(email="invited@example.com")
        self.assertEqual(invited.referred_by, self.referrer)
        sub = Subscription.for_user(invited)
        self.assertEqual(sub.computed_state, Subscription.ACTIVE)
        self.assertEqual(sub.active_tier, BASIC)
        expected_end = timezone.now() + datetime.timedelta(days=REFERRAL_BONUS_DAYS)
        self.assertAlmostEqual(
            sub.current_period_end.timestamp(), expected_end.timestamp(), delta=60
        )
        # A gift, not a purchase — no plan recorded.
        self.assertEqual(sub.plan, "")

    def test_unknown_code_still_signs_up_without_reward(self):
        res = self._verify("invited@example.com", "nosuchcode")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["referral_applied"])
        invited = User.objects.get(email="invited@example.com")
        self.assertIsNone(invited.referred_by)
        self.assertEqual(Subscription.for_user(invited).computed_state, Subscription.TRIAL)


    def test_returning_user_gets_no_reward(self):
        existing = User.objects.create_user(email="veteran@example.com")
        res = self._verify("veteran@example.com", self.referrer.referral_code)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["referral_applied"])
        existing.refresh_from_db()
        self.assertIsNone(existing.referred_by)
        self.assertEqual(Subscription.for_user(existing).computed_state, Subscription.TRIAL)

    def test_every_user_gets_a_unique_referral_code(self):
        another = User.objects.create_user(email="other@example.com")
        self.assertTrue(self.referrer.referral_code)
        self.assertTrue(another.referral_code)
        self.assertNotEqual(self.referrer.referral_code, another.referral_code)

    def test_referral_code_is_exposed_but_read_only_on_me(self):
        self.client.force_authenticate(self.referrer)
        me = reverse("me")
        res = self.client.get(me)
        self.assertEqual(res.data["referral_code"], self.referrer.referral_code)
        self.client.patch(me, {"referral_code": "hacked123"})
        self.referrer.refresh_from_db()
        self.assertNotEqual(self.referrer.referral_code, "hacked123")


class SignInLanguageTests(APITestCase):
    """The device's interface language only decides what a new account starts in."""

    def setUp(self):
        # Sign-ins are rate limited per IP; don't use up the other tests' share.
        self.addCleanup(cache.clear)

    def _verify(self, email, **extra):
        otp = EmailOTP.issue(email=email)
        res = self.client.post(
            reverse("auth-verify-otp"), {"otp_id": str(otp.id), "code": otp.code, **extra}
        )
        self.assertEqual(res.status_code, 200)
        return res.data["user"]["ui_language"]

    def test_new_account_starts_in_the_device_language(self):
        self.assertEqual(self._verify("new@example.com", ui_language="tr"), "tr")

    def test_saved_language_is_not_overridden(self):
        User.objects.create_user(email="old@example.com", ui_language="fa")
        self.assertEqual(self._verify("old@example.com", ui_language="de"), "fa")

    def test_missing_or_unknown_language_means_english(self):
        self.assertEqual(self._verify("a@example.com"), "en")
        self.assertEqual(self._verify("b@example.com", ui_language="klingon"), "en")


class NewUserTelegramNotificationTests(APITestCase):
    def setUp(self):
        self.url = reverse("auth-verify-otp")

    def _verify(self, email: str):
        otp = EmailOTP.issue(email=email)
        return self.client.post(self.url, {"otp_id": str(otp.id), "code": otp.code})

    @patch("apps.accounts.views.notify_new_user_signup")
    def test_first_signup_notifies(self, mock_notify):
        self._verify("brandnew@example.com")
        mock_notify.assert_called_once()
        notified_user = mock_notify.call_args.args[0]
        self.assertEqual(notified_user.email, "brandnew@example.com")

    @patch("apps.accounts.views.notify_new_user_signup")
    def test_returning_signin_does_not_notify(self, mock_notify):
        User.objects.create_user(email="already@example.com")
        self._verify("already@example.com")
        mock_notify.assert_not_called()


class SignupCdpTests(TestCase):
    """`signup` is emitted server-side at the moment the account row is
    created — the client only mirrors `is_new_user` for its welcome flow."""

    def _verify(self, email):
        from rest_framework.test import APIClient

        client = APIClient()
        res = client.post(reverse("auth-request-otp"), {"email": email})
        otp_id, code = res.data["otp_id"], res.data["dev_code"]
        return client.post(reverse("auth-verify-otp"), {"otp_id": otp_id, "code": code})

    def test_signup_once_login_every_time(self):
        from unittest.mock import patch

        with patch("apps.accounts.views.cdp.track") as track:
            first = self._verify("brand.new@x.com")
            self.assertTrue(first.data["is_new_user"])
            again = self._verify("brand.new@x.com")
            self.assertFalse(again.data["is_new_user"])

        events = [c.args[1] for c in track.call_args_list]
        # First verification: the account is born and signed in. Second: just a login.
        self.assertEqual(events, ["signup", "login", "login"])


class AnalyticsConsentTests(TestCase):
    """No usage event leaves the server unless the user said yes."""

    def setUp(self):
        from django.core.cache import cache

        # Sign-in is rate-limited per IP through the cache, which outlives a
        # test: start clean and leave nothing behind for the next one.
        cache.clear()
        self.addCleanup(cache.clear)

    def _verify(self, email, **extra):
        from rest_framework.test import APIClient

        otp = EmailOTP.issue(email=email)
        body = {"otp_id": str(otp.id), "code": otp.code, **extra}
        return APIClient().post(reverse("auth-verify-otp"), body, format="json")

    def _sent(self, user):
        from unittest.mock import patch

        from core import cdp

        with self.settings(CDP_INGEST_URL="https://cdp.test/ingest", CDP_WRITE_KEY="k"):
            with patch("core.cdp.threading.Thread") as thread:
                cdp.track(user, "anything")
        return thread.called

    def test_events_are_sent_only_after_a_yes(self):
        user = User.objects.create_user("consent@x.com")
        for answer, expected in ((None, False), (False, False), (True, True)):
            user.analytics_consent = answer
            self.assertEqual(self._sent(user), expected, answer)

    def test_not_asked_by_default(self):
        res = self._verify("fresh@x.com")
        self.assertIsNone(res.data["user"]["analytics_consent"])

    def test_device_answer_is_stored_before_the_signup_event(self):
        from unittest.mock import patch

        with self.settings(CDP_INGEST_URL="https://cdp.test/ingest", CDP_WRITE_KEY="k"):
            with patch("core.cdp.threading.Thread") as thread:
                res = self._verify("yes@x.com", analytics_consent=True)
        self.assertTrue(res.data["user"]["analytics_consent"])
        self.assertEqual(thread.call_count, 2)  # signup + login

    def test_a_refusal_is_not_undone_by_another_device(self):
        self._verify("both@x.com", analytics_consent=False)
        res = self._verify("both@x.com", analytics_consent=True)
        self.assertIs(res.data["user"]["analytics_consent"], False)

    def test_a_refusal_on_a_device_overrides_an_earlier_yes(self):
        self._verify("later@x.com", analytics_consent=True)
        res = self._verify("later@x.com", analytics_consent=False)
        self.assertIs(res.data["user"]["analytics_consent"], False)

    def test_user_can_change_it(self):
        from rest_framework.test import APIClient

        user = User.objects.create_user("change@x.com")
        client = APIClient()
        client.force_authenticate(user=user)
        for answer in (True, False):
            res = client.patch(reverse("me"), {"analytics_consent": answer}, format="json")
            self.assertEqual(res.status_code, 200)
            user.refresh_from_db()
            self.assertIs(user.analytics_consent, answer)
