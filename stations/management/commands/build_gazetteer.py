"""Download GeoNames + Census gazetteers and write ``data/us_places.csv.gz``.

Run once; the output file is committed so normal setup never needs the network.
"""

from __future__ import annotations

import io
import tempfile
import zipfile
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand

from stations.gazetteer import iter_census_places, iter_geonames_places, merge_places, write_gazetteer

GEONAMES_US = "https://download.geonames.org/export/dump/US.zip"
GEONAMES_CITIES500 = "https://download.geonames.org/export/dump/cities500.zip"
CENSUS_PLACES = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_place_national.zip"


class Command(BaseCommand):
    help = "Build the offline US places gazetteer from GeoNames and the US Census Gazetteer."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--output", default=str(settings.GAZETTEER_PATH))

    def handle(self, *args, **opts) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            us = self._fetch(GEONAMES_US, tmpdir / "us", "US.txt")
            world = self._fetch(GEONAMES_CITIES500, tmpdir / "world", "cities500.txt")
            census = self._fetch(CENSUS_PLACES, tmpdir / "census", "2024_Gaz_place_national.txt")
            rows = merge_places(
                iter_geonames_places(us, {"US"}),
                iter_census_places(census),
                iter_geonames_places(world, {"CA", "MX"}),
            )
        write_gazetteer(rows, Path(opts["output"]))
        us_rows = sum(1 for r in rows if r["country"] == "US")
        self.stdout.write(self.style.SUCCESS(f"Wrote {len(rows):,} places ({us_rows:,} US) to {opts['output']}"))

    def _fetch(self, url: str, dest: Path, member: str) -> Path:
        self.stdout.write(f"Downloading {url} ...")
        resp = requests.get(url, timeout=120, headers={"User-Agent": settings.NOMINATIM_USER_AGENT})
        resp.raise_for_status()
        dest.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            zf.extract(member, dest)
        return dest / member
