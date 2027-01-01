from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.cards.models import CustomReviewLog, ReviewLog
from apps.subscriptions.models import AiUsage

User = get_user_model()
URL = "/api/user-activity/"


@override_settings(USER_ACTIVITY_EMAILS=["owner@example.com"])
class UserActivityTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner@example.com")
        self.busy = User.objects.create_user("busy@example.com")
        self.light = User.objects.create_user("light@example.com")
        self.idle = User.objects.create_user("idle@example.com")

    def review(self, user, days_ago, n=1, model=ReviewLog):
        extra = {"prev_snapshot": {}} if model is ReviewLog else {}
        for _ in range(n):
            log = model.objects.create(user=user, rating=3, **extra)
            model.objects.filter(pk=log.pk).update(
                reviewed_at=timezone.now() - timedelta(days=days_ago)
            )

    def fetch(self, **params):
        self.client.force_authenticate(self.owner)
        res = self.client.get(URL, params)
        self.assertEqual(res.status_code, 200)
        return res.data

    def test_only_the_named_account(self):
        self.assertEqual(self.client.get(URL).status_code, 401)
        staff = User.objects.create_user("staff@example.com", is_staff=True)
        root = User.objects.create_superuser("root@example.com", "pw")
        for user, allowed in ((self.busy, False), (staff, False), (root, False), (self.owner, True)):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(URL).status_code, 200 if allowed else 403, user.email)
            self.assertIs(self.client.get("/api/me").data["can_view_user_activity"], allowed)

    @override_settings(USER_ACTIVITY_EMAILS=[])
    def test_nobody_when_unset(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(URL).status_code, 403)

    def test_cannot_be_granted_through_the_profile(self):
        self.client.force_authenticate(self.busy)
        self.client.patch(
            "/api/me", {"can_view_user_activity": True, "email": "owner@example.com"}, format="json"
        )
        self.assertEqual(self.client.get(URL).status_code, 403)

    def test_more_active_days_rank_above_more_reviews(self):
        self.review(self.light, 0, n=5)
        self.review(self.busy, 0)
        self.review(self.busy, 1)
        data = self.fetch()
        self.assertEqual([u["email"] for u in data["users"][:2]], [self.busy.email, self.light.email])
        busy = data["users"][0]
        self.assertEqual((busy["active_days"], busy["reviews"], busy["streak"]), (2, 2, 2))
        self.assertEqual([d["active"] for d in busy["days"]], [False] * 8 + [True, True])
        self.assertEqual(data["days"][-1]["active_users"], 2)
        self.assertEqual((data["active_users"], data["total_users"]), (2, 4))

    def test_custom_reviews_and_ai_count_as_activity(self):
        self.review(self.light, 1, n=2, model=CustomReviewLog)
        AiUsage.objects.create(user=self.light, day=timezone.localdate(), count=1)
        AiUsage.objects.create(user=self.idle, day=timezone.localdate(), count=0)
        data = self.fetch()
        light = data["users"][0]
        self.assertEqual((light["email"], light["active_days"], light["reviews"]), (self.light.email, 2, 2))
        self.assertEqual(data["active_users"], 1)

    def test_range(self):
        self.review(self.light, 8)
        self.assertEqual(self.fetch(days=7)["active_users"], 0)
        self.assertEqual(self.fetch(days=14)["active_users"], 1)
        self.assertEqual(len(self.fetch(days="999")["days"]), 10)
        self.assertIsNotNone(next(u for u in self.fetch(days=7)["users"] if u["id"] == self.light.id)["last_active"])

    def test_query_count_does_not_grow_with_users(self):
        self.client.force_authenticate(self.owner)
        for i in range(10):
            self.review(User.objects.create_user(f"u{i}@example.com"), 0)
        with self.assertNumQueries(6):
            self.client.get(URL)
