"""``manage.py load_stations <csv>``: parse, filter, dedupe, geocode and upsert stations.

Idempotent: rows are upserted on (opis_id, city, state) and stations no longer in the
file are removed, all inside one transaction.
"""

from __future__ import annotations

import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from stations.census import census_batch_geocode
from stations.gazetteer import get_gazetteer
from stations.index import reset_station_index
from stations.loader import LoadReport, StationRow, load_csv, write_rows
from stations.models import FuelStation

BATCH_SIZE = 1000
UPDATE_FIELDS = [
    "name", "alternate_names", "address", "rack_id", "price",
    "lat", "lon", "geocode_source", "geocode_confidence",
]  # fmt: skip


class Command(BaseCommand):
    help = "Load the OPIS fuel price CSV: US-only, deduplicated, geocoded offline."

    def add_arguments(self, parser) -> None:
        parser.add_argument("csv_path", nargs="?", default=str(settings.FUEL_CSV_PATH))
        parser.add_argument("--no-census", action="store_true", help="Skip the Census network fallback.")
        parser.add_argument("--export", default=str(settings.DATA_DIR / "stations_geocoded.csv"))
        parser.add_argument("--unmatched", default=str(settings.DATA_DIR / "unmatched_stations.csv"))

    def handle(self, *args, **opts) -> None:
        path = Path(opts["csv_path"])
        if not path.exists():
            raise CommandError(f"CSV not found: {path}")
        started = time.perf_counter()
        batch = None if opts["no_census"] else census_batch_geocode
        rows, report = load_csv(path, get_gazetteer(), batch)
        created, updated, deleted = self._persist(rows)
        write_rows(rows, Path(opts["export"]))
        write_rows([r for r in rows if r.lat is None], Path(opts["unmatched"]))
        reset_station_index()
        self._print_report(report, created, updated, deleted, time.perf_counter() - started)

    @staticmethod
    @transaction.atomic
    def _persist(rows: list[StationRow]) -> tuple[int, int, int]:
        existing = {(o, c, s): pk for pk, o, c, s in FuelStation.objects.values_list("id", "opis_id", "city", "state")}
        objs = [
            FuelStation(
                opis_id=r.opis_id,
                name=r.name,
                alternate_names=" | ".join(r.alternate_names),
                address=r.address,
                city=r.city,
                state=r.state,
                rack_id=r.rack_id,
                price=r.price,
                lat=r.lat,
                lon=r.lon,
                geocode_source=r.geocode_source,
                geocode_confidence=r.geocode_confidence,
            )
            for r in rows
        ]
        FuelStation.objects.bulk_create(
            objs,
            batch_size=BATCH_SIZE,
            update_conflicts=True,
            unique_fields=["opis_id", "city", "state"],
            update_fields=UPDATE_FIELDS,
        )
        keep = {(r.opis_id, r.city, r.state) for r in rows}
        stale = [pk for key, pk in existing.items() if key not in keep]
        deleted = 0
        for i in range(0, len(stale), BATCH_SIZE):
            deleted += FuelStation.objects.filter(id__in=stale[i : i + BATCH_SIZE]).delete()[0]
        updated = len(keep & existing.keys())
        return len(keep) - updated, updated, deleted

    def _print_report(self, rep: LoadReport, created: int, updated: int, deleted: int, secs: float) -> None:
        w = self.stdout.write
        w(f"Total CSV rows ........ {rep.total_rows:,}")
        w(f"Invalid rows skipped .. {rep.invalid_rows:,}")
        w(f"Non-US rows dropped ... {rep.non_us_rows:,}")
        w(f"US rows ............... {rep.us_rows:,}")
        w(f"Duplicates merged ..... {rep.duplicates_merged:,}")
        w(f"Unique stations ....... {rep.unique_stations:,}")
        w(
            f"Geocoded .............. {rep.geocoded:,} ({rep.geocoded_pct:.2f}%) "
            f"exact={rep.geocoded_exact} fuzzy={rep.geocoded_fuzzy} census={rep.geocoded_census}"
        )
        w(f"Unmatched ............. {rep.unmatched}")
        w(f"DB: created={created} updated={updated} deleted={deleted}")
        style = self.style.SUCCESS if rep.geocoded_pct >= 97 else self.style.WARNING
        self.stdout.write(style(f"Done in {secs:.1f}s"))
