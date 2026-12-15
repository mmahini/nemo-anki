from django.urls import reverse
from rest_framework import serializers

from .models import Episode, PodcastSeries


class SeriesSerializer(serializers.ModelSerializer):
    class Meta:
        model = PodcastSeries
        fields = ["slug", "title", "description", "language", "publisher", "source_url"]


class EpisodeListSerializer(serializers.ModelSerializer):
    series = serializers.CharField(source="series.slug", read_only=True)
    series_title = serializers.CharField(source="series.title", read_only=True)
    listened = serializers.SerializerMethodField()
    listened_at = serializers.SerializerMethodField()
    position = serializers.SerializerMethodField()

    class Meta:
        model = Episode
        fields = [
            "id", "series", "series_title", "number", "title", "level",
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
    series_info = SeriesSerializer(source="series", read_only=True)
    audio_url = serializers.SerializerMethodField()
    pdf_url = serializers.SerializerMethodField()

    class Meta(EpisodeListSerializer.Meta):
        fields = EpisodeListSerializer.Meta.fields + ["series_info", "transcript", "glossary", "audio_url", "pdf_url"]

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
