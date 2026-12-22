import os
import re
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Database URL support for Render / Railway
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip().strip('"').strip("'")

# Environment & Debug Configuration
raw_env = os.environ.get("FRAUDLENS_ENV")
if raw_env:
    FRAUDLENS_ENV = raw_env.lower()
elif DATABASE_URL or os.environ.get("DB_ENGINE", "").lower() == "postgres":
    FRAUDLENS_ENV = "production"
else:
    FRAUDLENS_ENV = "development" if os.environ.get("DJANGO_DEBUG", "").lower() in ("1", "true", "yes") else "production"
if FRAUDLENS_ENV not in {"development", "staging", "production", "test"}:
    raise ImproperlyConfigured("Unknown FRAUDLENS_ENV.")
IS_PRODUCTION = (FRAUDLENS_ENV == "production")
raw_debug = os.environ.get("DJANGO_DEBUG", "1" if FRAUDLENS_ENV == "development" else "0")
DEBUG = raw_debug.lower() in ("1", "true", "yes")

# Secret Key Validation
DEFAULT_INSECURE_SECRET = "dev-only-insecure-key-change-me"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", DEFAULT_INSECURE_SECRET if (FRAUDLENS_ENV != "production") else "")

# Allowed Hosts Validation
raw_allowed_hosts = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1" if (FRAUDLENS_ENV != "production") else "")
ALLOWED_HOSTS = []
for h in raw_allowed_hosts.split(","):
    h = h.strip()
    if h:
        if h.startswith("*."):
            h = h[1:]  # Django wildcard convention for subdomains is '.example.com'
        ALLOWED_HOSTS.append(h)

# CSRF Trusted Origins
raw_csrf_origins = os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "")
if raw_csrf_origins:
    CSRF_TRUSTED_ORIGINS = [o.strip() for o in raw_csrf_origins.split(",") if o.strip()]

# CORS Configuration
raw_cors_origins = os.environ.get("CORS_ALLOWED_ORIGINS", "")
CORS_ALLOWED_ORIGINS = [o.strip() for o in raw_cors_origins.split(",") if o.strip()]
raw_cors_allow_all = os.environ.get("CORS_ALLOW_ALL_ORIGINS", "0")
CORS_ALLOW_ALL_ORIGINS = raw_cors_allow_all.lower() in ("1", "true", "yes")


def validate_security_settings(
    secret_key,
    debug,
    allowed_hosts,
    is_production,
    cors_allow_all=False,
    db_engine=None,
):
    """Enforces fail-closed configuration invariants for production environments."""
    if is_production:
        if debug:
            raise ImproperlyConfigured("DEBUG cannot be True in production deployment.")
        if not secret_key or secret_key == DEFAULT_INSECURE_SECRET:
            raise ImproperlyConfigured(
                "Cannot use insecure default SECRET_KEY in production deployment. A strong secret is required."
            )
        if len(secret_key) < 32:
            raise ImproperlyConfigured(
                "DJANGO_SECRET_KEY must be at least 32 characters long for production deployment."
            )
        if not allowed_hosts:
            raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must be explicitly defined in production.")
        if "*" in allowed_hosts:
            raise ImproperlyConfigured("Wildcard '*' in ALLOWED_HOSTS is strictly prohibited in production.")
        if cors_allow_all:
            raise ImproperlyConfigured("CORS_ALLOW_ALL_ORIGINS cannot be True in production deployment.")
        if db_engine != "postgres" and not DATABASE_URL:
            raise ImproperlyConfigured(
                f"Production deployment strictly requires DB_ENGINE=postgres or DATABASE_URL set (got '{db_engine or 'none'}'). "
                "SQLite is strictly prohibited in production."
            )

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "transactions",
]

MIDDLEWARE = [
    "config.middleware.ApiRequestMiddleware",
    "config.middleware.SimpleCorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Security Headers and Cookie Policy
if IS_PRODUCTION:
    SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "1").lower() in ("1", "true", "yes")
    SESSION_COOKIE_SECURE = os.environ.get("DJANGO_SESSION_COOKIE_SECURE", "1").lower() in ("1", "true", "yes")
    CSRF_COOKIE_SECURE = os.environ.get("DJANGO_CSRF_COOKIE_SECURE", "1").lower() in ("1", "true", "yes")
    if not (SESSION_COOKIE_SECURE and CSRF_COOKIE_SECURE and SECURE_SSL_REDIRECT):
        raise ImproperlyConfigured("Production requires HTTPS redirects and secure cookies.")
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get("DJANGO_SECURE_HSTS_SUBDOMAINS", "1").lower() in ("1", "true", "yes")
    SECURE_HSTS_PRELOAD = os.environ.get("DJANGO_SECURE_HSTS_PRELOAD", "1").lower() in ("1", "true", "yes")
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
    # Railway & reverse-proxies terminate SSL at edge and send X-Forwarded-Proto: https
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
else:
    SECURE_SSL_REDIRECT = False
    SESSION_COOKIE_SECURE = False
    CSRF_COOKIE_SECURE = False
    SECURE_HSTS_SECONDS = 0
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_HSTS_PRELOAD = False
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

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

# Database Configuration
DB_ENGINE = os.environ.get("DB_ENGINE", "sqlite" if not IS_PRODUCTION else "").lower()

validate_security_settings(
    secret_key=SECRET_KEY,
    debug=DEBUG,
    allowed_hosts=ALLOWED_HOSTS,
    is_production=IS_PRODUCTION,
    cors_allow_all=CORS_ALLOW_ALL_ORIGINS,
    db_engine=DB_ENGINE,
)

if DATABASE_URL:
    import dj_database_url
    DATABASES = {
        "default": dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
elif DB_ENGINE == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME", "fraudlens"),
            "USER": os.environ.get("DB_USER", "postgres"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "PORT": os.environ.get("DB_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

if IS_PRODUCTION and DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production requires a PostgreSQL connection.")

if DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql":
    # Reuse connections per WSGI thread for both URL and explicit DB settings.
    age = int(os.getenv("DB_CONN_MAX_AGE", "600" if DATABASE_URL else "60"))
    if age < 0:
        raise ImproperlyConfigured("DB_CONN_MAX_AGE must be nonnegative.")
    DATABASES["default"].update(CONN_MAX_AGE=age, CONN_HEALTH_CHECKS=True)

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
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
PERSISTENT_DATA_DIR = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH", "").strip()
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(
    os.environ.get("DJANGO_MEDIA_ROOT")
    or (Path(PERSISTENT_DATA_DIR) / "media" if PERSISTENT_DATA_DIR else BASE_DIR / "media")
)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

IS_TESTING = "test" in sys.argv
if (IS_PRODUCTION or os.environ.get("USE_DB_CACHE", "").lower() in ("1", "true", "yes")) and not IS_TESTING:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "fraudlens_cache",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }

API_TOKEN_TTL_SECONDS = int(os.environ.get("API_TOKEN_TTL_SECONDS", "2592000"))
if not 1 <= API_TOKEN_TTL_SECONDS <= 315360000:
    raise ImproperlyConfigured("API_TOKEN_TTL_SECONDS must be between 1 and 315360000.")

SHARED_RATE_LIMITS = IS_PRODUCTION or (not IS_TESTING and DATABASES["default"]["ENGINE"].endswith("postgresql"))
TRUSTED_PROXY_COUNT = int(os.environ.get("DJANGO_TRUSTED_PROXY_COUNT", "0"))
if TRUSTED_PROXY_COUNT < 0:
    raise ImproperlyConfigured("DJANGO_TRUSTED_PROXY_COUNT must be nonnegative.")

REST_FRAMEWORK = {
    "NUM_PROXIES": TRUSTED_PROXY_COUNT,
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "transactions.authentication.ExpiringTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_THROTTLE_CLASSES": [
        "transactions.throttling.ApiThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "payment": os.environ.get("DJANGO_THROTTLE_PAYMENT", "60/minute"),
        "notification": os.environ.get("DJANGO_THROTTLE_NOTIFICATION", "120/minute"),
        "investigate": os.environ.get("DJANGO_THROTTLE_INVESTIGATE", "30/minute"),
        "anon": os.environ.get("DJANGO_THROTTLE_ANON", "60/minute"),
        "user": os.environ.get("DJANGO_THROTTLE_USER", "300/minute"),
        "auth_register": os.environ.get("DJANGO_THROTTLE_AUTH_REGISTER", "10/minute"),
        "auth_login": os.environ.get("DJANGO_THROTTLE_AUTH_LOGIN", "20/minute"),
        "richie_chat": os.environ.get("DJANGO_THROTTLE_RICHIE_CHAT", "30/minute"),
        "avatar_upload": os.environ.get("DJANGO_THROTTLE_AVATAR_UPLOAD", "20/minute"),
        "account_link": os.environ.get("DJANGO_THROTTLE_ACCOUNT_LINK", "20/minute"),
        "auth_password_change": os.environ.get("DJANGO_THROTTLE_AUTH_PASSWORD_CHANGE", "10/minute"),
        "account_delete": os.environ.get("DJANGO_THROTTLE_ACCOUNT_DELETE", "5/minute"),
    },
    "EXCEPTION_HANDLER": "transactions.exceptions.custom_exception_handler",
}

for scope, rate in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"].items():
    if not re.fullmatch(r"[1-9][0-9]*/(s|sec|second|m|min|minute|h|hour|d|day)s?", rate):
        raise ImproperlyConfigured(f"Invalid throttle rate for {scope}. Expected a rate like 60/minute.")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} [{name}:{lineno}] {message}",
            "style": "{",
        },
        "simple": {
            "format": "{levelname} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "loggers": {
        "fraudlens.requests": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "fraudlens.security": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}

ML_ARTIFACTS_DIR = BASE_DIR.parent / "ml" / "artifacts"
ML_PERSONAL_DIR = Path(
    os.environ.get("ML_PERSONAL_DIR")
    or (Path(PERSISTENT_DATA_DIR) / "personal_ml" if PERSISTENT_DATA_DIR else ML_ARTIFACTS_DIR / "personal")
)
ML_PROCESSED_DIR = BASE_DIR.parent / "ml" / "data" / "processed"
# Candidate C is opt-in. Rate snapshots are recorded at ingestion.
ML_NORMALIZE_CURRENCY = os.getenv("ML_NORMALIZE_CURRENCY", "0") == "1"
ML_LEGACY_UPLOAD_USD = os.getenv("ML_LEGACY_UPLOAD_USD", "1") == "1"
