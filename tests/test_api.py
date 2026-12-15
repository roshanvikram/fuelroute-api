"""End-to-end API tests. OSRM is mocked: tests never touch the network."""

import itertools
import re
from decimal import Decimal

import polyline
import pytest
import requests
from django.test import override_settings
from rest_framework.test import APIClient

from stations.models import FuelStation

# Chicago -> (40.0, -89.0) -> Saint Louis, ~300 miles of road.
PATH = [(41.85003, -87.65005), (40.0, -89.0), (38.62727, -90.19789)]
LINE = polyline.encode(PATH, 6)
OSRM_RE = re.compile(r"https://osrm\.test/route/v1/driving/.*")


def osrm_body(distance_miles=300.0):
    return {
        "code": "Ok",
        "routes": [{"distance": distance_miles * 1609.344, "duration": 18000, "geometry": LINE}],
    }


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def stations(db, gazetteer):
    rows = [
        (1, "START CHEAP", 41.86, -87.66, "3.100"),
        (2, "START PRICEY", 41.84, -87.64, "3.900"),
        (3, "MIDWAY", 40.0, -89.0, "2.900"),
        (4, "NEAR END", 38.70, -90.15, "3.500"),
        (5, "FAR AWAY", 45.0, -100.0, "1.000"),
    ]
    for opis, name, lat, lon, price in rows:
        FuelStation.objects.create(
            opis_id=opis, name=name, address="I-55", city="Town", state="IL", price=Decimal(price),
            lat=lat, lon=lon, geocode_source="gazetteer_exact",
        )  # fmt: skip


def post(client, **data):
    return client.post("/api/v1/route/", {"start": "Chicago, IL", "finish": "St. Louis, MO", **data}, format="json")


def test_route_success_shape_and_invariants(client, stations, http):
    http.get(OSRM_RE, json=osrm_body())
    resp = post(client, stop_penalty=0)
    assert resp.status_code == 200, resp.json()
    body = resp.json()
    assert set(body) == {"route", "fuel_stops", "summary", "assumptions", "map_url", "meta"}
    assert body["route"]["distance_miles"] == pytest.approx(300.0)
    assert body["route"]["geojson"]["geometry"]["type"] == "LineString"
    assert body["meta"]["routing_api_calls"] == 1 and body["meta"]["cache_hit"] is False
    names = [s["name"] for s in body["fuel_stops"]]
    assert names == ["START CHEAP", "MIDWAY"]  # FAR AWAY is outside the corridor
    assert [s["order"] for s in body["fuel_stops"]] == [1, 2]
    summary = body["summary"]
    assert summary["total_fuel_cost"] == pytest.approx(sum(s["cost"] for s in body["fuel_stops"]), abs=0.02)
    for s in body["fuel_stops"]:
        assert s["fuel_on_arrival_gallons"] + s["gallons_purchased"] <= 50 + 1e-6
    # empty start at the first station: gallons = (distance - first mile marker) / mpg
    first_mile = body["fuel_stops"][0]["mile_marker"]
    assert summary["total_gallons"] == pytest.approx((300 - first_mile) / 10, abs=0.05)
    assert summary["naive_cost_comparison"] >= summary["total_fuel_cost"]
    assert body["map_url"].startswith("/api/v1/route/map/?start=Chicago")


def test_legs_never_exceed_range(client, stations, http):
    http.get(OSRM_RE, json=osrm_body())
    body = post(client, max_range_miles=200).json()
    marks = [0.0] + [s["mile_marker"] for s in body["fuel_stops"]] + [body["route"]["distance_miles"]]
    assert all(b - a <= 200 + 1e-6 for a, b in itertools.pairwise(marks[1:]))


def test_second_request_is_cache_hit_with_zero_calls(client, stations, http):
    http.get(OSRM_RE, json=osrm_body())
    first = post(client).json()
    second = post(client).json()
    assert first["meta"]["routing_api_calls"] == 1
    assert second["meta"]["routing_api_calls"] == 0 and second["meta"]["cache_hit"] is True
    assert len(http.calls) == 1
    assert second["summary"] == first["summary"]


def test_get_with_query_params(client, stations, http):
    http.get(OSRM_RE, json=osrm_body())
    resp = client.get("/api/v1/route/", {"start": "Chicago, IL", "finish": "38.62727,-90.19789", "mpg": 8})
    assert resp.status_code == 200
    assert resp.json()["summary"]["mpg"] == 8


def test_start_full_needs_no_purchase_on_short_trip(client, stations, http):
    http.get(OSRM_RE, json=osrm_body())
    body = post(client, start_fuel_fraction=1).json()
    assert body["fuel_stops"] == [] and body["summary"]["total_fuel_cost"] == 0
    assert body["summary"]["fuel_at_destination_gallons"] == pytest.approx(20.0)


def test_include_detour_flag_echoed(client, stations, http):
    http.get(OSRM_RE, json=osrm_body())
    assert post(client, include_detour=True).json()["summary"]["include_detour"] is True


def test_non_us_input_is_400(client, stations):
    resp = post(client, start="Toronto, ON")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "outside_usa"


def test_validation_errors_are_400_with_envelope(client, stations):
    resp = post(client, mpg=0, finish="")
    err = resp.json()["error"]
    assert resp.status_code == 400 and err["code"] == "validation_error"
    assert {"mpg", "finish"} <= set(err["details"])
    assert post(client, finish="chicago, il").status_code == 400  # same as start


def test_infeasible_is_422_with_gap(client, stations, http):
    http.get(OSRM_RE, json=osrm_body())
    resp = post(client, max_range_miles=100)
    err = resp.json()["error"]
    assert resp.status_code == 422 and err["code"] == "infeasible_route"
    assert err["details"]["gap_miles"] > 100
    assert {"lat", "lon"} <= set(err["details"]["gap_start"])


def test_no_route_is_422(client, stations, http):
    http.get(OSRM_RE, status=400, json={"code": "NoRoute", "message": "Impossible route"})
    resp = post(client)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "route_not_found"


@override_settings(ROUTING_RETRIES=0)
def test_provider_down_is_502(client, stations, http):
    from routing.providers import _build

    _build.cache_clear()
    http.get(OSRM_RE, body=requests.ConnectionError("down"))
    resp = post(client)
    _build.cache_clear()
    assert resp.status_code == 502 and resp.json()["error"]["code"] == "upstream_unavailable"


@override_settings(ROUTING_RETRIES=0)
def test_provider_timeout_is_504(client, stations, http):
    from routing.providers import _build

    _build.cache_clear()
    http.get(OSRM_RE, body=requests.ReadTimeout("slow"))
    resp = post(client)
    _build.cache_clear()
    assert resp.status_code == 504 and resp.json()["error"]["code"] == "upstream_timeout"


def test_map_page_renders_route_and_stops(client, stations, http):
    http.get(OSRM_RE, json=osrm_body())
    resp = client.get("/api/v1/route/map/", {"start": "Chicago, IL", "finish": "St. Louis, MO", "stop_penalty": 0})
    html = resp.content.decode()
    assert resp.status_code == 200 and resp["Content-Type"].startswith("text/html")
    assert "leaflet" in html and 'id="plan-data"' in html
    assert "START CHEAP" in html and "MIDWAY" in html
    assert "Routing calls this request: 1" in html


def test_map_page_error_is_html(client, stations):
    resp = client.get("/api/v1/route/map/", {"start": "Toronto, ON", "finish": "St. Louis, MO"})
    assert resp.status_code == 400 and b"Could not plan this route" in resp.content


def test_stations_listing_filters_and_paginates(client, stations):
    body = client.get("/api/v1/stations/", {"state": "il", "max_price": "3.2"}).json()
    assert body["count"] == 3
    assert body["results"][0]["name"] == "FAR AWAY"  # sorted by price
    assert client.get("/api/v1/stations/", {"min_price": "3.5", "city": "town"}).json()["count"] == 2
    bad = client.get("/api/v1/stations/", {"max_price": "cheap"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "validation_error"


def test_health(client, stations):
    body = client.get("/api/v1/health/").json()
    assert body["status"] == "ok" and body["stations"] == 5 and body["index_size"] == 5


def test_health_degraded_when_empty(client, db):
    assert client.get("/api/v1/health/").json()["status"] == "degraded"


def test_unknown_url_is_json_404(client, db):
    resp = client.get("/api/v1/nope/")
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "not_found"


def test_method_not_allowed_envelope(client, db):
    resp = client.delete("/api/v1/route/")
    assert resp.status_code == 405 and resp.json()["error"]["code"] == "method_not_allowed"


def test_throttling_envelope(client, stations, http, settings):
    from rest_framework.throttling import ScopedRateThrottle

    http.get(OSRM_RE, json=osrm_body())
    old = ScopedRateThrottle.THROTTLE_RATES
    ScopedRateThrottle.THROTTLE_RATES = {"route": "1/min"}
    try:
        assert post(client).status_code == 200
        resp = post(client)
    finally:
        ScopedRateThrottle.THROTTLE_RATES = old
    assert resp.status_code == 429 and resp.json()["error"]["code"] == "throttled"


def test_openapi_schema_and_docs(client, db):
    schema = client.get("/api/schema/")
    assert schema.status_code == 200 and b"/api/v1/route/" in schema.content
    assert client.get("/api/docs/").status_code == 200


def test_unhandled_error_is_500_envelope(client, stations, monkeypatch):
    import api.views

    def boom(_trip):
        raise RuntimeError("bug")

    monkeypatch.setattr(api.views, "plan_trip", boom)
    resp = post(client)
    assert resp.status_code == 500 and resp.json()["error"]["code"] == "internal_error"


def test_home_page_is_the_web_app(client, db):
    resp = client.get("/")
    html = resp.content.decode()
    assert resp.status_code == 200 and resp["Content-Type"].startswith("text/html")
    assert 'id="form"' in html and "js/app/planner" in html and "leaflet" in html


def test_places_autocomplete(client, gazetteer):
    body = client.get("/api/v1/places/", {"q": "spring"}).json()
    assert [p["label"] for p in body] == ["Springfield, MO", "Springfield, IL"]
    assert client.get("/api/v1/places/", {"q": "spring, il"}).json()[0]["state"] == "IL"
    assert client.get("/api/v1/places/", {"q": "c"}).json() == []
    assert len(client.get("/api/v1/places/", {"q": "spring", "limit": "1"}).json()) == 1


def test_stats(client, stations):
    body = client.get("/api/v1/stats/").json()
    assert body["stations"] == 5 and body["states"] == 1
    assert body["min_price"] == 1.0 and body["max_price"] == 3.9


def test_station_points(client, stations):
    body = client.get("/api/v1/stations/points/").json()
    assert body["fields"][:4] == ["id", "lat", "lon", "price"] and len(body["rows"]) == 5
    assert len(client.get("/api/v1/stations/points/", {"sample": "2"}).json()["rows"]) == 2
    assert len(client.get("/api/v1/stations/points/", {"max_price": "3.0", "state": "il"}).json()["rows"]) == 2
    assert len(client.get("/api/v1/stations/points/", {"sample": "x"}).json()["rows"]) == 5


@pytest.mark.parametrize(
    ("path", "marker"),
    [("/", "Route planner"), ("/stations/", "Station explorer"), ("/about/", "How FuelRoute finds")],
)
def test_website_pages_render(client, path, marker):
    resp = client.get(path)
    html = resp.content.decode()
    assert resp.status_code == 200 and marker in html
    assert 'property="og:image"' in html
    # all behaviour lives in static modules: no inline <script> bodies
    assert "<script>" not in html


def test_planner_page_sets_csrf_cookie(client):
    assert "csrftoken" in client.get("/").cookies


def test_favicon_redirects_to_static_icon(client):
    resp = client.get("/favicon.ico")
    assert resp.status_code == 301 and resp["Location"].endswith("img/favicon.svg")
