import re

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import mark_daily_limits_asked
from apps.subscriptions.quota import AiQuotaMixin
from core import cdp
from core.share_links import find_link, link_state

from .access import ensure_editable
from .bookmarks import set_bookmarked
from .defaults import DEFAULT_CONFIG_NAME, default_config
from .mirrors import join, own_deck, refresh_all
from .models import Deck, DeckConfig, DeckShare, DeckShareLink, LanguageLimit
from .serializers import (
    DailyLimitsSerializer,
    DeckConfigSerializer,
    DeckLimitsSerializer,
    DeckSerializer,
)


def _with_counts(deck, now):
    from apps.cards.queue import deck_counts

    deck._counts = deck_counts(deck, now)
    return deck


def _deck_for(request, pk, owner_only=False):
    """Fetch a deck the user may access. owner_only=True restricts to the
    owner; otherwise the owner OR anyone it's shared with (see DeckShare) —
    mirrors apps.books.views._book_for."""
    qs = Deck.objects.filter(id=pk)
    if owner_only:
        return qs.filter(user=request.user).first()
    return qs.filter(Q(user=request.user) | Q(shares__user=request.user)).distinct().first()


class DeckListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from apps.cards.queue import bulk_deck_counts

        now = timezone.now()
        qs = (
            Deck.objects.filter(user=request.user)
            .select_related("parent", "config", "user")
            .prefetch_related("shares__user")
        )
        decks = list(qs)
        if refresh_all(decks, now):  # joined decks caught up with their owners
            decks = list(qs.all())
        # New accounts start empty — the Menschen + Oxford starter trees are
        # seeded once the user finishes (or skips) the placement test, via
        # DeckSeedView below, rather than at signup.
        #
        # Counts, card totals and full names are computed for the whole tree
        # at once: per-deck they cost ~10 queries each, and this endpoint is
        # hit on every deck-list and card-list load.
        counts = bulk_deck_counts(decks, now)
        by_id = {d.id: d for d in decks}
        for d in decks:
            c = counts[d.id]
            d._card_count = c.pop("card_count")
            d._counts = c
            parts, node = [], d
            while node is not None:
                parts.append(node.name)
                node = by_id.get(node.parent_id) if node.parent_id else None
            d._full_name = "::".join(reversed(parts))
        data = DeckSerializer(decks, many=True, context={"request": request}).data
        # Sort by full_name so the tree reads top-down.
        data.sort(key=lambda d: d["full_name"].lower())
        return Response(data)

    def post(self, request):
        serializer = DeckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.validated_data.pop("bookmarked", None)
        parent = serializer.validated_data.get("parent")
        if parent and parent.user_id != request.user.id:
            return Response({"detail": "Invalid parent."}, status=status.HTTP_400_BAD_REQUEST)
        ensure_editable(parent)
        config = serializer.validated_data.get("config") or default_config(request.user)
        deck = serializer.save(user=request.user, config=config)
        _with_counts(deck, timezone.now())
        cdp.track(request.user, "feature_used", {"feature": "deck_create"})
        return Response(DeckSerializer(deck, context={"request": request}).data, status=status.HTTP_201_CREATED)


class DeckSeedView(APIView):
    """Provision the Menschen + Oxford starter deck trees for the requesting
    user. Idempotent (get_or_create under the hood), so it's safe to call
    both when a placement test is submitted and when it's skipped."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        # Imported lazily to keep decks decoupled from the cards app.
        from apps.cards.seeding import seed_for_user

        result = seed_for_user(request.user)
        return Response(result)


class DecksSharedView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        decks = Deck.objects.filter(shares__user=request.user).select_related("config").distinct()
        return Response(DeckSerializer(decks, many=True, context={"request": request}).data)


class DeckSharesView(APIView):
    """Share/unshare a deck by email. Sharing only grants the recipient a
    one-click Import (DeckImportView) — never live access to this deck; see
    apps.decks.sharing for why."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        deck = _deck_for(request, pk, owner_only=True)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        ensure_editable(deck)
        email = (request.data.get("email") or "").strip().lower()
        if not email:
            return Response({"detail": "Email is required."}, status=status.HTTP_400_BAD_REQUEST)
        if email == request.user.email.lower():
            return Response({"detail": "That's you."}, status=status.HTTP_400_BAD_REQUEST)
        target = get_user_model().objects.filter(email=email).first()
        if not target:
            return Response({"detail": "No user with that email yet."}, status=status.HTTP_404_NOT_FOUND)
        DeckShare.objects.get_or_create(deck=deck, user=target)
        return Response(
            DeckSerializer(deck, context={"request": request}).data, status=status.HTTP_201_CREATED
        )

    def delete(self, request, pk):
        deck = _deck_for(request, pk, owner_only=True)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        ensure_editable(deck)
        email = (request.data.get("email") or "").strip().lower()
        DeckShare.objects.filter(deck=deck, user__email=email).delete()
        return Response(DeckSerializer(deck, context={"request": request}).data)


class DeckImportView(APIView):
    """Copy a shared deck's whole subtree into the requesting user's own
    account (see apps.decks.sharing.copy_deck_tree)."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from .sharing import copy_deck_tree

        deck = _deck_for(request, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        ensure_editable(deck)  # a joined deck can't be turned into a copy
        imported = copy_deck_tree(deck, request.user, wrapper_name=f"Shared by {deck.user.email}")
        return Response({"deck": imported.id}, status=status.HTTP_201_CREATED)


class DeckLinkView(APIView):
    """The owner's side of a deck's share link: GET shows it and who has
    joined, POST turns it on
    (creating it the first time), DELETE turns it off. People who already
    joined keep the deck either way; an off link only stops new ones."""

    permission_classes = [IsAuthenticated]

    @staticmethod
    def _state(deck, link) -> dict:
        # Including people who got it as part of a larger deck.
        joined = Deck.objects.filter(source=deck, view_only=True)
        return link_state(link, get_user_model().objects.filter(id__in=joined.values("user_id")))

    def _deck(self, request, pk):
        deck = _deck_for(request, pk, owner_only=True)
        if deck:
            ensure_editable(deck)
        return deck

    def get(self, request, pk):
        deck = self._deck(request, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(self._state(deck, DeckShareLink.objects.filter(deck=deck).first()))

    def post(self, request, pk):
        deck = self._deck(request, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(self._state(deck, DeckShareLink.turn_on(deck=deck)))

    def delete(self, request, pk):
        deck = self._deck(request, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(self._state(deck, DeckShareLink.turn_off(deck=deck)))


def _shared_link(token):
    return find_link(DeckShareLink.objects.select_related("deck"), token)


class SharedDeckView(APIView):
    """What a visitor sees before signing in. Public, so it carries the deck's
    name and size only: nothing about who owns it."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, token):
        from apps.cards.models import Card

        link, error = _shared_link(token)
        if error:
            return error
        ids = link.deck.descendant_ids()
        return Response(
            {
                "name": link.deck.name,
                "language": link.deck.language,
                "card_count": Card.objects.filter(deck_id__in=ids, direction="forward").count(),
                "subdeck_count": len(ids) - 1,
            }
        )


class SharedDeckJoinView(APIView):
    """Add the linked deck to the user's list, view-only. Safe to repeat; the
    owner just gets their own deck back."""

    permission_classes = [IsAuthenticated]

    def post(self, request, token):
        link, error = _shared_link(token)
        if error:
            return error
        if link.deck.user_id == request.user.id:
            return Response({"deck": link.deck_id, "is_owner": True, "created": False})
        deck, created = join(link.deck, request.user)
        return Response(
            {"deck": deck.id, "is_owner": False, "created": created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class DeckDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get(self, request, pk):
        return Deck.objects.filter(id=pk, user=request.user).select_related("parent", "config").first()

    def get(self, request, pk):
        deck = own_deck(request.user, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        _with_counts(deck, timezone.now())
        return Response(DeckSerializer(deck, context={"request": request}).data)

    def patch(self, request, pk):
        deck = self._get(request, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = DeckSerializer(deck, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        # On a joined deck only the bookmark is the viewer's to change.
        if set(serializer.validated_data) - {"bookmarked"}:
            ensure_editable(deck)
        # Validate a parent change: must be the user's deck, not itself, and
        # not one of its own descendants (which would create a cycle).
        if "parent" in serializer.validated_data:
            parent = serializer.validated_data["parent"]
            if parent is not None:
                if parent.user_id != request.user.id:
                    return Response({"detail": "Invalid parent."}, status=status.HTTP_400_BAD_REQUEST)
                if parent.id == deck.id or parent.id in deck.descendant_ids():
                    return Response(
                        {"detail": "A deck can't be moved under itself or its own sub-deck."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                ensure_editable(parent)
        # A bookmark change is a decision about Home, not a plain field write.
        bookmarked = serializer.validated_data.pop("bookmarked", None)
        serializer.save()
        if bookmarked is not None:
            set_bookmarked(deck, bookmarked)
        _with_counts(deck, timezone.now())
        return Response(DeckSerializer(deck, context={"request": request}).data)

    def delete(self, request, pk):
        deck = self._get(request, pk)
        if not deck:
            return Response(status=status.HTTP_204_NO_CONTENT)
        # A joined deck is left as a whole (this removes only the viewer's copy);
        # what is inside it follows the owner.
        if deck.parent_id is not None:
            ensure_editable(deck)
        deck.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeckStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        from apps.cards.queue import deck_counts

        deck = Deck.objects.filter(id=pk, user=request.user).select_related("config").first()
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(deck_counts(deck, timezone.now()))


class DeckColourizeView(AiQuotaMixin, APIView):
    """Bulk-run German colouring over a deck's cards: detect & set the article
    for vocab nouns, and the per-noun genders for sentence/grammar cards.
    Processes a capped batch per call (Gemini is per-card) and reports how many
    remain, so the client can re-run until done."""

    permission_classes = [IsAuthenticated]
    BATCH = 40  # cards per Gemini call (one call per request)

    def _eligible(self, deck):
        from django.db.models import Q

        from apps.cards.models import Card

        # No language filter — the action is explicitly "Colourise German", and
        # many decks (e.g. Anki imports) store no per-card language. We colour by
        # content and stamp language='de' as we go.
        return Card.objects.filter(
            deck_id__in=deck.descendant_ids(), reverse_of__isnull=True
        ).filter(
            Q(card_type="vocab", article="none")
            | Q(card_type__in=["sentence", "grammar"], genders=[])
            | Q(card_type__in=["sentence", "grammar"], genders__isnull=True)
        )

    def post(self, request, pk):
        from apps.cards.models import sync_card_group
        from apps.imports.gemini import analyze_german_batch

        deck = Deck.objects.filter(id=pk, user=request.user).first()
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        ensure_editable(deck)

        batch = list(self._eligible(deck)[: self.BATCH])
        if not batch:
            return Response({"colourized": 0, "remaining": 0})

        # One Gemini call for the whole batch.
        items = [
            {"i": c.id, "kind": "vocab" if c.card_type == "vocab" else "phrase", "text": c.front}
            for c in batch
        ]
        try:
            results = analyze_german_batch(items)
        except Exception:  # noqa: BLE001
            results = {}

        colourized = 0
        for card in batch:
            r = results.get(card.id)
            if not r:
                continue
            fields = []
            if card.card_type == "vocab":
                gender = r.get("gender")
                if gender in {"der", "die", "das", "plural"}:
                    card.article = gender
                    fields.append("article")
            else:
                nouns = r.get("nouns") or []
                if nouns:
                    card.genders = nouns
                    fields.append("genders")
            if not fields:
                continue
            if card.language != "de":
                card.language = "de"
                fields.append("language")
            card.save(update_fields=fields)
            sync_card_group(card)
            colourized += 1

        return Response({"colourized": colourized, "remaining": self._eligible(deck).count()})


class DeckAutotypeView(APIView):
    """Auto-detect each card's format (single word / sentence / grammar) from
    its content and update it. A fast, free heuristic — no LLM, so it cannot
    tell a noun from an adjective; a part of speech already on the card is
    preserved rather than flattened back to "vocab"."""

    permission_classes = [IsAuthenticated]

    @staticmethod
    def _classify(card) -> str:
        import re

        from apps.cards.models import WORD_TYPES

        if card.card_type == "connector":
            return "connector"
        f = (card.front or "").strip()
        low = f.lower()
        # A gap/cloze marker or an attached rule table ⇒ grammar.
        if card.table or "___" in f or "…" in f or "{{c" in low or ("[" in f and "]" in f):
            return "grammar"
        words = [w for w in re.split(r"\s+", f) if w]
        # Reads like a sentence: several words, or ends with sentence punctuation.
        if len(words) >= 4 or (len(words) >= 2 and f[-1:] in ".!?"):
            return "sentence"
        return card.card_type if card.card_type in WORD_TYPES else "vocab"

    def post(self, request, pk):
        from apps.cards.models import Card, sync_card_group

        deck = Deck.objects.filter(id=pk, user=request.user).first()
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        ensure_editable(deck)

        cards = Card.objects.filter(deck_id__in=deck.descendant_ids(), reverse_of__isnull=True)
        changed = 0
        counts: dict[str, int] = {"vocab": 0, "sentence": 0, "grammar": 0}
        for card in cards:
            new_type = self._classify(card)
            counts[new_type] = counts.get(new_type, 0) + 1
            if new_type != card.card_type:
                card.card_type = new_type
                card.save(update_fields=["card_type"])
                sync_card_group(card)
                changed += 1
        return Response({"changed": changed, "total": cards.count(), "counts": counts})


class DeckLimitsView(APIView):
    """PUT/PATCH /api/decks/<id>/limits/ — the Settings page's per-deck daily
    limits. Every deck starts on the user's shared "Default" config, so that
    one (and any config another deck uses) is first copied and the copy given
    to this deck alone: changing one deck never moves another, nor the limits
    the user chose for all their decks (DailyLimitsView)."""

    permission_classes = [IsAuthenticated]

    def put(self, request, pk):
        deck = Deck.objects.filter(id=pk, user=request.user).select_related("config").first()
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        cfg = deck.config
        current = {
            "reviews_per_day": cfg.reviews_per_day,
            "new_min_per_day": cfg.new_min_per_day,
            "new_per_day": cfg.new_per_day,
        }
        serializer = DeckLimitsSerializer(data={**current, **request.data})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            if (
                cfg.name == DEFAULT_CONFIG_NAME
                or Deck.objects.filter(config=cfg).exclude(id=deck.id).exists()
            ):
                cfg.pk = None
                cfg._state.adding = True
                # Never "Default": that name is looked up with get_or_create.
                cfg.name = f"{deck.name[:60]} #{deck.id}"
                cfg.save()
                deck.config = cfg
                deck.save(update_fields=["config"])
            for field, value in serializer.validated_data.items():
                setattr(cfg, field, value)
            cfg.save()
            mark_daily_limits_asked(request.user)
        _with_counts(deck, timezone.now())
        return Response(DeckSerializer(deck, context={"request": request}).data)

    patch = put


class DailyLimitsView(APIView):
    """GET/PUT /api/daily-limits/ — how much the user wants to study a day,
    asked in onboarding and changed in Settings. Stored on their "Default"
    config, so it covers every deck, now and later, that wasn't given limits of
    its own. It applies to each of those decks separately."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(DailyLimitsSerializer(default_config(request.user)).data)

    def put(self, request):
        serializer = DailyLimitsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            cfg = default_config(request.user)
            cfg.new_per_day = serializer.validated_data["new_per_day"]
            cfg.reviews_per_day = serializer.validated_data["reviews_per_day"]
            # A deck that was alone on this config may have set a minimum on it.
            cfg.new_min_per_day = min(
                cfg.new_min_per_day, cfg.new_per_day, cfg.reviews_per_day
            )
            cfg.save(update_fields=["new_per_day", "reviews_per_day", "new_min_per_day"])
            mark_daily_limits_asked(request.user)
        return Response(serializer.data)


def _limits_dict(obj) -> dict:
    return {
        "reviews_per_day": obj.reviews_per_day,
        "new_min_per_day": obj.new_min_per_day,
        "new_per_day": obj.new_per_day,
    }


class LanguageLimitListView(APIView):
    """GET /api/language-limits/ — one row per front language the user has
    cards in (card `language`, else the deck's), plus any language that still
    has a stored limit: {language, card_count, limits | null}. `limits` null
    means no language-level limit."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.db.models import Count

        from apps.cards.models import Card, CardDirection
        from apps.cards.queue import card_language

        counts = {
            row["lang"]: row["n"]
            for row in Card.objects.filter(deck__user=request.user, direction=CardDirection.FORWARD)
            .annotate(lang=card_language())
            .values("lang")
            .annotate(n=Count("id"))
            if row["lang"]
        }
        stored = {ll.language: ll for ll in LanguageLimit.objects.filter(user=request.user)}
        rows = [
            {
                "language": lang,
                "card_count": counts.get(lang, 0),
                "limits": _limits_dict(stored[lang]) if lang in stored else None,
            }
            for lang in sorted(set(counts) | set(stored), key=lambda k: (-counts.get(k, 0), k))
        ]
        return Response(rows)


class LanguageLimitDetailView(APIView):
    """PUT /api/language-limits/<lang>/ sets that language's daily limits
    (same three numbers and validation as a deck's); DELETE removes them
    ("no limit")."""

    permission_classes = [IsAuthenticated]

    def put(self, request, lang):
        lang = lang.lower()
        if not re.fullmatch(r"[a-z]{2,4}", lang):
            return Response({"detail": "Unknown language."}, status=status.HTTP_400_BAD_REQUEST)
        existing = LanguageLimit.objects.filter(user=request.user, language=lang).first()
        base = _limits_dict(existing) if existing else _limits_dict(LanguageLimit())
        serializer = DeckLimitsSerializer(data={**base, **request.data})
        serializer.is_valid(raise_exception=True)
        obj, _ = LanguageLimit.objects.update_or_create(
            user=request.user, language=lang, defaults=serializer.validated_data
        )
        mark_daily_limits_asked(request.user)
        return Response({"language": lang, "limits": _limits_dict(obj)})

    def delete(self, request, lang):
        LanguageLimit.objects.filter(user=request.user, language=lang.lower()).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeckConfigDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        cfg = DeckConfig.objects.filter(id=pk, user=request.user).first()
        if not cfg:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(DeckConfigSerializer(cfg).data)

    def patch(self, request, pk):
        cfg = DeckConfig.objects.filter(id=pk, user=request.user).first()
        if not cfg:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = DeckConfigSerializer(cfg, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


# ---- Import target: what the deck's cards look like -------------------------

def guess_back_language(backs: list[str], deck_language: str = "") -> str:
    """Best guess of the language a deck's card *backs* are written in, from
    their script. Persian-only letters separate Persian from Arabic; plain
    Latin text is English unless the deck itself is English (then German if
    it shows umlauts). Returns "" when there's nothing to go on."""
    counts: dict[str, int] = {}
    for text in backs:
        lang = _script_language(text, deck_language)
        if lang:
            counts[lang] = counts.get(lang, 0) + 1
    if not counts:
        return ""
    best = max(counts.items(), key=lambda kv: kv[1])[0]
    if best == "Latin":
        # A single umlaut anywhere is a strong German signal; plain ASCII words
        # ("Tisch") look the same in both.
        german = deck_language == "en" and any(ch in "äöüÄÖÜß" for b in backs for ch in (b or ""))
        return "German" if german else "English"
    return best


def _script_language(text: str, deck_language: str) -> str:
    text = text or ""
    if any("؀" <= ch <= "ۿ" for ch in text):
        return "Persian" if any(ch in "پچژگکی" for ch in text) else "Arabic"
    if any("Ѐ" <= ch <= "ӿ" for ch in text):
        return "Russian"
    if any("一" <= ch <= "鿿" for ch in text):
        return "Chinese"
    if any(ch.isalpha() for ch in text):
        return "Latin"
    return ""


class DeckProfileView(APIView):
    """For the import page's target-deck picker: the deck's language, the
    (inferred) language of its card backs and a few sample cards, so imported
    cards can be generated to match the deck."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        from apps.cards.models import Card

        deck = _deck_for(request, pk, owner_only=True)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        cards = list(
            Card.objects.filter(deck=deck, reverse_of__isnull=True)
            .exclude(back="")
            .order_by("-id")
            .values("front", "back", "synonyms", "article", "card_type")[:40]
        )
        # A deck saved as "Other" still has per-card languages — use the most
        # common one so the import doesn't fall back to guessing.
        # The import only tells German and English apart; a deck in any other
        # language is "" there (see apps.imports.views.CardLanguageField).
        language = deck.language if deck.language in ("de", "en") else ""
        front_language = language
        if not deck.language:
            from django.db.models import Count

            top = (
                Card.objects.filter(deck=deck, reverse_of__isnull=True, language__in=["de", "en"])
                .values("language").annotate(n=Count("id")).order_by("-n").first()
            )
            front_language = top["language"] if top else ""
        return Response(
            {
                "id": deck.id,
                "language": language,
                "front_language": front_language,
                "back_language": guess_back_language([c["back"] for c in cards], deck.language),
                "card_count": Card.objects.filter(deck=deck, reverse_of__isnull=True).count(),
                "samples": cards[:3],
            }
        )
