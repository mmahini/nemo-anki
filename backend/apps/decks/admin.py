from django.contrib import admin

from .models import Deck, DeckConfig, LanguageLimit


@admin.register(Deck)
class DeckAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "language", "config", "created_at")
    list_filter = ("language",)
    search_fields = ("name", "user__email")


@admin.register(DeckConfig)
class DeckConfigAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "new_per_day", "reviews_per_day", "starting_ease")
    search_fields = ("name", "user__email")


@admin.register(LanguageLimit)
class LanguageLimitAdmin(admin.ModelAdmin):
    list_display = ("user", "language", "reviews_per_day", "new_min_per_day", "new_per_day")
    search_fields = ("user__email",)
