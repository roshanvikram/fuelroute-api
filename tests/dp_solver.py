"""Exact dynamic-programming solver used only to verify the greedy optimiser.

Fuel is discretised to whole miles of range, so inputs must use integer mile markers,
integer range and integer start fuel. With integer data an optimal plan exists whose
purchases are whole miles, so the DP optimum equals the continuous optimum.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from routing.optimizer import StationOption


def dp_min_cost(
    stations: Sequence[StationOption],
    total_miles: int,
    max_range: int,
    mpg: float,
    start_fuel_miles: int = 0,
    start_window: float = 0,
) -> float:
    """Minimum cost of the trip, or ``math.inf`` when it is infeasible.

    ``dp[f]`` is the cheapest way to stand at the current node holding ``f`` miles of fuel.
    """
    inf = math.inf
    st = [s for s in stations if s.mile <= total_miles]
    if start_fuel_miles > 0:
        pos, price, nodes = 0, None, st  # virtual origin: nothing to buy
        dp = [inf] * (max_range + 1)
        dp[min(start_fuel_miles, max_range)] = 0.0
    else:
        if total_miles == 0:
            return 0.0
        nearby = [k for k, s in enumerate(st) if s.mile <= start_window]
        if not nearby:
            return inf
        k = min(nearby, key=lambda n: (st[n].price, st[n].mile))  # same start rule as the optimiser
        pos, price, nodes = int(st[k].mile), st[k].price, st[k + 1 :]
        dp = [0.0] + [inf] * max_range
    for node in [*nodes, None]:
        if price is not None:  # buy any whole number of miles here
            for f in range(1, max_range + 1):
                dp[f] = min(dp[f], dp[f - 1] + price / mpg)
        nxt = total_miles if node is None else int(node.mile)
        d = nxt - pos
        dp = [dp[f + d] if f + d <= max_range else inf for f in range(max_range + 1)]
        pos = nxt
        if node is None:
            return min(dp)
        price = node.price
    raise AssertionError("unreachable")  # pragma: no cover
