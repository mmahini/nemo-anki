from django.urls import reverse
from rest_framework import serializers

from .models import Episode, PodcastSource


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
    publisher = serializers.CharField(source="series.publisher", read_only=True)
    source_post_url = serializers.CharField(read_only=True)
    audio_url = serializers.SerializerMethodField()
    pdf_url = serializers.SerializerMethodField()

    class Meta(EpisodeListSerializer.Meta):
        fields = EpisodeListSerializer.Meta.fields + [
            "source_info", "publisher", "source_post_url", "transcript", "glossary", "audio_url", "pdf_url",
        ]

    def get_source_info(self, obj):
        s = obj.series.source
        return {"slug": s.slug, "name": s.name, "handle": s.handle, "url": s.url}

    def _media(self, obj, kind: str):
        from .views import media_token

        if not getattr(obj, kind):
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
