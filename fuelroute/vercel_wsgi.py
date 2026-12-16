"""Vercel entry point: build the /tmp SQLite database on cold start, then serve Django."""

import os
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fuelroute.settings.vercel")

import django
from django.core.management import call_command

django.setup()

READY = Path("/tmp/fuelroute.sqlite3.ready")
if os.environ["DATABASE_URL"].startswith("sqlite:////tmp/") and not READY.exists():
    call_command("migrate", interactive=False, verbosity=0)
    call_command("loaddata", "stations", verbosity=0)
    READY.touch()

from fuelroute.wsgi import application  # noqa: E402

app = application
