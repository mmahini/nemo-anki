"""Shared streak arithmetic — used by ReviewActivityView (the Stats page
heatmap) and apps.buddy's progress comparison, so the two never disagree."""
from __future__ import annotations

import datetime

from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import ReviewLog


ONE_DAY = datetime.timedelta(days=1)


def streak_detail(active: set[datetime.date], today: datetime.date) -> tuple[int, list[datetime.date]]:
    """The current streak, with streak freeze.

    Counts active days walking back from today. A single missed day is
    *frozen*: it keeps the streak alive but doesn't add to it. Two missed days
    in a row end the streak. Today never counts as missed — the day isn't over
    yet — so with no activity yet today the walk starts at yesterday.

    Returns (streak, frozen_days), frozen_days newest first. A frozen day is
    only reported when it actually bridges to an earlier active day.
    """
    if not active:
        return 0, []
    earliest = min(active)
    cur = today if today in active else today - ONE_DAY
    streak, misses, pending, frozen = 0, 0, None, []
    while cur >= earliest:
        if cur in active:
            streak += 1
            misses = 0
            if pending is not None:
                frozen.append(pending)
                pending = None
        else:
            misses += 1
            if misses >= 2:
                break
            pending = cur
        cur -= ONE_DAY
    return streak, frozen


def current_streak(active: set[datetime.date], today: datetime.date) -> int:
    """Active days in the current streak (see streak_detail for the freeze rule)."""
    return streak_detail(active, today)[0]


def longest_streak(active: set[datetime.date]) -> int:
    """Longest streak ever, by the same rule: a one-day gap is frozen, a gap of
    two or more days starts a new streak."""
    if not active:
        return 0
    ordered = sorted(active)
    run = best = 1
    for a, b in zip(ordered, ordered[1:]):
        run = run + 1 if (b - a).days <= 2 else 1
        best = max(best, run)
    return best


def streak_summary(user, today: datetime.date | None = None, days: int = 119) -> dict:
    """Today's review count + current streak for `user`, bounded to the same
    `days`-back window as ReviewActivityView (apps/cards/views.py)."""
    today = today or timezone.localdate()
    start = today - datetime.timedelta(days=days)
    rows = (
        ReviewLog.objects.filter(user=user, reviewed_at__date__gte=start)
        .annotate(d=TruncDate("reviewed_at"))
        .values("d")
        .distinct()
    )
    active = {r["d"] for r in rows}
    today_count = ReviewLog.objects.filter(user=user, reviewed_at__date=today).count()
    return {"today": today_count, "streak": current_streak(active, today)}
