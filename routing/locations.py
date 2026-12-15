"""Resolve user input ("Chicago, IL" or "41.88,-87.63") to a validated point inside the USA.

Free text is resolved against the offline gazetteer. Only when that fails do we call
Nominatim (the one case where a request may make an extra external call); its answers
are cached.
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass

import requests
from django.conf import settings
from django.core.cache import cache

from stations.gazetteer import get_gazetteer
from stations.normalize import CANADIAN_PROVINCES, STATE_NAME_TO_CODE, US_STATES, clean_text, normalize_state

from .exceptions import LocationNotFoundError, OutsideUSAError, UpstreamUnavailableError
from .providers import CallCounter

logger = logging.getLogger(__name__)

_COORDS = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
_COUNTRY_SUFFIX = re.compile(r"[,\s]+(USA|U\.S\.A\.|US|U\.S\.|UNITED STATES( OF AMERICA)?)\s*$", re.IGNORECASE)
_MAX_MILES_FROM_US_PLACE = 50.0
_FOREIGN_HINTS = re.compile(r"\b(CANADA|MEXICO|M[EÉ]XICO)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ResolvedLocation:
    query: str
    lat: float
    lon: float
    label: str
    state: str | None
    source: str  # "coordinates" | "gazetteer" | "nominatim"

    def as_dict(self) -> dict:
        return asdict(self)


def resolve_location(query: str, counter: CallCounter | None = None) -> ResolvedLocation:
    """Resolve and validate one endpoint. Raises ``LocationNotFoundError`` / ``OutsideUSAError``."""
    counter = counter or CallCounter()
    text = clean_text(query)
    if not text:
        raise LocationNotFoundError("Location must not be empty.")
    coord = _COORDS.match(text)
    if coord:
        lat, lon = float(coord.group(1)), float(coord.group(2))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise LocationNotFoundError(f"Invalid coordinates {text!r}: expected 'lat,lon'.", {"query": query})
        state = assert_in_usa(lat, lon, query)
        return ResolvedLocation(query, lat, lon, f"{lat:.5f},{lon:.5f}", state, "coordinates")

    if _FOREIGN_HINTS.search(text):
        raise OutsideUSAError(f"{query!r} is outside the USA; both locations must be in the USA.", {"query": query})
    text = _COUNTRY_SUFFIX.sub("", text)
    city, state = split_city_state(text)
    if state in CANADIAN_PROVINCES:
        raise OutsideUSAError(f"{query!r} is in Canada; both locations must be in the USA.", {"query": query})
    if state is not None and state not in US_STATES:
        city, state = text, None  # trailing token was not a state after all

    match = get_gazetteer().lookup(city, state)
    if match is not None:
        p = match.place
        return ResolvedLocation(query, p.lat, p.lon, f"{p.name}, {p.state}", p.state, "gazetteer")
    return _nominatim(query, counter)


def split_city_state(text: str) -> tuple[str, str | None]:
    """Split "City, ST" / "City, State Name" / "City ST" into (city, state-code-or-None)."""
    if "," in text:
        city, _, tail = text.rpartition(",")
        return clean_text(city), normalize_state(tail) or None
    tokens = text.split()
    for n in (2, 1):  # "Kansas City Missouri", "Salt Lake City UT", "Albany New York"
        if len(tokens) > n:
            tail = " ".join(tokens[-n:]).upper()
            code = tail if n == 1 and (tail in US_STATES or tail in CANADIAN_PROVINCES) else None
            code = code or STATE_NAME_TO_CODE.get(tail)
            if code:
                return " ".join(tokens[:-n]), code
    return text, None


def assert_in_usa(lat: float, lon: float, query: str) -> str:
    """Return the US state of the nearest populated place, or raise ``OutsideUSAError``.

    A point counts as inside the USA when its nearest populated place (from a gazetteer
    that also contains Canadian and Mexican towns) is a US place within 50 miles.
    """
    place, miles = get_gazetteer().nearest(lat, lon)
    if place.country != "US" or miles > _MAX_MILES_FROM_US_PLACE:
        raise OutsideUSAError(
            f"{query!r} is outside the USA; both locations must be in the USA.",
            {"query": query, "nearest_place": f"{place.name}, {place.state} ({place.country})"},
        )
    return place.state


def _nominatim(query: str, counter: CallCounter) -> ResolvedLocation:
    key = "geocode:" + re.sub(r"\s+", "_", query.strip().lower())[:200]
    cached = cache.get(key)
    if cached:
        return ResolvedLocation(**cached)
    counter.calls += 1
    counter.log.append("nominatim:GET")
    try:
        resp = requests.get(
            settings.NOMINATIM_URL,
            params={"q": query, "format": "jsonv2", "countrycodes": "us", "limit": 1},
            headers={"User-Agent": settings.NOMINATIM_USER_AGENT},
            timeout=(3.0, 5.0),
        )
        resp.raise_for_status()
        results = resp.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Nominatim lookup failed for %r: %s", query, exc)
        raise UpstreamUnavailableError("Geocoding service unavailable; try 'lat,lon' input.") from exc
    if not results:
        raise LocationNotFoundError(f"Could not find a US location matching {query!r}.", {"query": query})
    lat, lon = float(results[0]["lat"]), float(results[0]["lon"])
    state = assert_in_usa(lat, lon, query)
    loc = ResolvedLocation(query, lat, lon, results[0].get("display_name", query)[:120], state, "nominatim")
    cache.set(key, loc.as_dict(), settings.GEOCODE_CACHE_TTL)
    return loc
