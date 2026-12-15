"""Podcasts API. Signed-in users only. Episode content (transcript, glosses,
audio, PDF) is scoped by `visible_episodes(user)`: sources the user has been
granted (approved request, open source, allow-list, or staff).

Media is never handed out as a storage URL. The detail response carries
`/api/podcasts/episodes/<id>/media/<kind>/?t=<token>`: the token is signed,
bound to the user and episode, and short-lived. The media view re-checks
visibility and streams the bytes (with HTTP Range, so the player can seek).
An <audio> element can't send our Authorization header, so the token stands in for it.
"""

from __future__ import annotations

import mimetypes
import re

from django.core import signing
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from django.contrib.auth import get_user_model

from . import notifications
from .models import (
    APPROVED,
    EpisodeProgress,
    PodcastAccessRequest,
    PodcastReport,
    accessible_source_ids,
    listed_sources,
    visible_episodes,
)
from .serializers import EpisodeDetailSerializer, EpisodeListSerializer, SourceSerializer

TOKEN_SALT = "podcasts.media"
TOKEN_MAX_AGE = 12 * 60 * 60
MEDIA_KINDS = {"audio": "audio", "pdf": "pdf"}
CHUNK = 256 * 1024
# Longest answer to one Range request. Browsers ask for "bytes=N-" and then read
# at playback speed; with gunicorn's two sync workers an open-ended stream would
# hold a worker for minutes. Capped, each request finishes in well under a second
# and the player simply asks for the next piece.
MAX_RANGE = 1024 * 1024


def media_token(user_id: int, episode_id: int, kind: str) -> str:
    return signing.dumps({"u": user_id, "e": episode_id, "k": kind}, salt=TOKEN_SALT, compress=True)


def _progress_map(user, episodes) -> dict[int, EpisodeProgress]:
    return {p.episode_id: p for p in EpisodeProgress.objects.filter(user=user, episode__in=episodes)}


def _source_context(request, sources) -> dict:
    user = request.user
    reqs = {r.source_id: r.status for r in PodcastAccessRequest.objects.filter(user=user, source__in=sources)}
    return {"request": request, "access_ids": accessible_source_ids(user), "request_status": reqs}


class PodcastListView(APIView):
    """GET /api/podcasts/ — the library.

    `sources`: every source card this user may see, with its credit, episode
    count, levels and this user's access state. `episodes`: only episodes of
    sources they have access to. `?level=B2` narrows episodes to a CEFR step
    ("A2-B1" matches both A2 and B1).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        sources = list(listed_sources(request.user))
        episodes = visible_episodes(request.user)
        level = (request.query_params.get("level") or "").upper()
        if re.fullmatch(r"[ABC][12]", level):
            episodes = episodes.filter(level__contains=level)
        episodes = list(episodes)
        ctx = {"request": request, "progress": _progress_map(request.user, episodes)}
        return Response(
            {
                "sources": SourceSerializer(sources, many=True, context=_source_context(request, sources)).data,
                "episodes": EpisodeListSerializer(episodes, many=True, context=ctx).data,
            }
        )


class PodcastSummaryView(APIView):
    """GET /api/podcasts/summary/ — tiny, for Home: should the Podcasts doorway show at all?"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        episodes = visible_episodes(request.user)
        listened = EpisodeProgress.objects.filter(
            user=request.user, episode__in=episodes, listened_at__isnull=False
        ).count()
        return Response(
            {"sources": listed_sources(request.user).count(), "episodes": episodes.count(), "listened": listened}
        )


class RequestAccessView(APIView):
    """POST /api/podcasts/sources/<slug>/request-access/ — ask staff for a source's episodes.

    Idempotent while pending. A rejected or revoked request isn't reopened from
    here: staff can change it in the admin.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, slug):
        source = listed_sources(request.user).filter(slug=slug).first()
        if source is None:
            raise Http404
        if source.id in accessible_source_ids(request.user):
            return Response({"status": APPROVED})
        req, created = PodcastAccessRequest.objects.get_or_create(user=request.user, source=source)
        if created:
            notifications.notify_access_request(req, request)
        return Response({"status": req.status}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ReportView(APIView):
    """POST /api/podcasts/report/ {source, episode?, message?} — "Report / request removal"."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        source = listed_sources(request.user).filter(slug=request.data.get("source", "")).first()
        if source is None:
            raise Http404
        episode = None
        if request.data.get("episode"):
            episode = visible_episodes(request.user).filter(
                pk=request.data.get("episode"), series__source=source
            ).first()
            if episode is None:
                raise Http404
        message = str(request.data.get("message") or "")[:2000]
        report = PodcastReport.objects.create(user=request.user, source=source, episode=episode, message=message)
        notifications.notify_report(report, request)
        return Response({"ok": True}, status=status.HTTP_201_CREATED)


class EpisodeDetailView(APIView):
    """GET /api/podcasts/episodes/<id>/ — transcript, glossary, progress and media links."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        episode = visible_episodes(request.user).filter(pk=pk).first()
        if episode is None:
            raise Http404
        ctx = {"request": request, "progress": _progress_map(request.user, [episode])}
        return Response(EpisodeDetailSerializer(episode, context=ctx).data)


class EpisodeProgressView(APIView):
    """POST /api/podcasts/episodes/<id>/progress/ {position?, listened?}

    `listened: true` marks it finished (the green tick); `false` clears that.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        episode = visible_episodes(request.user).filter(pk=pk).first()
        if episode is None:
            raise Http404
        progress, _ = EpisodeProgress.objects.get_or_create(user=request.user, episode=episode)
        position = request.data.get("position")
        if position is not None:
            try:
                progress.position_seconds = max(0.0, float(position))
            except (TypeError, ValueError):
                return Response({"detail": "position must be a number"}, status=status.HTTP_400_BAD_REQUEST)
        listened = request.data.get("listened")
        if listened is True and progress.listened_at is None:
            progress.listened_at = timezone.now()
        elif listened is False:
            progress.listened_at = None
        progress.save()
        return Response(
            {
                "position": progress.position_seconds,
                "listened": progress.listened_at is not None,
                "listened_at": progress.listened_at,
            }
        )


class EpisodeMediaView(APIView):
    """GET /api/podcasts/episodes/<id>/media/<kind>/?t=<token> — stream audio or PDF."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, pk, kind):
        if kind not in MEDIA_KINDS:
            raise Http404
        try:
            data = signing.loads(request.query_params.get("t", ""), salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)
        except signing.BadSignature:
            return HttpResponse(status=403)
        if data.get("e") != pk or data.get("k") != kind:
            return HttpResponse(status=403)
        user = get_user_model().objects.filter(pk=data.get("u"), is_active=True).first()
        episode = visible_episodes(user).filter(pk=pk).first() if user else None
        if episode is None:
            raise Http404
        field = getattr(episode, MEDIA_KINDS[kind])
        if not field:
            raise Http404
        return _stream(field, request.headers.get("Range"))


def _stream(field, range_header: str | None):
    storage = field.storage
    name = field.name
    size = storage.size(name)
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    start, end = 0, size - 1
    partial = False
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (range_header or "").strip())
    if m and (m.group(1) or m.group(2)):
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
        else:  # suffix range: the last N bytes
            start = max(size - int(m.group(2)), 0)
        if start >= size:
            resp = HttpResponse(status=416)
            resp["Content-Range"] = f"bytes */{size}"
            return resp
        end = min(end, size - 1, start + MAX_RANGE - 1)
        if start > end:
            resp = HttpResponse(status=416)
            resp["Content-Range"] = f"bytes */{size}"
            return resp
        partial = True

    length = end - start + 1
    bucket = getattr(storage, "bucket", None)
    if bucket is not None:  # S3/R2: fetch only the requested bytes
        obj = bucket.Object(storage._normalize_name(name)).get(Range=f"bytes={start}-{end}")
        body = obj["Body"]
        resp = StreamingHttpResponse(iter(lambda: body.read(CHUNK), b""), content_type=ctype,
                                     status=206 if partial else 200)
    else:
        fh = storage.open(name, "rb")
        fh.seek(start)
        if not partial:
            resp = FileResponse(fh, content_type=ctype)
        else:
            def chunks(remaining=length):
                try:
                    while remaining > 0:
                        buf = fh.read(min(CHUNK, remaining))
                        if not buf:
                            break
                        remaining -= len(buf)
                        yield buf
                finally:
                    fh.close()

            resp = StreamingHttpResponse(chunks(), content_type=ctype, status=206)
    resp["Content-Length"] = str(length)
    resp["Accept-Ranges"] = "bytes"
    if partial:
        resp["Content-Range"] = f"bytes {start}-{end}/{size}"
    # Private material: browsers may cache it for the session, shared caches must not.
    resp["Cache-Control"] = "private, max-age=3600"
    resp["Content-Disposition"] = "inline"
    return resp
