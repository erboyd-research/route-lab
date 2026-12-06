# Route Lab

Built with [Freehand](https://github.com/microsoft/FreeHand), an AI coding agent, as a demonstration of what it can produce.

A small interactive demonstration of operations research, full-stack development,
and algorithm verification. Python standard library only; no packages or external
services are needed to run it.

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
Use `python3 app.py --port 8080` to choose another port.

- Click empty map space to add a stop (maximum 11).
- Drag any numbered stop, or the depot marked **D**, to move it.
- Use **Add stop**, **Remove last**, and **Reset** without a mouse.
- Toggle the input-order comparison; inspect distances and the optimal itinerary.

The initial eight-stop example reduces distance from **3,535.3 to 1,730.3 units**:
**51.1% less travel** compared with visiting the stops in their input order.
This is an illustrative baseline, not a claim of improvement over other route planners.

## Verify

```sh
python3 -m unittest -v
python3 app.py --example
```

Nine tests cover exhaustive-search agreement on 28 seeded small instances,
closed-tour validity, a known square, repeated coordinates, the maximum size,
invalid inputs, page delivery, and the JSON endpoint.

## How it works

The exact Held–Karp algorithm stores the shortest path to each final stop for
each subset of visited stops, then closes the tour back to the depot. Complexity
is O(n² 2ⁿ) time and O(n 2ⁿ) space for n delivery stops. At 11 stops this is
11,264 dynamic-programming states, rather than 11! complete orderings.

`app.py` provides the solver and a local HTTP server. `index.html` contains the
responsive SVG interface. `test_app.py` verifies the solver and HTTP API.
The browser sends coordinates to `POST /solve` and draws the returned itinerary.
Outdated responses are ignored when the map changes during calculation.

**Scope:** One vehicle, straight-line Euclidean distances, start and finish at
the same depot, and every stop visited once. Coordinates are abstract units,
not geographic locations. No road network, traffic, capacity constraints,
or time windows. Optimality applies only to this simplified model, up to
floating-point precision. The server binds to loopback and is a local demo,
not a production deployment.

## Optional browser checks

`browser_check.py` checks adding, removing, dragging, resetting, comparison
visibility, stop limits, and mobile overflow, then captures `preview.png` and
`preview-mobile.png`. This optional test requires Playwright and Chromium:

```sh
uv run --with playwright python -m playwright install --with-deps chromium
uv run --with playwright python browser_check.py
```

Playwright is only a development/testing dependency, not an application dependency.
