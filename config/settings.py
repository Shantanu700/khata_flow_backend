import os
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# .env wins over the process environment: the dev server re-imports settings when .env changes
# (see base/apps.py) and must not keep the values it inherited from the previous process.
load_dotenv(BASE_DIR / ".env", override=True)


def env_bool(name: str, default: str = "") -> bool:
    return os.environ.get(name, default).lower() in ("1", "true", "yes")


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = env_bool("DEBUG")

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY is not set. Copy .env.example to .env.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1" if DEBUG else "")


def env_origins(name: str, default: str = "") -> list[str]:
    "An origin has no path: a pasted URL's trailing / would stop corsheaders' start-up check (E014) and the API."
    return [origin.rstrip("/") for origin in env_list(name, default)]


CORS_ALLOWED_ORIGINS = env_origins("CORS_ALLOWED_ORIGINS", "http://localhost:3000")

CSRF_TRUSTED_ORIGINS = env_origins("CSRF_TRUSTED_ORIGINS", "https://localhost:8000,https://127.0.0.1:8000" if DEBUG else "")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "drf_spectacular",
]

LOCAL_APPS = [
    "base",
    "modules.shops",
    "modules.ledger",
    "modules.voice",
    "modules.i18n",
    "modules.notifications",
]

# runsslserver: the dev server over HTTPS (docker/nonprod).
DEV_APPS = ["sslserver"] if DEBUG else []

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + DEV_APPS + LOCAL_APPS

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

_db = urlparse(os.environ.get("DATABASE_URL", "postgres://khaataflow:khaataflow@db:5432/khaataflow"))

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _db.path.lstrip("/"),
        # Percent-encoded in the URL when they contain characters such as @ : / #
        "USER": unquote(_db.username or ""),
        "PASSWORD": unquote(_db.password or ""),
        "HOST": _db.hostname,
        "PORT": _db.port or 5432,
        # e.g. ?sslmode=require for Supabase
        "OPTIONS": dict(parse_qsl(_db.query)),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "base.openapi.BaseSchema",
    "EXCEPTION_HANDLER": "base.exceptions.exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["base.permissions.APIAuthenticationPermission"],
    "DEFAULT_PAGINATION_CLASS": "base.pagination.DefaultPagination",
    "COERCE_DECIMAL_TO_STRING": False,
    "DEFAULT_THROTTLE_RATES": {"login": "10/min"},
}

SPECTACULAR_SETTINGS = {
    "TITLE": "KhataFlow API",
    "DESCRIPTION": "Voice-first shop book for kirana merchants.",
    "VERSION": "0.1.0",
    "OPERATION_ID_METHOD_POSITION": "PRE",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # redoc@latest is 3.x, whose standalone bundle uses `import.meta` and throws a SyntaxError
    # when loaded by drf-spectacular's classic <script> tag.
    "REDOC_DIST": "https://cdn.jsdelivr.net/npm/redoc@2.5.4",
    "ENUM_NAME_OVERRIDES": {
        "EntryKindEnum": "modules.ledger.choices.EntryKind",
        "CommandStatusEnum": "modules.voice.choices.CommandStatus",
        "RecordStatusEnum": "base.enums.STATUS_CHOICES",
    },
    "SWAGGER_UI_SETTINGS": {
        "defaultModelsExpandDepth": -1,
        "displayRequestDuration": True,
        "filter": True,
        "requestSnippetsEnabled": True,
        "tagsSorter": "alpha",
    },
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Photos and voice audio go to a private Cloudflare R2 bucket when R2_BUCKET is set, else to MEDIA_ROOT.
# The API serves every file itself (owner-only), so the bucket is never public and URLs are never signed out.
R2_BUCKET = os.environ.get("R2_BUCKET", "")
if R2_BUCKET:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": R2_BUCKET,
                # https://<account id>.r2.cloudflarestorage.com (the EU jurisdiction has its own)
                "endpoint_url": os.environ["R2_ENDPOINT_URL"],
                "access_key": os.environ["R2_ACCESS_KEY_ID"],
                "secret_key": os.environ["R2_SECRET_ACCESS_KEY"],
                "region_name": "auto",
                "signature_version": "s3v4",
                # R2 has no object ACLs.
                "default_acl": None,
                "file_overwrite": False,
            },
        },
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

DEFAULT_LANGUAGE = os.environ.get("DEFAULT_LANGUAGE", "en-IN")

STT_PROVIDER = os.environ.get("STT_PROVIDER", "gnani")
TTS_PROVIDER = os.environ.get("TTS_PROVIDER", "gnani")

GNANI_API_KEY = os.environ.get("GNANI_API_KEY", "")
GNANI_BASE_URL = os.environ.get("GNANI_BASE_URL", "https://api.vachana.ai").rstrip("/")
GNANI_STT_MODEL = os.environ.get("GNANI_STT_MODEL", "prisma-v3.0")
GNANI_STREAM_URL = os.environ.get("GNANI_STREAM_URL", "wss://api.vachana.ai/stt/v3/stream")
# Where browsers reach the live-transcript WebSocket (the `stream` service, an ASGI server beside the API).
VOICE_STREAM_URL = os.environ.get("VOICE_STREAM_URL", "wss://localhost:8001/api/v1/voice/stream/")
# transcribe: digits and ₹ for numbers, English words in Latin, Hindi in Devanagari.
GNANI_STT_FORMAT = os.environ.get("GNANI_STT_FORMAT", "transcribe")
GNANI_TTS_MODEL = os.environ.get("GNANI_TTS_MODEL", "timbre-v3.0")
# Each Timbre model has its own voices: Poorvi is v2.5 only, Shivani v3.0 only.
GNANI_TTS_VOICE = os.environ.get("GNANI_TTS_VOICE", "Shivani")
# hi-IN, not hi-en: our replies are Latin-script Hinglish, and only an explicit Hindi language makes
# Timbre read their numbers in Hindi ("ek hazaar do sau pachaas") instead of English.
GNANI_TTS_LANGUAGE = os.environ.get("GNANI_TTS_LANGUAGE", "hi-IN")

LLM_PROVIDER = os.environ.get("LLM_PROVIDER") or "groq"
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL") or "openai/gpt-oss-120b"
# Used when LLM_MODEL has hit its daily token limit; empty turns that off.
LLM_FALLBACK_MODEL = os.environ.get("LLM_FALLBACK_MODEL", "openai/gpt-oss-20b")
# medium, not low: at low, gpt-oss-120b on Groq garbled some names ("Rathore ji" -> "Rathoth ji").
LLM_REASONING_EFFORT = os.environ.get("LLM_REASONING_EFFORT") or "medium"
# Any OpenAI-compatible chat completions base URL.
LLM_BASE_URL = (os.environ.get("LLM_BASE_URL") or "https://api.groq.com/openai/v1").rstrip("/")

MAX_AUDIO_SECONDS = float(os.environ.get("MAX_AUDIO_SECONDS", "20"))
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PHOTO_BYTES = 1024 * 1024
LEDGER_AMOUNT_CAP = int(os.environ.get("LEDGER_AMOUNT_CAP", "50000"))
CLARIFICATION_TTL_SECONDS = 600
RESOLVER_AUTO_SCORE = float(os.environ.get("RESOLVER_AUTO_SCORE", "88"))
RESOLVER_MIN_SCORE = float(os.environ.get("RESOLVER_MIN_SCORE", "70"))

# The Firebase service account's JSON key, whole; empty turns pushes off (the inbox still fills).
FCM_SERVICE_ACCOUNT = os.environ.get("FCM_SERVICE_ACCOUNT", "")
# Shared with the cron Worker that calls /api/v1/notifications/run/; empty refuses every call.
CRON_SECRET = os.environ.get("CRON_SECRET", "")
# Where a clicked web push opens.
WEB_APP_URL = os.environ.get("WEB_APP_URL", "https://app.khataflow.workers.dev").rstrip("/")
RESOLVER_MARGIN = float(os.environ.get("RESOLVER_MARGIN", "8"))
