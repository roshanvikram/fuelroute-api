"""Fuel-stop optimisation on a linear route. Pure Python: no Django, no I/O.

Internally fuel is measured in *miles of range* (gallons x mpg) so all quantities share
one unit; results are converted back to gallons.

Optimality of the greedy (classic "gas station problem", fixed capacity, linear route):
at a station S, if some station C within reach is cheaper, any fuel bought at S beyond
what is needed to reach C could have been bought at C for less, so buy just enough to
reach the *first* such C. If S is the cheapest within reach, every mile driven in the
next full tank is best paid for at S, so fill up (or buy just enough to finish) and move
to the cheapest station in reach, which is where the next cheapest fuel is. An exchange
argument on the purchased litres turns any optimal plan into the greedy plan without
increasing cost. ``tests/dp_solver.py`` checks this against an exact DP.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Hashable, Sequence
from dataclasses import dataclass, field

EPS = 1e-9


@dataclass(frozen=True, slots=True)
class StationOption:
    """A place to buy fuel. ``decision_price`` may include a detour penalty; ``price`` is what is paid."""

    mile: float
    price: float
    key: Hashable
    decision_price: float | None = None

    @property
    def rank_price(self) -> float:
        return self.price if self.decision_price is None else self.decision_price


@dataclass(frozen=True, slots=True)
class Purchase:
    station: StationOption
    gallons: float
    cost: float
    fuel_on_arrival_gallons: float


@dataclass(slots=True)
class FuelPlan:
    purchases: list[Purchase] = field(default_factory=list)
    fuel_at_destination_gallons: float = 0.0

    @property
    def total_cost(self) -> float:
        return sum(p.cost for p in self.purchases)

    @property
    def total_gallons(self) -> float:
        return sum(p.gallons for p in self.purchases)


class InfeasiblePlanError(Exception):
    """A stretch of road is longer than the vehicle's range."""

    def __init__(self, gap_start_mile: float, gap_end_mile: float, reason: str) -> None:
        super().__init__(reason)
        self.gap_start_mile = gap_start_mile
        self.gap_end_mile = gap_end_mile
        self.reason = reason


@dataclass(frozen=True, slots=True)
class Vehicle:
    max_range_miles: float = 500.0
    mpg: float = 10.0

    @property
    def capacity_gallons(self) -> float:
        return self.max_range_miles / self.mpg


def _start_state(
    stations: Sequence[StationOption], total_miles: float, vehicle: Vehicle, start_fuel_gallons: float,
    start_window_miles: float,
) -> tuple[int, float, float]:  # fmt: skip
    """Return ``(first_station_index, position_mile, fuel_miles)``; index -1 = virtual origin.

    Empty tank: the trip begins at the first station on the route, which must lie within
    ``start_window_miles`` of the origin (that short approach is assumed driven on reserve).
    """
    fuel = min(start_fuel_gallons * vehicle.mpg, vehicle.max_range_miles)
    if fuel > EPS:
        return -1, 0.0, fuel
    if total_miles <= EPS:
        return -1, 0.0, 0.0
    if not stations or stations[0].mile > start_window_miles + EPS:
        first = stations[0].mile if stations else total_miles
        raise InfeasiblePlanError(
            0.0,
            first,
            f"Tank starts empty and there is no fuel station within {start_window_miles:g} miles of the start.",
        )
    return 0, stations[0].mile, 0.0


def check_feasibility(
    stations: Sequence[StationOption], total_miles: float, vehicle: Vehicle,
    start_fuel_gallons: float = 0.0, start_window_miles: float = 10.0,
) -> None:  # fmt: skip
    """Raise :class:`InfeasiblePlanError` at the first stretch the vehicle cannot cover."""
    i, pos, fuel = _start_state(stations, total_miles, vehicle, start_fuel_gallons, start_window_miles)
    if i == -1:
        nxt = stations[0].mile if stations else total_miles
        if min(nxt, total_miles) - pos > fuel + EPS:
            raise InfeasiblePlanError(
                pos, min(nxt, total_miles), "Starting fuel is not enough to reach the first station."
            )
        i = 0
    points = [s.mile for s in stations[i:] if s.mile <= total_miles] + [total_miles]
    for a, b in itertools.pairwise(points):
        if b - a > vehicle.max_range_miles + EPS:
            raise InfeasiblePlanError(
                a, b, f"No fuel available for {b - a:.1f} miles, more than the {vehicle.max_range_miles:g}-mile range."
            )


def plan_fuel_stops(
    stations: Sequence[StationOption],
    total_miles: float,
    vehicle: Vehicle = Vehicle(),
    *,
    start_fuel_gallons: float = 0.0,
    start_window_miles: float = 10.0,
) -> FuelPlan:
    """Cheapest refuelling plan for a route of ``total_miles`` (stations sorted by mile)."""
    stations = [s for s in stations if s.mile <= total_miles + EPS]
    check_feasibility(stations, total_miles, vehicle, start_fuel_gallons, start_window_miles)
    rng, mpg = vehicle.max_range_miles, vehicle.mpg
    i, pos, fuel = _start_state(stations, total_miles, vehicle, start_fuel_gallons, start_window_miles)
    plan = FuelPlan()

    def buy(st: StationOption, miles_of_fuel: float, arrival: float) -> None:
        if miles_of_fuel > EPS:
            gallons = miles_of_fuel / mpg
            plan.purchases.append(Purchase(st, gallons, gallons * st.price, arrival / mpg))

    if i == -1:  # virtual origin with starting fuel: cannot buy here
        if total_miles - pos <= fuel + EPS:
            plan.fuel_at_destination_gallons = (fuel - (total_miles - pos)) / mpg
            return plan
        i = 0
        fuel -= stations[0].mile - pos

    while True:
        cur = stations[i]
        reach = cur.mile + rng
        cheaper = None
        best = None
        j = i + 1
        while j < len(stations) and stations[j].mile <= reach + EPS:
            cand = stations[j]
            if cand.rank_price < cur.rank_price - EPS:
                cheaper = j
                break
            if best is None or cand.rank_price <= stations[best].rank_price + EPS:
                best = j  # cheapest in reach; ties go to the farthest
            j += 1
        to_finish = total_miles - cur.mile
        if cheaper is not None and stations[cheaper].mile < total_miles:
            need = stations[cheaper].mile - cur.mile
            buy(cur, max(0.0, need - fuel), fuel)
            fuel = max(fuel, need) - need
            i = cheaper
            continue
        if to_finish <= rng + EPS:
            buy(cur, max(0.0, to_finish - fuel), fuel)
            plan.fuel_at_destination_gallons = max(0.0, fuel - to_finish) / mpg
            return plan
        buy(cur, rng - fuel, fuel)
        assert best is not None  # guaranteed by check_feasibility
        fuel = rng - (stations[best].mile - cur.mile)
        i = best


def plan_naive(
    stations: Sequence[StationOption],
    total_miles: float,
    vehicle: Vehicle = Vehicle(),
    *,
    start_fuel_gallons: float = 0.0,
    start_window_miles: float = 10.0,
    threshold: float = 0.10,
) -> FuelPlan:
    """Baseline: at each station, fill up if the tank would drop below ``threshold`` before the next one.

    On the last fill it buys only what is needed to finish, so its gallons match the
    optimiser's and the cost difference is purely price.
    """
    stations = [s for s in stations if s.mile <= total_miles + EPS]
    check_feasibility(stations, total_miles, vehicle, start_fuel_gallons, start_window_miles)
    rng, mpg = vehicle.max_range_miles, vehicle.mpg
    i, pos, fuel = _start_state(stations, total_miles, vehicle, start_fuel_gallons, start_window_miles)
    plan = FuelPlan()
    i = max(i, 0)
    for k in range(i, len(stations)):
        st = stations[k]
        fuel -= st.mile - pos
        pos = st.mile
        if total_miles - pos <= fuel + EPS:
            break
        nxt = stations[k + 1].mile if k + 1 < len(stations) else total_miles
        if fuel - (nxt - pos) < threshold * rng - EPS or nxt - pos > fuel + EPS:
            target = min(rng, total_miles - pos)
            gallons = (target - fuel) / mpg
            if gallons > EPS / mpg:
                plan.purchases.append(Purchase(st, gallons, gallons * st.price, fuel / mpg))
                fuel = target
    plan.fuel_at_destination_gallons = max(0.0, fuel - (total_miles - pos)) / mpg
    return plan


def detour_adjusted_price(price: float, detour_miles: float, vehicle: Vehicle) -> float:
    """Price per gallon including the fuel burned driving off-route and back.

    The round trip burns ``2 * detour / mpg`` gallons; we amortise that cost over a full
    tank (the typical purchase), giving ``price * (1 + 2 * detour / max_range)``.
    """
    if not math.isfinite(detour_miles) or detour_miles <= 0:
        return price
    return price * (1.0 + 2.0 * detour_miles / vehicle.max_range_miles)
