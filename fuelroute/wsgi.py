"""WSGI entry point. Warms the in-memory station index so the first request is fast."""

import logging
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fuelroute.settings.dev")

application = get_wsgi_application()

try:  # warm-up is best effort: an empty DB must not stop the server from booting
    from stations.index import get_station_index

    get_station_index()
except Exception:  # pragma: no cover - depends on deployment state
    logging.getLogger(__name__).warning("Station index warm-up skipped", exc_info=True)
