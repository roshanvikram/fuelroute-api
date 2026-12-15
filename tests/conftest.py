"""Shared fixtures. Tests never touch the network: ``responses`` blocks real HTTP."""

from __future__ import annotations

import pytest
import responses as responses_lib

from stations.gazetteer import Gazetteer, set_gazetteer
from stations.index import reset_station_index

PLACES = [
    # key, name, state, country, lat, lon, population
    ("CHICAGO", "Chicago", "IL", "US", 41.85003, -87.65005, 2_700_000),
    ("SPRINGFIELD", "Springfield", "IL", "US", 39.80172, -89.64371, 116_000),
    ("SPRINGFIELD", "Springfield", "MO", "US", 37.21533, -93.29824, 166_000),
    ("SAINT LOUIS", "Saint Louis", "MO", "US", 38.62727, -90.19789, 300_000),
    ("MCCALLA", "McCalla", "AL", "US", 33.32, -87.03, 1000),
    ("WEST DUNDEE", "West Dundee", "IL", "US", 42.098, -88.282, 7000),
    ("EAST DUNDEE", "East Dundee", "IL", "US", 42.099, -88.271, 3000),
    ("NEW YORK CITY", "New York City", "NY", "US", 40.71427, -74.00597, 8_000_000),
    ("NEW YORK", "New York", "NY", "US", 40.71427, -74.00597, 8_000_000),
    ("LOS ANGELES", "Los Angeles", "CA", "US", 34.05223, -118.24368, 3_900_000),
    ("AUSTIN", "Austin", "TX", "US", 30.26715, -97.74306, 960_000),
    ("HOUSTON", "Houston", "TX", "US", 29.76328, -95.36327, 2_300_000),
    ("BIG CABIN", "Big Cabin", "OK", "US", 36.53812, -95.22080, 250),
    ("TOMAH", "Tomah", "WI", "US", 43.98135, -90.50402, 9000),
    ("GILA BEND", "Gila Bend", "AZ", "US", 32.94783, -112.71683, 1900),
    ("TORONTO", "Toronto", "ON", "CA", 43.70011, -79.4163, 2_600_000),
    ("TIJUANA", "Tijuana", "02", "MX", 32.5027, -117.00371, 1_300_000),
]


def make_gazetteer(places=PLACES) -> Gazetteer:
    keys = ["key", "name", "state", "country", "lat", "lon", "population"]
    return Gazetteer([dict(zip(keys, map(str, p), strict=True)) for p in places])


@pytest.fixture
def gazetteer():
    gaz = make_gazetteer()
    set_gazetteer(gaz)
    yield gaz
    set_gazetteer(None)


@pytest.fixture(autouse=True)
def _isolation():
    """Fresh cache + station index per test, and fail on any unmocked HTTP call."""
    from django.core.cache import cache

    cache.clear()
    reset_station_index()
    with responses_lib.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps
    reset_station_index()


@pytest.fixture
def http(_isolation):
    """The active ``responses`` mock, for registering fake HTTP endpoints."""
    return _isolation
