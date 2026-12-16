"""Vercel (serverless) settings: prod hardening plus what a read-only, per-instance filesystem needs.

* The database is SQLite in /tmp, created and filled with the station fixture on cold start
  (see ``fuelroute/vercel_wsgi.py``). Set DATABASE_URL (e.g. Neon/Vercel Postgres) for accounts
  and saved trips that survive across instances and redeploys.
* Static files are served by WhiteNoise straight from ``static/`` (no collectstatic step).
* DJANGO_SECRET_KEY: taken from the environment if set; with Postgres, otherwise generated once and
  stored in the database so every instance signs sessions with the same key.
"""

import os
import secrets

if os.environ.get("POSTGRES_URL") and not os.environ.get("DATABASE_URL"):  # Vercel/Neon storage integration
    os.environ["DATABASE_URL"] = os.environ["POSTGRES_URL"]
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/fuelroute.sqlite3")


def _shared_secret_key(db_url: str) -> str:
    """One random key per database, created on first boot and shared by every instance.

    Keeps sessions valid across serverless instances without anyone handling the secret.
    """
    import psycopg

    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS fuelroute_secret (id int PRIMARY KEY, value text NOT NULL)")
        conn.execute(
            "INSERT INTO fuelroute_secret (id, value) VALUES (1, %s) ON CONFLICT (id) DO NOTHING",
            (secrets.token_urlsafe(50),),
        )
        return conn.execute("SELECT value FROM fuelroute_secret WHERE id = 1").fetchone()[0]


if not os.environ.get("DJANGO_SECRET_KEY") and os.environ["DATABASE_URL"].startswith(("postgres://", "postgresql://")):
    os.environ["DJANGO_SECRET_KEY"] = _shared_secret_key(os.environ["DATABASE_URL"])
os.environ.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(50))
os.environ.setdefault("DJANGO_SECURE_COOKIES", "true")

from .prod import *  # noqa: E402, F403
from .prod import ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS  # noqa: E402

ALLOWED_HOSTS = [*ALLOWED_HOSTS, ".vercel.app"]
CSRF_TRUSTED_ORIGINS = [*CSRF_TRUSTED_ORIGINS, "https://*.vercel.app"]

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = False
WHITENOISE_MAX_AGE = 3600
