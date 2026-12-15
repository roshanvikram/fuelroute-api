"""Pure, vectorised geometry helpers shared by the stations and routing apps.

All distances are in statute miles. Points are mapped onto the unit sphere so that a
KD-tree's Euclidean (chord) distance is a monotonic proxy for great-circle distance.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344


def to_unit_vectors(lat: ArrayLike, lon: ArrayLike) -> NDArray[np.float64]:
    """Convert latitude/longitude in degrees to an ``(n, 3)`` array of unit vectors."""
    lat_r = np.radians(np.asarray(lat, dtype=np.float64))
    lon_r = np.radians(np.asarray(lon, dtype=np.float64))
    cos_lat = np.cos(lat_r)
    return np.column_stack((cos_lat * np.cos(lon_r), cos_lat * np.sin(lon_r), np.sin(lat_r)))


def miles_to_chord(miles: float | NDArray[np.float64]) -> float | NDArray[np.float64]:
    """Great-circle distance in miles -> chord length on the unit sphere."""
    return 2.0 * np.sin(np.asarray(miles) / (2.0 * EARTH_RADIUS_MILES))


def chord_to_miles(chord: float | NDArray[np.float64]) -> float | NDArray[np.float64]:
    """Chord length on the unit sphere -> great-circle distance in miles."""
    return 2.0 * EARTH_RADIUS_MILES * np.arcsin(np.clip(np.asarray(chord) / 2.0, 0.0, 1.0))


def haversine_miles(lat1: ArrayLike, lon1: ArrayLike, lat2: ArrayLike, lon2: ArrayLike) -> NDArray[np.float64]:
    """Element-wise great-circle distance in miles."""
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(a, dtype=np.float64)) for a in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def cumulative_distance(lat: NDArray[np.float64], lon: NDArray[np.float64]) -> NDArray[np.float64]:
    """Distance in miles from the first point to every point along a polyline."""
    if len(lat) == 0:
        return np.zeros(0)
    seg = haversine_miles(lat[:-1], lon[:-1], lat[1:], lon[1:])
    return np.concatenate(([0.0], np.cumsum(seg)))


def resample_polyline(
    lat: NDArray[np.float64], lon: NDArray[np.float64], spacing_miles: float
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    """Resample a polyline to (roughly) evenly spaced points.

    Returns ``(lat, lon, mile_marker)``. Interpolation is linear in lat/lon, which is
    accurate to metres at sub-mile spacing. The final vertex is always kept.
    """
    cum = cumulative_distance(lat, lon)
    total = float(cum[-1]) if len(cum) else 0.0
    if total == 0.0:
        return lat[:1].copy(), lon[:1].copy(), np.zeros(min(1, len(lat)))
    marks = np.arange(0.0, total, spacing_miles)
    marks = np.append(marks, total)
    # np.interp needs strictly increasing x; drop zero-length segments.
    keep = np.concatenate(([True], np.diff(cum) > 0))
    return np.interp(marks, cum[keep], lat[keep]), np.interp(marks, cum[keep], lon[keep]), marks


def decode_polyline(encoded: str, precision: int = 6) -> NDArray[np.float64]:
    """Decode a Google encoded polyline into an ``(n, 2)`` array of ``(lat, lon)``.

    Fully vectorised with numpy (no per-character Python loop), so decoding a
    cross-country OSRM geometry (~50k vertices) takes a few milliseconds.
    """
    if not encoded:
        return np.zeros((0, 2))
    raw = np.frombuffer(encoded.encode("ascii"), dtype=np.uint8).astype(np.int64) - 63
    is_last = raw < 0x20
    chunk = raw & 0x1F
    group = np.concatenate(([0], np.cumsum(is_last)[:-1]))
    starts = np.flatnonzero(np.concatenate(([True], is_last[:-1])))
    shift = (np.arange(raw.size) - starts[group]) * 5
    values = np.zeros(int(group[-1]) + 1, dtype=np.int64)
    np.add.at(values, group, chunk << shift)
    deltas = np.where(values & 1, ~(values >> 1), values >> 1)
    coords = np.cumsum(deltas.reshape(-1, 2), axis=0)
    return coords / (10.0**precision)
