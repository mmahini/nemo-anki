from django.urls import reverse
from rest_framework import serializers

from .models import OPEN, Episode, PodcastSource, may_see_text


class SourceSerializer(serializers.ModelSerializer):
    """A source card: credit, what's inside, and this user's access state."""

    series = serializers.SerializerMethodField()
    episode_count = serializers.SerializerMethodField()
    levels = serializers.SerializerMethodField()
    access_state = serializers.SerializerMethodField()

    class Meta:
        model = PodcastSource
        fields = ["slug", "name", "handle", "url", "access", "series", "episode_count", "levels", "access_state"]

    def _episodes(self, obj):
        return Episode.objects.filter(series__source=obj, is_published=True)

    def get_series(self, obj):
        return [
            {"slug": s.slug, "title": s.title, "description": s.description, "publisher": s.publisher}
            for s in obj.series.all()
        ]

    def get_episode_count(self, obj) -> int:
        return self._episodes(obj).count()

    def get_levels(self, obj) -> list[str]:
        order = ["A1", "A2", "B1", "B2", "C1", "C2"]
        found = {lv for level in self._episodes(obj).values_list("level", flat=True) for lv in level.split("-")}
        return [lv for lv in order if lv in found]

    def get_access_state(self, obj) -> str:
        """granted | pending | rejected | revoked | none."""
        if obj.id in self.context.get("access_ids", set()):
            return "granted"
        return self.context.get("request_status", {}).get(obj.id, "none")


class FolderSerializer(serializers.ModelSerializer):
    """A folder card. `shared_with` and `transcript_with` (those of them who also get
    the episodes' text) are only for the owner, and `owner_email` only for
    people the owner shared it with; viewers of a public folder get neither."""

    is_owner = serializers.SerializerMethodField()
    is_public = serializers.SerializerMethodField()
    shared_with = serializers.SerializerMethodField()
    transcript_with = serializers.SerializerMethodField()
    owner_email = serializers.SerializerMethodField()
    podcasts = serializers.SerializerMethodField()
    episode_count = serializers.SerializerMethodField()
    listened_count = serializers.SerializerMethodField()

    class Meta:
        model = PodcastSource
        fields = ["slug", "name", "is_owner", "is_public", "shared_with", "transcript_with", "owner_email",
                  "podcasts", "episode_count", "listened_count"]

    def get_is_owner(self, obj) -> bool:
        return obj.owner_id == self.context["request"].user.id

    def get_is_public(self, obj) -> bool:
        return obj.access == OPEN

    def get_shared_with(self, obj) -> list[str]:
        return sorted(u.email for u in obj.allowed_users.all()) if self.get_is_owner(obj) else []

    def get_transcript_with(self, obj) -> list[str]:
        with_text = {u.id for u in obj.transcript_users.all()}
        people = obj.allowed_users.all() if self.get_is_owner(obj) else []
        return sorted(u.email for u in people if u.id in with_text)

    def get_owner_email(self, obj) -> str:
        return obj.owner.email if self.context["request"].user in obj.allowed_users.all() else ""

    def get_podcasts(self, obj):
        return [
            {
                "slug": s.slug, "title": s.title, "description": s.description,
                "publisher": s.publisher, "url": s.page_url, "feed_url": s.feed_url,
            }
            for s in obj.series.all()
        ]

    def _episodes(self, obj):
        return Episode.objects.filter(series__source=obj, is_published=True)

    def get_episode_count(self, obj) -> int:
        return self._episodes(obj).count()

    def get_listened_count(self, obj) -> int:
        user = self.context["request"].user
        return self._episodes(obj).filter(progress__user=user, progress__listened_at__isnull=False).count()


class EpisodeListSerializer(serializers.ModelSerializer):
    source = serializers.CharField(source="series.source.slug", read_only=True)
    series = serializers.CharField(source="series.slug", read_only=True)
    series_title = serializers.CharField(source="series.title", read_only=True)
    listened = serializers.SerializerMethodField()
    listened_at = serializers.SerializerMethodField()
    position = serializers.SerializerMethodField()

    class Meta:
        model = Episode
        fields = [
            "id", "source", "series", "series_title", "number", "title", "level",
            "published_at", "duration_seconds", "listened", "listened_at", "position",
        ]

    def _progress(self, obj):
        return self.context.get("progress", {}).get(obj.id)

    def get_listened(self, obj) -> bool:
        p = self._progress(obj)
        return bool(p and p.listened_at)

    def get_listened_at(self, obj):
        p = self._progress(obj)
        return p.listened_at if p else None

    def get_position(self, obj) -> float:
        p = self._progress(obj)
        return p.position_seconds if p else 0.0


class EpisodeDetailSerializer(EpisodeListSerializer):
    source_info = serializers.SerializerMethodField()
    folder = serializers.SerializerMethodField()
    publisher = serializers.CharField(source="series.publisher", read_only=True)
    source_post_url = serializers.CharField(read_only=True)
    audio_url = serializers.SerializerMethodField()
    pdf_url = serializers.SerializerMethodField()

    class Meta(EpisodeListSerializer.Meta):
        fields = EpisodeListSerializer.Meta.fields + [
            "source_info", "folder", "publisher", "source_post_url", "description", "youtube_id",
            "text_url", "transcript", "glossary", "audio_url", "pdf_url",
        ]

    def to_representation(self, obj):
        """`text_withheld`: there is a text, but the folder's owner didn't share it with this user."""
        data = super().to_representation(obj)
        no_text = {"text_url": "", "transcript": {}, "glossary": {}, "pdf_url": None}
        data["text_withheld"] = False
        if not may_see_text(self.context["request"].user, obj.series.source):
            data["text_withheld"] = any(data[k] for k in no_text)
            data.update(no_text)
        return data

    def get_source_info(self, obj):
        s = obj.series.source
        return {"slug": s.slug, "name": s.name, "handle": s.handle, "url": s.url}

    def get_folder(self, obj):
        s = obj.series.source
        if s.owner_id is None:
            return None
        return {
            "slug": s.slug, "name": s.name, "is_owner": s.owner_id == self.context["request"].user.id,
            "is_public": s.access == OPEN,
        }

    def _media(self, obj, kind: str):
        from .views import media_token

        if not getattr(obj, kind) and not (kind == "audio" and obj.remote_audio_url):
            return None
        # A path, not an absolute URL: behind Render's proxy Django would build
        # http:// links. The client prefixes its own API origin.
        request = self.context["request"]
        path = reverse("podcast-media", args=[obj.id, kind])
        return f"{path}?t={media_token(request.user.id, obj.id, kind)}"

    def get_audio_url(self, obj):
        return self._media(obj, "audio")

    def get_pdf_url(self, obj):
        return self._media(obj, "pdf")
