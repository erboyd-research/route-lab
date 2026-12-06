#!/usr/bin/env python3
"""Route Lab: local delivery planning on real roads, plus a Euclidean sandbox."""
import argparse
import json
import math
import mimetypes
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from routing import DEFAULT_STOPS, BOUNDS, RoutingError, optimize_matrix, plan_route, postcode_location

MAX_STOPS = 11
DEFAULT_POINTS = [[100, 250], [670, 100], [220, 380], [490, 170],
                  [180, 95], [690, 360], [360, 290], [450, 430], [340, 70]]


def solve(points):
    """Held–Karp dynamic programming; index 0 is the depot. Return a closed tour."""
    if not isinstance(points, list) or not 1 <= len(points) <= MAX_STOPS + 1:
        raise ValueError(f'Provide a depot and at most {MAX_STOPS} stops.')
    for p in points:
        if (not isinstance(p, list) or len(p) != 2
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in p)
                or not 0 <= p[0] <= 800 or not 0 <= p[1] <= 500):
            raise ValueError('Coordinates must be finite numbers inside the 800 × 500 map.')
    distance = [[math.dist(a, b) for b in points] for a in points]
    solution = optimize_matrix(distance)
    route, total, states = solution['route'], solution['cost'], solution['states']
    baseline = list(range(len(points))) + [0]
    baseline_distance = sum(distance[a][b] for a, b in zip(baseline, baseline[1:]))
    return {'route': route, 'distance': total, 'baseline': baseline,
            'baseline_distance': baseline_distance,
            'saved_percent': 100 * (1 - total / baseline_distance) if baseline_distance else 0,
            'states': states, 'elapsed_ms': solution['elapsed_ms']}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # The browser may have navigated away while routing was in flight.

    def log_request(self, code='-', size='-'):
        # Do not write postcode query values or request bodies to the access log.
        self.log_message('%s %s %s', self.command, urllib.parse.urlsplit(self.path).path, str(code))

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == '/api/config':
            return self.send(200, json.dumps({'stops': DEFAULT_STOPS, 'bounds': BOUNDS}).encode(), 'application/json')
        if path == '/api/postcode':
            try:
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                data = postcode_location(query.get('q', [''])[0])
                return self.send(200, json.dumps(data).encode(), 'application/json')
            except ValueError as exc:
                return self.send(400, json.dumps({'error': str(exc)}).encode(), 'application/json')
            except RoutingError as exc:
                return self.send(503, json.dumps({'error': str(exc)}).encode(), 'application/json')
        # Explicit allowlist: never expose Python source, logs, or .git.
        allowed = {'/': 'index.html', '/index.html': 'index.html', '/sandbox.html': 'sandbox.html',
                   '/style.css': 'style.css', '/map.js': 'map.js'}
        for name in ['leaflet.js', 'leaflet.css', 'images/layers.png', 'images/layers-2x.png',
                     'images/marker-icon.png', 'images/marker-icon-2x.png', 'images/marker-shadow.png']:
            allowed['/vendor/leaflet/' + name] = 'vendor/leaflet/' + name
        if path not in allowed:
            return self.send(404, b'Not found', 'text/plain')
        file = Path(__file__).parent / allowed[path]
        mime = mimetypes.guess_type(str(file))[0] or 'application/octet-stream'
        self.send(200, file.read_bytes(), mime + ('; charset=utf-8' if mime.startswith('text/') else ''))

    def do_POST(self):
        if self.path not in ('/solve', '/api/plan'):
            return self.send(404, b'Not found', 'text/plain')
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 8192:
                raise ValueError('Request must contain 1–8192 bytes of JSON.')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Expected a JSON object.')
            result = (solve(data.get('points')) if self.path == '/solve'
                      else plan_route(data.get('stops'), data.get('return_to_depot', True)))
            self.send(200, json.dumps(result, allow_nan=False).encode(), 'application/json')
        except (ValueError, TypeError, OverflowError) as exc:
            self.send(400, json.dumps({'error': str(exc)}).encode(), 'application/json')
        except RoutingError as exc:
            self.send(503, json.dumps({'error': str(exc)}).encode(), 'application/json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--road-example', action='store_true', help='Calculate the public local-area road example (needs internet)')
    parser.add_argument('--example', action='store_true', help='Print the sample result and exit')
    args = parser.parse_args()
    if args.road_example:
        print(json.dumps(plan_route(DEFAULT_STOPS), indent=2))
    elif args.example:
        print(json.dumps(solve(DEFAULT_POINTS), indent=2))
    else:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
        print(f'Route Lab → http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
