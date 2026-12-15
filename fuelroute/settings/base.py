"""Shared Django settings. Everything environment-specific is read from env vars."""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-insecure-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "0.0.0.0"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "accounts",
    "stations",
    "routing",
    "api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "fuelroute.urls"
WSGI_APPLICATION = "fuelroute.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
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

DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}

_redis_url = env("REDIS_URL", default="")
if _redis_url:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": _redis_url,
            "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "fuelroute",
            "OPTIONS": {"MAX_ENTRIES": 2000},
        }
    }

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "api.exceptions.envelope_exception_handler",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",  # API clients: "Authorization: Token <key>"
        "rest_framework.authentication.SessionAuthentication",  # the website
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_THROTTLE_RATES": {
        "route": env("ROUTE_THROTTLE_RATE", default="60/min"),
        "auth": env("AUTH_THROTTLE_RATE", default="10/min"),
        "live": env("LIVE_THROTTLE_RATE", default="20/min"),
    },
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "FuelRoute API",
    "DESCRIPTION": (
        "Plans the cheapest fuel stops for a US road trip. One routing call per request, "
        "station matching and optimisation done in memory."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# --- Domain configuration -------------------------------------------------------------
FUEL_CSV_PATH = DATA_DIR / "fuel-prices-for-be-assessment.csv"
GAZETTEER_PATH = DATA_DIR / "us_places.csv.gz"

ROUTING_PROVIDER = env("ROUTING_PROVIDER", default="osrm")  # "osrm" | "ors"
OSRM_BASE_URL = env("OSRM_BASE_URL", default="https://router.project-osrm.org")
ORS_BASE_URL = env("ORS_BASE_URL", default="https://api.openrouteservice.org")
ORS_API_KEY = env("ORS_API_KEY", default="")
ROUTING_CONNECT_TIMEOUT = env.float("ROUTING_CONNECT_TIMEOUT", default=3.0)
ROUTING_READ_TIMEOUT = env.float("ROUTING_READ_TIMEOUT", default=10.0)
ROUTING_RETRIES = env.int("ROUTING_RETRIES", default=1)
ROUTE_CACHE_TTL = env.int("ROUTE_CACHE_TTL", default=60 * 60 * 24)

NOMINATIM_URL = env("NOMINATIM_URL", default="https://nominatim.openstreetmap.org/search")
NOMINATIM_USER_AGENT = env("NOMINATIM_USER_AGENT", default="FuelRoute-API/1.0 (take-home assessment)")
GEOCODE_CACHE_TTL = env.int("GEOCODE_CACHE_TTL", default=60 * 60 * 24 * 7)

FUEL_DEFAULTS = {
    "max_range_miles": 500.0,
    "mpg": 10.0,
    "corridor_miles": 10.0,
    "start_fuel_fraction": 0.0,
    "include_detour": False,
    "stop_penalty": env.float("DEFAULT_STOP_PENALTY", default=10.0),
}
ROUTE_SAMPLE_SPACING_MILES = env.float("ROUTE_SAMPLE_SPACING_MILES", default=0.5)
NAIVE_REFUEL_THRESHOLD = 0.10  # naive driver refuels when the tank would drop below 10 %

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}

SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # two weeks
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
LIVE_TICK_SECONDS = env.float("LIVE_TICK_SECONDS", default=0.5)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Public demo account (credentials intentionally shown on the sign-in page; the account is locked down).
DEMO_EMAIL = env.str("DEMO_EMAIL", default="demo@fuelroute.app")
DEMO_PASSWORD = env.str("DEMO_PASSWORD", default="drive-the-demo-2026")

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/app/"
