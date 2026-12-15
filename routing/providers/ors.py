"""OpenRouteService provider (free API key). Pluggable alternative to OSRM."""

from __future__ import annotations

import polyline as polyline_codec

from fuelroute.geo import METERS_PER_MILE, decode_polyline
from routing.exceptions import RouteNotFoundError, UpstreamUnavailableError

from .base import CallCounter, LatLon, RouteResult, RoutingProvider


class ORSProvider(RoutingProvider):
    name = "ors"

    def __init__(self, base_url: str, api_key: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def route(self, start: LatLon, end: LatLon, counter: CallCounter) -> RouteResult:
        if not self.api_key:
            raise UpstreamUnavailableError("ORS_API_KEY is not configured.", {"provider": self.name})
        resp = self._request(
            "POST",
            f"{self.base_url}/v2/directions/driving-car",
            counter,
            json={"coordinates": [[start.lon, start.lat], [end.lon, end.lat]], "instructions": False},
            headers={"Authorization": self.api_key},
        )
        try:
            data = resp.json()
        except ValueError as exc:
            raise UpstreamUnavailableError("ORS returned a non-JSON response.", {"provider": self.name}) from exc
        if resp.status_code != 200 or not data.get("routes"):
            raise RouteNotFoundError(
                "No drivable route found between the two locations.",
                {"provider": self.name, "provider_error": data.get("error")},
            )
        best = data["routes"][0]
        # ORS encodes geometry at precision 5; normalise to precision 6 like OSRM.
        coords = decode_polyline(best["geometry"], precision=5)
        return RouteResult(
            distance_miles=best["summary"]["distance"] / METERS_PER_MILE,
            duration_hours=best["summary"]["duration"] / 3600.0,
            polyline=polyline_codec.encode([tuple(c) for c in coords.tolist()], 6),
            provider=self.name,
        )
