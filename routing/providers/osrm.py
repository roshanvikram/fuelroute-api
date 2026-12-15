"""OSRM (Open Source Routing Machine) provider; the public demo server needs no API key."""

from __future__ import annotations

from fuelroute.geo import METERS_PER_MILE
from routing.exceptions import RouteNotFoundError, UpstreamUnavailableError

from .base import CallCounter, LatLon, RouteResult, RoutingProvider


class OSRMProvider(RoutingProvider):
    name = "osrm"

    def __init__(self, base_url: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.base_url = base_url.rstrip("/")

    def route(self, start: LatLon, end: LatLon, counter: CallCounter) -> RouteResult:
        url = (
            f"{self.base_url}/route/v1/driving/{start.lon:.6f},{start.lat:.6f};{end.lon:.6f},{end.lat:.6f}"
            "?overview=full&geometries=polyline6&steps=false&alternatives=false"
        )
        resp = self._request("GET", url, counter)
        try:
            data = resp.json()
        except ValueError as exc:
            raise UpstreamUnavailableError("OSRM returned a non-JSON response.", {"provider": self.name}) from exc
        if resp.status_code != 200 or data.get("code") != "Ok" or not data.get("routes"):
            raise RouteNotFoundError(
                "No drivable route found between the two locations.",
                {"provider": self.name, "provider_code": data.get("code"), "provider_message": data.get("message")},
            )
        best = data["routes"][0]
        return RouteResult(
            distance_miles=best["distance"] / METERS_PER_MILE,
            duration_hours=best["duration"] / 3600.0,
            polyline=best["geometry"],
            provider=self.name,
        )
