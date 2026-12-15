"""HTTP layer: thin views over ``routing.planner``."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from urllib.parse import urlencode

import numpy as np
from django.conf import settings
from django.core.cache import cache
from django.db.models import Avg, Count, Max, Min
from django.http import StreamingHttpResponse
from django.urls import reverse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.renderers import BaseRenderer, JSONRenderer, TemplateHTMLRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import PlanLog
from fuelroute.geo import haversine_miles
from routing.planner import plan_trip
from stations.gazetteer import get_gazetteer
from stations.index import get_station_index, is_index_loaded
from stations.models import FuelStation

from .serializers import (
    ErrorSerializer,
    RouteRequestSerializer,
    RouteResponseSerializer,
    StationFilterSerializer,
    StationSerializer,
)

ERRORS = {
    400: OpenApiResponse(ErrorSerializer, description="Invalid input or location outside the USA."),
    422: OpenApiResponse(ErrorSerializer, description="No route, or a gap longer than the vehicle range."),
    429: OpenApiResponse(ErrorSerializer, description="Rate limited."),
    502: OpenApiResponse(ErrorSerializer, description="Routing/geocoding provider unavailable."),
    504: OpenApiResponse(ErrorSerializer, description="Routing provider timed out."),
}
EXAMPLE_REQUEST = OpenApiExample(
    "New York to Los Angeles",
    value={"start": "New York, NY", "finish": "Los Angeles, CA", "max_range_miles": 500, "mpg": 10},
    request_only=True,
)
QUERY_PARAMS = [
    OpenApiParameter("start", str, required=True, examples=[OpenApiExample("city", value="Chicago, IL")]),
    OpenApiParameter("finish", str, required=True, examples=[OpenApiExample("coords", value="25.7617,-80.1918")]),
    OpenApiParameter("max_range_miles", float),
    OpenApiParameter("mpg", float),
    OpenApiParameter("corridor_miles", float),
    OpenApiParameter("start_fuel_fraction", float),
    OpenApiParameter("include_detour", bool),
    OpenApiParameter("stop_penalty", float),
]


def _plan(request: Request, data, *, record: bool = True) -> dict:
    ser = RouteRequestSerializer(data=data)
    ser.is_valid(raise_exception=True)
    trip = ser.to_trip_request()
    body = plan_trip(trip)
    # history=false: comparison/what-if calls that shouldn't land in the user's history
    if record and str(data.get("history", "true")).lower() not in ("false", "0", "no"):
        PlanLog.record(request.user, data, body)
    body["map_url"] = f"{reverse('route-map')}?{urlencode(trip.query_params())}"
    return body


class RouteView(APIView):
    """Plan the cheapest fuel stops between two US locations."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "route"

    @extend_schema(
        summary="Plan a route with optimal fuel stops",
        request=RouteRequestSerializer,
        responses={200: RouteResponseSerializer, **ERRORS},
        examples=[EXAMPLE_REQUEST],
        tags=["route"],
    )
    def post(self, request: Request) -> Response:
        return Response(_plan(request, request.data))

    @extend_schema(
        summary="Same as POST, with query parameters (handy in a browser)",
        parameters=QUERY_PARAMS,
        responses={200: RouteResponseSerializer, **ERRORS},
        tags=["route"],
    )
    def get(self, request: Request) -> Response:
        return Response(_plan(request, request.query_params))


class RouteMapView(APIView):
    """HTML map (Leaflet + OpenStreetMap) of a planned route. Reuses the cached route."""

    renderer_classes = [TemplateHTMLRenderer, JSONRenderer]
    template_name = "route_map.html"
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "route"

    @extend_schema(
        summary="Interactive map of the route and fuel stops",
        parameters=QUERY_PARAMS,
        responses={(200, "text/html"): OpenApiTypes.STR},
        tags=["route"],
    )
    def get(self, request: Request) -> Response:
        return Response({"plan": _plan(request, request.query_params)})

    def handle_exception(self, exc: Exception) -> Response:
        """Render errors (bad input, infeasible route, throttling...) on the HTML page, not as bare text."""
        response = super().handle_exception(exc)
        if isinstance(getattr(response, "data", None), dict) and "error" in response.data:
            response.template_name = self.template_name
            response.exception = False  # otherwise DRF swaps in its bare "400 Bad Request" template
            response.data = {"error": response.data["error"]}
        return response


class StationListView(generics.ListAPIView):
    """List stations, filterable by state, city and price range (paginated)."""

    serializer_class = StationSerializer

    def get_queryset(self):
        f = StationFilterSerializer(data=self.request.query_params)
        f.is_valid(raise_exception=True)
        qs = FuelStation.objects.all().order_by("price", "id")
        params = f.validated_data
        if "state" in params:
            qs = qs.filter(state=params["state"].upper())
        if "city" in params:
            qs = qs.filter(city__iexact=params["city"])
        if "min_price" in params:
            qs = qs.filter(price__gte=params["min_price"])
        if "max_price" in params:
            qs = qs.filter(price__lte=params["max_price"])
        return qs

    @extend_schema(
        summary="List fuel stations",
        parameters=[
            OpenApiParameter("state", str, description="Two-letter state code, e.g. TX"),
            OpenApiParameter("city", str),
            OpenApiParameter("min_price", float),
            OpenApiParameter("max_price", float),
            OpenApiParameter("page", int),
        ],
        tags=["stations"],
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
    stations = serializers.IntegerField()
    geocoded_stations = serializers.IntegerField()
    index_loaded = serializers.BooleanField()
    index_size = serializers.IntegerField()
    routing_provider = serializers.CharField()


class HealthView(APIView):
    """Liveness/readiness: DB reachable, station count, in-memory index status."""

    @extend_schema(summary="Health check", responses={200: HealthSerializer}, tags=["ops"])
    def get(self, request: Request) -> Response:
        was_loaded = is_index_loaded()
        index = get_station_index()  # warm it so the next route request is fast
        return Response(
            {
                "status": "ok" if len(index) else "degraded",
                "stations": FuelStation.objects.count(),
                "geocoded_stations": len(index),
                "index_loaded": was_loaded,
                "index_size": len(index),
                "routing_provider": settings.ROUTING_PROVIDER,
            }
        )


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField()
    name = serializers.CharField()
    state = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    population = serializers.IntegerField()


class PlacesView(APIView):
    """Autocomplete for US places, served from the offline gazetteer (no external call)."""

    @extend_schema(
        summary="Autocomplete US places",
        parameters=[OpenApiParameter("q", str, required=True, description='Prefix, e.g. "chi" or "spring, mo"')],
        responses={200: PlaceSerializer(many=True)},
        tags=["places"],
    )
    def get(self, request: Request) -> Response:
        q = request.query_params.get("q", "")[:80]
        limit = min(max(int(request.query_params.get("limit", 8) or 8), 1), 20)
        places = get_gazetteer().suggest(q, limit)
        data = [
            {"label": f"{p.name}, {p.state}", "name": p.name, "state": p.state, "lat": p.lat, "lon": p.lon,
             "population": p.population}
            for p in places
        ]  # fmt: skip
        return Response(data, headers={"Cache-Control": "public, max-age=86400"})


class StatsSerializer(serializers.Serializer):
    stations = serializers.IntegerField()
    states = serializers.IntegerField()
    avg_price = serializers.FloatField()
    min_price = serializers.FloatField()
    max_price = serializers.FloatField()


class StatsView(APIView):
    """Headline numbers for the dataset (cached for an hour)."""

    @extend_schema(summary="Dataset statistics", responses={200: StatsSerializer}, tags=["stations"])
    def get(self, request: Request) -> Response:
        data = cache.get("stats:v1")
        if data is None:
            qs = FuelStation.objects.filter(lat__isnull=False)
            agg = qs.aggregate(n=Count("id"), avg=Avg("price"), lo=Min("price"), hi=Max("price"))
            data = {
                "stations": agg["n"],
                "states": qs.values("state").distinct().count(),
                "avg_price": round(float(agg["avg"] or 0), 3),
                "min_price": round(float(agg["lo"] or 0), 3),
                "max_price": round(float(agg["hi"] or 0), 3),
            }
            cache.set("stats:v1", data, 3600)
        return Response(data)


class InsightsView(APIView):
    """Price landscape of the dataset: per-state averages, a price histogram and the cheapest stops."""

    @extend_schema(
        summary="Diesel price insights by state",
        responses={
            200: inline_serializer(
                "Insights",
                {
                    "national": serializers.DictField(),
                    "states": serializers.ListField(child=serializers.DictField()),
                    "histogram": serializers.ListField(child=serializers.DictField()),
                    "cheapest": serializers.ListField(child=serializers.DictField()),
                },
            )
        },
        tags=["stations"],
    )
    def get(self, request: Request) -> Response:
        data = cache.get("insights:v1")
        if data is None:
            qs = FuelStation.objects.filter(lat__isnull=False)
            states = [
                {
                    "state": r["state"],
                    "stations": r["n"],
                    "avg": round(float(r["avg"]), 3),
                    "min": round(float(r["lo"]), 3),
                    "max": round(float(r["hi"]), 3),
                }
                for r in qs.values("state").annotate(n=Count("id"), avg=Avg("price"), lo=Min("price"), hi=Max("price"))
            ]
            states.sort(key=lambda r: r["avg"])
            prices = np.array([float(p) for p in qs.values_list("price", flat=True)])
            hist = []
            if prices.size:
                lo, hi = np.floor(np.percentile(prices, 1) * 4) / 4, np.ceil(np.percentile(prices, 99) * 4) / 4
                edges = np.arange(lo, hi + 0.25, 0.25)
                counts, _ = np.histogram(np.clip(prices, lo, hi - 1e-9), bins=edges)
                hist = [
                    {"from": round(float(a), 2), "to": round(float(a) + 0.25, 2), "count": int(c)}
                    for a, c in zip(edges[:-1], counts, strict=True)
                ]
            cheapest = [
                {
                    "id": s.id,
                    "name": s.name,
                    "city": s.city,
                    "state": s.state,
                    "price": float(s.price),
                    "lat": s.lat,
                    "lon": s.lon,
                }
                for s in qs.order_by("price", "id")[:12]
            ]
            data = {
                "national": {
                    "stations": int(prices.size),
                    "avg": round(float(prices.mean()), 3) if prices.size else 0,
                    "median": round(float(np.median(prices)), 3) if prices.size else 0,
                    "spread_cheapest_vs_priciest_state": round(states[-1]["avg"] - states[0]["avg"], 3)
                    if states
                    else 0,
                },
                "states": states,
                "histogram": hist,
                "cheapest": cheapest,
            }
            cache.set("insights:v1", data, 3600)
        return Response(data)


class StationPointsView(APIView):
    """All geocoded stations as compact rows, for map layers. ``sample`` thins them evenly."""

    FIELDS = ["id", "lat", "lon", "price", "name", "city", "state"]

    @extend_schema(
        summary="Compact station points for maps",
        parameters=[
            OpenApiParameter("state", str),
            OpenApiParameter("max_price", float),
            OpenApiParameter("sample", int, description="Return about this many evenly spread points"),
        ],
        responses={200: OpenApiTypes.OBJECT},
        tags=["stations"],
    )
    def get(self, request: Request) -> Response:
        f = StationFilterSerializer(data=request.query_params)
        f.is_valid(raise_exception=True)
        qs = FuelStation.objects.filter(lat__isnull=False).order_by("id")
        if "state" in f.validated_data:
            qs = qs.filter(state=f.validated_data["state"].upper())
        if "max_price" in f.validated_data:
            qs = qs.filter(price__lte=f.validated_data["max_price"])
        rows = [
            [i, round(lat, 4), round(lon, 4), round(float(price), 3), name, city, state]
            for i, lat, lon, price, name, city, state in qs.values_list(*self.FIELDS)
        ]
        try:
            sample = int(request.query_params.get("sample", 0))
        except ValueError:
            sample = 0
        if 0 < sample < len(rows):
            step = len(rows) / sample
            rows = [rows[int(k * step)] for k in range(sample)]
        return Response({"fields": self.FIELDS, "rows": rows}, headers={"Cache-Control": "public, max-age=3600"})


class EventStreamRenderer(BaseRenderer):
    """Lets content negotiation accept ``Accept: text/event-stream`` (what EventSource sends).
    The success path returns a StreamingHttpResponse; this only renders error envelopes."""

    media_type = "text/event-stream"
    format = "sse"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None) -> bytes:
        return _sse("error", data or {}).encode()


class LiveTripView(APIView):
    """Replay a planned trip in real time as Server-Sent Events.

    Events: ``start`` (plan summary), ``tick`` (position, fuel, spent, next stop, ETA)
    every ``LIVE_TICK_SECONDS``, ``refuel`` when passing a stop, and ``arrive``.
    ``speed`` is simulated miles per real second; ``from_mile`` resumes a paused trip.
    The route comes from the cache, so a live replay makes no extra routing call.
    """

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "live"
    renderer_classes = [JSONRenderer, EventStreamRenderer]
    MAX_SECONDS = 600  # a replay never streams longer than 10 minutes

    @extend_schema(
        summary="Live trip replay (text/event-stream)",
        parameters=[
            *QUERY_PARAMS,
            OpenApiParameter("speed", float, description="Simulated miles per second (1-500, default 25)"),
            OpenApiParameter("from_mile", float, description="Resume from this mile marker"),
        ],
        responses={(200, "text/event-stream"): OpenApiTypes.STR, **ERRORS},
        tags=["live"],
    )
    def get(self, request: Request) -> StreamingHttpResponse:
        try:
            speed = min(500.0, max(1.0, float(request.query_params.get("speed", 25))))
            from_mile = max(0.0, float(request.query_params.get("from_mile", 0)))
        except ValueError as exc:
            raise ValidationError({"speed": "speed and from_mile must be numbers."}) from exc
        plan = _plan(request, request.query_params, record=False)  # errors -> normal envelope
        sim = TripReplay(plan)
        tick = settings.LIVE_TICK_SECONDS
        speed = max(speed, sim.total / self.MAX_SECONDS)
        resp = StreamingHttpResponse(
            sim.stream(speed, min(from_mile, sim.total), tick), content_type="text/event-stream"
        )
        resp["Cache-Control"] = "no-cache"
        resp["X-Accel-Buffering"] = "no"  # tell proxies not to buffer the stream
        return resp


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


REFUEL_FIELDS = ("order", "name", "city", "state", "price_per_gallon", "gallons_purchased", "cost", "mile_marker")


class TripReplay:
    """Pure state of a trip at any mile marker, derived from the plan (no accumulation drift)."""

    def __init__(self, plan: dict) -> None:
        self.plan = plan
        self.summary = plan["summary"]
        coords = np.asarray(plan["route"]["geojson"]["geometry"]["coordinates"], dtype=float)
        self.lon, self.lat = coords[:, 0], coords[:, 1]
        seg = haversine_miles(self.lat[:-1], self.lon[:-1], self.lat[1:], self.lon[1:])
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        self.total = float(plan["route"]["distance_miles"])
        self.cum = cum * (self.total / cum[-1]) if cum[-1] > 0 else cum
        self.mph = self.total / max(plan["route"]["duration_hours"], 1e-6)
        self.mpg = self.summary["mpg"]
        self.stops = sorted(plan["fuel_stops"], key=lambda s: s["mile_marker"])

    def position(self, mile: float) -> tuple[float, float]:
        return float(np.interp(mile, self.cum, self.lat)), float(np.interp(mile, self.cum, self.lon))

    def fuel(self, mile: float) -> float:
        level, at = self.summary["start_fuel_gallons"], 0.0
        for s in self.stops:
            if s["mile_marker"] > mile:
                break
            level, at = s["fuel_on_arrival_gallons"] + s["gallons_purchased"], s["mile_marker"]
        return max(0.0, level - (mile - at) / self.mpg)

    def spent(self, mile: float) -> float:
        return sum(s["cost"] for s in self.stops if s["mile_marker"] <= mile)

    def state(self, mile: float) -> dict:
        lat, lon = self.position(mile)
        nxt = next((s for s in self.stops if s["mile_marker"] > mile), None)
        cap = self.summary["tank_capacity_gallons"]
        fuel = self.fuel(mile)
        return {
            "mile": round(mile, 2),
            "progress": round(mile / self.total, 4) if self.total else 1.0,
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "fuel_gallons": round(fuel, 2),
            "fuel_pct": round(100 * fuel / cap, 1) if cap else 0,
            "range_left_miles": round(fuel * self.mpg, 1),
            "spent": round(self.spent(mile), 2),
            "elapsed_hours": round(mile / self.mph, 3),
            "eta_hours": round((self.total - mile) / self.mph, 3),
            "next_stop": None
            if nxt is None
            else {"order": nxt["order"], "name": nxt["name"], "city": nxt["city"], "state": nxt["state"],
                  "miles_away": round(nxt["mile_marker"] - mile, 1), "price": nxt["price_per_gallon"]},
        }  # fmt: skip

    def stream(self, speed: float, mile: float, tick: float) -> Iterator[str]:
        route = self.plan["route"]
        yield _sse("start", {
            "start": route["start"]["label"], "finish": route["finish"]["label"], "distance_miles": self.total,
            "duration_hours": route["duration_hours"], "speed": speed, "from_mile": mile,
            "total_fuel_cost": self.summary["total_fuel_cost"], "stops": len(self.stops),
        })  # fmt: skip
        step = speed * (tick or 0.5)
        done = {s["order"] for s in self.stops if s["mile_marker"] < mile}  # passed before a resume
        while True:
            mile = min(self.total, mile + step)
            for s in self.stops:
                if s["order"] not in done and s["mile_marker"] <= mile:
                    done.add(s["order"])
                    yield _sse("refuel", {k: s[k] for k in REFUEL_FIELDS})
            yield _sse("tick", self.state(mile))
            if mile >= self.total:
                break
            if tick:
                time.sleep(tick)
        yield _sse("arrive", {"spent": round(self.spent(self.total), 2), "distance_miles": self.total})
