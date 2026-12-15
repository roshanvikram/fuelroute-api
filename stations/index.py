"""In-memory spatial index over all geocoded stations.

Built once per process (lazily, or eagerly from ``wsgi.py``) so a route request runs
zero DB queries until it fetches the handful of chosen stops.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.spatial import cKDTree

from fuelroute.geo import to_unit_vectors

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StationIndex:
    """Parallel numpy arrays plus a KD-tree on unit-sphere coordinates."""

    ids: NDArray[np.int64]
    lat: NDArray[np.float64]
    lon: NDArray[np.float64]
    prices: NDArray[np.float64]
    tree: cKDTree | None

    def __len__(self) -> int:
        return len(self.ids)

    @classmethod
    def from_arrays(cls, ids, lat, lon, prices) -> StationIndex:
        ids = np.asarray(ids, dtype=np.int64)
        lat = np.asarray(lat, dtype=np.float64)
        lon = np.asarray(lon, dtype=np.float64)
        prices = np.asarray(prices, dtype=np.float64)
        tree = cKDTree(to_unit_vectors(lat, lon)) if len(ids) else None
        return cls(ids=ids, lat=lat, lon=lon, prices=prices, tree=tree)


_index: StationIndex | None = None
_lock = threading.Lock()


def build_station_index() -> StationIndex:
    """Read all geocoded stations from the DB (one query) and build the index."""
    from .models import FuelStation

    start = time.perf_counter()
    rows = list(
        FuelStation.objects.filter(lat__isnull=False, lon__isnull=False).values_list("id", "lat", "lon", "price")
    )
    if rows:
        ids, lat, lon, prices = zip(*rows, strict=True)
        index = StationIndex.from_arrays(ids, lat, lon, [float(p) for p in prices])
    else:
        index = StationIndex.from_arrays([], [], [], [])
    logger.info("Station index built: %d stations in %.1f ms", len(index), (time.perf_counter() - start) * 1000)
    return index


def get_station_index() -> StationIndex:
    """Process-wide index (thread-safe lazy initialisation)."""
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                _index = build_station_index()
    return _index


def is_index_loaded() -> bool:
    return _index is not None


def reset_station_index() -> None:
    """Drop the cached index so the next request rebuilds it (after a reload, or in tests)."""
    global _index
    with _lock:
        _index = None
