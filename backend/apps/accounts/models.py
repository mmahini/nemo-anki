import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

from .languages import DEFAULT_UI_LANGUAGE

OTP_LENGTH = 5
OTP_TTL = timedelta(minutes=10)
OTP_MAX_ATTEMPTS = 5

# No 0/O/1/l/i — referral codes get read aloud and retyped from chat apps.
REFERRAL_CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
REFERRAL_CODE_LENGTH = 8


def generate_referral_code() -> str:
    return "".join(secrets.choice(REFERRAL_CODE_ALPHABET) for _ in range(REFERRAL_CODE_LENGTH))


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields["is_staff"] is not True:
            raise ValueError("Superuser must have is_staff=True")
        if extra_fields["is_superuser"] is not True:
            raise ValueError("Superuser must have is_superuser=True")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=80, blank=True, default="")
    # One of languages.UI_LANGUAGES. Checked by the serializers and the admin form,
    # not by `choices`, so that a new language needs no migration.
    ui_language = models.CharField(max_length=4, default=DEFAULT_UI_LANGUAGE)
    # What the user wants to learn, and what they already understand — distinct
    # from ui_language, which is only what the interface is written in. Someone
    # can read the app in Persian, be learning German, and understand both
    # Persian and English. Ordered lists; the first entry is the primary.
    # Empty means "not asked yet", which is what makes the reels feed prompt for
    # them. Codes come from accounts.languages. See docs/plans/reels.md.
    learning_languages = models.JSONField(default=list, blank=True)
    known_languages = models.JSONField(default=list, blank=True)
    # Learning languages whose default deck ("My German") has been dealt with,
    # so a deck the user deletes or renames isn't made again. Written only by
    # apps.decks.defaults.
    default_deck_languages = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    # Per-user feature flags — a list of capability strings (see
    # accounts.feature_flags). Editable in the Django admin; gate features with
    # `user.has_flag(...)` rather than reading this directly.
    feature_flags = models.JSONField(default=list, blank=True)
    # When the welcome flow was completed. Null means "still needs onboarding",
    # which is what routes a fresh account into it. A timestamp rather than a
    # boolean so we can tell *when* someone joined the flow as it changes.
    onboarded_at = models.DateTimeField(null=True, blank=True)
    # When the user chose their daily study limits, or was asked and kept what
    # they had. Null means "still to be asked", which the app does once. The
    # limits themselves are per language (apps.decks.models.LanguageLimit).
    daily_limits_asked_at = models.DateTimeField(null=True, blank=True)
    # Permission to send usage events to the analytics service (core.cdp and the
    # browser pixel). Null means "not asked yet" and counts as no: nothing is
    # sent until the user has said yes. See the /privacy page.
    analytics_consent = models.BooleanField(null=True, blank=True, default=None)
    # This user's own invite code — the `?ref=` value in the links they share.
    referral_code = models.CharField(
        max_length=12, unique=True, default=generate_referral_code
    )
    # Who invited this user. Set once at account creation (verify-otp) and never
    # rewritten, so referral rewards can't be re-triggered on later sign-ins.
    referred_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="referrals"
    )
    date_joined = models.DateTimeField(default=timezone.now)

    STUDY_REMINDER_CHANNEL_CHOICES = [("push", "Push"), ("telegram", "Telegram")]

    # Daily "time to study" reminder. Null time means the reminder is off.
    # The timezone is an IANA name captured from the browser (not a
    # user-facing picker) so the every-minute Celery beat task can tell what
    # the reminder time actually means in wall-clock terms for this user —
    # the server itself always runs in UTC.
    study_reminder_time = models.TimeField(null=True, blank=True)
    study_reminder_timezone = models.CharField(max_length=64, default="UTC")
    # Which channel delivers the reminder — mutually exclusive, not both at
    # once. "telegram" requires a linked apps.notifications.TelegramLink.
    study_reminder_channel = models.CharField(
        max_length=8, choices=STUDY_REMINDER_CHANNEL_CHOICES, default="push"
    )
    # Local (not UTC) date the last reminder push was sent, so the beat task
    # doesn't re-send within the same day.
    study_reminder_last_sent = models.DateField(null=True, blank=True)
    # Local date the last weekly progress digest was sent (same channel as
    # the reminder above), so the tick doesn't re-send within the same week.
    study_digest_last_sent = models.DateField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    def __str__(self) -> str:
        return self.email

    @property
    def effective_flags(self) -> list[str]:
        """Flags this user actually holds — stored flags plus every flag for a
        superuser (so an admin is never locked out of a gated feature)."""
        from .feature_flags import ALL_FLAGS, clean

        flags = set(clean(self.feature_flags))
        if self.is_superuser:
            flags |= ALL_FLAGS
        return sorted(flags)

    @property
    def can_view_user_activity(self) -> bool:
        """May open the user activity dashboard: only the accounts named in
        settings, whatever staff or superuser rights anyone else has."""
        return self.is_active and self.email.lower() in settings.USER_ACTIVITY_EMAILS

    def has_flag(self, flag: str) -> bool:
        return flag in self.effective_flags


def mark_daily_limits_asked(user: User) -> None:
    """The user has dealt with their daily limits, so don't ask any more."""
    if user.daily_limits_asked_at is None:
        user.daily_limits_asked_at = timezone.now()
        user.save(update_fields=["daily_limits_asked_at"])


def _generate_otp_code() -> str:
    return f"{secrets.randbelow(10**OTP_LENGTH):0{OTP_LENGTH}d}"


class EmailOTP(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField()
    code = models.CharField(max_length=OTP_LENGTH)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["email", "-created_at"])]

    @classmethod
    def issue(cls, email: str) -> "EmailOTP":
        return cls.objects.create(
            email=email.lower(),
            code=_generate_otp_code(),
            expires_at=timezone.now() + OTP_TTL,
        )

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    @property
    def is_used(self) -> bool:
        return self.used_at is not None

    @property
    def is_locked(self) -> bool:
        return self.attempt_count >= OTP_MAX_ATTEMPTS

    def mark_used(self) -> None:
        self.used_at = timezone.now()
        self.save(update_fields=["used_at"])

    def register_failed_attempt(self) -> None:
        self.attempt_count = models.F("attempt_count") + 1
        self.save(update_fields=["attempt_count"])
        self.refresh_from_db(fields=["attempt_count"])
