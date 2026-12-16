"""Vercel (serverless) settings: prod hardening plus what a read-only, per-instance filesystem needs.

* The database is SQLite in /tmp, created and filled with the station fixture on cold start
  (see ``fuelroute/vercel_wsgi.py``). Set DATABASE_URL (e.g. Neon/Vercel Postgres) for accounts
  and saved trips that survive across instances and redeploys.
* Static files are served by WhiteNoise straight from ``static/`` (no collectstatic step).
* DJANGO_SECRET_KEY should be set in the Vercel project; without it each instance makes a
  random one, which only means sign-ins don't survive a cold start.
"""

import os
import secrets

os.environ.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(50))
if os.environ.get("POSTGRES_URL") and not os.environ.get("DATABASE_URL"):  # Vercel/Neon storage integration
    os.environ["DATABASE_URL"] = os.environ["POSTGRES_URL"]
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/fuelroute.sqlite3")
os.environ.setdefault("DJANGO_SECURE_COOKIES", "true")

from .prod import *  # noqa: F403
from .prod import ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS

ALLOWED_HOSTS = [*ALLOWED_HOSTS, ".vercel.app"]
CSRF_TRUSTED_ORIGINS = [*CSRF_TRUSTED_ORIGINS, "https://*.vercel.app"]

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = False
WHITENOISE_MAX_AGE = 3600
