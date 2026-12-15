import numpy as np
import polyline
import pytest

from fuelroute.geo import (
    chord_to_miles,
    cumulative_distance,
    decode_polyline,
    haversine_miles,
    miles_to_chord,
    resample_polyline,
    to_unit_vectors,
)


def test_haversine_known_distance():
    # Chicago -> St. Louis is ~258 miles as the crow flies.
    d = haversine_miles(41.85003, -87.65005, 38.62727, -90.19789)
    assert d == pytest.approx(258, abs=3)


def test_chord_roundtrip():
    for miles in (0.0, 1.0, 10.0, 500.0, 2500.0):
        assert chord_to_miles(miles_to_chord(miles)) == pytest.approx(miles, abs=1e-6)


def test_unit_vectors_are_unit_length():
    v = to_unit_vectors([0, 45, -30], [0, 90, 170])
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0)


def test_unit_vector_chord_matches_haversine():
    a = to_unit_vectors([41.85], [-87.65])[0]
    b = to_unit_vectors([38.63], [-90.20])[0]
    assert chord_to_miles(np.linalg.norm(a - b)) == pytest.approx(haversine_miles(41.85, -87.65, 38.63, -90.20))


@pytest.mark.parametrize("precision", [5, 6])
def test_decode_polyline_matches_reference(precision):
    rng = np.random.default_rng(1)
    pts = [(float(a), float(b)) for a, b in zip(rng.uniform(25, 49, 500), rng.uniform(-124, -67, 500), strict=True)]
    encoded = polyline.encode(pts, precision)
    ours = decode_polyline(encoded, precision)
    ref = np.array(polyline.decode(encoded, precision))
    assert np.allclose(ours, ref)


def test_decode_empty():
    assert decode_polyline("").shape == (0, 2)


def test_resample_spacing_and_endpoints():
    lat = np.array([40.0, 40.0, 41.0])
    lon = np.array([-100.0, -99.0, -99.0])
    total = cumulative_distance(lat, lon)[-1]
    rlat, rlon, marks = resample_polyline(lat, lon, 1.0)
    assert marks[0] == 0 and marks[-1] == pytest.approx(total)
    assert np.all(np.diff(marks)[:-1] == pytest.approx(1.0))
    assert (rlat[-1], rlon[-1]) == pytest.approx((41.0, -99.0))


def test_resample_degenerate_route():
    rlat, _, marks = resample_polyline(np.array([40.0, 40.0]), np.array([-100.0, -100.0]), 1.0)
    assert len(rlat) == 1 and marks[0] == 0
