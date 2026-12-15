"""Match stations to a route corridor using the in-memory KD-tree (no DB access)."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import chain

import numpy as np
from numpy.typing import NDArray
from scipy.spatial import cKDTree

from fuelroute.geo import chord_to_miles, decode_polyline, miles_to_chord, resample_polyline, to_unit_vectors
from stations.index import StationIndex


@dataclass(frozen=True, slots=True)
class RouteGeometry:
    """Route resampled to evenly spaced points with mile markers along the road."""

    lat: NDArray[np.float64]
    lon: NDArray[np.float64]
    miles: NDArray[np.float64]

    @property
    def total_miles(self) -> float:
        return float(self.miles[-1]) if len(self.miles) else 0.0


@dataclass(frozen=True, slots=True)
class Candidate:
    """A station inside the corridor, positioned along the route."""

    station_id: int
    mile_marker: float
    detour_miles: float
    price: float
    lat: float
    lon: float


def build_route_geometry(encoded: str, road_miles: float, spacing_miles: float) -> RouteGeometry:
    """Decode a polyline6 and resample it every ``spacing_miles``.

    Mile markers are rescaled so the last point equals the provider's road distance
    (the polyline's great-circle length is a fraction of a percent shorter).
    """
    coords = decode_polyline(encoded, precision=6)
    lat, lon, miles = resample_polyline(coords[:, 0], coords[:, 1], spacing_miles)
    if miles[-1] > 0 and road_miles > 0:
        miles = miles * (road_miles / miles[-1])
    return RouteGeometry(lat, lon, miles)


def match_stations(geometry: RouteGeometry, index: StationIndex, corridor_miles: float) -> list[Candidate]:
    """Stations within ``corridor_miles`` of the route, sorted by mile marker then price.

    1. One vectorised ``query_ball_point`` of all route points against the station tree
       gives the candidate set.
    2. A small tree over the route points gives each candidate's nearest route point,
       i.e. its mile marker and how far off the road it is.
    3. Stations sharing identical coordinates (same city centroid) collapse to the
       cheapest one: they are interchangeable for planning.
    """
    if index.tree is None or len(geometry.lat) == 0:
        return []
    route_xyz = to_unit_vectors(geometry.lat, geometry.lon)
    hits = index.tree.query_ball_point(route_xyz, r=float(miles_to_chord(corridor_miles)), return_sorted=False)
    idx = np.unique(np.fromiter(chain.from_iterable(hits), dtype=np.int64))
    if idx.size == 0:
        return []
    station_xyz = to_unit_vectors(index.lat[idx], index.lon[idx])
    chord, nearest = cKDTree(route_xyz).query(station_xyz)
    detour = chord_to_miles(chord)
    miles = geometry.miles[nearest]
    prices = index.prices[idx]

    # cheapest per identical location: sort by (lat, lon, price) and keep first of each group
    order = np.lexsort((prices, index.lon[idx], index.lat[idx]))
    lat_s, lon_s = index.lat[idx][order], index.lon[idx][order]
    first = np.ones(order.size, dtype=bool)
    first[1:] = (lat_s[1:] != lat_s[:-1]) | (lon_s[1:] != lon_s[:-1])
    keep = order[first]

    keep = keep[np.lexsort((prices[keep], miles[keep]))]
    return [
        Candidate(
            station_id=int(index.ids[idx[k]]),
            mile_marker=float(miles[k]),
            detour_miles=float(detour[k]),
            price=float(prices[k]),
            lat=float(index.lat[idx[k]]),
            lon=float(index.lon[idx[k]]),
        )
        for k in keep
    ]
