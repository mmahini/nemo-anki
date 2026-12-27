"""Podcasts admin.

Takedown is one step: untick "Published" on a source (all of it) or an episode,
right in the list. Access requests are approved/rejected/revoked with the list
actions (or by editing a request's status); the user is told either way.

Users' private folders don't appear here, not even for superusers. Public ones do,
so they can be taken down.
"""

from django.contrib import admin, messages
from django.utils import timezone

from . import notifications
from .models import (
    APPROVED,
    PENDING,
    REJECTED,
    REVOKED,
    Episode,
    EpisodeProgress,
    PodcastAccessRequest,
    PodcastReport,
    PodcastSeries,
    PodcastSource,
    not_someone_elses_private,
)


class HidesPrivateFolders:
    """Leaves out rows that belong to another user's private folder, in the list,
    by direct URL, in filters and in foreign-key dropdowns."""

    source_path = ""  # lookup from this model to its source, e.g. "series__source__"

    def get_queryset(self, request):
        return super().get_queryset(request).filter(not_someone_elses_private(request.user, self.source_path))

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        path = {PodcastSource: "", PodcastSeries: "source__", Episode: "series__source__"}.get(
            db_field.remote_field.model
        )
        if path is not None:
            kwargs["queryset"] = db_field.remote_field.model.objects.filter(
                not_someone_elses_private(request.user, path)
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


RELATED = admin.RelatedOnlyFieldListFilter  # only values found in the rows shown


class SeriesInline(admin.TabularInline):
    model = PodcastSeries
    extra = 0
    fields = ["title", "slug", "publisher", "position"]


@admin.register(PodcastSource)
class PodcastSourceAdmin(HidesPrivateFolders, admin.ModelAdmin):
    raw_id_fields = ["owner"]
    list_display = ["name", "handle", "owner", "access", "is_published", "episode_count", "pending_requests"]
    list_editable = ["access", "is_published"]
    filter_horizontal = ["allowed_users"]
    exclude = ["transcript_users"]  # the folder owner's choice, made in the app
    inlines = [SeriesInline]

    @admin.display(description="Episodes")
    def episode_count(self, obj):
        return Episode.objects.filter(series__source=obj).count()

    @admin.display(description="Pending requests")
    def pending_requests(self, obj):
        return obj.requests.filter(status=PENDING).count()


@admin.register(PodcastSeries)
class PodcastSeriesAdmin(HidesPrivateFolders, admin.ModelAdmin):
    source_path = "source__"
    list_display = ["title", "source", "slug", "position"]
    list_filter = [("source", RELATED)]


@admin.register(Episode)
class EpisodeAdmin(HidesPrivateFolders, admin.ModelAdmin):
    source_path = "series__source__"
    list_display = ["title", "series", "number", "level", "published_at", "is_published"]
    list_filter = [("series__source", RELATED), ("series", RELATED), "level", "is_published"]
    list_editable = ["is_published"]
    search_fields = ["title", "key"]
    exclude = ["transcript", "glossary", "text_url"]  # imported, not hand-edited
    readonly_fields = ["key", "audio", "pdf", "source_post_id"]


def decide(queryset, status: str, by) -> int:
    changed = 0
    for req in queryset.select_related("user", "source"):
        if req.status == status:
            continue
        req.status = status
        req.decided_at = timezone.now()
        req.decided_by = by
        req.save(update_fields=["status", "decided_at", "decided_by"])
        notifications.notify_access_decision(req)
        changed += 1
    return changed


@admin.register(PodcastAccessRequest)
class PodcastAccessRequestAdmin(HidesPrivateFolders, admin.ModelAdmin):
    source_path = "source__"
    list_display = ["user", "source", "status", "created_at", "decided_at", "decided_by"]
    list_filter = ["status", ("source", RELATED)]
    search_fields = ["user__email"]
    readonly_fields = ["created_at", "decided_at", "decided_by"]
    actions = ["approve", "reject", "revoke"]

    def _act(self, request, queryset, status):
        n = decide(queryset, status, request.user)
        self.message_user(request, f"{n} request(s) marked {status}.", messages.SUCCESS)

    @admin.action(description="Approve: give access to the source's episodes")
    def approve(self, request, queryset):
        self._act(request, queryset, APPROVED)

    @admin.action(description="Reject")
    def reject(self, request, queryset):
        self._act(request, queryset, REJECTED)

    @admin.action(description="Revoke access")
    def revoke(self, request, queryset):
        self._act(request, queryset, REVOKED)

    def save_model(self, request, obj, form, change):
        status_changed = change and "status" in form.changed_data
        if status_changed:
            obj.decided_at = timezone.now()
            obj.decided_by = request.user
        super().save_model(request, obj, form, change)
        if status_changed and obj.status != PENDING:
            notifications.notify_access_decision(obj)


@admin.register(PodcastReport)
class PodcastReportAdmin(HidesPrivateFolders, admin.ModelAdmin):
    source_path = "source__"
    list_display = ["created_at", "source", "episode", "user", "handled"]
    list_filter = ["handled", ("source", RELATED)]
    list_editable = ["handled"]
    readonly_fields = ["user", "source", "episode", "message", "created_at"]


@admin.register(EpisodeProgress)
class EpisodeProgressAdmin(HidesPrivateFolders, admin.ModelAdmin):
    source_path = "episode__series__source__"
    list_display = ["user", "episode", "position_seconds", "listened_at", "updated_at"]
    list_filter = [("episode__series", RELATED)]

