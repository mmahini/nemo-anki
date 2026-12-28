from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.decks.models import Deck, DeckConfig, LanguageLimit
from apps.subscriptions.models import AiUsage
from apps.subscriptions.plans import TRIAL_DAILY_AI_LIMIT

from . import scheduler
from .activity import streak_summary
from .models import Card, CustomReviewLog, CustomReviewSession, ReviewLog

User = get_user_model()


def _config(**overrides):
    base = dict(
        learning_steps="1 10",
        relearning_steps="10",
        graduating_interval=1,
        easy_interval=4,
        starting_ease=2500,
        easy_bonus=1300,
        hard_interval=1200,
        interval_modifier=1000,
        new_interval=0,
        minimum_interval=1,
        maximum_interval=36500,
        leech_threshold=8,
        leech_suspend=True,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _new_card():
    return SimpleNamespace(
        state="new", due=timezone.now(), interval_days=0, ease=2500,
        reps=0, lapses=0, step_index=0, is_leech=False, last_reviewed_at=None,
    )


class SchedulerTests(TestCase):
    def setUp(self):
        self.cfg = _config()
        self.now = timezone.now()

    def test_new_good_advances_through_learning_then_graduates(self):
        c = _new_card()
        # Good on a new card -> second learning step (10m), still learning.
        scheduler.answer(c, scheduler.GOOD, self.cfg, self.now)
        self.assertEqual(c.state, "learning")
        self.assertEqual(c.step_index, 1)
        # Good again -> graduates to review at graduating interval (1 day).
        scheduler.answer(c, scheduler.GOOD, self.cfg, self.now)
        self.assertEqual(c.state, "review")
        self.assertEqual(c.interval_days, 1)
        self.assertEqual(c.ease, 2500)

    def test_new_easy_graduates_immediately(self):
        c = _new_card()
        scheduler.answer(c, scheduler.EASY, self.cfg, self.now)
        self.assertEqual(c.state, "review")
        self.assertEqual(c.interval_days, 4)

    def test_new_again_stays_first_step(self):
        c = _new_card()
        scheduler.answer(c, scheduler.AGAIN, self.cfg, self.now)
        self.assertEqual(c.state, "learning")
        self.assertEqual(c.step_index, 0)

    def test_review_good_multiplies_by_ease(self):
        c = _new_card()
        c.state, c.interval_days, c.ease, c.reps = "review", 10, 2500, 3
        scheduler.answer(c, scheduler.GOOD, _config(), self.now)
        # 10 * 2.5 = 25 (fuzz may shift; assert in a sane band).
        self.assertGreaterEqual(c.interval_days, 20)
        self.assertLessEqual(c.interval_days, 30)
        self.assertEqual(c.ease, 2500)

    def test_review_hard_lowers_ease_and_uses_hard_multiplier(self):
        c = _new_card()
        c.state, c.interval_days, c.ease, c.reps = "review", 10, 2500, 3
        scheduler.answer(c, scheduler.HARD, _config(), self.now)
        self.assertEqual(c.ease, 2350)  # 2500 - 150
        # 10 * 1.2 = 12, then ± fuzz; never drops below the original interval.
        self.assertGreaterEqual(c.interval_days, 10)

    def test_review_again_lapses_into_relearning(self):
        c = _new_card()
        c.state, c.interval_days, c.ease, c.reps, c.lapses = "review", 30, 2500, 5, 0
        scheduler.answer(c, scheduler.AGAIN, _config(), self.now)
        self.assertEqual(c.state, "relearning")
        self.assertEqual(c.ease, 2300)  # -200
        self.assertEqual(c.lapses, 1)

    def test_leech_suspends_at_threshold(self):
        c = _new_card()
        c.state, c.interval_days, c.ease, c.lapses = "review", 10, 1500, 7
        scheduler.answer(c, scheduler.AGAIN, _config(leech_threshold=8), self.now)
        self.assertTrue(c.is_leech)
        self.assertEqual(c.state, "suspended")

    def test_ease_never_below_floor(self):
        c = _new_card()
        c.state, c.interval_days, c.ease, c.reps = "review", 10, 1300, 3
        scheduler.answer(c, scheduler.HARD, _config(), self.now)
        self.assertEqual(c.ease, scheduler.EASE_FLOOR)

    def test_preview_intervals_does_not_mutate(self):
        c = _new_card()
        c.state, c.interval_days, c.ease, c.reps = "review", 10, 2500, 3
        before = (c.state, c.interval_days, c.ease)
        out = scheduler.preview_intervals(c, _config(), self.now)
        self.assertEqual((c.state, c.interval_days, c.ease), before)
        self.assertEqual(set(out.keys()), {"1", "2", "3", "4"})

    def test_relearning_good_returns_to_review(self):
        c = _new_card()
        c.state, c.interval_days, c.ease, c.step_index = "relearning", 15, 2300, 0
        scheduler.answer(c, scheduler.GOOD, _config(), self.now)
        self.assertEqual(c.state, "review")
        self.assertGreaterEqual(c.interval_days, 1)


class StatsOverviewTests(APITestCase):
    """The performance page's single data source."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)
        self.url = reverse("stats-overview")
        self.config = DeckConfig.objects.create(user=self.user)
        self.deck = Deck.objects.create(user=self.user, name="German", config=self.config)
        self.now = timezone.now()

    def _card(self, **kw):
        return Card.objects.create(deck=self.deck, front=kw.pop("front", "Tisch"), **kw)

    def _log(self, card, rating, state_before="review", **kw):
        log = ReviewLog.objects.create(
            card=card,
            user=self.user,
            rating=rating,
            state_before=state_before,
            state_after="review",
            prev_snapshot={},
            **kw,
        )
        return log

    def test_empty_collection_returns_zeroed_shape(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["range"]["reviews"], 0)
        self.assertIsNone(res.data["range"]["retention"])
        self.assertEqual(res.data["collection"]["total"], 0)
        self.assertEqual(len(res.data["forecast"]), 30)
        self.assertEqual(len(res.data["range"]["hours"]), 24)
        self.assertEqual(res.data["decks"], [])

    def test_retention_counts_only_answers_on_review_cards(self):
        card = self._card()
        # Good/Easy/Hard all pass, Again lapses -> 3 of 4. The failed *learning*
        # answer is excluded from the ratio entirely.
        for rating in (3, 4, 2, 1):
            self._log(card, rating)
        self._log(card, 1, state_before="learning")
        res = self.client.get(self.url)
        self.assertEqual(res.data["range"]["mature_answers"], 4)
        self.assertEqual(res.data["range"]["retention"], 0.75)
        self.assertEqual(res.data["range"]["reviews"], 5)

    def test_rating_and_maturity_breakdowns(self):
        card = self._card()
        self._log(card, 1, state_before="new")
        self._log(card, 3, state_before="learning")
        self._log(card, 3, state_before="relearning")
        self._log(card, 4)
        res = self.client.get(self.url)
        self.assertEqual(res.data["range"]["ratings"], {"again": 1, "hard": 0, "good": 2, "easy": 1})
        today = [d for d in res.data["range"]["days"] if d["count"]][0]
        self.assertEqual((today["new"], today["learning"], today["review"]), (1, 2, 1))

    def test_collection_splits_young_and_mature(self):
        self._card(state="new")
        self._card(state="learning")
        self._card(state="review", interval_days=5)
        self._card(state="review", interval_days=40)
        self._card(state="suspended", is_leech=True, lapses=9)
        res = self.client.get(self.url)
        c = res.data["collection"]
        self.assertEqual(
            (c["total"], c["new"], c["learning"], c["young"], c["mature"], c["suspended"]),
            (5, 1, 1, 1, 1, 1),
        )
        self.assertEqual(c["leeches"], 1)

    def test_forecast_folds_overdue_cards_into_today(self):
        self._card(state="review", interval_days=10, due=self.now - timedelta(days=5))
        self._card(state="review", interval_days=10, due=self.now + timedelta(days=2))
        res = self.client.get(self.url)
        forecast = res.data["forecast"]
        self.assertEqual(forecast[0]["count"], 1)  # the overdue one, today
        self.assertEqual(forecast[2]["count"], 1)
        self.assertEqual(forecast[-1]["cumulative"], 2)

    def test_interval_histogram_buckets_review_cards(self):
        self._card(state="review", interval_days=1)
        self._card(state="review", interval_days=3)
        self._card(state="review", interval_days=400)
        self._card(state="new")  # new cards have no interval to bucket
        buckets = {b["label"]: b["count"] for b in self.client.get(self.url).data["intervals"]}
        self.assertEqual(buckets["1d"], 1)
        self.assertEqual(buckets["2-3d"], 1)
        self.assertEqual(buckets["1y+"], 1)
        self.assertEqual(sum(buckets.values()), 3)

    def test_range_days_is_clamped_to_allowed_presets(self):
        self.assertEqual(self.client.get(self.url, {"days": 90}).data["range_days"], 90)
        self.assertEqual(len(self.client.get(self.url, {"days": 7}).data["range"]["days"]), 7)
        # Anything unsupported falls back to 30 rather than erroring.
        self.assertEqual(self.client.get(self.url, {"days": 5000}).data["range_days"], 30)
        self.assertEqual(self.client.get(self.url, {"days": "abc"}).data["range_days"], 30)

    def test_reviews_outside_the_range_are_excluded(self):
        card = self._card()
        old = self._log(card, 3)
        ReviewLog.objects.filter(pk=old.pk).update(reviewed_at=self.now - timedelta(days=40))
        self.assertEqual(self.client.get(self.url, {"days": 7}).data["range"]["reviews"], 0)
        self.assertEqual(self.client.get(self.url, {"days": 90}).data["range"]["reviews"], 1)

    def test_deck_row_carries_counts_and_retention(self):
        card = self._card(state="review", interval_days=30)
        self._log(card, 3, time_ms=4000)
        self._log(card, 1, time_ms=2000)
        row = self.client.get(self.url).data["decks"][0]
        self.assertEqual(row["full_name"], "German")
        self.assertEqual((row["cards"], row["mature"], row["reviews"]), (1, 1, 2))
        self.assertEqual(row["retention"], 0.5)  # one Good, one Again
        self.assertEqual(row["seconds"], 6)

    def test_leeches_list_only_primary_direction(self):
        forward = self._card(front="Tisch", lapses=9, is_leech=True)
        Card.objects.create(deck=self.deck, front="table", lapses=9, reverse_of=forward)
        self._card(front="Stuhl", lapses=0)  # never lapsed — not listed
        leeches = self.client.get(self.url).data["leeches"]
        self.assertEqual([l["front"] for l in leeches], ["Tisch"])

    def test_scoped_to_the_requesting_user(self):
        card = self._card()
        self._log(card, 3)
        other = User.objects.create_user(email="other@example.com")
        self.client.force_authenticate(other)
        res = self.client.get(self.url)
        self.assertEqual(res.data["range"]["reviews"], 0)
        self.assertEqual(res.data["collection"]["total"], 0)

    def test_unauthenticated_request_is_rejected(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 401)


class FindLevelDeckTests(TestCase):
    def setUp(self):
        from .seeding import seed_for_user

        self.user = get_user_model().objects.create_user(email="leveltest@example.com")
        seed_for_user(self.user)

    def test_maps_german_cefr_level_to_sub_level_deck(self):
        from .seeding import find_level_deck

        deck = find_level_deck(self.user, "de", "A2")
        self.assertEqual(deck.name, "A2.1")

    def test_german_above_b1_falls_back_to_highest_available(self):
        from .seeding import find_level_deck

        deck = find_level_deck(self.user, "de", "C1")
        self.assertEqual(deck.name, "B1.1")

    def test_maps_english_cefr_level_to_tier_deck(self):
        from .seeding import find_level_deck

        self.assertEqual(find_level_deck(self.user, "en", "A1").name, "Basic")
        self.assertEqual(find_level_deck(self.user, "en", "C1").name, "Advanced")

    def test_returns_none_when_user_has_no_decks(self):
        from .seeding import find_level_deck

        other = get_user_model().objects.create_user(email="nodecks@example.com")
        self.assertIsNone(find_level_deck(other, "de", "A1"))


class CardMnemonicViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)
        self.config = DeckConfig.objects.create(user=self.user)
        self.deck = Deck.objects.create(user=self.user, name="German", config=self.config)
        self.card = Card.objects.create(deck=self.deck, front="Tisch", back="table", language="de")
        self.url = reverse("card-mnemonic", args=[self.card.id])

    @patch("apps.imports.gemini.mnemonic_for")
    def test_generates_and_caches_on_first_call(self, mock_mnemonic):
        mock_mnemonic.return_value = "Think of a 'desk' — TISCH sounds like 'desk' backwards-ish."
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["mnemonic"], mock_mnemonic.return_value)
        self.card.refresh_from_db()
        self.assertEqual(self.card.mnemonic, mock_mnemonic.return_value)
        mock_mnemonic.assert_called_once_with("Tisch", "table", "de", "vocab")

    @patch("apps.imports.gemini.mnemonic_for")
    def test_second_call_returns_cached_value_without_calling_gemini_again(self, mock_mnemonic):
        self.card.mnemonic = "Already have one."
        self.card.save(update_fields=["mnemonic"])
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["mnemonic"], "Already have one.")
        mock_mnemonic.assert_not_called()

    @patch("apps.imports.gemini.mnemonic_for")
    def test_cache_hit_does_not_consume_quota(self, mock_mnemonic):
        self.card.mnemonic = "Already have one."
        self.card.save(update_fields=["mnemonic"])
        AiUsage.objects.create(user=self.user, day=timezone.now().date(), count=TRIAL_DAILY_AI_LIMIT)
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 200)

    @patch("apps.imports.gemini.mnemonic_for")
    def test_returns_429_once_quota_exhausted(self, mock_mnemonic):
        AiUsage.objects.create(user=self.user, day=timezone.now().date(), count=TRIAL_DAILY_AI_LIMIT)
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 429)
        mock_mnemonic.assert_not_called()
        self.card.refresh_from_db()
        self.assertEqual(self.card.mnemonic, "")

    @patch("apps.imports.gemini.mnemonic_for")
    def test_writes_land_on_primary_when_called_via_reverse_card(self, mock_mnemonic):
        mock_mnemonic.return_value = "A memory trick."
        reverse_card = Card.objects.create(
            deck=self.deck, front="table", back="Tisch", language="de",
            direction="reverse", reverse_of=self.card,
        )
        url = reverse("card-mnemonic", args=[reverse_card.id])
        res = self.client.post(url)
        self.assertEqual(res.status_code, 200)
        self.card.refresh_from_db()
        reverse_card.refresh_from_db()
        self.assertEqual(self.card.mnemonic, "A memory trick.")
        self.assertEqual(reverse_card.mnemonic, "A memory trick.")

    def test_404_for_another_users_card(self):
        other = User.objects.create_user(email="other@example.com")
        self.client.force_authenticate(other)
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 404)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, 401)


class StreakSummaryTests(TestCase):
    """apps.cards.activity.streak_summary — shared by ReviewActivityView (the
    Stats page) and apps.buddy's progress comparison."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.config = DeckConfig.objects.create(user=self.user)
        self.deck = Deck.objects.create(user=self.user, name="German", config=self.config)
        self.card = Card.objects.create(deck=self.deck, front="Tisch")
        self.today = date(2026, 8, 10)  # a Monday, arbitrary fixed anchor

    def _log_on(self, day: date):
        log = ReviewLog.objects.create(
            card=self.card, user=self.user, rating=3,
            state_before="new", state_after="review", prev_snapshot={},
        )
        ReviewLog.objects.filter(pk=log.pk).update(
            reviewed_at=timezone.make_aware(datetime.combine(day, datetime.min.time()))
        )

    def test_no_activity_is_zero_today_and_zero_streak(self):
        self.assertEqual(streak_summary(self.user, self.today), {"today": 0, "streak": 0})

    def test_counts_todays_reviews(self):
        self._log_on(self.today)
        self._log_on(self.today)
        self.assertEqual(streak_summary(self.user, self.today)["today"], 2)

    def test_streak_counts_consecutive_days_ending_today(self):
        for d in (self.today, self.today - timedelta(days=1), self.today - timedelta(days=2)):
            self._log_on(d)
        self.assertEqual(streak_summary(self.user, self.today)["streak"], 3)

    def test_streak_survives_before_todays_review_using_yesterday(self):
        # Studied every day through yesterday, hasn't opened the app yet today.
        for d in (self.today - timedelta(days=1), self.today - timedelta(days=2)):
            self._log_on(d)
        self.assertEqual(streak_summary(self.user, self.today)["streak"], 2)

    def _days_ago(self, *ns):
        for n in ns:
            self._log_on(self.today - timedelta(days=n))

    def test_one_missed_day_is_frozen(self):
        self._days_ago(0, 2, 3)  # missed yesterday only
        self.assertEqual(streak_summary(self.user, self.today)["streak"], 3)

    def test_two_missed_days_in_a_row_reset_the_streak(self):
        self._days_ago(0, 3, 4)  # missed yesterday and the day before
        self.assertEqual(streak_summary(self.user, self.today)["streak"], 1)

    def test_frozen_yesterday_still_alive_before_todays_review(self):
        # Missed yesterday, hasn't studied yet today: still alive until today ends.
        self._days_ago(2, 3)
        self.assertEqual(streak_summary(self.user, self.today)["streak"], 2)

    def test_missing_yesterday_and_today_ends_it_the_next_day(self):
        self._days_ago(3, 4)  # nothing on day -2 or -1
        self.assertEqual(streak_summary(self.user, self.today)["streak"], 0)

    def test_several_single_gaps_each_freeze(self):
        self._days_ago(0, 2, 4, 5)
        self.assertEqual(streak_summary(self.user, self.today)["streak"], 4)


class StreakFreezeTests(TestCase):
    """apps.cards.activity: the freeze rule itself and the longest streak."""

    today = date(2026, 8, 10)

    def _set(self, *ns):
        return {self.today - timedelta(days=n) for n in ns}

    def test_reports_the_frozen_days(self):
        from .activity import streak_detail

        streak, frozen = streak_detail(self._set(0, 2, 4, 5), self.today)
        self.assertEqual(streak, 4)
        self.assertEqual(frozen, [self.today - timedelta(days=1), self.today - timedelta(days=3)])

    def test_no_frozen_day_without_an_earlier_active_day(self):
        from .activity import streak_detail

        self.assertEqual(streak_detail(self._set(0), self.today), (1, []))

    def test_longest_streak_bridges_single_gaps_only(self):
        from .activity import longest_streak

        # 3 days, one missed day, 2 more days (= 5); then a longer gap; then 2 days.
        active = self._set(0, 1, 5, 6, 8, 9, 10)
        self.assertEqual(longest_streak(active), 5)
        self.assertEqual(longest_streak(set()), 0)


class CardTypeReverseTests(TestCase):
    """Single-word notes are drilled both ways. Adjectives, adverbs and
    prepositions are words like any other, so they earn a reverse card;
    verbs, sentences and grammar cards stay one-directional."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        config = DeckConfig.objects.create(user=self.user)
        self.deck = Deck.objects.create(user=self.user, name="German", config=config)

    def _card(self, card_type):
        return Card.objects.create(deck=self.deck, front="x", back="y", card_type=card_type)

    def test_word_types_want_a_reverse(self):
        for card_type in ("vocab", "adjective", "adverb", "preposition"):
            with self.subTest(card_type=card_type):
                self.assertTrue(self._card(card_type).wants_reverse())

    def test_verbs_sentences_and_grammar_do_not(self):
        for card_type in ("verb", "sentence", "grammar"):
            with self.subTest(card_type=card_type):
                self.assertFalse(self._card(card_type).wants_reverse())

    def test_add_reverse_cards_creates_the_companion_for_an_adjective(self):
        from .models import add_reverse_cards

        card = self._card("adjective")

        add_reverse_cards([card])

        reverse = Card.objects.filter(reverse_of=card).first()
        self.assertIsNotNone(reverse)
        self.assertEqual(reverse.card_type, "adjective")


class StudyQueueQueryTests(APITestCase):
    """The study batch serialises up to 50 cards. Per-card lookups (deck name,
    reverse companion, images) used to fire several queries each, which is
    what made the study screen hang between batches."""

    def setUp(self):
        from .models import CardImage, add_reverse_cards

        self.user = User.objects.create_user(email="study@example.com")
        self.client.force_authenticate(self.user)
        cfg = DeckConfig.objects.create(user=self.user, name="Default")
        parent = Deck.objects.create(user=self.user, name="Book", config=cfg)
        self.deck = Deck.objects.create(user=self.user, name="Ch1", parent=parent, config=cfg)
        self.CardImage = CardImage
        self.add_reverse_cards = add_reverse_cards
        self._add(3)

    def _add(self, n):
        cards = [
            Card.objects.create(deck=self.deck, front=f"Haus{Card.objects.count()}-{i}", back="house", card_type="vocab")
            for i in range(n)
        ]
        self.add_reverse_cards(cards)
        for c in cards:
            self.CardImage.objects.create(card=c, image="card_images/x.png")

    def test_queries_do_not_grow_with_the_batch(self):
        url = reverse("deck-study", args=[self.deck.id])
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        # The first session on a deck also bookmarks it (a one-off, a couple of
        # extra queries) — get that out of the way before counting.
        self.client.get(url)
        with CaptureQueriesContext(connection) as few:
            res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        first_batch = len(res.data)
        self.assertTrue(any(c["images"] for c in res.data))
        self.assertTrue(any(c["has_reverse"] for c in res.data))
        self.assertIn("Book::Ch1", {c["deck_name"] for c in res.data})

        self._add(10)
        with CaptureQueriesContext(connection) as many:
            res = self.client.get(url)
        self.assertGreater(len(res.data), first_batch)
        self.assertEqual(len(many), len(few))

    def test_studying_stamps_only_the_deck_that_was_opened(self):
        """Home's "continue" list is the decks with the newest last_studied_at."""
        self.assertIsNone(self.deck.last_studied_at)
        res = self.client.get(reverse("deck-study", args=[self.deck.id]))
        self.assertTrue(res.data)
        self.deck.refresh_from_db()
        self.assertIsNotNone(self.deck.last_studied_at)
        self.assertIsNone(self.deck.parent.last_studied_at)
        decks = {d["id"]: d for d in self.client.get(reverse("deck-list")).data}
        self.assertIsNotNone(decks[self.deck.id]["last_studied_at"])
        self.assertIsNone(decks[self.deck.parent_id]["last_studied_at"])
        # ...and it's what Home lists from now on.
        self.assertTrue(decks[self.deck.id]["bookmarked"])
        self.assertFalse(decks[self.deck.parent_id]["bookmarked"])

    def test_opening_a_deck_with_nothing_to_study_does_not_stamp_it(self):
        empty = Deck.objects.create(user=self.user, name="Empty", config=self.deck.config)
        res = self.client.get(reverse("deck-study", args=[empty.id]))
        self.assertEqual(res.data, [])
        empty.refresh_from_db()
        self.assertIsNone(empty.last_studied_at)


class BulkCreateSynonymsTests(APITestCase):
    """Synonyms survive the import commit and mirror onto the reverse card."""

    def test_bulk_create_keeps_synonyms_on_both_directions(self):
        from apps.decks.models import Deck, DeckConfig

        user = User.objects.create_user(email="bulk-syn@example.com")
        cfg, _ = DeckConfig.objects.get_or_create(user=user, name="Default")
        deck = Deck.objects.create(user=user, name="W", config=cfg, language="de")
        self.client.force_authenticate(user)
        res = self.client.post(
            "/api/cards/bulk/",
            {"deck": deck.id, "cards": [{
                "card_type": "vocab", "front": "anfangen", "back": "شروع کردن",
                "synonyms": [" beginnen ", "starten", "beginnen", ""],
            }]},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        cards = Card.objects.filter(deck=deck).order_by("id")
        self.assertEqual(cards.count(), 2)  # forward + reverse
        for c in cards:
            self.assertEqual(c.synonyms, ["beginnen", "starten"])


class BulkImportRepeatTests(APITestCase):
    """Importing a word the deck already has doesn't add it again; its review
    starts over, as if "Again" had been pressed on both directions."""

    def setUp(self):
        self.user = User.objects.create_user(email="repeat@example.com")
        self.cfg = DeckConfig.objects.create(user=self.user, name="Default")
        self.deck = Deck.objects.create(user=self.user, name="W", config=self.cfg, language="de")
        self.client.force_authenticate(self.user)

    def _import(self, *cards, deck=None):
        res = self.client.post(
            "/api/cards/bulk/",
            {"deck": (deck or self.deck).id, "cards": [{"card_type": "vocab", "back": "x", **c} for c in cards]},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        return res.data["created"], res.data["repeated"]

    def _learned(self, **extra):
        Card.objects.filter(deck=self.deck).update(
            **{"state": "review", "interval_days": 30, "reps": 5,
               "due": timezone.now() + timedelta(days=30), **extra}
        )

    def test_every_reversible_type_gets_two_separately_scheduled_cards(self):
        types = ["vocab", "adjective", "adverb", "preposition", "verb", "perfekt", "sentence"]
        self._import(*({"front": f"wort{t}", "card_type": t} for t in types))
        two_sided = set(
            Card.objects.filter(deck=self.deck, direction="reverse").values_list("card_type", flat=True)
        )
        self.assertEqual(two_sided, {"vocab", "adjective", "adverb", "preposition"})
        fwd = Card.objects.get(deck=self.deck, card_type="adjective", direction="forward")
        res = self.client.post(f"/api/cards/{fwd.id}/answer/", {"rating": 4}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        fwd.refresh_from_db()
        self.assertEqual(fwd.state, "review")
        self.assertEqual(fwd.reverses.get().state, "new")

    def test_repeat_restarts_both_directions(self):
        self._import({"front": "Tisch", "article": "der", "back": "table"})
        self._learned()
        self.assertEqual(
            self._import({"front": " der tisch ", "back": "other"}, {"front": "Stuhl"}), (1, 1)
        )
        cards = Card.objects.filter(deck=self.deck, front="Tisch")
        self.assertEqual(cards.count(), 2)
        for c in cards:
            self.assertEqual((c.state, c.step_index, c.interval_days, c.lapses), ("relearning", 0, 1, 1))
            self.assertEqual(c.back, "table")
            self.assertLess(c.due, timezone.now() + timedelta(hours=1))
        self.assertFalse(ReviewLog.objects.filter(user=self.user).exists())

    def test_repeat_brings_back_leeches_and_suspended_cards(self):
        for state in ("review", "suspended"):
            with self.subTest(state):
                self._import({"front": "Tisch"})
                self._learned(state=state, lapses=20)
                self._import({"front": "Tisch"})
                self.assertEqual(
                    set(Card.objects.filter(deck=self.deck).values_list("state", flat=True)), {"relearning"}
                )

    def test_new_card_and_repeats_inside_one_import(self):
        self.assertEqual(self._import({"front": "Tisch"}, {"front": "Tisch"}), (1, 0))
        self.assertEqual(self._import({"front": "Tisch"}), (0, 1))
        self.assertEqual(
            set(Card.objects.filter(deck=self.deck).values_list("state", "lapses")), {("new", 0)}
        )

    def test_look_alikes_and_other_decks_are_not_repeats(self):
        self._import({"front": "See", "article": "der"}, {"front": "essen", "card_type": "verb"})
        self._learned()
        self.assertEqual(
            self._import(
                {"front": "See", "article": "die"},
                {"front": "Essen", "article": "das"},
                {"front": "essen", "card_type": "perfekt"},
            ),
            (3, 0),
        )
        other = Deck.objects.create(user=self.user, name="O", config=self.cfg, language="de")
        self.assertEqual(self._import({"front": "essen", "card_type": "verb"}, deck=other), (1, 0))
        self.assertFalse(Card.objects.filter(deck=self.deck, state="relearning").exists())


class DailyLimitQueueTests(TestCase):
    """The study queue honours a language's daily limits (here the one of cards
    without a language, as nothing depends on which): `reviews_per_day` is the
    whole round (new cards included), `new_per_day` caps new cards and
    `new_min_per_day` keeps slots for new cards even with a review backlog."""

    def setUp(self):
        from .models import CardState

        self.S = CardState
        self.user = User.objects.create_user(email="limits@example.com")
        self.cfg = DeckConfig.objects.create(user=self.user, name="Default")
        self.limit = LanguageLimit.objects.create(
            user=self.user, language="none", reviews_per_day=25, new_per_day=10
        )
        self.root = Deck.objects.create(user=self.user, name="Book", config=self.cfg)
        self.child = Deck.objects.create(user=self.user, name="Ch1", parent=self.root, config=self.cfg)
        self.now = timezone.now()

    def _cards(self, deck, state, n):
        due = self.now - timedelta(hours=1)
        return [
            Card.objects.create(deck=deck, front=f"{state}{deck.id}-{i}", back="b", state=state, due=due, position=i)
            for i in range(n)
        ]

    def _queue(self, deck=None):
        from .queue import study_queue

        q = study_queue(deck or self.root, self.now, limit=0)
        return (
            sum(c.state == self.S.NEW for c in q),
            sum(c.state == self.S.REVIEW for c in q),
        )

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self.limit, k, v)
        self.limit.save()

    def test_reviews_fill_the_round_and_crowd_out_new_without_a_minimum(self):
        self._cards(self.root, self.S.REVIEW, 40)
        self._cards(self.root, self.S.NEW, 30)
        self.assertEqual(self._queue(), (0, 25))

    def test_minimum_new_cards_are_guaranteed_inside_the_round(self):
        self._cards(self.root, self.S.REVIEW, 40)
        self._cards(self.root, self.S.NEW, 30)
        self._set(new_min_per_day=5)
        self.assertEqual(self._queue(), (5, 20))

    def test_new_cards_fill_free_slots_up_to_the_maximum(self):
        self._cards(self.root, self.S.REVIEW, 3)
        self._cards(self.root, self.S.NEW, 30)
        self._set(new_min_per_day=2)
        self.assertEqual(self._queue(), (10, 3))

    def test_minimum_is_capped_by_the_maximum_and_by_what_exists(self):
        self._cards(self.root, self.S.REVIEW, 40)
        self._cards(self.root, self.S.NEW, 2)
        self._set(new_min_per_day=8)
        self.assertEqual(self._queue(), (2, 23))

    def test_answers_today_use_up_the_round_and_the_minimum(self):
        reviews = self._cards(self.root, self.S.REVIEW, 40)
        new = self._cards(self.root, self.S.NEW, 30)
        self._set(new_min_per_day=5)
        for c in new[:3]:
            ReviewLog.objects.create(card=c, user=self.user, rating=3, state_before=self.S.NEW,
                                     state_after=self.S.LEARNING, prev_snapshot={})
            c.state = self.S.LEARNING
            c.due = self.now + timedelta(minutes=10)
            c.save()
        for c in reviews[:10]:
            ReviewLog.objects.create(card=c, user=self.user, rating=3, state_before=self.S.REVIEW,
                                     state_after=self.S.REVIEW, prev_snapshot={})
            c.due = self.now + timedelta(days=3)
            c.save()
        # 25 - 13 done = 12 left; 2 of the 5 guaranteed new cards remain.
        self.assertEqual(self._queue(), (2, 10))

    def test_relearning_steps_do_not_use_up_the_round(self):
        card = self._cards(self.root, self.S.REVIEW, 1)[0]
        self._cards(self.root, self.S.REVIEW, 40)
        for before in (self.S.REVIEW, self.S.RELEARNING, self.S.RELEARNING):
            ReviewLog.objects.create(card=card, user=self.user, rating=1, state_before=before,
                                     state_after=self.S.RELEARNING, prev_snapshot={})
        card.state = self.S.RELEARNING
        card.due = self.now + timedelta(minutes=10)
        card.save()
        self.assertEqual(self._queue(), (0, 24))

    def test_parent_deck_pools_its_subtree(self):
        self._cards(self.root, self.S.REVIEW, 15)
        self._cards(self.child, self.S.REVIEW, 15)
        self._cards(self.child, self.S.NEW, 10)
        self._set(new_min_per_day=4)
        self.assertEqual(self._queue(), (4, 21))
        # Studying the child alone: only its own 15 reviews, so new fills to max.
        self.assertEqual(self._queue(self.child), (10, 15))

    def test_new_cards_are_spread_through_the_reviews(self):
        from .queue import study_queue

        self._cards(self.root, self.S.REVIEW, 40)
        self._cards(self.root, self.S.NEW, 30)
        self._set(new_min_per_day=5)
        q = study_queue(self.root, self.now, limit=0)
        first_half = q[: len(q) // 2]
        self.assertGreaterEqual(sum(c.state == self.S.NEW for c in first_half), 2)

    def test_deck_list_counts_match_the_queue(self):
        from .queue import bulk_deck_counts, deck_counts

        self._cards(self.root, self.S.REVIEW, 40)
        self._cards(self.child, self.S.NEW, 30)
        self._set(new_min_per_day=5)
        counts = deck_counts(self.root, self.now)
        self.assertEqual((counts["new"], counts["due"]), self._queue())
        decks = list(Deck.objects.filter(user=self.user).select_related("config"))
        bulk = bulk_deck_counts(decks, self.now)[self.root.id]
        self.assertEqual((bulk["new"], bulk["due"]), self._queue())


class LanguageLimitQueueTests(TestCase):
    """Per-language limits (LanguageLimit) are one daily budget shared by every
    deck whose cards are in that front language. Decks have none of their own."""

    def setUp(self):
        from .models import CardState

        self.S = CardState
        self.user = User.objects.create_user(email="lang-limits@example.com")
        self.cfg = DeckConfig.objects.create(user=self.user, name="Default")
        self.de1 = Deck.objects.create(user=self.user, name="DE 1", config=self.cfg, language="de")
        self.de2 = Deck.objects.create(user=self.user, name="DE 2", config=self.cfg, language="de")
        self.en = Deck.objects.create(user=self.user, name="EN", config=self.cfg, language="en")
        self.now = timezone.now()

    def _cards(self, deck, state, n, language=""):
        due = self.now - timedelta(hours=1)
        return [
            Card.objects.create(deck=deck, front=f"{state}{deck.id}{language}-{i}", back="b",
                                state=state, due=due, position=i, language=language)
            for i in range(n)
        ]

    def _limit(self, lang="de", **kw):
        return LanguageLimit.objects.create(user=self.user, language=lang, **kw)

    def _answer(self, cards, state_before):
        for c in cards:
            ReviewLog.objects.create(card=c, user=self.user, rating=3, state_before=state_before,
                                     state_after=self.S.REVIEW, prev_snapshot={})
            c.state = self.S.REVIEW
            c.due = self.now + timedelta(days=3)
            c.save()

    def _queue(self, deck):
        from .queue import study_queue

        q = study_queue(deck, self.now, limit=0)
        return (sum(c.state == self.S.NEW for c in q), sum(c.state == self.S.REVIEW for c in q))

    def test_language_cap_is_shared_across_decks_of_that_language(self):
        reviews1 = self._cards(self.de1, self.S.REVIEW, 30)
        self._cards(self.de2, self.S.REVIEW, 30)
        self._limit(reviews_per_day=25, new_per_day=0)
        self.assertEqual(self._queue(self.de1), (0, 25))
        # 20 German reviews answered in DE 1 leave 5 for DE 2.
        self._answer(reviews1[:20], self.S.REVIEW)
        self.assertEqual(self._queue(self.de2), (0, 5))

    def test_new_cards_answered_in_one_deck_count_toward_the_language_max(self):
        new1 = self._cards(self.de1, self.S.NEW, 10)
        self._cards(self.de2, self.S.NEW, 10)
        self._limit(reviews_per_day=100, new_per_day=6)
        self._answer(new1[:4], self.S.NEW)
        self.assertEqual(self._queue(self.de2), (2, 0))

    def test_a_language_nobody_set_has_the_defaults_for_all_its_decks(self):
        new1 = self._cards(self.de1, self.S.NEW, 60)
        self._cards(self.de2, self.S.NEW, 60)
        self.assertEqual(self._queue(self.de1), (20, 0))
        self._answer(new1[:15], self.S.NEW)
        self.assertEqual(self._queue(self.de2), (5, 0))

    def test_decks_without_a_language_share_one_budget(self):
        a, b = (Deck.objects.create(user=self.user, name=n, config=self.cfg) for n in "AB")
        new = self._cards(a, self.S.NEW, 30)
        self._cards(b, self.S.NEW, 30)
        self._limit("none", new_per_day=8)
        self._answer(new[:3], self.S.NEW)
        self.assertEqual(self._queue(b), (5, 0))

    def test_answers_to_cards_deleted_since_count_nowhere(self):
        deck = Deck.objects.create(user=self.user, name="A", config=self.cfg)
        new = self._cards(deck, self.S.NEW, 30)
        self._answer(new[:3], self.S.NEW)
        ReviewLog.objects.filter(user=self.user).update(card=None)
        self.assertEqual(self._queue(deck), (20, 0))

    def test_language_minimum_guarantees_new_cards(self):
        self._cards(self.de1, self.S.REVIEW, 60)
        self._cards(self.de1, self.S.NEW, 30)
        self._limit(reviews_per_day=50, new_min_per_day=8, new_per_day=15)
        self.assertEqual(self._queue(self.de1), (8, 42))

    def test_deck_in_another_language_is_unaffected(self):
        self._cards(self.en, self.S.REVIEW, 60)
        self._cards(self.en, self.S.NEW, 30)
        self._limit("de", reviews_per_day=25, new_per_day=0)
        self.assertEqual(self._queue(self.en), (20, 60))

    def test_card_language_overrides_the_deck_language(self):
        # English cards sitting in a German deck follow the English limit.
        self._cards(self.de1, self.S.REVIEW, 30)
        self._cards(self.de1, self.S.REVIEW, 30, language="en")
        self._limit("en", reviews_per_day=25, new_per_day=0)
        self.assertEqual(self._queue(self.de1), (0, 55))

    def test_mixed_parent_draws_each_language_within_its_budget(self):
        from .queue import study_queue

        root = Deck.objects.create(user=self.user, name="All", config=self.cfg)
        self.de1.parent = root
        self.de1.save()
        self.en.parent = root
        self.en.save()
        self._cards(self.de1, self.S.NEW, 30)
        self._cards(self.en, self.S.NEW, 30)
        self._limit("de", reviews_per_day=100, new_min_per_day=5, new_per_day=5)
        root.refresh_from_db()
        q = study_queue(root, self.now, limit=0)
        langs = [c.language or c.deck.language for c in q]
        self.assertEqual(langs.count("de"), 5)
        self.assertEqual(langs.count("en"), 20)  # each language its own budget

    def test_deck_list_counts_match_the_queue(self):
        from .queue import bulk_deck_counts, deck_counts

        root = Deck.objects.create(user=self.user, name="All", config=self.cfg)
        for d in (self.de1, self.en):
            d.parent = root
            d.save()
        self._cards(self.de1, self.S.REVIEW, 40)
        self._cards(self.de1, self.S.NEW, 30)
        self._cards(self.en, self.S.REVIEW, 10)
        self._cards(self.en, self.S.NEW, 30)
        self._cards(self.de2, self.S.NEW, 3)
        self._limit("de", reviews_per_day=25, new_min_per_day=4, new_per_day=10)
        decks = list(Deck.objects.filter(user=self.user).select_related("config"))
        bulk = bulk_deck_counts(decks, self.now)
        for d in decks:
            counts = deck_counts(d, self.now)
            self.assertEqual((counts["new"], counts["due"]), self._queue(d), d.name)
            self.assertEqual((bulk[d.id]["new"], bulk[d.id]["due"]), self._queue(d), d.name)


class CustomReviewTests(APITestCase):
    """Custom review: a filtered extra pass over a deck that never touches the
    cards' schedules or the normal routine's logs."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)
        self.config = DeckConfig.objects.create(user=self.user)
        self.deck = Deck.objects.create(user=self.user, name="German", config=self.config)
        self.sub = Deck.objects.create(
            user=self.user, name="Kapitel 1", parent=self.deck, config=self.config
        )
        self.now = timezone.now()
        self.url = reverse("deck-custom-review", args=[self.deck.id])

    def _card(self, deck=None, **kw):
        return Card.objects.create(deck=deck or self.deck, front=kw.pop("front", "x"), **kw)

    def _ids(self, **params):
        res = self.client.get(self.url, params)
        self.assertEqual(res.status_code, 200)
        return {c["id"] for c in res.data["cards"]}

    def test_default_is_every_unsuspended_card_in_the_subtree(self):
        a = self._card(state="new")
        b = self._card(deck=self.sub, state="review", due=self.now)
        c = self._card(state="learning")
        self._card(state="suspended")
        other = Deck.objects.create(user=self.user, name="Other", config=self.config)
        self._card(deck=other)
        self.assertEqual(self._ids(), {a.id, b.id, c.id})

    def test_type_filter_with_nouns(self):
        noun = self._card(card_type="vocab", article="der", front="Tisch")
        word = self._card(card_type="vocab", front="schnell")
        verb = self._card(card_type="verb", front="gehen")
        self._card(card_type="sentence", front="Ich gehe.")
        self.assertEqual(self._ids(types="noun"), {noun.id})
        self.assertEqual(self._ids(types="noun,verb"), {noun.id, verb.id})
        self.assertEqual(self._ids(types="vocab"), {noun.id, word.id})
        # Unknown types are ignored rather than matching nothing.
        self.assertEqual(self._ids(types="bogus,verb"), {verb.id})

    def test_due_after_keeps_cards_far_from_their_next_review(self):
        far = self._card(state="review", due=self.now + timedelta(days=45))
        self._card(state="review", due=self.now + timedelta(days=3))
        self._card(state="new")
        self.assertEqual(self._ids(due_after=30), {far.id})

    def test_state_lapsed_and_direction_filters(self):
        fwd = self._card(state="review", due=self.now, lapses=2)
        rev = self._card(state="review", due=self.now, direction="reverse", reverse_of=fwd)
        new = self._card(state="new")
        sus = self._card(state="suspended")
        self.assertEqual(self._ids(states="new"), {new.id})
        self.assertEqual(self._ids(states="suspended"), {sus.id})
        self.assertEqual(self._ids(lapsed=1), {fwd.id})
        self.assertEqual(self._ids(direction="reverse"), {rev.id})

    def test_count_only_and_limit(self):
        for i in range(5):
            self._card(front=f"w{i}")
        res = self.client.get(self.url, {"count": 1})
        self.assertEqual(res.data, {"total": 5})
        res = self.client.get(self.url, {"limit": 2, "order": "deck"})
        self.assertEqual(res.data["total"], 5)
        self.assertEqual(len(res.data["cards"]), 2)

    def test_answer_logs_without_touching_schedule_or_review_log(self):
        due = self.now + timedelta(days=60)
        card = self._card(state="review", due=due, interval_days=60, ease=2300, reps=7)
        res = self.client.post(
            reverse("card-custom-answer", args=[card.id]), {"rating": 1, "time_ms": 1500}
        )
        self.assertEqual(res.status_code, 201)
        card.refresh_from_db()
        self.assertEqual(
            (card.state, card.due, card.interval_days, card.ease, card.reps, card.lapses),
            ("review", due, 60, 2300, 7, 0),
        )
        self.assertFalse(ReviewLog.objects.exists())
        self.assertEqual(CustomReviewLog.objects.get().rating, 1)
        # The routine's streak and today's count don't see it…
        self.assertEqual(streak_summary(self.user), {"today": 0, "streak": 0})
        act = self.client.get(reverse("stats-activity")).data
        self.assertEqual(act["today"]["count"], 0)
        # …but the activity panel reports it as custom practice.
        self.assertEqual(act["custom"]["today"], 1)
        self.assertEqual(act["custom"]["total"], 1)

    def test_custom_undo_drops_only_the_latest_custom_answer(self):
        card = self._card()
        answer = reverse("card-custom-answer", args=[card.id])
        self.client.post(answer, {"rating": 3})
        self.client.post(answer, {"rating": 1})
        res = self.client.post(reverse("card-custom-undo"))
        self.assertEqual(res.data, {"card": card.id})
        self.assertEqual(list(CustomReviewLog.objects.values_list("rating", flat=True)), [3])

    def test_other_users_decks_and_cards_are_off_limits(self):
        stranger = User.objects.create_user(email="other@example.com")
        cfg = DeckConfig.objects.create(user=stranger)
        deck = Deck.objects.create(user=stranger, name="Theirs", config=cfg)
        card = Card.objects.create(deck=deck, front="geheim")
        self.assertEqual(
            self.client.get(reverse("deck-custom-review", args=[deck.id])).status_code, 404
        )
        res = self.client.post(reverse("card-custom-answer", args=[card.id]), {"rating": 3})
        self.assertEqual(res.status_code, 404)


class CustomReviewSessionTests(APITestCase):
    """Saved custom review rounds: started once, resumed any time, kept as
    history when finished — and still never touching a card's schedule."""

    def setUp(self):
        self.user = User.objects.create_user(email="learner@example.com")
        self.client.force_authenticate(self.user)
        self.config = DeckConfig.objects.create(user=self.user)
        self.deck = Deck.objects.create(user=self.user, name="German", config=self.config)
        self.now = timezone.now()
        self.cards = [
            Card.objects.create(deck=self.deck, front=f, card_type="vocab", article="der", position=i)
            for i, f in enumerate(["Tisch", "Stuhl", "Hund"])
        ]
        Card.objects.create(deck=self.deck, front="gehen", card_type="verb", position=9)

    def _start(self, **body):
        res = self.client.post(
            reverse("deck-custom-review", args=[self.deck.id]),
            {"types": ["noun"], "order": "deck", **body},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        return res.data

    def _answer(self, sid, card_id, rating):
        return self.client.post(
            reverse("custom-review-answer", args=[sid]), {"card": card_id, "rating": rating}
        )

    def test_start_deals_the_matching_cards_and_saves_the_round(self):
        data = self._start()
        ids = [c.id for c in self.cards]
        self.assertEqual(data["queue"], ids)
        self.assertEqual([c["id"] for c in data["cards"]], ids)
        self.assertEqual((data["total"], data["remaining"]), (3, 3))
        self.assertEqual(data["filters"]["types"], ["noun"])
        self.assertIsNone(data["finished_at"])

    def test_start_with_no_matches_is_refused(self):
        res = self.client.post(
            reverse("deck-custom-review", args=[self.deck.id]), {"types": ["grammar"]}, format="json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertFalse(CustomReviewSession.objects.exists())

    def test_resume_picks_up_where_it_was_left(self):
        sid = self._start()["id"]
        a, b, c = (x.id for x in self.cards)
        self._answer(sid, a, 3)
        self._answer(sid, b, 1)  # Again: back of the queue
        # "Closing the app": a fresh GET is all the client has.
        data = self.client.get(reverse("custom-review-detail", args=[sid])).data
        self.assertEqual(data["queue"], [c, b])
        self.assertEqual((data["remaining"], data["answered"], data["knew"], data["missed"]), (2, 2, 1, 1))
        active = self.client.get(reverse("custom-review-list"), {"status": "active"}).data
        self.assertEqual([s["id"] for s in active], [sid])

    def test_finishing_moves_it_to_history_and_schedule_is_untouched(self):
        sid = self._start()["id"]
        a, b, c = (x.id for x in self.cards)
        for card_id, rating in [(a, 1), (b, 3), (c, 4), (a, 3)]:
            self.assertEqual(self._answer(sid, card_id, rating).status_code, 200)
        session = CustomReviewSession.objects.get()
        self.assertIsNotNone(session.finished_at)
        self.assertEqual(session.answers, 4)
        self.assertEqual(CustomReviewLog.objects.filter(session=session).count(), 4)
        self.assertFalse(ReviewLog.objects.exists())
        for card in self.cards:
            card.refresh_from_db()
            self.assertEqual((card.state, card.reps), ("new", 0))
        self.assertEqual(self.client.get(reverse("custom-review-list"), {"status": "active"}).data, [])
        done = self.client.get(reverse("custom-review-list"), {"status": "finished"}).data
        self.assertEqual([(s["id"], s["knew"], s["missed"]) for s in done], [(sid, 2, 1)])

    def test_answering_a_card_not_waiting_is_a_conflict(self):
        sid = self._start()["id"]
        self._answer(sid, self.cards[0].id, 3)
        self.assertEqual(self._answer(sid, self.cards[0].id, 3).status_code, 409)

    def test_undo_restores_the_queue_and_reopens_a_finished_round(self):
        sid = self._start()["id"]
        a, b, c = (x.id for x in self.cards)
        self._answer(sid, a, 1)
        res = self.client.post(reverse("custom-review-undo", args=[sid]))
        self.assertEqual(res.data["card"], a)
        session = CustomReviewSession.objects.get()
        self.assertEqual(session.queue, [a, b, c])
        self.assertEqual((session.first_ratings, session.answers), ({}, 0))
        for card_id in (a, b, c):
            self._answer(sid, card_id, 3)
        self.client.post(reverse("custom-review-undo", args=[sid]))
        session.refresh_from_db()
        self.assertIsNone(session.finished_at)
        self.assertEqual(session.queue, [c])

    def test_retry_starts_a_round_of_the_missed_cards(self):
        sid = self._start()["id"]
        a, b, c = (x.id for x in self.cards)
        for card_id, rating in [(a, 1), (b, 3), (c, 1), (a, 3), (c, 3)]:
            self._answer(sid, card_id, rating)
        res = self.client.post(reverse("custom-review-retry", args=[sid]))
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["queue"], [a, c])
        self.assertEqual(res.data["retry_of"], sid)

    def test_deleted_cards_drop_out_of_a_resumed_round(self):
        sid = self._start()["id"]
        self.cards[1].delete()
        data = self.client.get(reverse("custom-review-detail", args=[sid])).data
        self.assertEqual(data["queue"], [self.cards[0].id, self.cards[2].id])

    def test_discard_keeps_the_activity_and_others_cannot_touch_it(self):
        sid = self._start()["id"]
        self._answer(sid, self.cards[0].id, 3)
        stranger = User.objects.create_user(email="other@example.com")
        self.client.force_authenticate(stranger)
        self.assertEqual(self.client.get(reverse("custom-review-detail", args=[sid])).status_code, 404)
        self.assertEqual(self._answer(sid, self.cards[1].id, 3).status_code, 404)
        self.client.force_authenticate(self.user)
        res = self.client.delete(reverse("custom-review-detail", args=[sid]))
        self.assertEqual(res.status_code, 204)
        self.assertFalse(CustomReviewSession.objects.exists())
        self.assertEqual(CustomReviewLog.objects.count(), 1)
