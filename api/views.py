"""HTTP layer: thin views over ``routing.planner``."""

from __future__ import annotations

from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics, serializers
from rest_framework.renderers import JSONRenderer, TemplateHTMLRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from routing.planner import plan_trip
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


def _plan(request: Request, data) -> dict:
    ser = RouteRequestSerializer(data=data)
    ser.is_valid(raise_exception=True)
    trip = ser.to_trip_request()
    body = plan_trip(trip)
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
