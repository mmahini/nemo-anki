from rest_framework import serializers

from .models import Deck, DeckConfig


class DeckConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeckConfig
        exclude = ["user"]
        read_only_fields = ["id", "created_at"]


REVIEWS_PER_DAY_CHOICES = [25, 50, 75, 100, 150, 200, 350, 500]
MAX_NEW_PER_DAY = 500


class DeckLimitsSerializer(serializers.Serializer):
    """A deck's daily study limits (stored on its DeckConfig)."""

    reviews_per_day = serializers.ChoiceField(choices=REVIEWS_PER_DAY_CHOICES)
    new_min_per_day = serializers.IntegerField(min_value=0, max_value=MAX_NEW_PER_DAY)
    new_per_day = serializers.IntegerField(min_value=0, max_value=MAX_NEW_PER_DAY)

    def validate(self, attrs):
        lo, hi = attrs["new_min_per_day"], attrs["new_per_day"]
        if lo > hi:
            raise serializers.ValidationError(
                {"new_min_per_day": "The minimum can't be more than the maximum."}
            )
        if lo > attrs["reviews_per_day"]:
            raise serializers.ValidationError(
                {"new_min_per_day": "The minimum can't be more than the daily review limit."}
            )
        return attrs


class DailyLimitsSerializer(serializers.Serializer):
    """The two numbers a user picks for all their decks at once."""

    new_per_day = serializers.IntegerField(min_value=0, max_value=MAX_NEW_PER_DAY)
    reviews_per_day = serializers.ChoiceField(choices=REVIEWS_PER_DAY_CHOICES)


class DeckSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    # Study counts injected by the view (avoids N+1 in the serializer).
    counts = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()
    owner_email = serializers.SerializerMethodField()
    # A view-only deck whose original is gone: it no longer changes.
    orphaned = serializers.SerializerMethodField()
    shared_with = serializers.SerializerMethodField()
    card_count = serializers.SerializerMethodField()
    limits = serializers.SerializerMethodField()
    # Listed on Home. Writable: true pins the deck, false removes it for good
    # (DeckDetailView hands the change to apps.decks.bookmarks).
    bookmarked = serializers.BooleanField(required=False)

    class Meta:
        model = Deck
        fields = [
            "id",
            "name",
            "full_name",
            "parent",
            "language",
            "color",
            "config",
            "counts",
            "is_owner",
            "view_only",
            "orphaned",
            "owner_email",
            "shared_with",
            "card_count",
            "limits",
            "last_studied_at",
            "bookmarked",
            "created_at",
        ]
        read_only_fields = ["id", "full_name", "view_only", "last_studied_at", "created_at"]
        extra_kwargs = {"config": {"required": False}}

    def get_full_name(self, obj) -> str:
        # Precomputed by DeckListView for the whole tree; walks parents otherwise.
        return getattr(obj, "_full_name", None) or obj.full_name

    def get_counts(self, obj) -> dict:
        return getattr(obj, "_counts", {"new": 0, "learning": 0, "due": 0, "total": 0, "unseen": 0})

    def _request_user(self):
        req = self.context.get("request")
        return req.user if req else None

    def get_is_owner(self, obj) -> bool:
        u = self._request_user()
        return bool(u and obj.user_id == u.id and not obj.view_only)

    def get_owner_email(self, obj) -> str:
        # A joined deck never says whose it is.
        return "" if obj.view_only else obj.user.email

    def get_orphaned(self, obj) -> bool:
        return obj.view_only and obj.source_id is None

    def get_shared_with(self, obj) -> list[str]:
        # Only the owner sees who it's shared with.
        if self.get_is_owner(obj):
            # Honour a view's prefetch_related("shares__user") when present.
            if "shares" in getattr(obj, "_prefetched_objects_cache", {}):
                shares = obj.shares.all()
            else:
                shares = obj.shares.select_related("user")
            return [s.user.email for s in shares]
        return []

    def get_limits(self, obj) -> dict:
        cfg = obj.config
        return {
            "reviews_per_day": cfg.reviews_per_day,
            "new_min_per_day": cfg.new_min_per_day,
            "new_per_day": cfg.new_per_day,
        }

    def get_card_count(self, obj) -> int:
        if hasattr(obj, "_card_count"):
            return obj._card_count
        from apps.cards.models import Card

        return Card.objects.filter(deck_id__in=obj.descendant_ids(), direction="forward").count()
