# Route Lab

A small **real-road delivery planner for Belvedere, Thamesmead and Abbey Wood**,
south-east London. Set a depot, add up to 11 deliveries, and find the order with
the lowest estimated driving time. This is a working local prototype, not
production dispatch software or a live-traffic navigation service.

## Preview

### Desktop

![Route Lab desktop preview](preview.png)

### Mobile

![Route Lab mobile preview](preview-mobile.png)

## Run

```sh
cd route-lab
python3 app.py
```

Open **http://127.0.0.1:8000** in a modern browser. Keep the server running.
Python 3.10+; no Python packages or API key needed. **Internet access is needed**
for map tiles, road routing and postcode lookup. Leaflet 1.9.4 is vendored locally.
Use `python3 app.py --port 8080` to choose another port.

## Build a delivery round

1. Start with the public local example, or **Clear deliveries** to retain only
   the starting depot.
2. Click the map, enter a UK postcode, or use the exact latitude/longitude form
   to add a delivery. The prototype accepts stops within longitude 0.06–0.20,
   latitude 51.46–51.53, covering the named area and immediate surroundings.
3. Drag pins to the actual vehicle access point. **A postcode is an area, not a
   doorstep.** Road snapping is limited to 250 m. Orange dotted connectors
   indicate the offset to a road; they are **not drivable route segments**.
4. Use **Set as depot** to change the fixed starting point. Leave **Return to
   the depot** checked for a round trip, or uncheck it to finish at the best
   final delivery. This does not enforce a specific finishing address.
5. Press **Optimize driving route**. Changes invalidate the previous route;
   edits do not automatically send routing requests.
6. Compare with the input-order route, add a fixed number of minutes per delivery,
   and inspect the ordered itinerary. Delivery time affects elapsed totals but
   not the optimal order because it is the same for every ordering.
7. **Export itinerary CSV** or open **Navigate** beside a leg to hand off to
   Google Maps. Each link opens one leg, not a complete multi-stop itinerary.
   Google Maps may calculate a different path or ETA; opening a link shares the
   two road-access coordinates with Google. This app does not provide spoken
   directions, live vehicle tracking, or navigation progress.

### The public example

Start at **Abbey Wood station**, with deliveries at **Belvedere station**,
**Thamesmead town centre**, and **Lesnes Abbey** (nearby road access).
These are illustrative public landmarks, not customer addresses or verified
parking/loading places. Check local access before driving.

During development, the routing service returned:

- Optimized order: **Abbey Wood → Lesnes Abbey → Belvedere → Thamesmead → Abbey Wood**.
- Estimated driving: **18.4 min / 11.53 km**, versus **20.2 min** in input order.
- Estimated saving: **1.8 min / 8.8%**, excluding delivery time.
- A **60 m road snap at Lesnes Abbey**, shown as an access warning.

These are service estimates, not measured driving times. Results can change
with the provider's map data and routing profile; they do not include live traffic.
The input-order comparison is illustrative, not a comparison against commercial
route-planning products.

## How the optimization works

1. OSRM's **Table API** supplies a directed travel-time matrix on mapped roads.
   One-way streets and other mapped car restrictions can make A → B differ
   from B → A. Speeds come from the routing profile, not live traffic.
2. **Held–Karp dynamic programming** computes the exact minimum-cost stop order
   for that matrix, supporting both a depot-return tour and an open route.
   Complexity is O(n² 2ⁿ) time / O(n 2ⁿ) memory for n deliveries. At 11 deliveries,
   there are 11,264 DP states.
3. OSRM's **Route API** provides road-following GeoJSON for the chosen order
   and the input-order comparison, plus per-leg time and distance.

**Optimality is for the supplied pairwise matrix**, not a promise of the fastest
real-world journey. Matrix times and continuous multi-waypoint routing can differ;
the app warns if the totals differ by more than 5 seconds or 1% (whichever is larger).
It never silently substitutes straight-line geometry if road routing fails.

## Privacy, dependencies and limits

- Map tiles: [OpenStreetMap](https://www.openstreetmap.org/copyright), subject to
  the [OSM tile usage policy](https://operations.osmfoundation.org/policies/tiles/).
  The browser makes normal viewport tile requests; no tile scraping or prefetching.
- Routing: the public [FOSSGIS OSRM car service](https://routing.openstreetmap.de/),
  using OpenStreetMap data. Coordinates (not stop labels) leave your machine.
- Postcodes: [Postcodes.io](https://postcodes.io/). Postcodes leave your machine.
- Provider responses, including coordinates and postcode results, are cached
  **in server memory** for five minutes, up to 128 entries. Public-service requests
  are serialized and spaced by at least 1.05 seconds. No API key is embedded.
- Stops and labels stay in browser memory and are lost on reload. The server does
  not persist submitted stops, and its access log omits query strings and bodies.
  Exported CSVs contain your stop labels and coordinates: handle them accordingly.
- Only submit customer locations if you have permission to share them with these
  providers. This prototype is not a reviewed personal-data processing system.
- Free public services have usage limits and **no uptime guarantee**. For real
  delivery operations, use a suitable contracted provider or self-hosted routing,
  and a tile service licensed for your load. There is no offline road-routing mode.
- This is a **car profile**, not van/HGV routing: no vehicle dimensions, height,
  weight, loading-bay availability, time windows, capacity, multi-driver planning,
  delivery priorities, live road closures or live traffic. Follow road signs and
  verify access/parking. Plan while parked; do not interact with it while driving.
- The server binds to **127.0.0.1**. It has no authentication or deployment hardening;
  do not expose it publicly as-is. The GitHub repository remains private.

To point the server at a compatible OSRM deployment:

```sh
ROUTING_URL=http://127.0.0.1:5000 python3 app.py
```

The base URL must expose `/table/v1/driving/…` and `/route/v1/driving/…`.
Map tiles and postcode lookup still use their public providers.

## Verify

```sh
python3 -m unittest -v       # deterministic; does not contact external services
python3 app.py --road-example  # live public-area road calculation; needs internet
python3 app.py --example    # original Euclidean calculation; works offline
```

Tests compare directed open and closed optimization with exhaustive search,
exercise the 11-stop limit, validate geography/inputs, mock road-service failures,
check caching and postcode handling, and verify that private files cannot be
served. The original Euclidean optimizer and API are also regression-tested.

### Optional live browser checks

```sh
uv run --with playwright python -m playwright install --with-deps chromium
uv run --with playwright python browser_check.py
```

Requires internet and working public services. The browser check uses only the
public example and a public postcode, verifies loaded map tiles and road geometry,
exercises dragging, depot changes, postcode and coordinate entry, open routes,
CSV download, navigation links, service-time totals, capacity, stale-response
handling, outages and mobile layout, and captures both previews above.
Playwright is a development dependency only. The test deliberately checks live
service behavior, so provider changes can require updating example expectations.

## Files and original sandbox

- `app.py`: local HTTP server, allowlisted assets and JSON endpoints.
- `routing.py`: road adapter, validation, caching and directed exact optimizer.
- `index.html`, `map.js`, `style.css`: Leaflet-based delivery planner.
- `vendor/leaflet/`: Leaflet 1.9.4 and its BSD-2-Clause licence.
- `test_app.py`, `test_routing.py`: deterministic tests.
- `browser_check.py`: optional live integration and browser checks.
- `sandbox.html`: original synthetic map, accessible at **/sandbox.html**.

The original sandbox still uses `/solve` for exact Euclidean round trips with
up to 11 stops, runs without internet, and retains its 51.1% sample distance saving.
