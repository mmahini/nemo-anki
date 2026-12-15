from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(_request):
    return JsonResponse({"status": "ok", "service": "nemo-anki-backend"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.decks.urls")),
    path("api/", include("apps.cards.urls")),
    path("api/", include("apps.imports.urls")),
    path("api/", include("apps.books.urls")),
    path("api/", include("apps.subscriptions.urls")),
    path("api/", include("apps.support.urls")),
    path("api/", include("apps.placement.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.buddy.urls")),
    path("api/", include("apps.classroom.urls")),
    path("api/", include("apps.reels.urls")),
    path("api/", include("apps.podcasts.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
