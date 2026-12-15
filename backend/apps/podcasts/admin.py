from django.contrib import admin

from .models import Episode, EpisodeProgress, PodcastSeries


@admin.register(PodcastSeries)
class PodcastSeriesAdmin(admin.ModelAdmin):
    list_display = ["title", "slug", "visibility", "episode_count", "position"]
    list_editable = ["visibility", "position"]
    filter_horizontal = ["allowed_users"]

    @admin.display(description="Episodes")
    def episode_count(self, obj):
        return obj.episodes.count()


@admin.register(Episode)
class EpisodeAdmin(admin.ModelAdmin):
    list_display = ["title", "series", "number", "level", "published_at", "visibility", "is_published"]
    list_filter = ["series", "level", "visibility", "is_published"]
    list_editable = ["visibility", "is_published"]
    search_fields = ["title", "key"]
    exclude = ["transcript", "glossary"]  # large JSON: imported, not hand-edited
    readonly_fields = ["key", "audio", "pdf"]


@admin.register(EpisodeProgress)
class EpisodeProgressAdmin(admin.ModelAdmin):
    list_display = ["user", "episode", "position_seconds", "listened_at", "updated_at"]
    list_filter = ["episode__series"]
