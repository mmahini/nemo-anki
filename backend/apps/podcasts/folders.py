"""Folders API: a user's own podcast collections (see models.py).

Reading is scoped by `listed_sources`/`visible_episodes`; changing anything is
scoped to the owner. What you may not see or change is a 404, never a 403, so a
private folder can't be told apart from one that doesn't exist.
"""

from __future__ import annotations

import uuid

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import feeds
from .models import OPEN, PRIVATE, PodcastSource, listed_sources, visible_episodes
from .serializers import EpisodeListSerializer, FolderSerializer
from .views import _progress_map

MAX_FOLDERS = 30


def _own_folder(request, slug: str) -> PodcastSource:
    return get_object_or_404(listed_sources(request.user).filter(owner=request.user), slug=slug)


def _name(request) -> str:
    return str(request.data.get("name") or "").strip()[:200]


def _error(code: str) -> Response:
    return Response({"detail": code}, status=status.HTTP_400_BAD_REQUEST)


def _card(request, folder) -> dict:
    return FolderSerializer(folder, context={"request": request}).data


class FolderListView(APIView):
    """POST /api/podcasts/folders/ {name} — a new, private folder. (Listing is part of /api/podcasts/.)"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        name = _name(request)
        if not name:
            return _error("name_required")
        if PodcastSource.objects.filter(owner=request.user).count() >= MAX_FOLDERS:
            return _error("too_many_folders")
        folder = PodcastSource.objects.create(
            owner=request.user, name=name, access=PRIVATE, slug=f"f-{uuid.uuid4().hex[:16]}"
        )
        return Response(_card(request, folder), status=status.HTTP_201_CREATED)


class FolderView(APIView):
    """GET /api/podcasts/folders/<slug>/ — the folder and its episodes, in order.
    PATCH {name?, is_public?} and DELETE — the owner only."""

    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        folder = get_object_or_404(listed_sources(request.user).filter(owner__isnull=False), slug=slug)
        episodes = list(
            visible_episodes(request.user)
            .filter(series__source=folder)
            .defer("transcript", "glossary")
            .order_by("series__position", "series_id", "number", "id")
        )
        ctx = {"request": request, "progress": _progress_map(request.user, episodes)}
        return Response(
            {**_card(request, folder), "episodes": EpisodeListSerializer(episodes, many=True, context=ctx).data}
        )

    def patch(self, request, slug):
        folder = _own_folder(request, slug)
        if "name" in request.data:
            folder.name = _name(request)
            if not folder.name:
                return _error("name_required")
        if "is_public" in request.data:
            if not isinstance(request.data["is_public"], bool):
                return _error("is_public must be true or false")
            folder.access = OPEN if request.data["is_public"] else PRIVATE
        folder.save(update_fields=["name", "access"])
        return Response(_card(request, folder))

    def delete(self, request, slug):
        _own_folder(request, slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FolderSharesView(APIView):
    """POST / DELETE /api/podcasts/folders/<slug>/shares/ {email, transcript?} — the
    owner adds or removes someone who may see and play the folder while it stays private.

    `transcript` says whether they also get the episodes' text; left out, they don't.
    Posting someone already on the list changes that choice."""

    permission_classes = [IsAuthenticated]

    def _email(self, request) -> str:
        return str(request.data.get("email") or "").strip()

    def post(self, request, slug):
        folder = _own_folder(request, slug)
        target = get_user_model().objects.filter(email__iexact=self._email(request), is_active=True).first()
        if target is None:
            return _error("no_such_user")
        if target == request.user:
            return _error("thats_you")
        transcript = request.data.get("transcript", False)
        if not isinstance(transcript, bool):
            return _error("transcript must be true or false")
        folder.allowed_users.add(target)
        if transcript:
            folder.transcript_users.add(target)
        else:
            folder.transcript_users.remove(target)
        return Response(_card(request, folder))

    def delete(self, request, slug):
        folder = _own_folder(request, slug)
        people = list(folder.allowed_users.filter(email__iexact=self._email(request)))
        folder.allowed_users.remove(*people)
        folder.transcript_users.remove(*people)
        return Response(_card(request, folder))


class FolderPodcastsView(APIView):
    """POST /api/podcasts/folders/<slug>/podcasts/ {url} — add a podcast by its RSS
    feed, or refresh it if it's already in the folder."""

    permission_classes = [IsAuthenticated]

    def post(self, request, slug):
        folder = _own_folder(request, slug)
        try:
            series, created, updated = feeds.add_or_refresh(folder, str(request.data.get("url") or ""))
        except feeds.FeedError as e:
            return _error(e.code)
        return Response({"podcast": series.slug, "created": created, "updated": updated})


class FolderPodcastView(APIView):
    """DELETE /api/podcasts/folders/<slug>/podcasts/<series>/ — take a podcast out of the folder."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, slug, series):
        get_object_or_404(_own_folder(request, slug).series, slug=series).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
