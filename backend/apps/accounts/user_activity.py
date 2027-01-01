"""The owner's dashboard of who has been using the app, day by day.

There is no visit log, so a day counts as active when the user left a trace of
doing something: a review, a custom review, an AI action, a reel watched or a
placement test. Cards created are left out on purpose: seeding and shared-deck
syncing create cards for people who never opened the app. Days are UTC, like
the streak users see (apps.cards.activity).
"""
import datetime
from collections import defaultdict

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User
from .permissions import CanViewUserActivity

RANGES = (7, 10, 14, 30)
DEFAULT_RANGE = 10
# How far back streaks are counted, as in apps.cards.views.ReviewActivityView.
STREAK_DAYS = 119


def _reviews_by_day(start: datetime.date) -> dict[int, dict[datetime.date, int]]:
    """user id -> day -> cards answered, scheduled and custom reviews together."""
    from apps.cards.models import CustomReviewLog, ReviewLog

    out: dict[int, dict[datetime.date, int]] = defaultdict(lambda: defaultdict(int))
    for model in (ReviewLog, CustomReviewLog):
        rows = (
            model.objects.filter(reviewed_at__date__gte=start)
            .annotate(d=TruncDate("reviewed_at"))
            .order_by()
            .values("user_id", "d")
            .annotate(n=Count("id"))
        )
        for r in rows:
            out[r["user_id"]][r["d"]] += r["n"]
    return out


def _other_active_days(start: datetime.date) -> dict[int, set[datetime.date]]:
    """user id -> days with activity that isn't a review."""
    from apps.placement.models import PlacementAttempt
    from apps.reels.models import ReelView
    from apps.subscriptions.models import AiUsage

    out: dict[int, set[datetime.date]] = defaultdict(set)
    for user_id, day in AiUsage.objects.filter(day__gte=start, count__gt=0).values_list(
        "user_id", "day"
    ):
        out[user_id].add(day)
    for model, field in ((ReelView, "seen_at"), (PlacementAttempt, "created_at")):
        rows = (
            model.objects.filter(**{f"{field}__date__gte": start})
            .annotate(d=TruncDate(field))
            .order_by()
            .values_list("user_id", "d")
            .distinct()
        )
        for user_id, day in rows:
            out[user_id].add(day)
    return out


class UserActivityView(APIView):
    """Every user with their last `days` days, the most active first."""

    permission_classes = [CanViewUserActivity]

    def get(self, request):
        # Imported lazily to keep accounts decoupled from the cards app.
        from apps.cards.activity import current_streak

        try:
            days = int(request.query_params.get("days", DEFAULT_RANGE))
        except ValueError:
            days = DEFAULT_RANGE
        if days not in RANGES:
            days = DEFAULT_RANGE

        today = timezone.localdate()
        since = today - datetime.timedelta(days=STREAK_DAYS)
        window = [today - datetime.timedelta(days=i) for i in range(days - 1, -1, -1)]
        reviews = _reviews_by_day(since)
        other = _other_active_days(since)

        users = []
        for u in User.objects.filter(is_active=True).only("id", "email", "display_name", "date_joined"):
            counts = reviews.get(u.id, {})
            active = set(counts) | other.get(u.id, set())
            users.append(
                {
                    "id": u.id,
                    "email": u.email,
                    "display_name": u.display_name,
                    "date_joined": u.date_joined.date().isoformat(),
                    "days": [{"active": d in active, "reviews": counts.get(d, 0)} for d in window],
                    "active_days": sum(d in active for d in window),
                    "reviews": sum(counts.get(d, 0) for d in window),
                    "streak": current_streak(active, today),
                    # Null when there was nothing within STREAK_DAYS.
                    "last_active": max(active).isoformat() if active else None,
                }
            )
        # Most active days first, then most cards, then most recently seen.
        users.sort(
            key=lambda r: (r["active_days"], r["reviews"], r["last_active"] or "", r["date_joined"]),
            reverse=True,
        )
        return Response(
            {
                "days": [
                    {"date": d.isoformat(), "active_users": sum(u["days"][i]["active"] for u in users)}
                    for i, d in enumerate(window)
                ],
                "total_users": len(users),
                "active_users": sum(u["active_days"] > 0 for u in users),
                "users": users,
            }
        )
