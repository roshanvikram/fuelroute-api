import math
import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from routing.optimizer import (
    InfeasiblePlanError,
    StationOption,
    Vehicle,
    detour_adjusted_price,
    plan_fuel_stops,
    plan_naive,
    plan_with_stop_penalty,
)
from tests.dp_solver import dp_min_cost

V = Vehicle(max_range_miles=500, mpg=10)


def S(mile, price, key=None, decision=None):
    return StationOption(mile=mile, price=price, key=key if key is not None else f"s{mile}", decision_price=decision)


def assert_plan_valid(plan, stations, total, vehicle=V, start_gallons=0.0):
    """Tank never exceeds capacity and never runs dry; gallons balance."""
    cap = vehicle.capacity_gallons
    for p in plan.purchases:
        assert p.fuel_on_arrival_gallons >= -1e-9
        assert p.fuel_on_arrival_gallons + p.gallons <= cap + 1e-9
    miles = [p.station.mile for p in plan.purchases]
    assert miles == sorted(miles)


def test_cheaper_station_ahead_buys_only_enough():
    plan = plan_fuel_stops([S(0, 4.0), S(100, 3.0)], 400, V)
    assert [(p.station.mile, round(p.gallons, 6)) for p in plan.purchases] == [(0, 10.0), (100, 30.0)]
    assert plan.total_cost == pytest.approx(10 * 4 + 30 * 3)


def test_cheapest_here_fills_up_then_tops_up():
    # Cheap at 0, expensive at 300 and 450; destination at 900.
    plan = plan_fuel_stops([S(0, 3.0), S(300, 5.0), S(450, 4.0)], 900, V)
    # Fill 50 gal at 0, skip 300 and go to the cheapest in reach (450 @ 4.0) arriving with 5 gal;
    # 450 miles remain = 45 gal, so buy 40.
    assert [(p.station.mile, round(p.gallons, 6)) for p in plan.purchases] == [(0, 50.0), (450, 40.0)]
    assert plan.total_cost == pytest.approx(150 + 160)
    assert plan.fuel_at_destination_gallons == pytest.approx(0.0)


def test_all_equal_prices():
    stations = [S(m, 3.5) for m in range(0, 1500, 100)]
    plan = plan_fuel_stops(stations, 1450, V)
    assert plan.total_gallons == pytest.approx(145.0)
    assert plan.total_cost == pytest.approx(145 * 3.5)
    assert len(plan.purchases) <= 4  # ties jump to the farthest station
    assert_plan_valid(plan, stations, 1450)


def test_destination_within_range_buys_just_enough():
    plan = plan_fuel_stops([S(0, 3.0)], 120, V)
    assert plan.total_gallons == pytest.approx(12.0)


def test_start_full_short_trip_needs_no_stops():
    plan = plan_fuel_stops([S(10, 3.0)], 300, V, start_fuel_gallons=50)
    assert plan.purchases == [] and plan.fuel_at_destination_gallons == pytest.approx(20.0)


def test_start_full_vs_empty():
    stations = [S(0, 4.0), S(400, 3.0), S(700, 3.5)]
    empty = plan_fuel_stops(stations, 1000, V)
    full = plan_fuel_stops(stations, 1000, V, start_fuel_gallons=50)
    assert empty.total_gallons == pytest.approx(100.0)
    assert full.total_gallons == pytest.approx(50.0)
    assert full.total_cost < empty.total_cost


def test_infeasible_gap_reports_location():
    with pytest.raises(InfeasiblePlanError) as exc:
        plan_fuel_stops([S(0, 3.0), S(200, 3.0), S(800, 3.0)], 900, V)
    assert (exc.value.gap_start_mile, exc.value.gap_end_mile) == (200, 800)


def test_infeasible_last_leg():
    with pytest.raises(InfeasiblePlanError) as exc:
        plan_fuel_stops([S(0, 3.0)], 501, V)
    assert exc.value.gap_end_mile == 501


def test_no_station_near_empty_start():
    with pytest.raises(InfeasiblePlanError, match="no fuel station within 10 miles"):
        plan_fuel_stops([S(25, 3.0)], 100, V)
    with pytest.raises(InfeasiblePlanError):
        plan_fuel_stops([], 100, V)


def test_start_fuel_cannot_reach_first_station():
    with pytest.raises(InfeasiblePlanError, match="Starting fuel"):
        plan_fuel_stops([S(300, 3.0)], 600, V, start_fuel_gallons=20)


def test_zero_length_trip():
    assert plan_fuel_stops([], 0, V).purchases == []


def test_stations_past_destination_ignored():
    plan = plan_fuel_stops([S(0, 5.0), S(150, 1.0)], 100, V)
    assert [p.station.mile for p in plan.purchases] == [0]


def test_decision_price_changes_choice_but_cost_uses_real_price():
    # Station at 100 is cheaper at the pump but a long detour makes it worse.
    stations = [S(0, 3.0, decision=3.0), S(100, 2.95, decision=3.2)]
    plan = plan_fuel_stops(stations, 400, V)
    assert [p.station.mile for p in plan.purchases] == [0]
    assert plan.total_cost == pytest.approx(40 * 3.0)


def test_detour_adjusted_price():
    assert detour_adjusted_price(3.0, 0, V) == 3.0
    assert detour_adjusted_price(3.0, 10, V) == pytest.approx(3.0 * 1.04)
    assert detour_adjusted_price(3.0, math.inf, V) == 3.0


def test_naive_costs_at_least_optimal_and_same_gallons():
    stations = [S(0, 3.9), S(120, 3.1), S(260, 4.2), S(410, 3.0), S(600, 3.8), S(830, 3.3)]
    opt = plan_fuel_stops(stations, 1000, V)
    naive = plan_naive(stations, 1000, V)
    assert naive.total_gallons == pytest.approx(opt.total_gallons)
    assert naive.total_cost >= opt.total_cost - 1e-9


def test_naive_with_start_fuel_and_short_trip():
    assert plan_naive([S(5, 3.0)], 100, V, start_fuel_gallons=50).purchases == []
    plan = plan_naive([S(0, 3.0), S(450, 3.5)], 800, V)
    assert plan.total_gallons == pytest.approx(80.0)


# --- greedy == exact DP ---------------------------------------------------------------


def _check_against_dp(positions, prices, total, rng, start_fuel, window, mpg=1.0):
    stations = [S(p, float(c), key=k) for k, (p, c) in enumerate(zip(positions, prices, strict=True))]
    vehicle = Vehicle(max_range_miles=rng, mpg=mpg)
    expected = dp_min_cost(stations, total, rng, mpg, start_fuel, window)
    try:
        plan = plan_fuel_stops(stations, total, vehicle, start_fuel_gallons=start_fuel / mpg, start_window_miles=window)
    except InfeasiblePlanError:
        assert expected == math.inf
        return False
    assert expected != math.inf
    assert plan.total_cost == pytest.approx(expected, abs=1e-6)
    for p in plan.purchases:
        assert p.fuel_on_arrival_gallons + p.gallons <= vehicle.capacity_gallons + 1e-9
    return True


@settings(max_examples=300, deadline=None)
@given(
    data=st.data(),
    total=st.integers(1, 120),
    rng=st.integers(5, 40),
    n=st.integers(0, 12),
)
def test_greedy_matches_dp_property(data, total, rng, n):
    n = min(n, total + 1)
    positions = sorted(data.draw(st.sets(st.integers(0, total), min_size=n, max_size=n)))
    prices = data.draw(st.lists(st.integers(1, 9), min_size=len(positions), max_size=len(positions)))
    start_fuel = data.draw(st.sampled_from([0, 0, rng // 2, rng]))
    window = data.draw(st.integers(0, 5))
    _check_against_dp(positions, prices, total, rng, start_fuel, window)


def test_greedy_matches_dp_500_random_routes():
    r = random.Random(42)
    feasible = 0
    for _ in range(500):
        rng = r.randint(10, 50)
        total = r.randint(rng, rng * 5)
        positions = sorted({0, *r.sample(range(total), k=min(total, r.randint(3, 25)))})
        prices = [r.choice([2.99, 3.05, 3.19, 3.25, 3.49, 3.89, 4.10]) for _ in positions]
        mpg = r.choice([1.0, 10.0])
        feasible += _check_against_dp(positions, prices, total, rng, 0, 0, mpg)
    assert feasible >= 200  # greedy == DP on at least 200 feasible plans (infeasible ones must agree too)


# --- stop penalty ----------------------------------------------------------------------


def _brute_penalised(stations, total, vehicle, penalty):
    """Exact optimum of cost + penalty x stops: try every subset of non-start stations."""
    import itertools

    first, rest = stations[0], stations[1:]
    best = math.inf
    for m in range(len(rest) + 1):
        for comb in itertools.combinations(rest, m):
            try:
                p = plan_fuel_stops([first, *comb], total, vehicle, start_window_miles=0)
            except InfeasiblePlanError:
                continue
            best = min(best, p.total_cost + penalty * len(p.purchases))
    return best


def test_stop_penalty_removes_tiny_top_ups():
    # Pure optimum buys 2 gal to reach a station 1 cent cheaper 20 miles on.
    stations = [S(0, 3.10), S(20, 3.09), S(300, 3.50)]
    pure = plan_fuel_stops(stations, 400, V)
    pen = plan_with_stop_penalty(stations, 400, V, stop_penalty=10)
    assert len(pure.purchases) == 2 and len(pen.purchases) == 1
    assert pen.total_cost >= pure.total_cost
    assert plan_with_stop_penalty(stations, 400, V, stop_penalty=0).total_cost == pure.total_cost


def test_stop_penalty_matches_brute_force():
    r = random.Random(7)
    checked = 0
    for _ in range(250):
        rng = r.randint(10, 40)
        total = r.randint(rng, rng * 4)
        positions = sorted({0, *r.sample(range(total), k=min(total, r.randint(2, 9)))})
        stations = [S(p, r.choice([2.9, 3.0, 3.05, 3.1, 3.3, 3.5]), key=i) for i, p in enumerate(positions)]
        vehicle = Vehicle(rng, r.choice([1.0, 10.0]))
        penalty = r.choice([0.5, 1.0, 3.0, 10.0])
        try:
            plan = plan_with_stop_penalty(stations, total, vehicle, stop_penalty=penalty, start_window_miles=0)
        except InfeasiblePlanError:
            continue
        got = plan.total_cost + penalty * len(plan.purchases)
        assert got == pytest.approx(_brute_penalised(stations, total, vehicle, penalty), abs=1e-6)
        checked += 1
    assert checked >= 100


def test_stop_penalty_with_start_fuel():
    stations = [S(100, 3.0), S(101, 2.99), S(400, 3.2), S(700, 3.1)]
    plan = plan_with_stop_penalty(stations, 900, V, stop_penalty=10, start_fuel_gallons=25)
    assert plan.total_gallons == pytest.approx(65.0)
    assert len(plan.purchases) <= 2


def test_empty_start_picks_cheapest_station_in_window():
    plan = plan_fuel_stops([S(0, 3.5), S(4, 3.1), S(200, 3.3)], 300, V)
    assert plan.purchases[0].station.mile == 4
