"""Time 10 sample routes in-process: cold (live routing call) and warm (cache hit).

Usage: python scripts/benchmark.py [--markdown]
Needs network access for the cold runs (public OSRM by default).
"""

from __future__ import annotations

import os
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fuelroute.settings.dev")
os.environ.setdefault("LOG_LEVEL", "WARNING")

import django

django.setup()

from routing.exceptions import FuelRouteError  # noqa: E402
from routing.planner import TripRequest, plan_trip  # noqa: E402
from stations.warmup import warm_up  # noqa: E402

ROUTES = [
    ("New York, NY", "Los Angeles, CA"),
    ("Chicago, IL", "Miami, FL"),
    ("Seattle, WA", "Dallas, TX"),
    ("Austin, TX", "Houston, TX"),
    ("Boston, MA", "Washington, DC"),
    ("Denver, CO", "Salt Lake City, UT"),
    ("Atlanta, GA", "Nashville, TN"),
    ("San Francisco, CA", "Las Vegas, NV"),
    ("Minneapolis, MN", "Kansas City, MO"),
    ("Phoenix, AZ", "El Paso, TX"),
]


def main() -> None:
    markdown = "--markdown" in sys.argv
    warm_up()  # what wsgi.py does at boot
    rows = []
    for start, finish in ROUTES:
        req = TripRequest(start, finish)
        try:
            cold = plan_trip(req)
            warm = plan_trip(req)
        except FuelRouteError as exc:
            rows.append((f"{start} → {finish}", "-", "-", "-", "-", "-", "-", f"{exc.code}"))
            continue
        rows.append(
            (
                f"{start} → {finish}",
                f"{cold['route']['distance_miles']:,.0f}",
                str(cold["summary"]["number_of_stops"]),
                f"${cold['summary']['total_fuel_cost']:,.2f}",
                f"{cold['meta']['routing_api_calls']}/{warm['meta']['routing_api_calls']}",
                f"{cold['meta']['total_ms']:,.0f}",
                f"{warm['meta']['total_ms']:.1f}",
                f"{cold['meta']['compute_ms']:.1f} / {warm['meta']['compute_ms']:.1f}",
            )
        )
    header = ("Route", "Miles", "Stops", "Fuel cost", "Calls cold/warm", "Cold ms", "Cache-hit ms", "Compute ms c/w")
    if markdown:
        print("| " + " | ".join(header) + " |")
        print("|" + "|".join("---" for _ in header) + "|")
        for r in rows:
            print("| " + " | ".join(r) + " |")
    else:
        widths = [max(len(str(x)) for x in col) for col in zip(header, *rows, strict=False)]
        for r in (header, *rows):
            print("  ".join(str(x).ljust(w) for x, w in zip(r, widths, strict=False)))
    ok = [r for r in rows if r[1] != "-"]
    if ok:
        warm_ms = [float(r[6]) for r in ok]
        print(f"\nmedian cache-hit total: {statistics.median(warm_ms):.1f} ms; max: {max(warm_ms):.1f} ms")


if __name__ == "__main__":
    main()
