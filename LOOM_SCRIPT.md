# Loom talk track (~5 minutes)

**Setup before recording:**

* Run `make run`.
* Import `postman_collection.json` and set `baseUrl`.
* Have [`README.md`](README.md) and these files open in the editor: `stations/loader.py`, `stations/index.py`, `routing/matching.py`, `routing/optimizer.py`, `routing/planner.py`, `api/views.py`.
* **Restart the server right before recording** so request #1 is a real cold call (the route cache is in-process).

---

### 0:00 – Intro & problem (30 s)

> "This is FuelRoute, a Django 6.1 / DRF API. You give it a start and finish in the US and it returns the route, a map, and the cheapest fuel stops for a truck with 500 miles of range at 10 mpg, priced from the OPIS CSV. Two constraints drove the design: it has to be fast, and it may call the routing API only once per request."

### 0:30 – Postman demo: New York → Los Angeles (60 s)

* Send **#1 Long route**.
* Scroll `fuel_stops`: ordered, with mile marker, price, gallons and cost. Every leg is under 500 miles (the Postman tests assert this, and that the tank never exceeds 50 gal).
* `summary`:
  * total fuel cost **≈ $860** over 8 stops
  * `naive_cost_comparison`: a driver who refills whenever under 10% pays **≈ $928**
  * `pure_fuel_optimum_cost` **$846** comes with 19 stops, some of them 0.2-gallon top-ups. That's why there's a `stop_penalty`, which I'll come back to.
* `meta`:
  * **`routing_api_calls: 1`**
  * `compute_ms` ≈ **40 ms**; nearly all of `total_ms` is the public OSRM server
  * per-stage `timings_ms`

### 1:30 – Web app & map (30 s)

* Open http://localhost:8000/, click the "Chicago → Miami" example, and walk through the cost cards and the stop list. Click a stop to zoom the map to it.

* Open `map_url` in the browser.
* Point out the route line, A/B markers, numbered stops (click one for the popup) and the summary panel.
* > "This page reuses the cached route: no extra routing call."

### 2:00 – Cache hit + error cases (45 s)

* **#5 Cache hit** → `cache_hit: true`, `routing_api_calls: 0`, total ≈ 20 ms.
* **#3 Toronto** → `400 outside_usa`.
  > "Locations resolve against an offline gazetteer that also has Canadian and Mexican towns."
* **#4 San Francisco → Las Vegas** → `422 infeasible_route` with the exact gap (mile 0 → 536) and its coordinates.
  > "That's real: the CSV has only 16 California rows, all near the Mexican border."
* Mention the 502/504 tests: OSRM down or slow, with 1 retry and a clean error envelope.

### 2:45 – Code tour (90 s)

1. **`stations/loader.py`**: CSV → filter Canada (620 rows) → merge 905 duplicate OPIS IDs at the lowest price.
   * The CSV has no coordinates and its addresses are highway exits, so I geocode by **city + state offline**: GeoNames + Census gazetteer; exact → compact → variants → fuzzy → Census batch.
   * 99.91% geocoded. Done once at load time and committed as a fixture, never during a request.
2. **`stations/index.py` + `routing/matching.py`**:
   * At boot, stations go into a `cKDTree` as 3-D unit vectors, so Euclidean distance tracks great-circle distance.
   * Per request: decode the polyline (vectorised numpy), resample every half mile, run **one `query_ball_point` for all route points**, then a route tree gives each candidate its mile marker and detour.
   * No DB access until the final `in_bulk` of the chosen stops.
3. **`routing/optimizer.py`** (no Django imports):
   * The greedy: if something cheaper is in reach, buy just enough to get to the first one. Otherwise fill up and go to the cheapest in reach.
   * The exchange argument for why that's optimal.
   * Then `plan_with_stop_penalty`: an exact numpy DP over fuel levels picks which stations to stop at, and the greedy sets the gallons. NY→LA goes from 19 stops to 8 for $13 more, and `stop_penalty=0` returns the pure optimum.
4. **`routing/planner.py` → `api/views.py`**: orchestration with per-stage timers; thin views; one error envelope.

### 4:15 – Tests & benchmark (30 s)

* Run `make test`:
  * 117 tests, ~99% coverage, no network
  * greedy = exact DP on 800 random routes (Hypothesis + seeded)
  * stop-penalty plan = brute force
  * API asserts `routing_api_calls == 1`, then `0` on the cache hit
* Show the benchmark table in the README:
  * compute < 50 ms on every route
  * cache hits 4–25 ms
  * cold ≈ 0.3–0.5 s, except NY→LA, where the public OSRM server takes ~2 s
* Mention the `gc.freeze()` warm-up trick.

### 4:45 – Wrap-up (15 s)

> "Main limitations: city-level station coordinates and the OSRM demo server. Next I'd add PostGIS, real station coordinates, Celery to precompute popular lanes, and live prices. Thanks for watching."
