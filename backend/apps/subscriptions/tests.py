"""Subscription tests — the Wiser CDP server-side events and the daily AI limit."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.exceptions import Throttled
from rest_framework.test import APIClient

from .models import Subscription
from .plans import TRIAL_DAILY_AI_LIMIT
from .quota import consume_ai_quota

User = get_user_model()


class SubscriptionCdpTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("payer@x.com")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_activate_emits_subscription_activated(self):
        sub = Subscription.for_user(self.user)
        with patch("core.cdp.track") as track:
            sub.activate("pro_monthly")
        track.assert_called_once()
        self.assertEqual(track.call_args.args[1], "subscription_activated")
        props = track.call_args.args[2]
        self.assertEqual((props["plan"], props["tier"]), ("pro_monthly", "pro"))

    def test_cdp_is_a_noop_without_config(self):
        """The module must not even spawn a thread when unconfigured — dev,
        CI and tests all run without the env vars."""
        from core import cdp

        self.user.analytics_consent = True
        with patch("core.cdp.threading.Thread") as thread:
            cdp.track(self.user, "anything")
        thread.assert_not_called()


class AiLimitTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("asker@x.com")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_nothing_is_sold(self):
        for path in ("plans", "claim"):
            self.assertEqual(self.client.get(f"/api/subscription/{path}").status_code, 404)

    def test_over_the_limit_points_to_support(self):
        with self.assertRaises(Throttled) as caught:
            consume_ai_quota(self.user, units=TRIAL_DAILY_AI_LIMIT + 1)
        self.assertIn("message support", str(caught.exception.detail))
        self.assertNotIn("upgrade", str(caught.exception.detail))
