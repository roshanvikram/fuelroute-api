"""Vercel entry point: prepare the database on cold start, then serve Django.

* SQLite in /tmp (no DATABASE_URL set): migrate and load the station fixture every cold start.
* Postgres (DATABASE_URL / POSTGRES_URL from a Vercel storage integration): migrate (a no-op once
  applied) and load the fixture only while the stations table is empty.
"""

import os
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fuelroute.settings.vercel")

import django
from django.core.management import call_command

django.setup()

from django.db import connection  # noqa: E402

READY = Path("/tmp/fuelroute.db.ready")
if not READY.exists():
    call_command("migrate", interactive=False, verbosity=0)
    from stations.models import FuelStation

    if connection.vendor == "sqlite" or not FuelStation.objects.exists():
        call_command("loaddata", "stations", verbosity=0)
    READY.touch()

from fuelroute.wsgi import application  # noqa: E402

app = application
