"""Offline gazetteer of populated places, used to geocode stations and user input.

The data file (``data/us_places.csv.gz``) is derived from GeoNames (CC BY 4.0) and the
US Census Gazetteer (public domain) by ``manage.py build_gazetteer``. It also holds
Canadian and Mexican towns so a coordinate can be classified as "inside the USA" by
asking which country its nearest populated place belongs to.
"""

from __future__ import annotations

import bisect
import csv
import gzip
import heapq
import re
import threading
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from rapidfuzz import fuzz, process
from scipy.spatial import cKDTree

from fuelroute.geo import chord_to_miles, to_unit_vectors

from .normalize import US_STATES, normalize_place_name

FUZZY_CUTOFF = 88.0
GAZETTEER_FIELDS = ["key", "name", "state", "country", "lat", "lon", "population"]
# GeoNames populated-place codes we ignore: historical, abandoned, destroyed.
_EXCLUDED_FEATURE_CODES = {"PPLH", "PPLQ", "PPLW", "PPLCH"}
_CENSUS_SUFFIX = re.compile(
    r"\s+(city and borough|consolidated government.*|metropolitan government.*|"
    r"unified government.*|urban county|municipality|borough|village|town|city|CDP)$",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Place:
    """A populated place."""

    name: str
    state: str
    country: str
    lat: float
    lon: float
    population: int


@dataclass(frozen=True, slots=True)
class GeocodeMatch:
    """A gazetteer hit for a (city, state) query."""

    place: Place
    source: str  # "gazetteer_exact" | "gazetteer_fuzzy"
    confidence: float


class Gazetteer:
    """In-memory lookup over populated places with exact, fuzzy and nearest queries."""

    def __init__(self, rows: Iterable[dict[str, str]]) -> None:
        self._by_key: dict[tuple[str, str], Place] = {}
        self._by_compact: dict[tuple[str, str], Place] = {}
        self._by_name: dict[str, Place] = {}
        self._keys_by_state: dict[str, list[str]] = defaultdict(list)
        places: list[Place] = []
        for row in rows:
            place = Place(
                name=row["name"],
                state=row["state"],
                country=row["country"],
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                population=int(row["population"] or 0),
            )
            places.append(place)
            if place.country != "US":
                continue
            key = (row["key"], place.state)
            if key not in self._by_key:
                self._keys_by_state[place.state].append(row["key"])
            current = self._by_key.get(key)
            if current is None or place.population > current.population:
                self._by_key[key] = place
            ckey = (compact_key(row["key"]), place.state)
            current = self._by_compact.get(ckey)
            if current is None or place.population > current.population:
                self._by_compact[ckey] = place
            best = self._by_name.get(row["key"])
            if best is None or place.population > best.population:
                self._by_name[row["key"]] = place
        self._places = places
        # autocomplete index: unique US (key, state) entries sorted by key
        self._suggest = sorted(self._by_key.items(), key=lambda kv: kv[0][0])
        self._suggest_keys = [k[0] for k, _ in self._suggest]
        self._tree: cKDTree | None = None
        self._tree_lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._places)

    def lookup(self, city: str, state: str | None, *, fuzzy: bool = True) -> GeocodeMatch | None:
        """Find a US place by city name and optional state code.

        Exact match on the normalised name first, then on the name with spaces removed
        ("Mc Calla" == "McCalla", "La Place" == "Laplace"), then a conservative fuzzy
        match restricted to the same state (so "Mt Vernon, IL" never resolves to Ohio).
        """
        key = normalize_place_name(city)
        if not key:
            return None
        if state is None:
            place = self._by_name.get(key)
            return GeocodeMatch(place, "gazetteer_exact", 1.0) if place else None
        place = self._by_key.get((key, state))
        if place is not None:
            return GeocodeMatch(place, "gazetteer_exact", 1.0)
        place = self._by_compact.get((compact_key(key), state))
        if place is not None:
            return GeocodeMatch(place, "gazetteer_exact", 0.98)
        if not fuzzy or state not in self._keys_by_state:
            return None
        variants = [self._by_key.get((v, state)) for v in name_variants(key)]
        found = [v for v in variants if v is not None]
        if found:
            return GeocodeMatch(max(found, key=lambda p: p.population), "gazetteer_fuzzy", 0.85)
        candidates = [k for k in self._keys_by_state[state] if k[:1] == key[:1]]
        hit = process.extractOne(key, candidates, scorer=fuzz.ratio, score_cutoff=FUZZY_CUTOFF)
        if hit is None:
            return None
        return GeocodeMatch(self._by_key[(hit[0], state)], "gazetteer_fuzzy", round(hit[1] / 100.0, 3))

    def suggest(self, query: str, limit: int = 8) -> list[Place]:
        """Places whose name starts with ``query`` (most populous first). "spring, mo" filters by state."""
        text, _, state = query.partition(",")
        prefix = normalize_place_name(text)
        state = state.strip().upper()
        if len(prefix) < 2:
            return []
        lo = bisect.bisect_left(self._suggest_keys, prefix)
        hi = bisect.bisect_left(self._suggest_keys, prefix + "\uffff")
        hits = (place for (_, st), place in self._suggest[lo:hi] if not state or st.startswith(state))
        return heapq.nlargest(limit, hits, key=lambda p: p.population)

    def nearest(self, lat: float, lon: float) -> tuple[Place, float]:
        """Nearest populated place (any country) and its distance in miles."""
        tree = self._ensure_tree()
        chord, idx = tree.query(to_unit_vectors([lat], [lon])[0])
        return self._places[int(idx)], float(chord_to_miles(chord))

    def _ensure_tree(self) -> cKDTree:
        if self._tree is None:
            with self._tree_lock:
                if self._tree is None:
                    lat = np.fromiter((p.lat for p in self._places), dtype=np.float64)
                    lon = np.fromiter((p.lon for p in self._places), dtype=np.float64)
                    self._tree = cKDTree(to_unit_vectors(lat, lon))
        return self._tree

    @classmethod
    def from_file(cls, path: Path) -> Gazetteer:
        """Load a gazetteer written by :func:`write_gazetteer`."""
        with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
            return cls(csv.DictReader(fh))


def compact_key(key: str) -> str:
    """Normalised key without spaces, so split particles ("DE FOREST") match ("DEFOREST")."""
    return key.replace(" ", "")


_PREFIXES = ("EAST ", "WEST ", "NORTH ", "SOUTH ", "THE ")
_SUFFIXES = (" CENTER", " VILLAGE", " CITY", " JUNCTION", " TOWNSHIP")
_STRIP_SUFFIXES = (" NATIONAL PARK", " TOWNSHIP", " CITY", " VILLAGE")


def name_variants(key: str) -> list[str]:
    """Common naming variants of a normalised key, tried before fuzzy matching.

    Handles OPIS city names that refer to a township while the gazetteer has its
    villages ("DUNDEE" -> "EAST DUNDEE"), "THE BRONX", "PUEBLO OF ACOMA" -> "ACOMA PUEBLO",
    and "HOT SPRINGS NATIONAL PARK" -> "HOT SPRINGS".
    """
    out = [p + key for p in _PREFIXES] + [key + s for s in _SUFFIXES]
    out += [key[: -len(s)] for s in _STRIP_SUFFIXES if key.endswith(s)]
    if key.startswith("PUEBLO OF "):
        out.append(key.removeprefix("PUEBLO OF ") + " PUEBLO")
    return out


_gazetteer: Gazetteer | None = None
_lock = threading.Lock()


def get_gazetteer() -> Gazetteer:
    """Process-wide gazetteer, loaded lazily on first use."""
    global _gazetteer
    if _gazetteer is None:
        with _lock:
            if _gazetteer is None:
                from django.conf import settings

                _gazetteer = Gazetteer.from_file(Path(settings.GAZETTEER_PATH))
    return _gazetteer


def set_gazetteer(gazetteer: Gazetteer | None) -> None:
    """Replace the process-wide gazetteer (used by tests)."""
    global _gazetteer
    _gazetteer = gazetteer


# --- Building the data file -----------------------------------------------------------


def iter_geonames_places(path: Path, countries: set[str]) -> Iterator[dict[str, str]]:
    """Yield populated places from a GeoNames dump (``US.txt`` / ``cities500.txt``)."""
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) < 15 or p[6] != "P" or p[7] in _EXCLUDED_FEATURE_CODES or p[8] not in countries:
                continue
            state = p[10]
            if p[8] == "US" and state not in US_STATES:
                continue
            for name in dict.fromkeys((p[1], p[2])):
                yield {
                    "key": normalize_place_name(name),
                    "name": p[1],
                    "state": state,
                    "country": p[8],
                    "lat": f"{float(p[4]):.5f}",
                    "lon": f"{float(p[5]):.5f}",
                    "population": p[14] or "0",
                }


def iter_census_places(path: Path) -> Iterator[dict[str, str]]:
    """Yield places from the US Census Gazetteer national places file."""
    with open(path, encoding="latin-1", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t")
        next(reader, None)
        for r in reader:
            if len(r) < 12 or r[0] not in US_STATES:
                continue
            name = _CENSUS_SUFFIX.sub("", r[3].strip())
            yield {
                "key": normalize_place_name(name),
                "name": name,
                "state": r[0],
                "country": "US",
                "lat": f"{float(r[10]):.5f}",
                "lon": f"{float(r[11].strip()):.5f}",
                "population": "0",
            }


def merge_places(*sources: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    """Merge sources, keeping one row per (key, state, country): the most populous, first wins ties."""
    merged: dict[tuple[str, str, str], dict[str, str]] = {}
    for source in sources:
        for row in source:
            if not row["key"]:
                continue
            k = (row["key"], row["state"], row["country"])
            cur = merged.get(k)
            if cur is None or int(row["population"]) > int(cur["population"]):
                merged[k] = row
    return sorted(merged.values(), key=lambda r: (r["country"], r["state"], r["key"]))


def write_gazetteer(rows: list[dict[str, str]], path: Path) -> None:
    """Write rows as a gzip-compressed CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=GAZETTEER_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
