"""US Census batch geocoder: free, keyless, last-resort fallback used only at load time."""

from __future__ import annotations

import csv
import io
import logging

import requests

from .loader import StationRow

logger = logging.getLogger(__name__)

CENSUS_BATCH_URL = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"
MAX_BATCH = 10_000


def census_batch_geocode(rows: list[StationRow], *, timeout: float = 60.0) -> dict[int, tuple[float, float]]:
    """Geocode rows via the Census batch API. Returns ``{row_index: (lat, lon)}`` for matches."""
    results: dict[int, tuple[float, float]] = {}
    for offset in range(0, len(rows), MAX_BATCH):
        chunk = rows[offset : offset + MAX_BATCH]
        buf = io.StringIO()
        writer = csv.writer(buf)
        for i, row in enumerate(chunk, start=offset):
            writer.writerow([i, row.address, row.city, row.state, ""])
        resp = requests.post(
            CENSUS_BATCH_URL,
            files={"addressFile": ("stations.csv", buf.getvalue(), "text/csv")},
            data={"benchmark": "Public_AR_Current"},
            timeout=timeout,
        )
        resp.raise_for_status()
        results.update(parse_census_response(resp.text))
    logger.info("Census geocoder matched %d of %d rows", len(results), len(rows))
    return results


def parse_census_response(text: str) -> dict[int, tuple[float, float]]:
    """Parse the Census batch CSV response (coordinates are ``"lon,lat"``)."""
    out: dict[int, tuple[float, float]] = {}
    for rec in csv.reader(io.StringIO(text)):
        if len(rec) >= 6 and rec[2] == "Match" and rec[5]:
            lon, lat = (float(v) for v in rec[5].split(","))
            out[int(rec[0])] = (lat, lon)
    return out
