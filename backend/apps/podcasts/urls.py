from django.urls import path

from .views import (
    EpisodeDetailView,
    EpisodeMediaView,
    EpisodeProgressView,
    PodcastListView,
    PodcastSummaryView,
    ReportView,
    RequestAccessView,
)

urlpatterns = [
    path("podcasts/", PodcastListView.as_view(), name="podcast-list"),
    path("podcasts/summary/", PodcastSummaryView.as_view(), name="podcast-summary"),
    path("podcasts/report/", ReportView.as_view(), name="podcast-report"),
    path(
        "podcasts/sources/<slug:slug>/request-access/",
        RequestAccessView.as_view(),
        name="podcast-request-access",
    ),
    path("podcasts/episodes/<int:pk>/", EpisodeDetailView.as_view(), name="podcast-episode"),
    path("podcasts/episodes/<int:pk>/progress/", EpisodeProgressView.as_view(), name="podcast-progress"),
    path("podcasts/episodes/<int:pk>/media/<str:kind>/", EpisodeMediaView.as_view(), name="podcast-media"),
]
