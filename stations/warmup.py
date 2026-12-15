"""Process warm-up: build in-memory indexes before the first request."""

from __future__ import annotations

import gc
import logging
import time

logger = logging.getLogger(__name__)


def warm_up() -> None:
    """Load the station KD-tree and gazetteer, then freeze them out of the GC.

    The gazetteer holds ~200k long-lived objects; without ``gc.freeze()`` the first
    full collection during a request walks all of them (~60 ms pause).
    """
    from .gazetteer import get_gazetteer
    from .index import get_station_index

    t0 = time.perf_counter()
    get_station_index()
    get_gazetteer().nearest(39.8, -98.6)  # loads names and builds the place KD-tree
    gc.collect()
    gc.freeze()
    logger.info("Warm-up done in %.0f ms", (time.perf_counter() - t0) * 1000)
