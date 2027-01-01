from datetime import timedelta
from pathlib import Path
import os

from celery.schedules import crontab
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-insecure-secret-change-me")
DEBUG = os.getenv("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "*").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "apps.accounts",
    "apps.decks",
    "apps.cards",
    "apps.imports",
    "apps.books",
    "apps.subscriptions",
    "apps.support",
    "apps.placement",
    "apps.notifications",
    "apps.buddy",
    "apps.classroom",
    "apps.reels",
    "apps.podcasts",
]

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "core.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "core.wsgi.application"

db_url = os.getenv("DATABASE_URL")
if db_url:
    from urllib.parse import urlparse

    url = urlparse(db_url)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": url.path[1:],
            "USER": url.username,
            "PASSWORD": url.password,
            "HOST": url.hostname,
            "PORT": url.port or 5432,
        }
    }
    # Optional: pin tables to a specific schema. Used in prod to share a
    # single Render Postgres instance across multiple projects without
    # table-name collisions (each project gets its own schema). NOTE: no
    # `public` fallback — when another project lives in `public` on the
    # same DB, including it in search_path would let our migrate see (and
    # worse, write into) their django_migrations table on the first run.
    db_schema = os.getenv("DATABASE_SCHEMA", "").strip()
    if db_schema:
        DATABASES["default"]["OPTIONS"] = {
            "options": f"-c search_path={db_schema}",
        }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", "nemo_anki"),
            "USER": os.getenv("POSTGRES_USER", "nemo"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", "nemo"),
            "HOST": os.getenv("POSTGRES_HOST", "db"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Media on Cloudflare R2 (S3-compatible). When the env vars are present
# Django uploads go to R2; when absent we fall through to local filesystem
# (good for dev, ephemeral on Render's free disk).
R2_ACCESS_KEY = os.getenv("R2_ACCESS_KEY", "")
R2_SECRET_KEY = os.getenv("R2_SECRET_KEY", "")
R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID", "")
R2_BUCKET = os.getenv("R2_BUCKET", "")
R2_PUBLIC_DOMAIN = os.getenv("R2_PUBLIC_DOMAIN", "")
R2_LOCATION_PREFIX = os.getenv("R2_LOCATION_PREFIX", "").strip("/")
# Optional separate, non-public bucket for private podcast media (apps.podcasts.storage).
PODCASTS_R2_BUCKET = os.getenv("PODCASTS_R2_BUCKET", "")

if R2_ACCESS_KEY and R2_SECRET_KEY and R2_ACCOUNT_ID and R2_BUCKET:
    _r2_options = {
        "bucket_name": R2_BUCKET,
        "access_key": R2_ACCESS_KEY,
        "secret_key": R2_SECRET_KEY,
        "endpoint_url": f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        "custom_domain": R2_PUBLIC_DOMAIN or None,
        "region_name": "auto",
    }
    if R2_LOCATION_PREFIX:
        _r2_options["location"] = R2_LOCATION_PREFIX
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": _r2_options,
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Allow the app to embed its own media (e.g. per-lesson PDFs) in an iframe.
X_FRAME_OPTIONS = "SAMEORIGIN"

CORS_ALLOWED_ORIGINS = os.getenv(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5176,http://127.0.0.1:5176",
).split(",")

# Required for Django admin POSTs over HTTPS when hosted on a custom domain.
_csrf_trusted = os.getenv("CSRF_TRUSTED_ORIGINS", "").strip()
if _csrf_trusted:
    CSRF_TRUSTED_ORIGINS = [o.strip() for o in _csrf_trusted.split(",") if o.strip()]

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}

SIMPLE_JWT = {
    # Long-lived sessions: the frontend keeps tokens in localStorage and
    # silently refreshes, so users stay signed in until they log out. OTP is
    # only needed again once the refresh token finally expires (~1 year).
    "ACCESS_TOKEN_LIFETIME": timedelta(days=1),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=365),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# Gemini — powers the Import flow (paste book text -> draft cards).
# When unset, the import endpoint falls back to a deterministic line parser.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

# Wiser CDP server-side events (core.cdp) — the browser pixel has its own
# VITE_-prefixed pair on Vercel. Unset (dev/CI/tests) means: emit nothing.
CDP_INGEST_URL = os.getenv("CDP_INGEST_URL", "")
CDP_WRITE_KEY = os.getenv("CDP_WRITE_KEY", "")

# Who may open the user activity dashboard (accounts.user_activity), as
# comma-separated emails. Being staff or a superuser is not enough. Unset means
# nobody. Set it in the Render dashboard, not here: this repository is public.
USER_ACTIVITY_EMAILS = [
    e.strip().lower() for e in os.getenv("USER_ACTIVITY_EMAILS", "").split(",") if e.strip()
]

# Watching a reel spends daily AI quota (first view of each reel only; replays
# are free). At 5, a Basic day (80) buys 16 reels. Env-tunable so pricing can
# move without a deploy.
REELS_VIEW_QUOTA_UNITS = int(os.getenv("REELS_VIEW_QUOTA_UNITS", "5"))
# "Make cards from this reel" (Gemini on the caption). Off by default: hidden
# for everyone and the endpoint refuses. Set REELS_MAKE_CARDS_ENABLED=1 to
# bring it back.
REELS_MAKE_CARDS_ENABLED = os.getenv("REELS_MAKE_CARDS_ENABLED", "0") == "1"
GEMINI_VERIFY_SSL = os.getenv("GEMINI_VERIFY_SSL", "1") != "0"

# Auto image lookup (Gemini picks a search phrase, Openverse supplies the
# picture). Off by default: the pictures it finds are usually a poor match for
# the word. Manual uploads and images from Anki/deck-share imports are
# unaffected. Set CARD_IMAGE_SEARCH_ENABLED=1 to turn it back on.
CARD_IMAGE_SEARCH_ENABLED = os.getenv("CARD_IMAGE_SEARCH_ENABLED", "0") == "1"

# Resend — transactional email for sign-in OTP codes. When RESEND_API_KEY is
# set the code is emailed (and never returned in the API response); otherwise
# (local dev) the code is surfaced as `dev_code` so sign-in still works offline.
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
OTP_FROM_EMAIL = os.getenv("OTP_FROM_EMAIL", "Nemo Anki <noreply@nemoapps.xyz>")

# Celery — runs the every-minute study-reminder scan (apps.notifications.tasks).
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CELERY_TIMEZONE = "UTC"
# "True" makes .delay() run the task inline, no broker/worker needed — how the
# single-server deployment (web service + in-process reminder ticker, see
# apps.notifications.ticker) sends reminders without Redis/Celery services.
CELERY_TASK_ALWAYS_EAGER = os.getenv("CELERY_TASK_ALWAYS_EAGER", "") == "True"
CELERY_BEAT_SCHEDULE = {
    "check-study-reminders": {
        "task": "apps.notifications.tasks.check_study_reminders",
        "schedule": crontab(minute="*"),
    },
    # Reels (apps.reels). All three are no-ops until their env switches are set,
    # so adding them to the schedule can't start spending money on its own.
    "poll-reel-sources": {
        "task": "apps.reels.tasks.poll_reel_sources",
        "schedule": crontab(minute=7),  # hourly, off the reminder minute
    },
    "purge-expired-reel-media": {
        "task": "apps.reels.tasks.purge_expired_reel_media",
        "schedule": crontab(hour=3, minute=20),
    },
    "snapshot-reels-storage": {
        "task": "apps.reels.tasks.snapshot_reels_storage",
        "schedule": crontab(hour=3, minute=40),  # after the purge
    },
}

# Reels — Instagram reels scraped through Apify, plus our own uploads.
# See docs/plans/reels.md. Cost is entirely determined by the knobs below plus
# each source's results_limit, and is capped three ways: maxTotalChargeUsd per
# run, the monthly budget guard, and this kill switch.
APIFY_TOKEN = os.getenv("APIFY_TOKEN", "")
APIFY_REEL_ACTOR = os.getenv("APIFY_REEL_ACTOR", "apify/instagram-reel-scraper")
# Apify bills per reel *returned* — free plan $2.60/1k, Starter $2.30/1k.
REELS_RATE_PER_1000 = float(os.getenv("REELS_RATE_PER_1000", "2.60"))
# Unset means the hourly poll does nothing: the only way to spend is the admin's
# "Fetch now" button. Arm this only after measuring real cost (plan, phase 3).
REELS_SCRAPING_ENABLED = os.getenv("REELS_SCRAPING_ENABLED", "") == "True"
REELS_MONTHLY_BUDGET_USD = os.getenv("REELS_MONTHLY_BUDGET_USD", "5.00")
# Media TTL, counted from when a reel was fetched. Purges the stored video,
# never the row — deleting rows would let the next poll re-scrape and re-bill
# the same reels. Two weeks keeps R2 small; set 0 to keep media forever.
REELS_RETENTION_DAYS = int(os.getenv("REELS_RETENTION_DAYS", "14") or 0)
REELS_BUDGET_ALERT_PCT = [
    int(p) for p in os.getenv("REELS_BUDGET_ALERT_PCT", "50,80,100").split(",") if p.strip()
]

# Web Push (VAPID) — one shared keypair for both study-reminder push
# (apps.notifications.tasks.send_reminder_push) and staff push alerts on new
# support messages (apps.support.notifications.notify_staff_of_message).
# Generate a keypair locally (e.g. `npx web-push generate-vapid-keys`) and put
# it only in .env; VAPID_PUBLIC_KEY also needs to be exposed to the frontend
# build as VITE_VAPID_PUBLIC_KEY since the browser needs it for
# pushManager.subscribe(). Unset means push sends are silently skipped rather
# than erroring.
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
VAPID_SUBJECT_EMAIL = os.getenv("VAPID_SUBJECT_EMAIL", "support@nemoapps.xyz")

# Telegram — one shared bot handles both the interactive per-user bot
# (TelegramLink, /lang, /sentence, reminders — see apps.notifications) and
# one-way staff/group alerts (new signups, new support messages — see
# core.telegram.send_telegram_message, apps.support.notifications). Unset
# TELEGRAM_BOT_TOKEN disables both: TelegramConnectView returns 503 and
# poll_telegram_updates idles; the staff alert senders no-op. Create a bot via
# @BotFather to get a token + its @username.
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_BOT_USERNAME = os.getenv("TELEGRAM_BOT_USERNAME", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
# Webhook mode (production): Telegram POSTs updates to
# /api/notifications/telegram/webhook and echoes this secret in the
# X-Telegram-Bot-Api-Secret-Token header (registered via setWebhook). Unset →
# the endpoint rejects everything; local dev keeps using poll_telegram_updates
# (run `deleteWebhook` first — Telegram allows only one delivery mode at a time).
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
