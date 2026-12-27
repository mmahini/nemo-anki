"""Folders API: a user's own podcast collections (see models.py).

Reading is scoped by `listed_sources`/`visible_episodes`; changing anything is
scoped to the owner. What you may not see or change is a 404, never a 403, so a
private folder can't be told apart from one that doesn't exist.
"""

from __future__ import annotations

import uuid

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.share_links import find_link, link_state

from . import feeds
from .models import OPEN, PRIVATE, Episode, PodcastFolderLink, PodcastSource, listed_sources, visible_episodes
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


def _link_state(folder, link) -> dict:
    """The shared part (core.share_links), plus which link and which people come with the text."""
    state = link_state(link.with_transcript_token() if link else None, folder.allowed_users)
    with_text = set(folder.transcript_users.values_list("email", flat=True))
    return {
        **state,
        "transcript_token": link.transcript_token if state["token"] else None,
        "people": [{**p, "transcript": p["email"] in with_text} for p in state["people"]],
    }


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


class FolderLinkView(APIView):
    """/api/podcasts/folders/<slug>/link/ — the owner's side of the share link: GET
    shows it and who has joined, POST turns it on, DELETE turns it off. People who
    already joined keep the folder either way."""

    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        folder = _own_folder(request, slug)
        return Response(_link_state(folder, PodcastFolderLink.objects.filter(folder=folder).first()))

    def post(self, request, slug):
        folder = _own_folder(request, slug)
        return Response(_link_state(folder, PodcastFolderLink.turn_on(folder=folder)))

    def delete(self, request, slug):
        folder = _own_folder(request, slug)
        return Response(_link_state(folder, PodcastFolderLink.turn_off(folder=folder)))


class FolderSharesView(APIView):
    """/api/podcasts/folders/<slug>/shares/
    PATCH {email, transcript} — the owner decides whether someone in the folder also
    gets the episodes' text.
    DELETE — the owner takes someone out of the folder {email}; anyone else leaves it."""

    permission_classes = [IsAuthenticated]

    def patch(self, request, slug):
        folder = _own_folder(request, slug)
        transcript = request.data.get("transcript")
        if not isinstance(transcript, bool):
            return _error("transcript must be true or false")
        email = str(request.data.get("email") or "").strip()
        person = get_object_or_404(folder.allowed_users, email__iexact=email)
        folder.set_transcript(person, transcript)
        return Response(_link_state(folder, PodcastFolderLink.objects.filter(folder=folder).first()))

    def delete(self, request, slug):
        folder = get_object_or_404(listed_sources(request.user).filter(owner__isnull=False), slug=slug)
        if folder.owner_id != request.user.id:
            folder.allowed_users.remove(request.user)
            folder.transcript_users.remove(request.user)
            return Response(status=status.HTTP_204_NO_CONTENT)
        email = str(request.data.get("email") or "").strip()
        people = list(folder.allowed_users.filter(email__iexact=email))
        folder.allowed_users.remove(*people)
        folder.transcript_users.remove(*people)
        return Response(_link_state(folder, PodcastFolderLink.objects.filter(folder=folder).first()))


def _shared_link(token: str):
    # A folder taken down in the admin has no working link.
    links = PodcastFolderLink.objects.filter(folder__is_published=True)
    links = links.select_related("folder")
    with_text = links.filter(transcript_token=token).first()
    return find_link(links, with_text.token if with_text else token)


class SharedFolderView(APIView):
    """GET /api/podcasts/shared/<token>/ — what a visitor sees before signing in.
    Public, so nothing about who owns it."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, token):
        link, error = _shared_link(token)
        if error:
            return error
        episodes = Episode.objects.filter(series__source=link.folder, is_published=True)
        return Response({"name": link.folder.name, "episode_count": episodes.count()})


class SharedFolderJoinView(APIView):
    """POST /api/podcasts/shared/<token>/join/ — share the folder with this user.
    Safe to repeat; the owner just gets their own folder back.

    Which of the two links it was decides about the text only on joining: opening one
    again must not undo what the owner has since chosen for this person."""

    permission_classes = [IsAuthenticated]

    def post(self, request, token):
        link, error = _shared_link(token)
        if error:
            return error
        folder, user = link.folder, request.user
        is_owner = folder.owner_id == user.id
        created = not is_owner and not folder.allowed_users.filter(id=user.id).exists()
        if created:
            folder.set_transcript(user, token == link.transcript_token)
            folder.allowed_users.add(user)
        return Response({"folder": folder.slug, "is_owner": is_owner, "created": created})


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
