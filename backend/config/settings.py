"""Django settings for the Book & Library Finder demo."""
import mimetypes
import os
from pathlib import Path

# Windows can map .js to "text/plain" in its registry, which makes browsers refuse to run the app (blank page).
# Register the correct types explicitly so static files are served properly on every OS.
for _ext, _type in {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
                    ".wasm": "application/wasm", ".json": "application/json", ".svg": "image/svg+xml"}.items():
    mimetypes.add_type(_type, _ext, strict=True)

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

from django.core.exceptions import ImproperlyConfigured  # noqa: E402

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DJANGO_DEBUG=0.")
    SECRET_KEY = "dev-only-insecure-key"

ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if h not in ("localhost", "127.0.0.1")]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

# The React build (frontend/ -> backend/frontend_dist) provides index.html as a template.
FRONTEND_DIST = BASE_DIR / "frontend_dist"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [FRONTEND_DIST],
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

# Postgres in production (DATABASE_URL), SQLite locally.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Anyone can sign up as a Reader or Contributor. Reviewer accounts need this code (keep it private).
# Unset = reviewer sign-up disabled (reviewers can still be set in /admin).
REVIEWER_ACCESS_CODE = os.environ.get("REVIEWER_ACCESS_CODE", "local-reviewer-code" if DEBUG else "")

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [FRONTEND_DIST] if FRONTEND_DIST.exists() else []
# Vite puts a content hash in every file under /static/assets/, so browsers can cache them forever.
WHITENOISE_IMMUTABLE_FILE_TEST = r"^.+/assets/.+-[A-Za-z0-9_-]{8,}\.(js|css)$"
WHITENOISE_MIMETYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".wasm": "application/wasm"}
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

REST_FRAMEWORK = {
    # Demonstration sign-in (no passwords) sets a normal Django session; CSRF is enforced on writes.
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "EXCEPTION_HANDLER": "core.errors.exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "auth": os.environ.get("AUTH_RATE_LIMIT", "20/min"),
        "identify": os.environ.get("IDENTIFY_RATE_LIMIT", "30/min"),
    },
    # The browsable HTML API is a developer tool; production returns JSON only.
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + ([] if not DEBUG else ["rest_framework.renderers.BrowsableAPIRenderer"]),
}

SECURE_COOKIES = os.environ.get("DJANGO_SECURE_COOKIES", "0" if DEBUG else "1") == "1"
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
# Production security (behind Render's HTTPS proxy). Local HTTP testing with DEBUG=0 can set DJANGO_SECURE_COOKIES=0.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = SECURE_COOKIES
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30 if SECURE_COOKIES else 0
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_REDIRECT_EXEMPT = [r"^api/health$"]
# Subdomain/preload HSTS only make sense on a domain you own (not *.onrender.com).
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# External services
HTTP_TIMEOUT_SECONDS = float(os.environ.get("HTTP_TIMEOUT_SECONDS", "8"))
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "demo@example.com")
# Nominatim/Overpass ask for an identifying User-Agent with a real contact address.
USER_AGENT = f"ShelfFinder/1.0 (book and library finder; contact: {CONTACT_EMAIL})"
OPEN_LIBRARY_SEARCH_URL = os.environ.get("OPEN_LIBRARY_SEARCH_URL", "https://openlibrary.org/search.json")
NOMINATIM_URL = os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
# Tried in order. Public Overpass servers are often busy, so several are listed.
OVERPASS_URLS = [u.strip() for u in os.environ.get(
    "OVERPASS_URLS",
    os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter,https://overpass.private.coffee/api/interpreter"),
).split(",") if u.strip()]
OPEN_METEO_GEOCODING_URL = os.environ.get("OPEN_METEO_GEOCODING_URL", "https://geocoding-api.open-meteo.com/v1/search")
# Tests only: point catalogue base URLs elsewhere, e.g. "strathmore=http://127.0.0.1:8099/strathmore".
CATALOGUE_URL_OVERRIDES = dict(
    pair.split("=", 1) for pair in os.environ.get("CATALOGUE_URL_OVERRIDES", "").split(",") if "=" in pair
)
# Optional. A free key (geoapify.com) adds a geocoding + library provider on separate infrastructure.
GEOAPIFY_API_KEY = os.environ.get("GEOAPIFY_API_KEY", "")
SEARCH_RADIUS_MILES = 5.0

# Lets the demo show an outage on purpose (sends requests to an invalid endpoint). Off in a real deployment.
ALLOW_OUTAGE_SIMULATION = os.environ.get("ALLOW_OUTAGE_SIMULATION", "1") == "1"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"core.sources": {"handlers": ["console"], "level": "INFO"}},
}
