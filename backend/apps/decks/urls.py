from django.urls import path

from .views import (
    DailyLimitsView,
    DeckAutotypeView,
    DeckColourizeView,
    DeckConfigDetailView,
    DeckDetailView,
    DeckImportView,
    DeckLimitsView,
    DeckLinkView,
    DeckListView,
    DeckProfileView,
    DeckSeedView,
    DecksSharedView,
    DeckSharesView,
    DeckStatsView,
    LanguageLimitDetailView,
    LanguageLimitListView,
    SharedDeckJoinView,
    SharedDeckView,
)

urlpatterns = [
    path("decks/", DeckListView.as_view(), name="deck-list"),
    path("decks/seed/", DeckSeedView.as_view(), name="deck-seed"),
    path("decks/shared/", DecksSharedView.as_view(), name="deck-shared"),
    path("decks/<int:pk>/", DeckDetailView.as_view(), name="deck-detail"),
    path("decks/<int:pk>/stats/", DeckStatsView.as_view(), name="deck-stats"),
    path("decks/<int:pk>/colourize/", DeckColourizeView.as_view(), name="deck-colourize"),
    path("decks/<int:pk>/autotype/", DeckAutotypeView.as_view(), name="deck-autotype"),
    path("decks/<int:pk>/shares/", DeckSharesView.as_view(), name="deck-shares"),
    path("decks/<int:pk>/link/", DeckLinkView.as_view(), name="deck-link"),
    path("shared-decks/<str:token>/", SharedDeckView.as_view(), name="shared-deck"),
    path("shared-decks/<str:token>/join/", SharedDeckJoinView.as_view(), name="shared-deck-join"),
    path("decks/<int:pk>/profile/", DeckProfileView.as_view(), name="deck-profile"),
    path("decks/<int:pk>/limits/", DeckLimitsView.as_view(), name="deck-limits"),
    path("decks/<int:pk>/import/", DeckImportView.as_view(), name="deck-import"),
    path("daily-limits/", DailyLimitsView.as_view(), name="daily-limits"),
    path("language-limits/", LanguageLimitListView.as_view(), name="language-limit-list"),
    path(
        "language-limits/<str:lang>/", LanguageLimitDetailView.as_view(), name="language-limit-detail"
    ),
    path("deck-configs/<int:pk>/", DeckConfigDetailView.as_view(), name="deck-config-detail"),
]
