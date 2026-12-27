from django.urls import path

from .folders import (
    FolderLinkView,
    FolderListView,
    FolderPodcastsView,
    FolderPodcastView,
    FolderSharesView,
    FolderView,
    SharedFolderJoinView,
    SharedFolderView,
)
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
    path("podcasts/folders/", FolderListView.as_view(), name="podcast-folders"),
    path("podcasts/folders/<slug:slug>/", FolderView.as_view(), name="podcast-folder"),
    path("podcasts/shared/<str:token>/", SharedFolderView.as_view(), name="podcast-shared-folder"),
    path("podcasts/shared/<str:token>/join/", SharedFolderJoinView.as_view(), name="podcast-shared-folder-join"),
    path("podcasts/folders/<slug:slug>/link/", FolderLinkView.as_view(), name="podcast-folder-link"),
    path("podcasts/folders/<slug:slug>/shares/", FolderSharesView.as_view(), name="podcast-folder-shares"),
    path("podcasts/folders/<slug:slug>/podcasts/", FolderPodcastsView.as_view(), name="podcast-folder-podcasts"),
    path(
        "podcasts/folders/<slug:slug>/podcasts/<slug:series>/",
        FolderPodcastView.as_view(),
        name="podcast-folder-podcast",
    ),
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
