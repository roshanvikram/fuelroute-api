"""Pure functions that turn the raw OPIS CSV into clean, deduplicated, geocoded rows.

No Django imports: the management command handles persistence, which keeps this
module trivially unit-testable.
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .gazetteer import Gazetteer
from .normalize import clean_text, is_us_state, normalize_place_name, normalize_state

logger = logging.getLogger(__name__)

COLUMN_MAP = {
    "opis_id": "OPIS Truckstop ID",
    "name": "Truckstop Name",
    "address": "Address",
    "city": "City",
    "state": "State",
    "rack_id": "Rack ID",
    "price": "Retail Price",
}


@dataclass(slots=True)
class StationRow:
    """One cleaned station record."""

    opis_id: int
    name: str
    address: str
    city: str
    state: str
    rack_id: int | None
    price: Decimal
    alternate_names: list[str] = field(default_factory=list)
    lat: float | None = None
    lon: float | None = None
    geocode_source: str = "none"
    geocode_confidence: float = 0.0

    @property
    def key(self) -> tuple[int, str, str]:
        """Identity used for de-duplication and upserts."""
        return (self.opis_id, normalize_place_name(self.city), self.state)


@dataclass(slots=True)
class LoadReport:
    """Counts produced while loading, printed by the management command."""

    total_rows: int = 0
    invalid_rows: int = 0
    non_us_rows: int = 0
    us_rows: int = 0
    duplicates_merged: int = 0
    unique_stations: int = 0
    geocoded_exact: int = 0
    geocoded_fuzzy: int = 0
    geocoded_census: int = 0
    unmatched: int = 0

    @property
    def geocoded(self) -> int:
        return self.geocoded_exact + self.geocoded_fuzzy + self.geocoded_census

    @property
    def geocoded_pct(self) -> float:
        return 100.0 * self.geocoded / self.unique_stations if self.unique_stations else 0.0


def _title(value: str) -> str:
    """Title-case a city while keeping short tokens like 'Mc' readable."""
    return " ".join(word.capitalize() for word in value.split())


def parse_rows(lines: Iterable[dict[str, str]], report: LoadReport) -> list[StationRow]:
    """Parse and normalise raw CSV dict rows; invalid rows are counted and skipped."""
    rows: list[StationRow] = []
    for raw in lines:
        report.total_rows += 1
        try:
            rack = clean_text(raw[COLUMN_MAP["rack_id"]])
            row = StationRow(
                opis_id=int(clean_text(raw[COLUMN_MAP["opis_id"]])),
                name=clean_text(raw[COLUMN_MAP["name"]]),
                address=clean_text(raw[COLUMN_MAP["address"]]),
                city=_title(clean_text(raw[COLUMN_MAP["city"]])),
                state=normalize_state(raw[COLUMN_MAP["state"]]),
                rack_id=int(rack) if rack else None,
                price=Decimal(clean_text(raw[COLUMN_MAP["price"]])).quantize(Decimal("0.000001")),
            )
        except (KeyError, ValueError, InvalidOperation):
            report.invalid_rows += 1
            logger.warning("Skipping invalid row: %r", raw)
            continue
        if row.price <= 0 or not row.city:
            report.invalid_rows += 1
            continue
        rows.append(row)
    return rows


def filter_us(rows: list[StationRow], report: LoadReport) -> list[StationRow]:
    """Keep only the 50 states + DC (drops Canadian provinces)."""
    kept = [r for r in rows if is_us_state(r.state)]
    report.non_us_rows = len(rows) - len(kept)
    report.us_rows = len(kept)
    return kept


def dedupe(rows: list[StationRow], report: LoadReport) -> list[StationRow]:
    """Merge rows sharing OPIS ID + city + state, keeping the lowest price.

    The other names (e.g. ``PILOT #1243`` vs ``PILOT TRAVEL CENTER #1243``) are kept
    in ``alternate_names``; the longest, most descriptive name becomes the main name.
    """
    merged: dict[tuple[int, str, str], StationRow] = {}
    for row in rows:
        current = merged.get(row.key)
        if current is None:
            merged[row.key] = row
            continue
        names = {current.name, row.name, *current.alternate_names}
        if row.price < current.price:
            row.alternate_names = current.alternate_names
            merged[row.key] = row
            current = row
        current.name = max(names, key=lambda n: (len(n), n))
        current.alternate_names = sorted(names - {current.name})
    report.duplicates_merged = len(rows) - len(merged)
    report.unique_stations = len(merged)
    logger.info("Merged %d duplicate rows into %d unique stations", report.duplicates_merged, len(merged))
    return sorted(merged.values(), key=lambda r: r.key)


BatchGeocoder = Callable[[list[StationRow]], dict[int, tuple[float, float]]]


def geocode(
    rows: list[StationRow],
    gazetteer: Gazetteer,
    report: LoadReport,
    batch_geocoder: BatchGeocoder | None = None,
) -> list[StationRow]:
    """Attach coordinates: gazetteer exact -> gazetteer fuzzy -> optional batch geocoder.

    ``batch_geocoder`` receives the still-unmatched rows and returns ``{index: (lat, lon)}``
    keyed by position in the list it was given.
    """
    pending: list[StationRow] = []
    for row in rows:
        match = gazetteer.lookup(row.city, row.state)
        if match is None:
            pending.append(row)
            continue
        row.lat, row.lon = match.place.lat, match.place.lon
        row.geocode_source, row.geocode_confidence = match.source, match.confidence
        if match.source == "gazetteer_exact":
            report.geocoded_exact += 1
        else:
            report.geocoded_fuzzy += 1
            logger.info("Fuzzy geocode %s, %s -> %s (%.2f)", row.city, row.state, match.place.name, match.confidence)
    if pending and batch_geocoder is not None:
        try:
            found = batch_geocoder(pending)
        except Exception:  # network fallback must never break the offline load
            logger.warning("Batch geocoder failed; continuing without it", exc_info=True)
            found = {}
        for idx, (lat, lon) in found.items():
            row = pending[idx]
            row.lat, row.lon = lat, lon
            row.geocode_source, row.geocode_confidence = "census", 0.9
            report.geocoded_census += 1
    report.unmatched = sum(1 for r in rows if r.lat is None)
    return rows


def load_csv(
    path: Path, gazetteer: Gazetteer, batch_geocoder: BatchGeocoder | None = None
) -> tuple[list[StationRow], LoadReport]:
    """Run the full pipeline on a CSV file."""
    report = LoadReport()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = parse_rows(csv.DictReader(fh), report)
    rows = dedupe(filter_us(rows, report), report)
    return geocode(rows, gazetteer, report, batch_geocoder), report


EXPORT_FIELDS = [
    "opis_id", "name", "address", "city", "state", "rack_id", "price",
    "lat", "lon", "geocode_source", "geocode_confidence", "alternate_names",
]  # fmt: skip


def write_rows(rows: Iterable[StationRow], path: Path) -> None:
    """Write station rows to CSV (used for the geocoded export and the unmatched report)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(EXPORT_FIELDS)
        for r in rows:
            writer.writerow([
                r.opis_id, r.name, r.address, r.city, r.state, r.rack_id or "", r.price,
                "" if r.lat is None else r.lat, "" if r.lon is None else r.lon,
                r.geocode_source, r.geocode_confidence, " | ".join(r.alternate_names),
            ])  # fmt: skip
