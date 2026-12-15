"""Request validation and response documentation serializers."""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from routing.planner import TripRequest
from stations.models import FuelStation

D = settings.FUEL_DEFAULTS


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(
        max_length=200, trim_whitespace=True, help_text='"City, ST" (e.g. "Chicago, IL") or "lat,lon".'
    )
    finish = serializers.CharField(max_length=200, trim_whitespace=True, help_text="Same format as start.")
    max_range_miles = serializers.FloatField(
        default=D["max_range_miles"], min_value=50, max_value=3000, help_text="Range on a full tank."
    )
    mpg = serializers.FloatField(default=D["mpg"], min_value=1, max_value=150, help_text="Fuel economy.")
    corridor_miles = serializers.FloatField(
        default=D["corridor_miles"], min_value=0.5, max_value=50, help_text="Max distance of a station from the road."
    )
    start_fuel_fraction = serializers.FloatField(
        default=D["start_fuel_fraction"], min_value=0, max_value=1, help_text="0 = start empty, 1 = start full."
    )
    include_detour = serializers.BooleanField(
        default=D["include_detour"], help_text="Rank stations by price including the fuel burned on the detour."
    )

    stop_penalty = serializers.FloatField(
        default=D["stop_penalty"],
        min_value=0,
        max_value=500,
        help_text="USD cost attributed to each stop (driver time). 0 = pure fuel-cost optimum.",
    )

    def validate(self, attrs: dict) -> dict:
        if attrs["start"].strip().lower() == attrs["finish"].strip().lower():
            raise serializers.ValidationError({"finish": "Finish must differ from start."})
        return attrs

    def to_trip_request(self) -> TripRequest:
        return TripRequest(**self.validated_data)


class LocationSerializer(serializers.Serializer):
    query = serializers.CharField()
    label = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    state = serializers.CharField(allow_null=True)
    resolved_by = serializers.ChoiceField(choices=["coordinates", "gazetteer", "nominatim"])


class RouteInfoSerializer(serializers.Serializer):
    start = LocationSerializer()
    finish = LocationSerializer()
    distance_miles = serializers.FloatField()
    duration_hours = serializers.FloatField()
    polyline = serializers.CharField(help_text="Google encoded polyline, precision 6 (full resolution).")
    polyline_precision = serializers.IntegerField()
    geojson = serializers.JSONField(help_text="GeoJSON Feature (LineString), resampled every ~1 mile.")


class FuelStopSerializer(serializers.Serializer):
    order = serializers.IntegerField()
    station_id = serializers.IntegerField()
    opis_id = serializers.IntegerField()
    name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    price_per_gallon = serializers.FloatField()
    mile_marker = serializers.FloatField()
    detour_miles = serializers.FloatField()
    gallons_purchased = serializers.FloatField()
    cost = serializers.FloatField()
    fuel_on_arrival_gallons = serializers.FloatField()


class SummarySerializer(serializers.Serializer):
    total_fuel_cost = serializers.FloatField()
    total_gallons = serializers.FloatField()
    number_of_stops = serializers.IntegerField()
    average_price_paid = serializers.FloatField(allow_null=True)
    mpg = serializers.FloatField()
    max_range_miles = serializers.FloatField()
    tank_capacity_gallons = serializers.FloatField()
    start_fuel_gallons = serializers.FloatField()
    fuel_at_destination_gallons = serializers.FloatField()
    fuel_consumed_gallons = serializers.FloatField()
    stop_penalty = serializers.FloatField()
    pure_fuel_optimum_cost = serializers.FloatField()
    pure_fuel_optimum_stops = serializers.IntegerField()
    naive_cost_comparison = serializers.FloatField()
    savings_vs_naive = serializers.FloatField()
    corridor_miles = serializers.FloatField()
    include_detour = serializers.BooleanField()


class MetaSerializer(serializers.Serializer):
    routing_api_calls = serializers.IntegerField()
    geocoding_api_calls = serializers.IntegerField()
    cache_hit = serializers.BooleanField()
    provider = serializers.CharField()
    candidate_stations = serializers.IntegerField()
    timings_ms = serializers.DictField(child=serializers.FloatField())
    compute_ms = serializers.FloatField()
    total_ms = serializers.FloatField()


class RouteResponseSerializer(serializers.Serializer):
    route = RouteInfoSerializer()
    fuel_stops = FuelStopSerializer(many=True)
    summary = SummarySerializer()
    assumptions = serializers.ListField(child=serializers.CharField())
    map_url = serializers.CharField()
    meta = MetaSerializer()


class ErrorDetailSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.JSONField()


class ErrorSerializer(serializers.Serializer):
    error = ErrorDetailSerializer()


class StationSerializer(serializers.ModelSerializer):
    price = serializers.DecimalField(max_digits=9, decimal_places=3, coerce_to_string=False)

    class Meta:
        model = FuelStation
        fields = ["id", "opis_id", "name", "address", "city", "state", "price", "lat", "lon", "geocode_source"]


class StationFilterSerializer(serializers.Serializer):
    state = serializers.CharField(required=False, min_length=2, max_length=2)
    city = serializers.CharField(required=False, max_length=80)
    min_price = serializers.DecimalField(required=False, max_digits=6, decimal_places=3, min_value=0)
    max_price = serializers.DecimalField(required=False, max_digits=6, decimal_places=3, min_value=0)
