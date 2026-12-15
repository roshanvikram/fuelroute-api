import csv
from decimal import Decimal

import pytest
from django.core.management import call_command

from stations.census import census_batch_geocode, parse_census_response
from stations.loader import LoadReport, load_csv, parse_rows
from stations.models import FuelStation
from tests.conftest import make_gazetteer

HEADER = ["OPIS Truckstop ID", "Truckstop Name", "Address", "City", "State", "Rack ID", "Retail Price"]
ROWS = [
    ["7", "WOODSHED OF BIG CABIN", "I-44, EXIT 283 & US-69", "Big Cabin", "OK", "307", "3.00733333"],
    ["9", "KWIK TRIP #796", "I-94, EXIT 143", "Tomah          ", "WI", "420", "3.28733333"],
    ["20", "PILOT TRAVEL CENTER #1243", "I-8, EXIT 119 & SR-85", "Gila Bend", "AZ", "930", "3.899"],
    ["20", "PILOT #1243", "I-8, EXIT 119 & SR-85", "Gila Bend", "AZ", "930", "3.799"],
    ["30", "FLYING J #1", "HWY 401", "Toronto", "ON", "1", "1.5"],
    ["40", "NOWHERE STOP", "I-1", "Atlantis", "TX", "2", "3.10"],
    ["bad", "BROKEN", "x", "y", "TX", "", "abc"],
]


@pytest.fixture
def csv_path(tmp_path):
    path = tmp_path / "fuel.csv"
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(ROWS)
    return path


def test_pipeline_filters_dedupes_and_geocodes(csv_path):
    rows, rep = load_csv(csv_path, make_gazetteer())
    assert rep.total_rows == 7
    assert rep.invalid_rows == 1
    assert rep.non_us_rows == 1  # Toronto, ON dropped
    assert rep.us_rows == 5
    assert rep.duplicates_merged == 1
    assert rep.unique_stations == 4
    assert rep.unmatched == 1 and rep.geocoded == 3
    pilot = next(r for r in rows if r.opis_id == 20)
    assert pilot.price == Decimal("3.799000")  # lowest price kept
    assert pilot.name == "PILOT TRAVEL CENTER #1243"  # most descriptive name kept
    assert pilot.alternate_names == ["PILOT #1243"]
    tomah = next(r for r in rows if r.opis_id == 9)
    assert tomah.city == "Tomah" and tomah.geocode_source == "gazetteer_exact"


def test_batch_geocoder_fallback_and_failure(csv_path):
    rows, rep = load_csv(csv_path, make_gazetteer(), lambda pending: {0: (29.0, -98.0)})
    assert rep.geocoded_census == 1 and rep.unmatched == 0
    assert next(r for r in rows if r.opis_id == 40).geocode_source == "census"

    def boom(_):
        raise RuntimeError("network down")

    _, rep = load_csv(csv_path, make_gazetteer(), boom)
    assert rep.unmatched == 1


def test_report_percentages():
    assert LoadReport().geocoded_pct == 0.0
    rep = LoadReport(unique_stations=4, geocoded_exact=3)
    assert rep.geocoded_pct == 75.0


def test_negative_price_is_invalid():
    rep = LoadReport()
    rows = parse_rows([dict(zip(HEADER, ["1", "X", "a", "Tomah", "WI", "", "-1"], strict=True))], rep)
    assert rows == [] and rep.invalid_rows == 1


def test_parse_census_response():
    text = '0,"SR-9, Baileyville, ME, ",Match,Exact,"X","-67.4,45.1",1,L\n1,"x",No_Match\n'
    assert parse_census_response(text) == {0: (45.1, -67.4)}


def test_census_batch_geocode_posts_csv(http, csv_path):
    http.post(
        "https://geocoding.geo.census.gov/geocoder/locations/addressbatch",
        body='0,"a",Match,Exact,"b","-95.0,36.0",1,L\n',
    )
    rows, _ = load_csv(csv_path, make_gazetteer())
    assert census_batch_geocode(rows[:1]) == {0: (36.0, -95.0)}


@pytest.mark.django_db
def test_load_command_is_idempotent(csv_path, tmp_path, gazetteer):
    args = [str(csv_path), "--no-census", "--export", str(tmp_path / "g.csv"), "--unmatched", str(tmp_path / "u.csv")]
    call_command("load_stations", *args)
    first = list(FuelStation.objects.order_by("opis_id").values_list("opis_id", "price", "lat"))
    call_command("load_stations", *args)
    second = list(FuelStation.objects.order_by("opis_id").values_list("opis_id", "price", "lat"))
    assert first == second and len(first) == 4
    assert not FuelStation.objects.filter(state="ON").exists()
    unmatched = (tmp_path / "u.csv").read_text().splitlines()
    assert len(unmatched) == 2 and "Atlantis" in unmatched[1]


@pytest.mark.django_db
def test_load_command_prunes_removed_rows(csv_path, tmp_path, gazetteer):
    args = ["--no-census", "--export", str(tmp_path / "g.csv"), "--unmatched", str(tmp_path / "u.csv")]
    call_command("load_stations", str(csv_path), *args)
    smaller = tmp_path / "small.csv"
    smaller.write_text("\n".join(csv_path.read_text().splitlines()[:2]) + "\n")
    call_command("load_stations", str(smaller), *args)
    assert FuelStation.objects.count() == 1


def test_load_command_missing_file():
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("load_stations", "/nope.csv")
