"""Podcast alerts. All best-effort: a Telegram or push failure never breaks a request.

  * admins hear about new access requests and removal reports in the team's
    Telegram group (the same path subscription requests use);
  * a user hears about a decision on their request by web push and, if they've
    linked Telegram, a message from the bot.
"""

from __future__ import annotations

import json
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


def _admin_url(request, path: str) -> str:
    url = request.build_absolute_uri(path) if request else path
    # Behind Render's proxy Django sees http; the admin is only served over https.
    return url.replace("http://", "https://", 1) if not settings.DEBUG else url


def notify_access_request(req, request=None) -> None:
    from django.urls import reverse

    from core.telegram import send_telegram_message

    user = req.user
    name = f" ({user.display_name})" if getattr(user, "display_name", "") else ""
    link = _admin_url(request, reverse("admin:podcasts_podcastaccessrequest_change", args=[req.id]))
    send_telegram_message(
        "\U0001f3a7 Podcast access request\n"
        f"User: {user.email}{name}\n"
        f"Source: {req.source}\n"
        f"Approve or reject: {link}"
    )


def notify_report(report, request=None) -> None:
    from django.urls import reverse

    from core.telegram import send_telegram_message

    ep = report.episode
    what = f"Episode #{ep.id}: {ep.series.title} – {ep.title}" if ep else "The whole source"
    hide = (
        _admin_url(request, reverse("admin:podcasts_episode_change", args=[ep.id]))
        if ep
        else _admin_url(request, reverse("admin:podcasts_podcastsource_change", args=[report.source_id]))
    )
    who = report.user.email if report.user else "unknown user"
    send_telegram_message(
        "⚠️ Podcast report / removal request\n"
        f"Source: {report.source}\n"
        f"{what}\n"
        f"From: {who}\n"
        + (f"Message: {report.message[:800]}\n" if report.message else "")
        + f"To take it down, untick Published: {hide}"
    )


def notify_access_decision(req) -> None:
    from .models import APPROVED

    approved = req.status == APPROVED
    if approved:
        title = "Podcasts unlocked"
        body = f"You now have access to the podcasts from {req.source}."
    else:
        title = "Podcast access"
        body = f"Your access to the podcasts from {req.source} was not approved."
    _push(req.user, title, body, "/app/podcasts")
    _telegram_dm(req.user, f"\U0001f3a7 {body}")


def _push(user, title: str, body: str, url: str) -> None:
    if not getattr(settings, "VAPID_PRIVATE_KEY", ""):
        return
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:  # pragma: no cover
        return
    payload = json.dumps({"title": title, "body": body, "url": url})
    for sub in user.push_subscriptions.all():
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": f"mailto:{settings.VAPID_SUBJECT_EMAIL}"},
            )
        except WebPushException as e:
            if getattr(e.response, "status_code", None) in (404, 410):
                sub.delete()
        except Exception:  # noqa: BLE001
            logger.exception("Podcast push failed")


def _telegram_dm(user, text: str) -> None:
    token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")
    link = getattr(user, "telegram_link", None) if hasattr(user, "telegram_link") else None
    chat_id = getattr(link, "chat_id", None)
    if not token or not chat_id:
        return
    import requests

    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=5,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Podcast Telegram DM failed")
