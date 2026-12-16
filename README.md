# FuelRoute API

A Django REST API that takes a start and finish anywhere in the USA and returns the driving route, a map, and the most cost-effective fuel stops along it, for a vehicle with a 500-mile range at 10 MPG, priced from the provided OPIS truck-stop CSV. Each uncached request makes **exactly one routing API call** (OSRM, free, no key). Repeat requests make **zero**. Station matching and optimisation run in memory in **< 50 ms** using a KD-tree and a provably optimal greedy algorithm, which is checked against an exact DP solver in the tests.

**Stack:** Python 3.12 · Django 6.1.4 (latest stable) · DRF 3.18 · drf-spectacular · numpy/scipy (`cKDTree`) · RapidFuzz · SQLite (Postgres/Redis optional) · pytest + Hypothesis · Ruff · Docker · WhiteNoise + gunicorn. The website is served by the same Django app: templates + vanilla ES modules + Leaflet, no build step.

**Live demo:** https://fuelroute-api-two.vercel.app (Vercel + Neon Postgres). Sign in with the one-click demo account on the login page.

---

## Quick start (≤ 5 commands)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py loaddata stations        # 6,626 pre-geocoded stations (no network needed)
python manage.py runserver
```

Or use `make setup && make run` (`PORT=8765 make run` if 8000 is busy). Then open:

| URL | What |
|---|---|
| **http://localhost:8000/** | **Website**: route planner with map, stops, fuel chart, shareable links |
| http://localhost:8000/stations/ | Station explorer: all stations on a clustered map, filters, top-20 cheapest |
| http://localhost:8000/about/ | How the algorithm works |
| http://localhost:8000/api/docs/ | Swagger UI with examples |
| http://localhost:8000/api/v1/route/?start=New%20York,%20NY&finish=Los%20Angeles,%20CA | JSON plan (GET works in a browser) |
| http://localhost:8000/api/v1/route/map/?start=New%20York,%20NY&finish=Los%20Angeles,%20CA | Leaflet map |
| http://localhost:8000/api/v1/stations/?state=TX&max_price=3.2 | Station listing |
| http://localhost:8000/api/v1/places/?q=spring,%20mo | Place autocomplete (offline gazetteer) |
| http://localhost:8000/api/v1/health/ | Health and index status |

To rebuild stations from the raw CSV instead of the fixture (offline, ~3 s): `python manage.py load_stations data/fuel-prices-for-be-assessment.csv`.

**Docker** (Postgres + Redis + gunicorn): `docker compose up --build`, then visit http://localhost:8000.

## Website

A product website on top of the public API, served by Django (one repo, one deploy). Light theme by default; the moon button switches to dark, and the choice is remembered.

### Site map

| URL | Who | What |
|---|---|---|
| `/` | everyone | Landing page: hero with an animated product preview, live dataset numbers, 9 feature cards, how it works, an interactive savings estimate, the live "happening now" feed, an API snippet, FAQ |
| `/login/`, `/signup/` | everyone | Sign-in / sign-up with the **demo account** (credentials shown, plus a one-click demo button), password show/hide and a strength meter |
| `/about/` | everyone | How the algorithm works |
| `/app/` | signed in | **Dashboard**: KPIs, quick plan, getting-started checklist, fuel cost per plan chart, recent and pinned routes, diesel market snapshot, live feed |
| `/app/plan/` | signed in | **Route planner** with a Plan / Live switch (the planning features below) |
| `/app/trips/` | signed in | **Trips & history**: saved vs. history, search, sort, pin, delete, totals, CSV export |
| `/app/stations/` | signed in | **Station explorer** map |
| `/app/insights/` | signed in | **Price insights**: price by state (chart or table, filterable), price histogram, compare two states, the 12 cheapest stops |
| `/app/fleet/` | signed in | **Fleet**: vehicles, annual fuel budget per vehicle, compare every vehicle on one route |
| `/app/tools/` | signed in | **Calculators**: trip cost, detour break-even, tank range, mpg ↔ L/100 km, idling cost, cost per load |
| `/app/developers/` | signed in | **Developers**: API token, endpoint list, curl / Python / JS samples, a live request playground |
| `/app/settings/` | signed in | **Settings**: name, password change, preferences, download my data (JSON), delete account |

The app pages share a navigation rail (a drawer on phones) with the dashboard, planner, live trip, trips, stations, insights, fleet, calculators, developers and settings, plus the command palette, theme toggle and sign out. Unauthenticated visits to `/app/…` redirect to `/login/?next=…`. Old share links (`/?start=…&finish=…`) redirect into the planner.

**Demo account.** `demo@fuelroute.app` / `drive-the-demo-2026` (override with `DEMO_EMAIL` / `DEMO_PASSWORD`). The credentials are public on purpose. The account is created on first use and re-seeded with 3 vehicles and 4 saved trips. It is locked down: it can't be renamed, change its password, create API tokens or be deleted. It is shared, so anyone using it sees the same trips.

**The API stays public.** The assessment's `/api/v1/route/` (and the other read endpoints) work without signing in. Only the website's app pages need a login.

### 38 features

Each feature lives in exactly one place: the planner holds what needs the map (Plan and Live); trips, vehicles and the account have their own pages in the sidebar.

| # | Feature | Where |
|---|---|---|
| 1 | Autocomplete for US places (offline gazetteer) | Plan |
| 2 | Use my location (browser geolocation) as the start | Plan |
| 3 | Vehicle picker: 5 presets + your garage (sets MPG and range) | Plan |
| 4 | Advanced options: corridor, cost per stop, start tank, detour pricing | Plan |
| 5 | Departure time → clock time at every stop and at arrival | Plan |
| 6 | Fuel budget with an over/under meter | Plan |
| 7 | Cost split between drivers, and cost per mile | Plan |
| 8 | CO₂ estimate (10.18 kg per gallon of diesel) | Plan |
| 9 | Hours-of-service plan: driving time, 10 h rests, 30 min breaks | Plan |
| 10 | Price what-if slider (−25 % … +40 %) | Plan |
| 11 | Strategy comparison: cost per stop $0 / $10 / $25 / $50 (click to re-plan) | Plan |
| 12 | Map layer: every station in the corridor that the optimizer passed over | Plan |
| 13 | Save trip ★ (account) | Plan |
| 14 | Return trip in one click | Plan |
| 15 | GPX export for GPS units | Plan |
| 16 | Native share sheet (mobile), copy link, download JSON, printable map | Plan |
| 17 | **Live trip mode**: the server streams the trip in real time (SSE) | Live |
| 18 | Live fuel gauge, range left, money spent, drive time, ETA | Live |
| 19 | Live next stop, progress bar with stop markers, follow-truck camera | Live |
| 20 | Live trip log: refuels, milestones and low-fuel warnings; pause/resume at the same mile; 10×–120× speed | Live |
| 21 | "Happening now" feed: what everyone is planning, with today's totals (anonymous) | Live |
| 22 | Saved trips: pin, delete, re-plan with the same options | Trips & history page |
| 23 | History of every plan, with totals and CSV export | Trips & history page |
| 24 | Your vehicles: add/remove, annual budget, fleet comparison | Fleet page |
| 25 | Sign up / sign in / sign out (email + password), demo account | Sign-in page |
| 26 | Personal stats: trips, miles, fuel planned, savings vs. naive | Dashboard |
| 27 | API token: create, rotate, revoke (shown once), code samples, playground | Developers page |
| 28 | Round trip: price the return leg too (costs differ by direction) | Plan |
| 29 | Cost projector: weekly / monthly / yearly fuel, miles and CO₂ | Plan |
| 30 | Copy the itinerary as text | Plan |
| 31 | Stops as CSV (for spreadsheets) | Plan |
| 32 | Printable trip sheet with a checkbox per stop | Plan |
| 33 | Cheapest fuel near me (25 mi, from your location) | Plan |
| 34 | Map style: auto (theme), streets or satellite | Map |
| 35 | Focus mode: hide the sidebar, full-screen map (F) | Map |
| 36 | Keyboard shortcuts with a `?` help sheet (1/2 Plan/Live, G+letter to jump to a page, F, M, T, S, R) | Everywhere |
| 37 | Live voice announcements (refuels, low fuel, milestones, arrival) | Live |
| 38 | Search and sort saved trips and history | Trips & history page |

**Accounts.** Django's built-in users, with sessions for the website and DRF tokens for scripts (`Authorization: Token …`). Signup and login are CSRF-protected and rate limited (10/min), and passwords go through Django's validators. Every user's trips, vehicles and history are private (`/api/v1/trips/`, `/vehicles/`, `/history/`). The live activity feed exposes only city names and totals.

**Live trip mode.** `GET /api/v1/live/trip/?start=…&finish=…&speed=25&from_mile=0` returns `text/event-stream` events: `start`, a `tick` every 0.5 s (position, fuel, spent, next stop, ETA), `refuel` at each stop, and `arrive`. The replay is derived from the plan, so it adds no routing call (the route is cached). A replay never streams longer than 10 minutes, and gunicorn runs threaded workers so streams don't block other requests.

### Planner and design

* **Planner (`/app/plan/`).** A full-screen map with a floating glass panel:
  * **Inputs:** From/To with instant autocomplete (`/api/v1/places/`), a swap button, advanced options (mpg, range, corridor, cost per stop, start tank, detour pricing) and example chips.
  * **While planning:** a skeleton loader with the planning stages.
  * **Map:** the route draws itself, then a truck drives it and pauses at each stop. Pins are colored by price, with a "Best price" badge.
  * **Results:** cost cards that count up, a stops timeline (click to fly to a stop), a fuel-level sawtooth chart, a performance badge (compute ms, cache hit, routing calls) and friendly error states. An infeasible route draws the fuel gap on the map.
  * **Sharing:** every plan has a shareable URL (Copy link) and a Download JSON button.
* **Station explorer (`/app/stations/`).** All 6,620 stations in price-colored clusters, a state filter and a max-price slider, and a top-20 cheapest table (click a row to zoom).
* **About (`/about/`).** The pipeline, the optimality argument and the assumptions.
* **Design.** A dark "mission control" glass theme:
  * an animated mesh-gradient background with a highway-network canvas built from 400 real station positions (30 fps, paused when the tab is hidden), a grain overlay and pointer parallax;
  * glass panels with a rotating glow border and a cursor spotlight;
  * fonts: Space Grotesk, Inter and JetBrains Mono.
* **Interaction and accessibility:**
  * a light theme toggle, persisted;
  * a command palette on ⌘K / Ctrl+K;
  * a draggable bottom sheet on phones;
  * full `prefers-reduced-motion` support (all motion off, background static);
  * keyboard-navigable autocomplete and palette, and a skip link.
* **Code.** `static/js/app/` holds app logic: `common.js` (API client, CSRF, toasts, theme, palette), `planner.js` and `stations.js`. `static/js/fx/` holds pure effects: `background.js`, `motion.js` and `map-fx.js`. There is no inline JS. POSTs send the CSRF token, and no secrets reach the browser.

## API

### `POST /api/v1/route/` (or `GET` with the same fields as query params)

```bash
curl -s -X POST localhost:8000/api/v1/route/ -H 'Content-Type: application/json' \
  -d '{"start": "Chicago, IL", "finish": "Miami, FL"}'
```

| Field | Default | Notes |
|---|---|---|
| `start`, `finish` | required | `"City, ST"`, `"City, State"`, `"City ST"` or `"lat,lon"` |
| `max_range_miles` | 500 | tank capacity = range / mpg = 50 gal |
| `mpg` | 10 | |
| `corridor_miles` | 10 | max distance of a station from the road |
| `start_fuel_fraction` | 0 | 0 = start empty, 1 = start full |
| `include_detour` | false | rank stations by price + fuel burned on the detour |
| `stop_penalty` | 10 | USD per stop (driver time); `0` = pure fuel-cost optimum |

Response (abridged, real output):

```json
{
  "route": {
    "start":  {"query": "Chicago, IL", "label": "Chicago, IL", "lat": 41.85003, "lon": -87.65005, "state": "IL", "resolved_by": "gazetteer"},
    "finish": {"query": "Miami, FL", "label": "Miami, FL", "lat": 25.77427, "lon": -80.19366, "state": "FL", "resolved_by": "gazetteer"},
    "distance_miles": 1343.7, "duration_hours": 25.31,
    "polyline": "_hiynAvjvdfDaj@b@@nFs~@z@...", "polyline_precision": 6,
    "geojson": {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-87.64998, 41.85], "..."]}}
  },
  "fuel_stops": [
    {"order": 1, "station_id": 3866, "opis_id": 69047, "name": "SPEEDWAY #7461", "address": "I-294 & SR-50/SR-31",
     "city": "Alsip", "state": "IL", "lat": 41.66892, "lon": -87.73866, "price_per_gallon": 3.219,
     "mile_marker": 6.5, "detour_miles": 9.3, "gallons_purchased": 28.714, "cost": 92.43, "fuel_on_arrival_gallons": 0.0},
    {"order": 2, "name": "Thorntons #155", "city": "Louisville", "state": "KY", "price_per_gallon": 2.906,
     "mile_marker": 293.6, "detour_miles": 0.5, "gallons_purchased": 27.166, "cost": 78.94, "...": "..."}
  ],
  "summary": {
    "total_fuel_cost": 393.32, "total_gallons": 133.723, "number_of_stops": 4, "average_price_paid": 2.941,
    "mpg": 10.0, "max_range_miles": 500.0, "tank_capacity_gallons": 50.0,
    "stop_penalty": 10.0, "pure_fuel_optimum_cost": 388.78, "pure_fuel_optimum_stops": 7,
    "naive_cost_comparison": 435.44, "savings_vs_naive": 42.12, "...": "..."
  },
  "assumptions": ["..."],
  "map_url": "/api/v1/route/map/?start=Chicago%2C+IL&finish=Miami%2C+FL",
  "meta": {"routing_api_calls": 1, "geocoding_api_calls": 0, "cache_hit": false, "provider": "osrm",
           "candidate_stations": 104, "compute_ms": 28.7, "total_ms": 1797.8,
           "timings_ms": {"geocode": 0.05, "route": 1768.8, "decode": 10.0, "match": 12.3, "optimize": 3.8, "...": 0}}
}
```

* `polyline` is OSRM's full-resolution geometry (Google polyline, precision 6). `geojson` is the same line resampled every ~1 mile to keep the payload small.
* `meta.routing_api_calls` shows the one-call requirement on every response.

### Errors: always `{"error": {"code", "message", "details"}}`

| Status | `code` | When |
|---|---|---|
| 400 | `validation_error` | bad/missing params (`details` = per-field messages) |
| 400 | `outside_usa` / `location_not_found` | e.g. `"Toronto, ON"`, `"43.65,-79.38"`, unknown town |
| 422 | `infeasible_route` | a stretch longer than the range has no station; `details` gives `gap_start_mile`, `gap_end_mile` and their lat/lon |
| 422 | `route_not_found` | the router has no drivable route |
| 429 | `throttled` | over 60 req/min per IP (protects the free routing API) |
| 502 / 504 | `upstream_unavailable` / `upstream_timeout` | OSRM down / slow after 1 retry |

Other endpoints: `GET /api/v1/route/map/` (HTML), `GET /api/v1/stations/?state=&city=&min_price=&max_price=&page=`, `GET /api/v1/health/`, `GET /api/docs/`, `GET /api/schema/`.

## Architecture

```mermaid
flowchart LR
    C[Client] -->|POST /api/v1/route/| V[api.views<br/>validate + envelope]
    V --> P[routing.planner]
    P -->|1. resolve| L[routing.locations<br/>offline gazetteer]
    L -. only if unknown .-> N[(Nominatim)]
    P -->|2. route| S[routing.service<br/>cache 24h]
    S -. miss: exactly 1 call .-> O[(OSRM / ORS)]
    P -->|3. match| M[routing.matching<br/>query_ball_point]
    M --- K[[stations.index<br/>cKDTree in memory]]
    P -->|4. optimise| G[routing.optimizer<br/>greedy + stop-penalty DP]
    P -->|5. details of chosen stops| DB[(FuelStation<br/>1 in_bulk query)]
    CSV[OPIS CSV] -->|load_stations| DB
    GZ[us_places.csv.gz<br/>GeoNames + Census] --> L
    GZ -->|geocode at load time| DB
```

```
fuelroute/        settings (base/dev/prod/test), urls, wsgi (boot warm-up), geo.py (vectorised geometry)
stations/         FuelStation model, loader.py (parse/filter/dedupe/geocode), gazetteer.py, census.py,
                  index.py (KD-tree), management commands load_stations + build_gazetteer, fixtures/
routing/          providers/ (OSRM, ORS), locations.py, service.py (cache), matching.py,
                  optimizer.py (no Django imports), planner.py (orchestration + timings)
api/              views, serializers (validation + OpenAPI), exceptions (error envelope)
templates/        base.html, index.html (planner), stations.html, about.html, route_map.html (printable map)
static/           css/app.css (design system), js/app/ (page logic), js/fx/ (visual effects), img/
accounts/         users' vehicles, saved trips, plan log; auth/token/garage/trips/history/activity views
tests/            166 tests, incl. dp_solver.py (exact DP used only to verify the optimiser)
scripts/          benchmark.py
```

### 1. Station ingestion (offline, once)

`load_stations` parses the CSV, trims padded fields and **drops 620 Canadian rows** (8,151 → 7,531 US rows). It then **merges 905 duplicates** by OPIS ID + city + state, keeping the lowest price and the most descriptive name, which leaves 6,626 stations. The CSV has no coordinates and its addresses are highway exits, so stations are **geocoded by city + state against an offline gazetteer** (`data/us_places.csv.gz`: 194k places from GeoNames + the US Census Gazetteer). Lookup order:

1. exact normalised name (`St.`→`Saint`, `Ft`→`Fort`, punctuation stripped)
2. spaces removed (`Mc Calla` = `McCalla`)
3. naming variants (`Dundee` → `West Dundee`, `Bronx` → `The Bronx`)
4. a conservative same-state fuzzy match
5. the US Census batch geocoder as a last resort

**Result: 6,620 / 6,626 geocoded (99.91%)**. Each row records `geocode_source` and `geocode_confidence`, and the 6 misses are listed in `data/unmatched_stations.csv`. The upsert is idempotent (`bulk_create(update_conflicts=True)`, batch 1000, stale rows pruned in the same transaction). The output is committed as `stations/fixtures/stations.json` and `data/stations_geocoded.csv`.

### 2. Routing: one call

Free-text locations resolve **locally** against the same gazetteer. Nominatim is called only for inputs the gazetteer doesn't know (e.g. a street address); that is the single case where a second external call can happen, it is cached, and it is reported as `meta.geocoding_api_calls`. A point counts as "in the USA" if its nearest populated place is a US place within 50 miles. The gazetteer also contains Canadian and Mexican towns, so Toronto or Tijuana coordinates are rejected. Then **one** OSRM call: `/route/v1/driving/{lon},{lat};{lon},{lat}?overview=full&geometries=polyline6&steps=false`. Timeouts are 3 s connect / 10 s read with 1 retry and backoff. The result is cached (LocMem, or Redis via `REDIS_URL`) for 24 h, keyed by provider + coordinates rounded to 4 dp. OpenRouteService is a drop-in alternative behind the `RoutingProvider` interface (`ROUTING_PROVIDER=ors`, `ORS_API_KEY=...`).

### 3. Matching stations to the route

At boot, all station coordinates go into a `scipy.spatial.cKDTree` as **3-D unit-sphere vectors**, so chord distance is monotonic in great-circle distance. A parallel numpy price array sits alongside. Per request:

1. Decode the polyline with a vectorised numpy decoder (35k vertices in ~5 ms).
2. Resample every 0.5 mi and compute cumulative mile markers, rescaled to OSRM's road distance.
3. Run **one `query_ball_point` call for all route points** with the corridor radius.
4. Use a small tree over the route points to give each candidate its mile marker and detour distance.
5. Collapse stations sharing the same coordinates (same city centroid) to the cheapest one.

There are no DB queries in the hot path. The only query is one `in_bulk` for the chosen stops' names and addresses.

### 4. Optimisation

Fuel is tracked in miles of range. At the current station **S**:

```
if a station C cheaper than S is within reach:        buy just enough to reach the FIRST such C; go there
elif the destination is within reach:                 buy just enough to finish
else:                                                 fill up; go to the CHEAPEST station within reach
```

**Why this is optimal.** Any fuel bought at S beyond what is needed to reach a cheaper C could have been bought at C instead, so the plan never does that. If S is the cheapest station within one tank, every mile of that tank is cheapest bought at S, so it fills up. An exchange argument then turns any optimal plan into this one without raising its cost. This is the classic "gas station problem" result for a fixed-capacity vehicle on a line. **Verified:** the greedy equals an exact DP solver (`tests/dp_solver.py`) on 300 Hypothesis-generated cases plus 500 seeded random routes, including infeasible ones, where both must agree.

**Stop penalty (product choice).** The pure fuel-cost optimum for New York → Los Angeles is $846.30 over **19 stops**, several of them under 2 gallons (e.g. buying 0.2 gal to reach a station 1¢ cheaper). No dispatcher would accept that plan. So the API minimises `fuel cost + stop_penalty × stops` (default **$10 per stop** of driver time). The method:

1. An exact DP over (station, fuel level) with fuel in whole miles picks *which* stations to stop at. It is vectorised with numpy using a running-min trick, and takes about 4 ms for 233 candidates.
2. The greedy runs on that subset to get exact gallons.
3. The result is never worse than the plain greedy under the penalised objective.

It is verified against brute force over all stop subsets. NY→LA becomes **8 stops for $859.73**, +$13 (1.6%) over the fuel-only optimum. The response always includes `pure_fuel_optimum_cost` and `pure_fuel_optimum_stops`, and `stop_penalty=0` returns exactly the pure optimum.

**Detours.** With `include_detour=true`, stations are ranked by `price × (1 + 2·detour / range)`. That is the round-trip detour fuel amortised over a full tank, so a station 9 miles off the road isn't falsely "cheap". The cost charged is still the pump price.

**Feasibility.** Before planning, every gap is checked: start → first station, station → station, last station → destination. The first gap longer than the range returns `422` with its mile markers and coordinates.

**Naive baseline.** `naive_cost_comparison` fills up at the next station whenever the tank would drop below 10%, buying only what is needed on the last fill. It buys the same gallons, so `savings_vs_naive` is a pure price effect (for example $42 on Chicago → Miami).

## Assumptions

* **Website login gate.** The product pages (`/app/…`) need a session, as asked; the landing page, sign-in, About and the whole REST API stay public, so the assessment endpoint is still callable without an account.
* **Demo account.** I read "a demo mail and text" as a demo email and password that anyone can use. They're shown on the sign-in page, and the account is locked down (see above) so a visitor can't take it over.
* **Empty start (default).** The vehicle starts empty and drives on reserve to the **cheapest station within `corridor_miles` of the start**, then pays for everything from there. With `start_fuel_fraction > 0` it starts with that fraction of a tank and only pays for fuel bought en route.
* **Total cost** = Σ gallons purchased × pump price. The plan arrives with an empty tank (`fuel_at_destination_gallons`). `total_gallons` ≈ `distance / mpg`, minus the short approach to the first station when starting empty.
* **Pricing.** Prices are the CSV's retail prices, treated as current. For duplicate OPIS IDs the lowest listed price is used.
* **Positions.** Station positions are city-level, so mile markers and `detour_miles` are approximate (see limitations).
* **Distances.** Leg distances are measured along the route at the point nearest each station; the off-road detour is reported but not added to fuel burn (unless `include_detour`, which affects ranking only).
* **Stop penalty.** `stop_penalty` defaults to $10. Set it to 0, or `DEFAULT_STOP_PENALTY=0`, to return the strict fuel-cost minimum by default.
* **Website stack.** The brief suggested Tailwind (CDN), Alpine.js, Chart.js, GSAP and CARTO dark tiles. I kept the same look and behaviour with fewer dependencies:
  * hand-written CSS instead of Tailwind: the Tailwind CDN build is for prototyping only and costs Lighthouse points;
  * small vanilla ES modules instead of Alpine;
  * an inline SVG fuel chart instead of Chart.js (~200 KB saved);
  * the Web Animations API and CSS instead of GSAP;
  * **Esri Dark/Light Gray Canvas** tiles instead of CARTO, because CARTO's basemaps now return "API key required" for keyless use.
* **Matching radius.** A point within 50 miles of a US populated place, and nearer to it than to any Canadian or Mexican one, counts as inside the USA.

## Performance

`python scripts/benchmark.py --markdown` runs in-process after the same warm-up `wsgi.py` does, against the public OSRM server:

| Route | Miles | Stops | Fuel cost | Calls cold/warm | Cold ms | Cache-hit ms | Compute ms c/w |
|---|---|---|---|---|---|---|---|
| New York, NY → Los Angeles, CA | 2,800 | 8 | $859.73 | 1/0 | 2,268 | 25.4 | 42.1 / 25.0 |
| Chicago, IL → Miami, FL | 1,344 | 4 | $393.32 | 1/0 | 372 | 16.0 | 21.8 / 15.7 |
| Seattle, WA → Dallas, TX | 2,078 | 6 | $665.91 | 1/0 | 501 | 18.5 | 25.9 / 18.3 |
| Austin, TX → Houston, TX | 162 | 1 | $47.58 | 1/0 | 471 | 4.4 | 6.3 / 4.1 |
| Boston, MA → Washington, DC | 439 | 3 | $146.22 | 1/0 | 309 | 11.3 | 15.6 / 11.1 |
| Denver, CO → Salt Lake City, UT | 520 | 2 | $159.50 | 1/0 | 292 | 7.8 | 9.3 / 7.6 |
| Atlanta, GA → Nashville, TN | 249 | 1 | $73.96 | 1/0 | 297 | 5.5 | 7.7 / 5.4 |
| San Francisco, CA → Las Vegas, NV | – | – | – | – | – | – | `infeasible_route` (see below) |
| Minneapolis, MN → Kansas City, MO | 436 | 2 | $139.94 | 1/0 | 315 | 8.2 | 9.3 / 8.0 |
| Phoenix, AZ → El Paso, TX | 430 | 1 | $125.69 | 1/0 | 298 | 6.3 | 8.7 / 6.1 |

* **Compute < 50 ms on every route** (decode, match, optimise, naive and assemble together).
* **Cache hits** take 4–25 ms in total, with 0 external calls.
* **Cold totals** are ~0.3–0.5 s, dominated by the OSRM round trip. NY→LA cold is ~2.3 s because the public OSRM demo server itself takes ~2.2 s to compute a 2,800-mile route. A self-hosted OSRM answers this in tens of ms.
* **Warm-up.** `wsgi.py` builds both KD-trees at boot and calls `gc.freeze()`. Without that, the first cyclic GC pass over the gazetteer's ~200k long-lived objects added a ~60 ms pause to the first large request.

## Tests

```bash
make test        # ruff + 166 tests, ~99% coverage, no network (HTTP mocked with `responses`)
```

* **Optimiser:** hand-built scenarios (cheaper station ahead, equal prices, destination in range, infeasible gaps, start full vs empty, detour pricing). Greedy = DP on 300 Hypothesis cases + 500 seeded routes. Stop-penalty plan = brute force on 250 random cases.
* **Matching:** corridor filtering, mile-marker order, detour distance, same-location dedupe.
* **Loader:** Canada filtered, duplicates merged at the lowest price, idempotent re-run, stale rows pruned, Census fallback (mocked).
* **API:**
  * response shape and invariants: legs ≤ range, tank ≤ 50 gal, gallons balance
  * `routing_api_calls == 1` cold and `0` on cache hit
  * error codes: 400 non-US, 400 validation, 422 infeasible / no route, 502 provider down, 504 timeout, 429 throttled, 404/405/500 envelopes
  * map HTML, station filters, places autocomplete, stats, health, OpenAPI schema
  * website pages render with Open Graph tags and no inline scripts
  * accounts: signup/login/logout, login CSRF, password rules, token rotate/revoke, per-user isolation, history logging
  * website: public pages, the login gate on all 9 app pages, no open redirect after login, the demo account (seeding, published credentials, lock-down) and a **100× demo sign-in → dashboard → sign-out loop**
  * profile rename, password change (session kept), account deletion, price insights
  * live replay: event order, monotonic miles, fuel within the tank, spent equals the plan total, resume, error envelopes
* **CI:** `.github/workflows/ci.yml` runs ruff, `manage.py check`, the migrations check, schema validation, pytest with `--cov-fail-under=90`, and a fixture load + idempotent reload.

## Deploy

The repo deploys as a single Docker web service. Gunicorn runs 2 workers with `--preload`, WhiteNoise serves hashed, compressed static files, and `DEBUG=False`. On start, the container runs `migrate` and `loaddata stations` (idempotent).

**Vercel (serverless).** Import this repo at vercel.com/new; `vercel.json` routes every request to `fuelroute/vercel_wsgi.py` (settings `fuelroute.settings.vercel`). On a cold start (~3 s) it builds a SQLite database in `/tmp` and loads the station fixture; WhiteNoise serves `static/` directly. Trade-offs, accepted for a demo: accounts and saved trips live in that instance's `/tmp`, so they reset on a cold start (set `DATABASE_URL` to a Postgres database to keep them), and the Live trip stream ends at the function's time limit. Set `DJANGO_SECRET_KEY` in the project's environment variables so sign-ins survive cold starts.

**Render (free).** New → **Blueprint** → select this repo. `render.yaml` sets up the service:

* it generates `DJANGO_SECRET_KEY` and uses `fuelroute.settings.prod`;
* the health check is `/api/v1/health/`;
* Render's own hostname is added to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` automatically (from `RENDER_EXTERNAL_HOSTNAME`);
* add more hosts with `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`.

**Railway / Fly / anything Docker.** Build the `Dockerfile` and set these env vars:

* `DJANGO_SECRET_KEY`
* `DJANGO_ALLOWED_HOSTS=<your host>`
* `DJANGO_CSRF_TRUSTED_ORIGINS=https://<your host>`
* `DJANGO_SECURE_COOKIES=true`

The container listens on `$PORT` (default 8000).

**Cold starts.** Render's free plan sleeps after ~15 minutes idle. The first request then takes ~30–60 s while the container boots and the indexes warm. After that, requests are as fast as locally.

Checked locally with the production settings and gunicorn (DEBUG=False):

* every page and the API return 200, and unknown paths return the JSON 404;
* hashed assets are served `immutable`, and ES module imports are rewritten to the hashed files (`fuelroute/storage.py`), so each module loads once;
* `manage.py check --deploy` leaves only the HSTS and SSL-redirect warnings, both opt-in by env var because the platform's edge terminates TLS.

## Known limitations

* **City-level geocoding.** The CSV has no coordinates and its addresses are highway exits, so every station in a city shares the city's centroid. Detour distances are therefore approximate, and stations in big metros may appear slightly off the highway they serve.
* **Data coverage.** California has only 16 rows, all near the Mexican border, so routes starting in San Francisco or Los Angeles can be infeasible with an empty tank. San Francisco → Las Vegas has no station for 536 mi (`422`, with the gap location). `start_fuel_fraction=1` helps for routes ending in CA (e.g. NY → LA works).
* **OSRM demo server.** It has rate limits and no SLA, and it uses a car profile. For production, self-host OSRM with a truck profile or use ORS `driving-hgv`.
* **Local cache.** LocMem is per process; set `REDIS_URL` so gunicorn workers share the route cache.
* **Live index.** The station index is rebuilt per process at boot. After `load_stations` in production, restart the workers (or add a version check).

## What I'd do next

* **PostGIS** (`ST_DWithin` on a route buffer) to drop the in-memory index once data outgrows RAM, plus real station coordinates from OPIS or a geocoding vendor.
* **Celery jobs** to precompute and cache popular lanes, and to refresh prices on a schedule with **live price feeds**.
* **Truck-aware routing** (height, weight, hazmat) and hours-of-service-aware stop placement.
* **Ops.** Per-stage latency metrics (Prometheus or OpenTelemetry) and Sentry.

---

Data attribution: place names © [GeoNames](https://www.geonames.org/) (CC BY 4.0) and the US Census Bureau Gazetteer (public domain). Map tiles © Esri, HERE, Garmin and OpenStreetMap contributors (website) and © OpenStreetMap contributors (printable map). Routing by OSRM.
