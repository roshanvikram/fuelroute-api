# Loom talk track (~5 minutes)

**Setup before recording:**

* **Postman.** Import `postman_collection.json` and set `baseUrl` to the live URL (or `http://localhost:8000`).
* **Wake the deployment.** Open the live site once, about a minute before recording, so the free instance is awake. **Don't** plan NY→LA there yet: request #1 should be a real cold call.
* **Editor.** Open these files: `stations/loader.py`, `stations/index.py`, `routing/matching.py`, `routing/optimizer.py`, `routing/planner.py`, `api/views.py`, `static/js/app/planner.js`.
* **Browser tabs.** Open the live `/`, `/stations/` and `/about/`.

---

### 0:00 – Intro (25 s)

> "This is FuelRoute, a Django 6.1 / DRF API with a website on top. Give it a start and finish in the US and it returns the route, the cheapest fuel stops for a truck with 500 miles of range at 10 mpg, priced from the OPIS CSV, and the total cost. Two constraints drove the design: it must be fast, and it may call the routing API only once."

### 0:25 – Postman: New York → Los Angeles (50 s)

* Send **#1 Long route**.
* `fuel_stops`: ordered, each with mile marker, price, gallons and cost. Every leg is under 500 mi and the tank never exceeds 50 gal; the Postman tests assert both.
* `summary`:
  * total fuel cost **≈ $860** over 8 stops
  * `naive_cost_comparison`: a driver who refills whenever under 10% pays **≈ $928**
  * `pure_fuel_optimum_cost` **$846** needs 19 stops, some of them 0.2-gallon top-ups. That's why there's a $10 `stop_penalty`.
* `meta`:
  * **`routing_api_calls: 1`**
  * `compute_ms` ≈ **40 ms**; the rest of `total_ms` is the public OSRM server
  * per-stage `timings_ms`

### 1:15 – Cache hit + errors (30 s)

* **#5 Cache hit**: `cache_hit: true`, `routing_api_calls: 0`, ≈ 20 ms.
* **#3 Toronto**: `400 outside_usa`.
  > "Locations resolve against an offline gazetteer that also has Canadian and Mexican towns."
* **#4 San Francisco → Las Vegas**: `422 infeasible_route` with the exact gap location.
  > "The CSV has only 16 California rows."

### 1:45 – Website tour on the live URL (45 s)

* **Hero.** The live stats count up. The background is a network drawn from 400 real station positions.
* **Planner.**
  * Type "chi": autocomplete comes from the same offline gazetteer.
  * Pick Chicago → Miami and plan. The route draws itself, a truck drives it and pauses at each stop, and pins are colored by price with a "Best price" badge.
  * Walk through the cost cards, the fuel-level sawtooth chart (never below zero, never above 50 gal), the timeline (click a stop to fly to it) and the performance badge.
  * Click **Copy link**, open it in a new tab: the same plan comes back from the cache. Then **Download JSON**.
* **Phone width.** The panel becomes a draggable bottom sheet.
* **Live tab.** Press start: the server streams the trip (SSE). The truck drives, the gauge drains, and refuels show in the log. Mention there's no extra routing call.
* **Plan tools.** Compare strategies, the price what-if slider, and the corridor-stations layer.
* **Sign in.** Save the trip and show Trips, Garage, and an API token in Account.
* **⌘K.** Jump to another route. Toggle the dark theme.
* **Station explorer.** Price-colored clusters, the state filter and the top-20 cheapest table.

### 2:30 – Code tour (105 s)

1. **`stations/loader.py`**: CSV → drop 620 Canadian rows → merge 905 duplicate OPIS IDs at the lowest price.
   * The addresses are highway exits with no coordinates, so I geocode by **city + state offline**: exact → compact → variants → fuzzy → Census batch.
   * 99.91% geocoded, once at load time, committed as a fixture.
2. **`stations/index.py` + `routing/matching.py`**:
   * At boot, stations go into a `cKDTree` as 3-D unit vectors.
   * Per request: decode the polyline (vectorised numpy), resample every half mile, run **one `query_ball_point` for all route points**, then a route tree gives each candidate its mile marker and detour.
   * No DB in the hot path.
3. **`routing/optimizer.py`** (no Django imports):
   * The greedy: if something cheaper is in reach, buy just enough to get there. Otherwise fill up and go to the cheapest in reach.
   * Explain why that's optimal (exchange argument).
   * Then the stop-penalty DP picks which stops to make and the greedy sets the gallons.
4. **`routing/planner.py` → `api/views.py`**: per-stage timers, thin views, one error envelope.
5. **Frontend**, briefly:
   * served by Django, no build step;
   * `static/js/app` holds page logic, `static/js/fx` holds effects;
   * CSRF on POST; reduced-motion turns all animation off.

### 4:15 – Tests & benchmark (30 s)

* Run `make test`:
  * 166 tests, ~99% coverage, no network
  * greedy = exact DP on 800 random routes
  * stop-penalty plan = brute force
  * the API asserts `routing_api_calls == 1`, then `0` on the cache hit
* README benchmark table:
  * compute < 50 ms on every route
  * cache hits 4–25 ms
  * cold ≈ 0.3–0.5 s, except NY→LA, where the public OSRM server takes ~2 s

### 4:45 – Wrap-up (15 s)

> "Limitations: city-level station coordinates, the OSRM demo server, and free-tier cold starts. Next: PostGIS, real station coordinates, Celery to precompute popular lanes, live prices. Thanks for watching."
