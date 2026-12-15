"""Routing provider registry; choose with the ``ROUTING_PROVIDER`` setting."""

from __future__ import annotations

from functools import cache

from django.conf import settings

from .base import CallCounter, LatLon, RouteResult, RoutingProvider
from .ors import ORSProvider
from .osrm import OSRMProvider

__all__ = ["CallCounter", "LatLon", "ORSProvider", "OSRMProvider", "RouteResult", "RoutingProvider", "get_provider"]


@cache
def _build(name: str, osrm_url: str, ors_url: str, ors_key: str) -> RoutingProvider:
    common = {
        "connect_timeout": settings.ROUTING_CONNECT_TIMEOUT,
        "read_timeout": settings.ROUTING_READ_TIMEOUT,
        "retries": settings.ROUTING_RETRIES,
    }
    if name == "ors":
        return ORSProvider(ors_url, ors_key, **common)
    if name == "osrm":
        return OSRMProvider(osrm_url, **common)
    raise ValueError(f"Unknown ROUTING_PROVIDER {name!r}; expected 'osrm' or 'ors'")


def get_provider() -> RoutingProvider:
    """Provider configured in settings (one long-lived instance, so HTTP keep-alive is reused)."""
    return _build(settings.ROUTING_PROVIDER, settings.OSRM_BASE_URL, settings.ORS_BASE_URL, settings.ORS_API_KEY)
