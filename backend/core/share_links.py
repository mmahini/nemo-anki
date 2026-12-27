"""Links that share something with whoever opens them (decks, podcast folders).

One per shared thing, made and turned off by its owner. Turning it off keeps the
row, so the page can say so; turning it on again issues a new token, so a link
that got around stays dead. Who has joined is not stored here: it follows from
what joining creates, and only the owner is told.
"""
from __future__ import annotations

import secrets

from django.db import models
from rest_framework import status
from rest_framework.response import Response


def new_share_token() -> str:
    return secrets.token_urlsafe(16)  # 128 random bits


class ShareLink(models.Model):
    token = models.CharField(max_length=43, unique=True, default=new_share_token)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True

    @classmethod
    def turn_on(cls, **target):
        """The target's working link: the one it has, or a new one."""
        link, _ = cls.objects.get_or_create(**target)
        if not link.active:
            link.token, link.active = new_share_token(), True
            link.save(update_fields=["token", "active"])
        return link

    @classmethod
    def turn_off(cls, **target):
        cls.objects.filter(**target).update(active=False)
        return cls.objects.filter(**target).first()


def link_state(link: ShareLink | None, people) -> dict:
    """The owner's view: the link, and `people`, the users who have joined."""
    return {
        "token": link.token if link and link.active else None,
        # Off by the owner's choice, as opposed to never made.
        "turned_off": bool(link and not link.active),
        "people": [
            {"name": name, "email": email}
            for name, email in people.order_by("email").values_list("display_name", "email")
        ],
    }


def find_link(links, token: str):
    """(link, None) or (None, the error response): 404 for a token that never
    was or was replaced, 410 for a link its owner turned off."""
    link = links.filter(token=token).first()
    if link is None:
        return None, Response({"detail": "This link isn't valid."}, status=status.HTTP_404_NOT_FOUND)
    if not link.active:
        return None, Response(
            {"detail": "The owner turned this link off."}, status=status.HTTP_410_GONE
        )
    return link, None
