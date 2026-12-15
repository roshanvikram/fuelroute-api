"""Fetch a route through the configured provider, with a cache in front of it."""

from __future__ import annotations

import logging

from django.conf import settings
from django.core.cache import cache

from .providers import CallCounter, LatLon, RouteResult, get_provider

logger = logging.getLogger(__name__)

COORD_PRECISION = 4  # ~11 m; nearby requests share a cache entry


def route_cache_key(provider: str, start: LatLon, end: LatLon) -> str:
    p = COORD_PRECISION
    return f"route:v1:{provider}:{start.lat:.{p}f},{start.lon:.{p}f};{end.lat:.{p}f},{end.lon:.{p}f}"


def get_route(start: LatLon, end: LatLon, counter: CallCounter) -> tuple[RouteResult, bool]:
    """Return ``(route, cache_hit)``. A cache hit makes zero external calls."""
    provider = get_provider()
    start = LatLon(round(start.lat, COORD_PRECISION), round(start.lon, COORD_PRECISION))
    end = LatLon(round(end.lat, COORD_PRECISION), round(end.lon, COORD_PRECISION))
    key = route_cache_key(provider.name, start, end)
    cached = cache.get(key)
    if cached is not None:
        return RouteResult.from_cache(cached), True
    result = provider.route(start, end, counter)
    cache.set(key, result.to_cache(), settings.ROUTE_CACHE_TTL)
    return result, False
