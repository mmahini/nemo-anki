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
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect, StreamingHttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from django.contrib.auth import get_user_model

from . import notifications
from .models import (
    APPROVED,
    OPEN,
    EpisodeProgress,
    PodcastAccessRequest,
    PodcastReport,
    accessible_source_ids,
    listed_sources,
    may_see_text,
    visible_episodes,
)
from .serializers import EpisodeDetailSerializer, EpisodeListSerializer, FolderSerializer, SourceSerializer

TOKEN_SALT = "podcasts.media"
TOKEN_MAX_AGE = 12 * 60 * 60
MEDIA_KINDS = {"audio": "audio", "pdf": "pdf"}
# Lifetime of the storage URL the media endpoint redirects to. Short, so a copied
# link stops working soon; the player asks the endpoint again when it expires.
SIGNED_URL_TTL = 5 * 60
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
    count, levels and this user's access state. `folders`: their own folders, ones
    shared with them and public ones; a folder's episodes come from FolderView, not from here.
    `episodes`: only episodes of sources they have access to. `?level=B2` narrows episodes to a CEFR step
    ("A2-B1" matches both A2 and B1).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        listed = listed_sources(request.user)
        sources = list(listed.filter(owner__isnull=True))
        folders = listed.filter(owner__isnull=False).select_related("owner").prefetch_related(
            "series", "allowed_users", "transcript_users"
        )
        # Your own folders first.
        folders = sorted(folders, key=lambda f: f.owner_id != request.user.id)
        episodes = visible_episodes(request.user).filter(series__source__owner__isnull=True)
        level = (request.query_params.get("level") or "").upper()
        if re.fullmatch(r"[ABC][12]", level):
            episodes = episodes.filter(level__contains=level)
        episodes = list(episodes)
        ctx = {"request": request, "progress": _progress_map(request.user, episodes)}
        return Response(
            {
                "sources": SourceSerializer(sources, many=True, context=_source_context(request, sources)).data,
                "folders": FolderSerializer(folders, many=True, context={"request": request}).data,
                "episodes": EpisodeListSerializer(episodes, many=True, context=ctx).data,
            }
        )


class PodcastSummaryView(APIView):
    """GET /api/podcasts/summary/ — tiny, for Home: should the Podcasts doorway show at all?"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        # The "new" badge is about the library; a folder can hold a whole back catalogue.
        episodes = visible_episodes(request.user).filter(series__source__owner__isnull=True)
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
        # Not for your own folder, nor a private one shared with you: the alert would
        # name it to the admins, who aren't meant to know it exists.
        if source is None or source.owner_id == request.user.id or (source.owner_id and source.access != OPEN):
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
    """GET /api/podcasts/episodes/<id>/media/<kind>/?t=<token> — audio or PDF.

    Checks the token and the user's access on every request (so revoking access
    takes effect at once), then redirects to a storage URL that is signed for a
    few minutes. Range requests and the bytes go straight to storage, never
    through the app's workers. Without R2 (local dev, tests) the file is
    streamed from disk instead.
    """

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
        if episode is None or (kind == "pdf" and not may_see_text(user, episode.series.source)):
            raise Http404
        field = getattr(episode, MEDIA_KINDS[kind])
        if field:
            url = _signed_url(field, kind, episode)
        elif kind == "audio" and episode.remote_audio_url:
            url = episode.remote_audio_url  # the publisher's own file
        else:
            raise Http404
        if url:
            resp = HttpResponseRedirect(url)
            resp["Cache-Control"] = "no-store, private"
            resp["Referrer-Policy"] = "no-referrer"
            return resp
        return _stream(field, request.headers.get("Range"))


def _signed_url(field, kind: str, episode) -> str | None:
    """A short-lived signed storage URL, or None when storage can't sign (disk)."""
    storage = field.storage
    storage = getattr(storage, "_wrapped", storage)
    if not hasattr(storage, "bucket_name"):
        return None
    ctype = "audio/mpeg" if kind == "audio" else "application/pdf"
    filename = f"{episode.series.slug}-{episode.number or episode.pk}.{'mp3' if kind == 'audio' else 'pdf'}"
    return storage.url(
        field.name,
        parameters={
            "ResponseContentType": ctype,
            "ResponseContentDisposition": f'inline; filename="{filename}"',
        },
        expire=SIGNED_URL_TTL,
    )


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
