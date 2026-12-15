"""Test settings: in-memory DB and cache, no throttling, never touch the network."""

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK

DEBUG = False
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tests"}}
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {"route": "10000/min", "auth": "10000/min", "live": "10000/min"},
}
LIVE_TICK_SECONDS = 0
OSRM_BASE_URL = "https://osrm.test"
NOMINATIM_URL = "https://nominatim.test/search"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
WHITENOISE_AUTOREFRESH = True  # no collectstatic in tests
