import datetime
import math

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import ExtractHour, TruncDate
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.decks.access import ensure_editable
from apps.decks.bookmarks import note_studied
from apps.decks.mirrors import own_deck
from apps.decks.models import Deck
from apps.subscriptions.quota import AiQuotaMixin, consume_ai_quota
from core import cdp

from . import scheduler
from .activity import longest_streak, streak_detail
from . import custom_review
from .custom_review import filter_cards, order_cards, parse_filters
from .duplicates import CardIndex
from .models import (
    Card,
    CardImage,
    CardState,
    CustomReviewLog,
    CustomReviewSession,
    ReviewLog,
    add_reverse_cards,
    sync_card_group,
)
from .queue import study_queue
from .serializers import AnswerSerializer, BulkCardSerializer, CardSerializer


DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


def _empty_page(page_size: int) -> dict:
    return {"results": [], "count": 0, "page": 1, "page_size": page_size, "num_pages": 1}


class CardListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Management list shows one row per note (the forward/primary card);
        # the reverse companion is hidden here but still studied & edited in sync.
        # Paginated + searchable so heavy decks stay fast. prefetch avoids an
        # N+1 on images / reverse lookups when serializing the page.
        qs = (
            Card.objects.filter(deck__user=request.user, reverse_of__isnull=True)
            .select_related("deck")
            .prefetch_related("images", "reverses")
        )

        page_size = self._int_param(request, "page_size", DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE)

        deck_id = request.query_params.get("deck")
        if deck_id:
            deck = own_deck(request.user, deck_id)
            if not deck:
                return Response(_empty_page(page_size), status=status.HTTP_200_OK)
            qs = qs.filter(deck_id__in=deck.descendant_ids())

        card_type = request.query_params.get("type")
        if card_type:
            qs = qs.filter(card_type=card_type)

        search = (request.query_params.get("q") or "").strip()
        if search:
            qs = qs.filter(
                Q(front__icontains=search)
                | Q(back__icontains=search)
                | Q(reading__icontains=search)
            )

        count = qs.count()
        num_pages = max(1, math.ceil(count / page_size))
        page = self._int_param(request, "page", 1, 1, num_pages)
        offset = (page - 1) * page_size
        rows = qs[offset : offset + page_size]

        return Response(
            {
                "results": CardSerializer(rows, many=True).data,
                "count": count,
                "page": page,
                "page_size": page_size,
                "num_pages": num_pages,
            }
        )

    @staticmethod
    def _int_param(request, name: str, default: int, lo: int, hi: int) -> int:
        try:
            val = int(request.query_params.get(name, default))
        except (TypeError, ValueError):
            val = default
        return max(lo, min(hi, val))

    @transaction.atomic
    def post(self, request):
        serializer = CardSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        deck = serializer.validated_data["deck"]
        # Inherit deck language when the card didn't specify one.
        extra = {}
        if not serializer.validated_data.get("language"):
            extra["language"] = deck.language
        extra["position"] = _next_position(deck)
        card = serializer.save(**extra)
        add_reverse_cards([card])  # vocab → also create the reverse direction
        cdp.track(request.user, "feature_used", {"feature": "card_create"})
        return Response(CardSerializer(card).data, status=status.HTTP_201_CREATED)


def _next_position(deck: Deck) -> int:
    last = Card.objects.filter(deck=deck).order_by("-position").first()
    return (last.position + 1) if last else 0


class CardDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get(self, request, pk):
        return Card.objects.filter(id=pk, deck__user=request.user).select_related("deck").first()

    def get(self, request, pk):
        card = self._get(request, pk)
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(CardSerializer(card).data)

    @transaction.atomic
    def patch(self, request, pk):
        card = self._get(request, pk)
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)
        ensure_editable(card.deck)
        serializer = CardSerializer(card, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        sync_card_group(card)  # mirror content/deck onto the other direction
        return Response(CardSerializer(card).data)

    def delete(self, request, pk):
        card = self._get(request, pk)
        if not card:
            return Response(status=status.HTTP_204_NO_CONTENT)
        ensure_editable(card.deck)
        card.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BulkCardView(APIView):
    """The import "proceed" action: create many edited cards in one deck.

    A card the deck already has isn't added again. Importing it means the user
    has forgotten it, so the existing card (both directions) goes back to the
    start of its steps, see `scheduler.forget`. No ReviewLog is written: it
    isn't an answer and must not count towards limits, streaks or stats."""

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = BulkCardSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        deck = serializer.validated_data["deck"]
        # One import into a deck at a time, so a double submit can't add twice.
        Deck.objects.select_for_update().get(id=deck.id)
        in_deck = CardIndex(Card.objects.filter(deck=deck, reverse_of__isnull=True))
        in_batch = CardIndex()
        forgotten: set[int] = set()
        repeated = 0
        pos = _next_position(deck)
        created = []
        for item in serializer.validated_data["cards"]:
            item.pop("deck", None)
            if not item.get("language"):
                item["language"] = deck.language
            card = Card(deck=deck, position=pos + len(created), **item)
            existing = in_deck.matches(card)
            if existing:
                repeated += 1
                forgotten.update(c.id for c in existing)
            elif not in_batch.matches(card):
                in_batch.add(card)
                created.append(card)
        Card.objects.bulk_create(created)
        add_reverse_cards(created)  # vocab cards get their reverse direction
        self._forget(deck, forgotten)
        cdp.track(request.user, "feature_used", {"feature": "import", "count": len(created)})
        return Response(
            {"created": len(created), "repeated": repeated, "deck": deck.id},
            status=status.HTTP_201_CREATED,
        )

    @staticmethod
    def _forget(deck: Deck, primary_ids: set[int]) -> None:
        now = timezone.now()
        cards = Card.objects.select_for_update().filter(
            Q(id__in=primary_ids) | Q(reverse_of_id__in=primary_ids)
        )
        changed = [c for c in cards if scheduler.forget(c, deck.config, now)]
        Card.objects.bulk_update(
            changed,
            ["state", "due", "interval_days", "ease", "lapses", "step_index", "is_leech"],
        )


MAX_IMAGE_BYTES = 8 * 1024 * 1024
_IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/svg+xml"}


class CardImageView(APIView):
    """Attach a photo to a card (stored on the primary/forward card so both
    review directions share it)."""

    permission_classes = [IsAuthenticated]

    def _primary(self, request, pk):
        card = (
            Card.objects.filter(id=pk, deck__user=request.user)
            .select_related("reverse_of", "deck")
            .first()
        )
        if not card:
            return None
        ensure_editable(card.deck)
        return card.reverse_of or card

    @transaction.atomic
    def post(self, request, pk):
        card = self._primary(request, pk)
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)
        upload = request.FILES.get("image")
        if not upload:
            return Response({"detail": "Attach an image."}, status=status.HTTP_400_BAD_REQUEST)
        if upload.size and upload.size > MAX_IMAGE_BYTES:
            return Response({"detail": "Image too large (8 MB max)."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        if upload.content_type and upload.content_type not in _IMAGE_TYPES:
            return Response({"detail": "Unsupported image type."}, status=status.HTTP_400_BAD_REQUEST)
        if upload.content_type != "image/svg+xml":  # SVGs aren't raster — skip Pillow
            from PIL import Image

            try:
                Image.open(upload).verify()
            except Exception:  # noqa: BLE001
                return Response({"detail": "That file isn't a valid image."}, status=status.HTTP_400_BAD_REQUEST)
            upload.seek(0)
        last = card.images.order_by("-position").first()
        img = CardImage.objects.create(
            card=card, image=upload, position=(last.position + 1) if last else 0
        )
        return Response({"id": img.id, "url": img.image.url}, status=status.HTTP_201_CREATED)


class CardImageDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk, img_id):
        card = (
            Card.objects.filter(id=pk, deck__user=request.user)
            .select_related("reverse_of", "deck")
            .first()
        )
        primary = (card.reverse_of or card) if card else None
        if primary:
            ensure_editable(card.deck)
            CardImage.objects.filter(id=img_id, card=primary).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CardColourizeView(AiQuotaMixin, APIView):
    """Colour one card: detect the German article (vocab) or per-noun genders
    (sentence/grammar) and save them. Targets the note's primary card so both
    directions stay in sync."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from apps.imports.gemini import analyze_german

        card = (
            Card.objects.filter(id=pk, deck__user=request.user)
            .select_related("reverse_of", "deck")
            .first()
        )
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)
        ensure_editable(card.deck)
        primary = card.reverse_of or card
        nouns = (analyze_german(primary.front) or {}).get("nouns") or []

        fields = []
        if primary.card_type == "vocab":
            if nouns:
                primary.article = nouns[0]["gender"]
                fields.append("article")
        elif nouns:
            primary.genders = nouns
            fields.append("genders")

        if fields:
            if primary.language != "de":
                primary.language = "de"
                fields.append("language")
            primary.save(update_fields=fields)
            sync_card_group(primary)

        card.refresh_from_db()
        return Response(CardSerializer(card).data)


class CardMnemonicView(APIView):
    """Generate (once) and cache an AI memory aid for a card, stored on the
    note's primary card so both directions share it. Deliberately does NOT
    mix in AiQuotaMixin (which would meter every request in `initial()`,
    before we know whether this is a cache hit) — quota is only consumed in
    the branch that actually calls Gemini, so repeat clicks on an
    already-generated card are free."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from apps.imports.gemini import mnemonic_for

        card = (
            Card.objects.filter(id=pk, deck__user=request.user)
            .select_related("reverse_of", "deck")
            .first()
        )
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)
        primary = card.reverse_of or card
        if not primary.mnemonic:
            ensure_editable(card.deck)  # a viewer only sees the owner's
            consume_ai_quota(request.user)
            text = mnemonic_for(primary.front, primary.back, primary.language, primary.card_type)
            if text:
                primary.mnemonic = text
                primary.save(update_fields=["mnemonic"])
                sync_card_group(primary)

        card.refresh_from_db()
        return Response(CardSerializer(card).data)


class CardFindImageView(APIView):
    """Auto-find a small image for a card and attach it (stored on the primary
    card). Best for concrete vocab; uses the English meaning when available."""

    permission_classes = [IsAuthenticated]

    @staticmethod
    def _looks_latin(s: str) -> bool:
        letters = [c for c in s if c.isalpha()]
        return bool(letters) and sum(1 for c in letters if ord(c) < 0x250) >= 0.6 * len(letters)

    def _english_term(self, primary) -> str:
        """A good English search term: the meaning if it's Latin-script, else a
        translation of the word (the stored meaning may be Persian/etc.)."""
        back = (primary.back or "").strip()
        if back and self._looks_latin(back):
            return back
        front = (primary.front or "").strip()
        lang = primary.language or (primary.deck.language if primary.deck_id else "")
        if front and lang and lang != "en":
            try:
                from apps.imports.gemini import enrich_card

                tr = (enrich_card(front, lang, "vocab", "English") or {}).get("back", "").strip()
                if tr:
                    return tr
            except Exception:  # noqa: BLE001 - fall back to the raw term
                pass
        return front or back

    def post(self, request, pk):
        from .image_search import find_thumbnail

        if not settings.CARD_IMAGE_SEARCH_ENABLED:
            return Response(
                {"detail": "Automatic image lookup is turned off."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        card = (
            Card.objects.filter(id=pk, deck__user=request.user)
            .select_related("reverse_of", "deck")
            .first()
        )
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)
        ensure_editable(card.deck)
        primary = card.reverse_of or card
        data = find_thumbnail(self._english_term(primary))
        if not data:
            return Response(
                {"detail": "Couldn't find an image for this card."},
                status=status.HTTP_404_NOT_FOUND,
            )
        # Regenerate: drop the previous auto-found image (keep manual uploads).
        primary.images.filter(auto=True).delete()
        last = primary.images.order_by("-position").first()
        pos = (last.position + 1) if last else 0
        img = CardImage.objects.create(
            card=primary,
            image=ContentFile(data, name=f"auto_{primary.id}_{pos}.jpg"),
            position=pos,
            auto=True,
        )
        return Response({"id": img.id, "url": img.image.url}, status=status.HTTP_201_CREATED)


class CardReviewView(APIView):
    """Return one card (with grade-interval previews) so it can be studied on
    its own from the card list."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        card = (
            Card.objects.filter(id=pk, deck__user=request.user)
            .select_related("deck", "deck__config")
            .first()
        )
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)
        card._intervals = scheduler.preview_intervals(card, card.deck.config, timezone.now())
        return Response(CardSerializer(card).data)


class StudyView(APIView):
    """Return the next batch of due cards for a deck (with interval previews)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        deck = own_deck(request.user, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        now = timezone.now()
        cards = study_queue(deck, now)
        config = deck.config
        for c in cards:
            c._intervals = scheduler.preview_intervals(c, config, now)
        # Remember which deck the user is working through, for Home's
        # "continue" list — only when there was something to study (opening a
        # finished deck isn't working on it).
        if cards:
            note_studied(deck, now)
        return Response(CardSerializer(cards, many=True).data)


class AnswerView(APIView):
    """Apply a 1-4 rating to a card and persist the new scheduling state."""

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        card = (
            Card.objects.select_for_update()
            .filter(id=pk, deck__user=request.user)
            .select_related("deck", "deck__config")
            .first()
        )
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)

        serializer = AnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rating = serializer.validated_data["rating"]
        time_ms = serializer.validated_data["time_ms"]

        now = timezone.now()
        config = card.deck.config
        snapshot = card.scheduling_snapshot()
        state_before, interval_before, ease_before = card.state, card.interval_days, card.ease

        scheduler.answer(card, rating, config, now)
        card.save()

        ReviewLog.objects.create(
            card=card,
            user=request.user,
            rating=rating,
            state_before=state_before,
            state_after=card.state,
            interval_before=interval_before,
            interval_after=card.interval_days,
            ease_before=ease_before,
            ease_after=card.ease,
            time_ms=time_ms,
            prev_snapshot=snapshot,
        )
        return Response(CardSerializer(card).data)


class CustomReviewView(APIView):
    """The cards of a custom review: a deck's subtree narrowed by the filters
    in apps/cards/custom_review.py. `?count=1` returns just how many match,
    for the live count on the setup screen."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        deck = own_deck(request.user, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        filters = parse_filters(request.query_params)
        qs = filter_cards(deck, filters, timezone.now())
        total = qs.count()
        if request.query_params.get("count") in ("1", "true"):
            return Response({"total": total})
        cards = list(
            order_cards(qs, filters["order"])
            .select_related("deck", "reverse_of")
            .prefetch_related("images", "reverses", "reverse_of__images")[: filters["limit"]]
        )
        return Response({"total": total, "cards": CardSerializer(cards, many=True).data})

    @transaction.atomic
    def post(self, request, pk):
        """Start a saved round: the matching cards are dealt now and fixed,
        so the round can be left and resumed (CustomReviewSessionView)."""
        deck = own_deck(request.user, pk)
        if not deck:
            return Response(status=status.HTTP_404_NOT_FOUND)
        filters = parse_filters(request.data)
        ids = list(
            order_cards(filter_cards(deck, filters, timezone.now()), filters["order"])
            .values_list("id", flat=True)[: filters["limit"]]
        )
        if not ids:
            return Response(
                {"detail": "No cards match these filters."}, status=status.HTTP_400_BAD_REQUEST
            )
        session = CustomReviewSession.objects.create(
            user=request.user, deck=deck, filters=filters, card_ids=ids, queue=ids
        )
        return Response(_session_detail(session), status=status.HTTP_201_CREATED)


def _own_session(request, pk, lock=False):
    qs = CustomReviewSession.objects.filter(id=pk, user=request.user).select_related("deck")
    return (qs.select_for_update(of=("self",)) if lock else qs).first()


def _session_detail(session) -> dict:
    """The round's summary plus its remaining cards, in queue order. Cards
    deleted since the round started are dropped from it on the way."""
    cards = {
        c.id: c
        for c in Card.objects.filter(id__in=set(session.queue), deck__user=session.user_id)
        .select_related("deck", "reverse_of")
        .prefetch_related("images", "reverses", "reverse_of__images")
    }
    queue = [i for i in session.queue if i in cards]
    if queue != session.queue:
        session.queue = queue
        if not queue and session.finished_at is None:
            session.finished_at = timezone.now()
        session.save(update_fields=["queue", "finished_at", "updated_at"])
    return {
        **custom_review.summary(session),
        "queue": queue,
        "cards": CardSerializer([cards[i] for i in dict.fromkeys(queue)], many=True).data,
    }


class CustomReviewSessionListView(APIView):
    """The user's custom review rounds, latest activity first.
    `?status=active|finished`, `?deck=<id>`, `?limit=` (default 30, max 100)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = CustomReviewSession.objects.filter(user=request.user).select_related("deck")
        state = request.query_params.get("status")
        if state == "active":
            qs = qs.filter(finished_at__isnull=True)
        elif state == "finished":
            qs = qs.filter(finished_at__isnull=False).order_by("-finished_at")
        deck_id = request.query_params.get("deck")
        if deck_id:
            qs = qs.filter(deck_id=deck_id)
        limit = CardListView._int_param(request, "limit", 30, 1, 100)
        return Response([custom_review.summary(s) for s in qs[:limit]])


class CustomReviewSessionView(APIView):
    """One round: GET to resume it, DELETE to discard it."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        session = _own_session(request, pk)
        if not session:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(_session_detail(session))

    def delete(self, request, pk):
        session = _own_session(request, pk)
        if not session:
            return Response(status=status.HTTP_404_NOT_FOUND)
        session.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomReviewSessionAnswerView(APIView):
    """Answer the round's card `card` (1-4). Logs it and moves the queue on;
    the card's own schedule is never touched."""

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        session = _own_session(request, pk, lock=True)
        if not session:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = AnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            card_id = int(request.data.get("card"))
        except (TypeError, ValueError):
            return Response({"card": "Required."}, status=status.HTTP_400_BAD_REQUEST)
        if card_id not in session.queue:
            return Response(
                {"detail": "That card isn't waiting in this round."},
                status=status.HTTP_409_CONFLICT,
            )
        rating = serializer.validated_data["rating"]
        now = timezone.now()
        card = Card.objects.filter(id=card_id, deck__user=request.user).first()
        if card is None:
            # Deleted since the round started: just take it out.
            session.queue = [i for i in session.queue if i != card_id]
            session.finished_at = None if session.queue else now
        else:
            custom_review.apply_answer(session, card_id, rating, now)
            CustomReviewLog.objects.create(
                card=card,
                user=request.user,
                session=session,
                rating=rating,
                time_ms=serializer.validated_data["time_ms"],
            )
        session.save()
        return Response(custom_review.summary(session))


class CustomReviewSessionUndoView(APIView):
    """Take back the round's latest answer: its card is back at the front."""

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        session = _own_session(request, pk, lock=True)
        if not session:
            return Response(status=status.HTTP_404_NOT_FOUND)
        log = session.logs.order_by("-reviewed_at", "-id").first()
        if not log or log.card_id is None:
            return Response({"detail": "Nothing to undo."}, status=status.HTTP_404_NOT_FOUND)
        others = session.logs.filter(card_id=log.card_id).exclude(id=log.id).exists()
        custom_review.undo_answer(session, log, others)
        log.delete()
        session.save()
        return Response({**custom_review.summary(session), "card": log.card_id})


class CustomReviewSessionRetryView(APIView):
    """Start a new round of just the cards this one's first try missed."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        session = _own_session(request, pk)
        if not session:
            return Response(status=status.HTTP_404_NOT_FOUND)
        alive = set(
            Card.objects.filter(
                id__in=custom_review.missed_ids(session), deck__user=request.user
            ).values_list("id", flat=True)
        )
        ids = [i for i in custom_review.missed_ids(session) if i in alive]
        if not ids:
            return Response({"detail": "Nothing was missed."}, status=status.HTTP_400_BAD_REQUEST)
        retry = CustomReviewSession.objects.create(
            user=request.user,
            deck=session.deck,
            filters=session.filters,
            card_ids=ids,
            queue=ids,
            retry_of=session,
        )
        return Response(_session_detail(retry), status=status.HTTP_201_CREATED)


class CustomAnswerView(APIView):
    """Record an answer given in a custom review. The card's schedule is left
    exactly as it was — this only logs that the practice happened."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        card = Card.objects.filter(id=pk, deck__user=request.user).first()
        if not card:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = AnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        log = CustomReviewLog.objects.create(
            card=card,
            user=request.user,
            rating=serializer.validated_data["rating"],
            time_ms=serializer.validated_data["time_ms"],
        )
        return Response({"id": log.id}, status=status.HTTP_201_CREATED)


class CustomUndoView(APIView):
    """Forget the user's latest custom-review answer (its card is untouched
    either way, so there is nothing else to restore)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        log = CustomReviewLog.objects.filter(user=request.user).order_by("-reviewed_at", "-id").first()
        if not log or log.card_id is None:
            return Response({"detail": "Nothing to undo."}, status=status.HTTP_404_NOT_FOUND)
        card_id = log.card_id
        log.delete()
        return Response({"card": card_id})


class ReviewActivityView(APIView):
    """Per-day review activity for the motivational panel: counts + time spent
    over a trailing window, plus current/longest streaks. One missed day is a
    streak freeze; two in a row reset the streak (apps.cards.activity)."""

    permission_classes = [IsAuthenticated]
    DAYS = 119  # ~17 weeks of heatmap

    def get(self, request):
        today = timezone.localdate()
        start = today - datetime.timedelta(days=self.DAYS)
        rows = (
            ReviewLog.objects.filter(user=request.user, reviewed_at__date__gte=start)
            .annotate(d=TruncDate("reviewed_at"))
            .values("d")
            .annotate(count=Count("id"), ms=Sum("time_ms"))
        )
        by_date = {r["d"]: (r["count"], r["ms"] or 0) for r in rows}

        days = []
        for i in range(self.DAYS + 1):
            day = start + datetime.timedelta(days=i)
            c, ms = by_date.get(day, (0, 0))
            days.append({"date": day.isoformat(), "count": c, "seconds": round(ms / 1000)})

        active = {d for d, (c, _) in by_date.items() if c > 0}
        streak, frozen = streak_detail(active, today)
        longest = longest_streak(active)

        tc, tms = by_date.get(today, (0, 0))
        # Custom reviews (extra practice, see CustomReviewLog) are reported on
        # their own: they don't feed the streak or the heatmap above.
        custom_today = CustomReviewLog.objects.filter(
            user=request.user, reviewed_at__date=today
        ).aggregate(count=Count("id"), ms=Sum("time_ms"))
        return Response(
            {
                "days": days,
                "streak": streak,
                "longest_streak": longest,
                # Missed days that a streak freeze bridged, newest first.
                "frozen_days": [d.isoformat() for d in frozen],
                "active_days": len(active),
                "today": {"count": tc, "seconds": round(tms / 1000)},
                "total_reviews": ReviewLog.objects.filter(user=request.user).count(),
                "custom": {
                    "today": custom_today["count"],
                    "today_seconds": round((custom_today["ms"] or 0) / 1000),
                    "total": CustomReviewLog.objects.filter(user=request.user).count(),
                },
            }
        )


# Card states that still get scheduled (i.e. can come due).
SCHEDULED_STATES = [CardState.LEARNING, CardState.REVIEW, CardState.RELEARNING]

# "Mature" threshold, matching Anki: a review card with a >= 21 day interval.
MATURE_DAYS = 21

# Interval histogram buckets as (label, lower, upper) in days; upper None = open.
INTERVAL_BUCKETS = [
    ("1d", 0, 1),
    ("2-3d", 2, 3),
    ("4-7d", 4, 7),
    ("1-2w", 8, 14),
    ("2-4w", 15, 30),
    ("1-3m", 31, 90),
    ("3-6m", 91, 180),
    ("6-12m", 181, 365),
    ("1y+", 366, None),
]


class StatsOverviewView(APIView):
    """Everything the performance page shows, in one call.

    Two kinds of numbers live here and they answer different questions, so they
    are namespaced apart rather than merged:

    * `range` — derived from ReviewLog over the last `days` days: what you *did*.
    * `collection` / `forecast` — derived from the cards' current scheduling
      state: where you *are* and what's coming.

    "Retention" is Anki's true retention: of the answers given on cards that
    were already in the `review` state, the share not rated Again. Hard counts as
    a pass — the card *was* recalled, just with effort. Answers on new/learning
    cards are excluded entirely: failing a card you are still learning is the
    system working, not a memory lapse.
    """

    permission_classes = [IsAuthenticated]
    FORECAST_DAYS = 30
    ALLOWED_DAYS = (7, 30, 90, 365)
    TOP_LEECHES = 8

    def get(self, request):
        try:
            days = int(request.query_params.get("days", 30))
        except (TypeError, ValueError):
            days = 30
        if days not in self.ALLOWED_DAYS:
            days = 30

        user = request.user
        now = timezone.now()
        today = timezone.localdate()
        start = today - datetime.timedelta(days=days - 1)

        logs = ReviewLog.objects.filter(user=user, reviewed_at__date__gte=start)

        return Response(
            {
                "range_days": days,
                "range": {
                    **self._range_totals(logs),
                    "days": self._daily_series(logs, start, days),
                    "hours": self._hourly_series(logs),
                },
                "collection": self._collection(user, now),
                "forecast": self._forecast(user, today),
                "intervals": self._intervals(user),
                "decks": self._decks(user, now, start),
                "leeches": self._leeches(user),
            }
        )

    # ---- Review log (what you did) ----

    def _range_totals(self, logs) -> dict:
        agg = logs.aggregate(
            reviews=Count("id"),
            ms=Sum("time_ms"),
            mature=Count("id", filter=Q(state_before=CardState.REVIEW)),
            mature_pass=Count("id", filter=Q(state_before=CardState.REVIEW, rating__gt=1)),
            again=Count("id", filter=Q(rating=1)),
            hard=Count("id", filter=Q(rating=2)),
            good=Count("id", filter=Q(rating=3)),
            easy=Count("id", filter=Q(rating=4)),
        )
        reviews = agg["reviews"]
        mature = agg["mature"]
        active_days = (
            logs.annotate(d=TruncDate("reviewed_at")).values("d").distinct().count()
        )
        return {
            "reviews": reviews,
            "seconds": round((agg["ms"] or 0) / 1000),
            "active_days": active_days,
            # Per *active* day — averaging over calendar days punishes people for
            # picking a long range and makes the number meaningless.
            "avg_per_active_day": round(reviews / active_days, 1) if active_days else 0,
            "avg_seconds_per_card": round((agg["ms"] or 0) / 1000 / reviews, 1) if reviews else 0,
            "retention": round(agg["mature_pass"] / mature, 4) if mature else None,
            "mature_answers": mature,
            "ratings": {
                "again": agg["again"],
                "hard": agg["hard"],
                "good": agg["good"],
                "easy": agg["easy"],
            },
        }

    def _daily_series(self, logs, start, days) -> list[dict]:
        """Reviews per day, split by how far along the card was — the three
        buckets are a maturity progression, so the UI ramps one hue over them."""
        rows = (
            logs.annotate(d=TruncDate("reviewed_at"))
            .values("d")
            .annotate(
                count=Count("id"),
                ms=Sum("time_ms"),
                new=Count("id", filter=Q(state_before=CardState.NEW)),
                learning=Count(
                    "id",
                    filter=Q(state_before__in=[CardState.LEARNING, CardState.RELEARNING]),
                ),
                review=Count("id", filter=Q(state_before=CardState.REVIEW)),
            )
        )
        by_date = {r["d"]: r for r in rows}
        out = []
        for i in range(days):
            day = start + datetime.timedelta(days=i)
            r = by_date.get(day)
            out.append(
                {
                    "date": day.isoformat(),
                    "count": r["count"] if r else 0,
                    "seconds": round((r["ms"] or 0) / 1000) if r else 0,
                    "new": r["new"] if r else 0,
                    "learning": r["learning"] if r else 0,
                    "review": r["review"] if r else 0,
                }
            )
        return out

    def _hourly_series(self, logs) -> list[dict]:
        """Reviews (and retention) by hour of day — answers "when do I study
        well?", which is actionable in a way a raw count is not."""
        rows = (
            logs.annotate(h=ExtractHour("reviewed_at"))
            .values("h")
            .annotate(
                count=Count("id"),
                mature=Count("id", filter=Q(state_before=CardState.REVIEW)),
                mature_pass=Count("id", filter=Q(state_before=CardState.REVIEW, rating__gt=1)),
            )
        )
        by_hour = {r["h"]: r for r in rows}
        out = []
        for h in range(24):
            r = by_hour.get(h)
            mature = r["mature"] if r else 0
            out.append(
                {
                    "hour": h,
                    "count": r["count"] if r else 0,
                    "retention": round(r["mature_pass"] / mature, 4) if mature else None,
                }
            )
        return out

    # ---- Scheduling state (where you are) ----

    def _collection(self, user, now) -> dict:
        cards = Card.objects.filter(deck__user=user)
        agg = cards.aggregate(
            total=Count("id"),
            new=Count("id", filter=Q(state=CardState.NEW)),
            learning=Count(
                "id", filter=Q(state__in=[CardState.LEARNING, CardState.RELEARNING])
            ),
            young=Count(
                "id", filter=Q(state=CardState.REVIEW, interval_days__lt=MATURE_DAYS)
            ),
            mature=Count(
                "id", filter=Q(state=CardState.REVIEW, interval_days__gte=MATURE_DAYS)
            ),
            suspended=Count("id", filter=Q(state=CardState.SUSPENDED)),
            due_now=Count("id", filter=Q(state__in=SCHEDULED_STATES, due__lte=now)),
            leeches=Count("id", filter=Q(is_leech=True)),
            avg_ease=Avg("ease", filter=Q(state=CardState.REVIEW)),
            avg_interval=Avg("interval_days", filter=Q(state=CardState.REVIEW)),
        )
        return {
            **{k: v for k, v in agg.items() if k not in ("avg_ease", "avg_interval")},
            "avg_ease": round(agg["avg_ease"]) if agg["avg_ease"] else None,
            "avg_interval": round(agg["avg_interval"], 1) if agg["avg_interval"] else None,
        }

    def _forecast(self, user, today) -> list[dict]:
        """Cards coming due over the next 30 days. Anything already overdue is
        folded into day 0 — it is work waiting today, not history."""
        end = today + datetime.timedelta(days=self.FORECAST_DAYS - 1)
        rows = (
            Card.objects.filter(
                deck__user=user, state__in=SCHEDULED_STATES, due__date__lte=end
            )
            .annotate(d=TruncDate("due"))
            .values("d")
            .annotate(count=Count("id"))
        )
        by_date = {r["d"]: r["count"] for r in rows}
        backlog = sum(c for d, c in by_date.items() if d < today)

        out, running = [], 0
        for i in range(self.FORECAST_DAYS):
            day = today + datetime.timedelta(days=i)
            count = by_date.get(day, 0) + (backlog if i == 0 else 0)
            running += count
            out.append({"date": day.isoformat(), "count": count, "cumulative": running})
        return out

    def _intervals(self, user) -> list[dict]:
        rows = Card.objects.filter(
            deck__user=user, state=CardState.REVIEW
        ).values_list("interval_days", flat=True)
        counts = [0] * len(INTERVAL_BUCKETS)
        for iv in rows:
            for i, (_, lo, hi) in enumerate(INTERVAL_BUCKETS):
                if iv >= lo and (hi is None or iv <= hi):
                    counts[i] += 1
                    break
        return [
            {"label": label, "count": c}
            for (label, _, _), c in zip(INTERVAL_BUCKETS, counts)
        ]

    def _decks(self, user, now, start) -> list[dict]:
        """Per-deck rows. Counts are the deck's *own* cards (not its subtree) so
        the column sums to the collection total instead of double-counting."""
        card_rows = (
            Card.objects.filter(deck__user=user)
            .values("deck_id")
            .annotate(
                cards=Count("id"),
                due=Count("id", filter=Q(state__in=SCHEDULED_STATES, due__lte=now)),
                new=Count("id", filter=Q(state=CardState.NEW)),
                mature=Count(
                    "id", filter=Q(state=CardState.REVIEW, interval_days__gte=MATURE_DAYS)
                ),
            )
        )
        log_rows = (
            ReviewLog.objects.filter(user=user, reviewed_at__date__gte=start)
            .values("card__deck_id")
            .annotate(
                reviews=Count("id"),
                ms=Sum("time_ms"),
                mature=Count("id", filter=Q(state_before=CardState.REVIEW)),
                mature_pass=Count("id", filter=Q(state_before=CardState.REVIEW, rating__gt=1)),
            )
        )
        by_deck_logs = {r["card__deck_id"]: r for r in log_rows}
        names = {d.id: d for d in Deck.objects.filter(user=user).select_related("parent")}

        out = []
        for row in card_rows:
            deck = names.get(row["deck_id"])
            if deck is None:
                continue
            log = by_deck_logs.get(row["deck_id"])
            mature = log["mature"] if log else 0
            out.append(
                {
                    "id": deck.id,
                    "name": deck.name,
                    "full_name": deck.full_name,
                    "language": deck.language,
                    "cards": row["cards"],
                    "new": row["new"],
                    "mature": row["mature"],
                    "due": row["due"],
                    "reviews": log["reviews"] if log else 0,
                    "seconds": round((log["ms"] or 0) / 1000) if log else 0,
                    "retention": round(log["mature_pass"] / mature, 4) if mature else None,
                }
            )
        out.sort(key=lambda r: (-r["reviews"], -r["cards"], r["full_name"]))
        return out

    def _leeches(self, user) -> list[dict]:
        """The cards fighting back hardest — highest lapse count first. Only the
        primary direction is listed so a note doesn't appear twice."""
        cards = (
            Card.objects.filter(deck__user=user, lapses__gt=0, reverse_of__isnull=True)
            .select_related("deck")
            .order_by("-lapses", "id")[: self.TOP_LEECHES]
        )
        return [
            {
                "id": c.id,
                "front": c.front[:80],
                "back": c.back[:80],
                "deck": c.deck.name,
                "lapses": c.lapses,
                "state": c.state,
                "interval_days": c.interval_days,
                "is_leech": c.is_leech,
            }
            for c in cards
        ]


class UndoView(APIView):
    """Undo the most recent answer for the user, restoring the card state."""

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        log = (
            ReviewLog.objects.select_related("card")
            .filter(user=request.user)
            .order_by("-reviewed_at")
            .first()
        )
        if not log or log.card_id is None:
            return Response({"detail": "Nothing to undo."}, status=status.HTTP_404_NOT_FOUND)
        card = log.card
        card.restore_snapshot(log.prev_snapshot)
        card.save()
        log.delete()
        return Response(CardSerializer(card).data)
