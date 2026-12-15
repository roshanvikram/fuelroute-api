import json

import polyline
import pytest
import requests
from django.test import override_settings

from routing.exceptions import (
    LocationNotFoundError,
    OutsideUSAError,
    RouteNotFoundError,
    UpstreamTimeoutError,
    UpstreamUnavailableError,
)
from routing.locations import resolve_location, split_city_state
from routing.providers import CallCounter, LatLon, ORSProvider, OSRMProvider, get_provider
from routing.service import get_route

OSRM = "https://osrm.test/route/v1/driving/"
CHI, STL = LatLon(41.85003, -87.65005), LatLon(38.62727, -90.19789)
LINE = polyline.encode([(41.85003, -87.65005), (40.0, -89.0), (38.62727, -90.19789)], 6)


def osrm_ok(distance_m=480_000.0, duration_s=17_000.0, geometry=LINE):
    return {"code": "Ok", "routes": [{"distance": distance_m, "duration": duration_s, "geometry": geometry}]}


def fast_osrm(**kw):
    return OSRMProvider("https://osrm.test", backoff=0, **kw)


def test_osrm_parses_route_and_counts_one_call(http):
    http.get(url=OSRM + "-87.650050,41.850030;-90.197890,38.627270", json=osrm_ok())
    counter = CallCounter()
    result = fast_osrm().route(CHI, STL, counter)
    assert counter.calls == 1
    assert result.distance_miles == pytest.approx(298.26, abs=0.01)
    assert result.duration_hours == pytest.approx(4.72, abs=0.01)
    assert result.polyline == LINE
    req = http.calls[0].request
    assert "overview=full" in req.url and "geometries=polyline6" in req.url and "steps=false" in req.url


def test_osrm_no_route_is_422(http):
    http.get(url=OSRM + "-87.650050,41.850030;-90.197890,38.627270", status=400, json={"code": "NoRoute"})
    with pytest.raises(RouteNotFoundError):
        fast_osrm().route(CHI, STL, CallCounter())


def test_osrm_retries_once_then_502(http):
    http.get(url=OSRM + "-87.650050,41.850030;-90.197890,38.627270", status=503)
    counter = CallCounter()
    with pytest.raises(UpstreamUnavailableError):
        fast_osrm().route(CHI, STL, counter)
    assert counter.calls == 2  # original + 1 retry


def test_osrm_retry_recovers(http):
    url = OSRM + "-87.650050,41.850030;-90.197890,38.627270"
    http.get(url=url, body=requests.ConnectionError("reset"))
    http.get(url=url, json=osrm_ok())
    counter = CallCounter()
    assert fast_osrm().route(CHI, STL, counter).distance_miles > 0
    assert counter.calls == 2


def test_osrm_timeout_is_504(http):
    http.get(url=OSRM + "-87.650050,41.850030;-90.197890,38.627270", body=requests.ReadTimeout("slow"))
    with pytest.raises(UpstreamTimeoutError):
        fast_osrm(retries=0).route(CHI, STL, CallCounter())


def test_osrm_connection_error_is_502(http):
    http.get(url=OSRM + "-87.650050,41.850030;-90.197890,38.627270", body=requests.ConnectionError("down"))
    with pytest.raises(UpstreamUnavailableError):
        fast_osrm(retries=0).route(CHI, STL, CallCounter())


def test_osrm_bad_json_is_502(http):
    http.get(url=OSRM + "-87.650050,41.850030;-90.197890,38.627270", body="<html>")
    with pytest.raises(UpstreamUnavailableError):
        fast_osrm().route(CHI, STL, CallCounter())


def test_ors_provider_normalises_precision(http):
    geom5 = polyline.encode([(41.85, -87.65), (38.63, -90.2)], 5)
    http.post(
        "https://ors.test/v2/directions/driving-car",
        json={"routes": [{"summary": {"distance": 480_000, "duration": 17_000}, "geometry": geom5}]},
    )
    result = ORSProvider("https://ors.test", "key", backoff=0).route(CHI, STL, CallCounter())
    assert polyline.decode(result.polyline, 6)[0] == pytest.approx((41.85, -87.65))
    body = json.loads(http.calls[0].request.body)
    assert body["coordinates"][0] == [CHI.lon, CHI.lat]
    assert http.calls[0].request.headers["Authorization"] == "key"


def test_ors_errors(http):
    with pytest.raises(UpstreamUnavailableError):
        ORSProvider("https://ors.test", "").route(CHI, STL, CallCounter())
    http.post("https://ors.test/v2/directions/driving-car", status=404, json={"error": {"code": 2010}})
    with pytest.raises(RouteNotFoundError):
        ORSProvider("https://ors.test", "k", backoff=0).route(CHI, STL, CallCounter())


def test_ors_bad_json(http):
    http.post("https://ors.test/v2/directions/driving-car", body="nope")
    with pytest.raises(UpstreamUnavailableError):
        ORSProvider("https://ors.test", "k", backoff=0).route(CHI, STL, CallCounter())


def test_provider_registry():
    assert get_provider().name == "osrm"
    with override_settings(ROUTING_PROVIDER="ors"):
        assert get_provider().name == "ors"
    with override_settings(ROUTING_PROVIDER="nope"), pytest.raises(ValueError):
        get_provider()


def test_get_route_caches(http):
    http.get(url=OSRM + "-87.650000,41.850000;-90.197900,38.627300", json=osrm_ok())
    c1, c2 = CallCounter(), CallCounter()
    _, hit1 = get_route(CHI, STL, c1)
    _, hit2 = get_route(LatLon(41.850001, -87.650002), STL, c2)  # rounds to the same key
    assert (hit1, hit2) == (False, True)
    assert (c1.calls, c2.calls) == (1, 0)
    assert len(http.calls) == 1


# --- location resolution --------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Chicago, IL", ("Chicago", "IL")),
        ("Chicago, Illinois", ("Chicago", "IL")),
        ("Chicago IL", ("Chicago", "IL")),
        ("Albany New York", ("Albany", "NY")),
        ("Chicago", ("Chicago", None)),
    ],
)
def test_split_city_state(text, expected):
    assert split_city_state(text) == expected


@pytest.mark.parametrize("query", ["Chicago, IL", "chicago il", "Chicago, Illinois, USA", "St. Louis, MO"])
def test_resolve_text_locally(gazetteer, query):
    counter = CallCounter()
    loc = resolve_location(query, counter)
    assert loc.source == "gazetteer" and counter.calls == 0


def test_resolve_city_without_state(gazetteer):
    assert resolve_location("Springfield").state == "MO"


def test_resolve_coordinates(gazetteer):
    loc = resolve_location(" 41.88 , -87.63 ")
    assert (loc.lat, loc.lon, loc.state, loc.source) == (41.88, -87.63, "IL", "coordinates")


@pytest.mark.parametrize("query", ["Toronto, ON", "Toronto, Ontario", "43.65,-79.38", "Tijuana, Mexico", "10,10"])
def test_non_us_inputs_rejected(gazetteer, query):
    with pytest.raises(OutsideUSAError):
        resolve_location(query)


@pytest.mark.parametrize("query", ["", "   ", "95,10"])
def test_invalid_inputs(gazetteer, query):
    with pytest.raises(LocationNotFoundError):
        resolve_location(query)


def test_nominatim_fallback_and_cache(gazetteer, http):
    http.get("https://nominatim.test/search", json=[{"lat": "41.9", "lon": "-87.7", "display_name": "Somewhere, IL"}])
    c1, c2 = CallCounter(), CallCounter()
    loc = resolve_location("1600 Some Street, Somewhere, IL", c1)
    again = resolve_location("1600 Some Street, Somewhere, IL", c2)
    assert loc.source == "nominatim" and loc.state == "IL" and again == loc
    assert (c1.calls, c2.calls) == (1, 0)
    req = http.calls[0].request
    assert "countrycodes=us" in req.url and "FuelRoute" in req.headers["User-Agent"]


def test_nominatim_no_result(gazetteer, http):
    http.get("https://nominatim.test/search", json=[])
    with pytest.raises(LocationNotFoundError):
        resolve_location("Nowhereville, TX")


def test_nominatim_down(gazetteer, http):
    http.get("https://nominatim.test/search", status=503)
    with pytest.raises(UpstreamUnavailableError):
        resolve_location("Nowhereville, TX")
