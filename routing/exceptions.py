"""Domain errors. Pure Python; the API layer maps them to HTTP responses."""

from __future__ import annotations

from typing import Any


class FuelRouteError(Exception):
    """Base error carrying an HTTP status, a stable machine code and optional details."""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class LocationNotFoundError(FuelRouteError):
    status_code = 400
    code = "location_not_found"


class OutsideUSAError(FuelRouteError):
    status_code = 400
    code = "outside_usa"


class RouteNotFoundError(FuelRouteError):
    status_code = 422
    code = "route_not_found"


class InfeasibleRouteError(FuelRouteError):
    status_code = 422
    code = "infeasible_route"


class NoStationsError(FuelRouteError):
    status_code = 422
    code = "no_stations_near_route"


class UpstreamUnavailableError(FuelRouteError):
    status_code = 502
    code = "upstream_unavailable"


class UpstreamTimeoutError(FuelRouteError):
    status_code = 504
    code = "upstream_timeout"
