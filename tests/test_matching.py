import numpy as np
import polyline
import pytest

from fuelroute.geo import haversine_miles
from routing.matching import build_route_geometry, match_stations
from stations.index import StationIndex

# A straight east-west road along latitude 40 from lon -100 to -98 (~106 miles).
ROAD = polyline.encode([(40.0, -100.0), (40.0, -99.0), (40.0, -98.0)], 6)
ROAD_MILES = float(haversine_miles(40.0, -100.0, 40.0, -98.0))


def index(rows):
    ids, lat, lon, price = zip(*rows, strict=True)
    return StationIndex.from_arrays(ids, lat, lon, price)


def test_geometry_rescaled_to_road_distance():
    geom = build_route_geometry(ROAD, ROAD_MILES * 1.1, 0.5)
    assert geom.total_miles == pytest.approx(ROAD_MILES * 1.1)
    assert np.all(np.diff(geom.miles) > 0)


def test_corridor_filtering_and_ordering():
    geom = build_route_geometry(ROAD, ROAD_MILES, 0.5)
    idx = index(
        [
            (1, 40.05, -98.5, 3.0),  # ~3.5 mi off-road, near the end
            (2, 40.00, -99.5, 3.2),  # on the road, ~26 mi in
            (3, 40.50, -99.0, 2.5),  # ~35 mi off-road: excluded
            (4, 39.95, -100.0, 3.1),  # at the start
        ]
    )
    cands = match_stations(geom, idx, corridor_miles=10)
    assert [c.station_id for c in cands] == [4, 2, 1]
    assert cands[0].mile_marker == pytest.approx(0.0, abs=0.5)
    assert cands[1].mile_marker == pytest.approx(ROAD_MILES / 4, abs=0.5)
    assert cands[2].detour_miles == pytest.approx(3.45, abs=0.2)
    assert all(c.detour_miles <= 10 for c in cands)


def test_identical_locations_collapse_to_cheapest():
    geom = build_route_geometry(ROAD, ROAD_MILES, 0.5)
    idx = index([(1, 40.0, -99.0, 3.5), (2, 40.0, -99.0, 3.1), (3, 40.0, -99.0, 3.3)])
    cands = match_stations(geom, idx, 10)
    assert [(c.station_id, c.price) for c in cands] == [(2, 3.1)]


def test_wider_corridor_finds_more():
    geom = build_route_geometry(ROAD, ROAD_MILES, 0.5)
    idx = index([(1, 40.2, -99.0, 3.0)])  # ~13.8 mi off-road
    assert match_stations(geom, idx, 10) == []
    assert len(match_stations(geom, idx, 20)) == 1


def test_empty_index():
    geom = build_route_geometry(ROAD, ROAD_MILES, 0.5)
    assert match_stations(geom, StationIndex.from_arrays([], [], [], []), 10) == []
