import csv
import gzip

import pytest

from stations.gazetteer import (
    Gazetteer,
    iter_census_places,
    iter_geonames_places,
    merge_places,
    name_variants,
    write_gazetteer,
)
from stations.normalize import normalize_place_name, normalize_state
from tests.conftest import make_gazetteer


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("St. Louis", "SAINT LOUIS"),
        ("Ft Worth", "FORT WORTH"),
        ("Mt. Vernon", "MOUNT VERNON"),
        ("Coeur d'Alene", "COEUR DALENE"),
        ("  big   cabin ", "BIG CABIN"),
    ],
)
def test_normalize_place_name(raw, expected):
    assert normalize_place_name(raw) == expected


def test_normalize_state():
    assert normalize_state(" il ") == "IL"
    assert normalize_state("Texas") == "TX"
    assert normalize_state("Ontario") == "ON"


def test_exact_and_abbreviation_lookup():
    gaz = make_gazetteer()
    assert gaz.lookup("St. Louis", "MO").place.name == "Saint Louis"
    assert gaz.lookup("Chicago", "IL").source == "gazetteer_exact"


def test_state_disambiguates_same_name():
    gaz = make_gazetteer()
    assert gaz.lookup("Springfield", "MO").place.state == "MO"
    assert gaz.lookup("Springfield", "IL").place.state == "IL"
    # without a state, the most populous wins
    assert gaz.lookup("Springfield", None).place.state == "MO"


def test_compact_key_handles_split_particles():
    m = make_gazetteer().lookup("Mc Calla", "AL")
    assert m.place.name == "McCalla" and m.confidence == pytest.approx(0.98)


def test_variant_prefers_most_populous():
    m = make_gazetteer().lookup("Dundee", "IL")
    assert m.place.name == "West Dundee" and m.source == "gazetteer_fuzzy"


def test_fuzzy_typo_same_state_only():
    gaz = make_gazetteer()
    assert gaz.lookup("Chicagoo", "IL").source == "gazetteer_fuzzy"
    assert gaz.lookup("Chicagoo", "TX") is None
    assert gaz.lookup("Chicagoo", "IL", fuzzy=False) is None
    assert gaz.lookup("", "IL") is None


def test_nearest_place_and_country():
    gaz = make_gazetteer()
    place, miles = gaz.nearest(43.65, -79.38)
    assert place.country == "CA" and miles < 10
    assert len(gaz) == 17


def test_name_variants():
    assert "ACOMA PUEBLO" in name_variants("PUEBLO OF ACOMA")
    assert "HOT SPRINGS" in name_variants("HOT SPRINGS NATIONAL PARK")
    assert "THE BRONX" in name_variants("BRONX")


def test_build_from_sources_roundtrip(tmp_path):
    geonames = tmp_path / "US.txt"
    row = ["1", "Big Cabin", "Big Cabin", "", "36.5", "-95.2", "P", "PPL", "US", "", "OK", "", "", "", "250"]
    hist = ["2", "Old Town", "Old Town", "", "36.0", "-95.0", "P", "PPLH", "US", "", "OK", "", "", "", "0"]
    ca = ["3", "Toronto", "Toronto", "", "43.7", "-79.4", "P", "PPLA", "CA", "", "08", "", "", "", "2600000"]
    geonames.write_text("\n".join("\t".join(r) for r in (row, hist, ca)) + "\n", encoding="utf-8")
    census = tmp_path / "census.txt"
    census.write_text(
        "USPS\tGEOID\tANSICODE\tNAME\tLSAD\tFUNCSTAT\tALAND\tAWATER\tALAND_SQMI\tAWATER_SQMI\tINTPTLAT\tINTPTLONG\n"
        "OK\t1\t1\tVinita city\t25\tA\t1\t1\t1\t1\t36.64\t-95.15   \n",
        encoding="latin-1",
    )
    rows = merge_places(
        iter_geonames_places(geonames, {"US"}), iter_census_places(census), iter_geonames_places(geonames, {"CA"})
    )
    out = tmp_path / "places.csv.gz"
    write_gazetteer(rows, out)
    with gzip.open(out, "rt") as fh:
        keys = {r["key"] for r in csv.DictReader(fh)}
    assert keys == {"BIG CABIN", "VINITA", "TORONTO"}
    gaz = Gazetteer.from_file(out)
    assert gaz.lookup("Vinita", "OK").place.lat == pytest.approx(36.64)
