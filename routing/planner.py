"""Orchestrates one trip request: resolve -> route (1 call / cache) -> match -> optimise.

Timings for each stage are measured with ``perf_counter`` and logged, and returned in
the response's ``meta`` block.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, TypeVar

import numpy as np
from django.conf import settings

from stations.index import get_station_index
from stations.models import FuelStation

from .exceptions import InfeasibleRouteError
from .locations import ResolvedLocation, resolve_location
from .matching import Candidate, RouteGeometry, build_route_geometry, match_stations
from .optimizer import (
    FuelPlan,
    InfeasiblePlanError,
    StationOption,
    Vehicle,
    detour_adjusted_price,
    plan_fuel_stops,
    plan_naive,
    plan_with_stop_penalty,
)
from .providers import CallCounter, LatLon, RouteResult
from .service import get_route

logger = logging.getLogger(__name__)
T = TypeVar("T")

GEOJSON_SPACING_MILES = 1.0


@dataclass(frozen=True)
class TripRequest:
    start: str
    finish: str
    max_range_miles: float = 500.0
    mpg: float = 10.0
    corridor_miles: float = 10.0
    start_fuel_fraction: float = 0.0
    include_detour: bool = False
    stop_penalty: float = 10.0

    def query_params(self) -> dict[str, Any]:
        """Non-default parameters, for building shareable map URLs."""
        defaults = TripRequest(self.start, self.finish)
        return {k: v for k, v in asdict(self).items() if k in ("start", "finish") or v != getattr(defaults, k)}


class _Timer:
    def __init__(self) -> None:
        self.ms: dict[str, float] = {}

    def run(self, stage: str, fn: Callable[[], T]) -> T:
        t0 = time.perf_counter()
        try:
            return fn()
        finally:
            self.ms[stage] = round((time.perf_counter() - t0) * 1000, 2)


def plan_trip(req: TripRequest) -> dict[str, Any]:
    """Plan the cheapest fuel stops for a trip and return the API response body."""
    t_start = time.perf_counter()
    timer = _Timer()
    geo_calls, route_calls = CallCounter(), CallCounter()
    vehicle = Vehicle(max_range_miles=req.max_range_miles, mpg=req.mpg)

    start, finish = timer.run(
        "geocode", lambda: (resolve_location(req.start, geo_calls), resolve_location(req.finish, geo_calls))
    )
    route, cache_hit = timer.run(
        "route", lambda: get_route(LatLon(start.lat, start.lon), LatLon(finish.lat, finish.lon), route_calls)
    )
    geometry = timer.run(
        "decode",
        lambda: build_route_geometry(route.polyline, route.distance_miles, settings.ROUTE_SAMPLE_SPACING_MILES),
    )
    candidates = timer.run("match", lambda: match_stations(geometry, get_station_index(), req.corridor_miles))

    options = [
        StationOption(
            mile=c.mile_marker,
            price=c.price,
            key=n,
            decision_price=detour_adjusted_price(c.price, c.detour_miles, vehicle) if req.include_detour else None,
        )
        for n, c in enumerate(candidates)
    ]
    kwargs = {
        "start_fuel_gallons": req.start_fuel_fraction * vehicle.capacity_gallons,
        "start_window_miles": req.corridor_miles,
    }
    try:
        plan = timer.run(
            "optimize",
            lambda: plan_with_stop_penalty(
                options, route.distance_miles, vehicle, stop_penalty=req.stop_penalty, **kwargs
            ),
        )
        pure = timer.run("pure_optimum", lambda: plan_fuel_stops(options, route.distance_miles, vehicle, **kwargs))
        naive = timer.run("naive", lambda: plan_naive(options, route.distance_miles, vehicle, **kwargs))
    except InfeasiblePlanError as exc:
        raise _infeasible(exc, geometry, req) from exc

    body = timer.run(
        "assemble", lambda: _assemble(req, vehicle, start, finish, route, geometry, candidates, plan, pure, naive)
    )
    compute_ms = sum(timer.ms.get(k, 0.0) for k in ("decode", "match", "optimize", "pure_optimum", "naive", "assemble"))
    total_ms = round((time.perf_counter() - t_start) * 1000, 2)
    body["meta"] = {
        "routing_api_calls": route_calls.calls,
        "geocoding_api_calls": geo_calls.calls,
        "cache_hit": cache_hit,
        "provider": route.provider,
        "candidate_stations": len(candidates),
        "timings_ms": timer.ms,
        "compute_ms": round(compute_ms, 2),
        "total_ms": total_ms,
    }
    logger.info(
        "trip %r -> %r: %.0f mi, %d stops, $%.2f | routing_calls=%d cache_hit=%s timings=%s total=%.1fms",
        req.start, req.finish, route.distance_miles, len(plan.purchases), plan.total_cost,
        route_calls.calls, cache_hit, timer.ms, total_ms,
    )  # fmt: skip
    return body


def _point_at(geometry: RouteGeometry, mile: float) -> dict[str, float]:
    return {
        "lat": round(float(np.interp(mile, geometry.miles, geometry.lat)), 5),
        "lon": round(float(np.interp(mile, geometry.miles, geometry.lon)), 5),
    }


def _infeasible(exc: InfeasiblePlanError, geometry: RouteGeometry, req: TripRequest) -> InfeasibleRouteError:
    return InfeasibleRouteError(
        f"Route cannot be completed with a {req.max_range_miles:g}-mile range: {exc.reason}",
        {
            "gap_start_mile": round(exc.gap_start_mile, 1),
            "gap_end_mile": round(exc.gap_end_mile, 1),
            "gap_miles": round(exc.gap_end_mile - exc.gap_start_mile, 1),
            "gap_start": _point_at(geometry, exc.gap_start_mile),
            "gap_end": _point_at(geometry, exc.gap_end_mile),
            "max_range_miles": req.max_range_miles,
            "corridor_miles": req.corridor_miles,
            "hint": "Try a wider corridor_miles, a larger max_range_miles or start_fuel_fraction > 0.",
        },
    )


def _geojson(geometry: RouteGeometry) -> dict[str, Any]:
    step = max(1, round(GEOJSON_SPACING_MILES / settings.ROUTE_SAMPLE_SPACING_MILES))
    lat, lon = geometry.lat[::step], geometry.lon[::step]
    if len(geometry.lat) and (len(lat) == 0 or lat[-1] != geometry.lat[-1]):
        lat, lon = np.append(lat, geometry.lat[-1]), np.append(lon, geometry.lon[-1])
    coords = np.column_stack((np.round(lon, 5), np.round(lat, 5))).tolist()
    return {"type": "Feature", "properties": {}, "geometry": {"type": "LineString", "coordinates": coords}}


def _location(loc: ResolvedLocation) -> dict[str, Any]:
    return {"query": loc.query, "label": loc.label, "lat": round(loc.lat, 5), "lon": round(loc.lon, 5),
            "state": loc.state, "resolved_by": loc.source}  # fmt: skip


def _assemble(
    req: TripRequest, vehicle: Vehicle, start: ResolvedLocation, finish: ResolvedLocation, route: RouteResult,
    geometry: RouteGeometry, candidates: list[Candidate], plan: FuelPlan, pure: FuelPlan,
    naive: FuelPlan,
) -> dict[str, Any]:  # fmt: skip
    chosen = [candidates[p.station.key] for p in plan.purchases]
    details = FuelStation.objects.in_bulk([c.station_id for c in chosen])  # the only DB query
    stops = []
    for order, (purchase, cand) in enumerate(zip(plan.purchases, chosen, strict=True), start=1):
        st = details[cand.station_id]
        stops.append({
            "order": order, "station_id": st.id, "opis_id": st.opis_id, "name": st.name,
            "address": st.address, "city": st.city, "state": st.state,
            "lat": round(cand.lat, 5), "lon": round(cand.lon, 5),
            "price_per_gallon": round(cand.price, 3),
            "mile_marker": round(cand.mile_marker, 1), "detour_miles": round(cand.detour_miles, 1),
            "gallons_purchased": round(purchase.gallons, 3), "cost": round(purchase.cost, 2),
            "fuel_on_arrival_gallons": round(purchase.fuel_on_arrival_gallons, 3),
        })  # fmt: skip
    total_cost, total_gallons = plan.total_cost, plan.total_gallons
    start_gallons = req.start_fuel_fraction * vehicle.capacity_gallons
    return {
        "route": {
            "start": _location(start),
            "finish": _location(finish),
            "distance_miles": round(route.distance_miles, 1),
            "duration_hours": round(route.duration_hours, 2),
            "polyline": route.polyline,
            "polyline_precision": 6,
            "geojson": _geojson(geometry),
        },
        "fuel_stops": stops,
        "summary": {
            "total_fuel_cost": round(total_cost, 2),
            "total_gallons": round(total_gallons, 3),
            "number_of_stops": len(stops),
            "average_price_paid": round(total_cost / total_gallons, 3) if total_gallons else None,
            "mpg": req.mpg,
            "max_range_miles": req.max_range_miles,
            "tank_capacity_gallons": round(vehicle.capacity_gallons, 3),
            "start_fuel_gallons": round(start_gallons, 3),
            "fuel_at_destination_gallons": round(plan.fuel_at_destination_gallons, 3),
            "fuel_consumed_gallons": round(route.distance_miles / req.mpg, 3),
            "stop_penalty": req.stop_penalty,
            "pure_fuel_optimum_cost": round(pure.total_cost, 2),
            "pure_fuel_optimum_stops": len(pure.purchases),
            "naive_cost_comparison": round(naive.total_cost, 2),
            "savings_vs_naive": round(naive.total_cost - total_cost, 2),
            "corridor_miles": req.corridor_miles,
            "include_detour": req.include_detour,
        },
        "assumptions": [
            "Vehicle starts empty and drives on reserve to the cheapest station within corridor_miles of the start, "
            "unless start_fuel_fraction > 0, in which case only fuel bought en route is paid for.",
            "Stops minimise fuel cost + stop_penalty per stop (default $10 of driver time); stop_penalty=0 gives the "
            "pure fuel-cost optimum, always reported as pure_fuel_optimum_cost.",
            "Total cost = sum of gallons purchased x pump price; the plan buys exactly enough to arrive empty.",
            "Station positions are city-level (offline gazetteer), so detour_miles is approximate.",
            "naive_cost_comparison: fill up at the next station whenever the tank would drop below 10%.",
        ],
    }
