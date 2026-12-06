#!/usr/bin/env python3
"""Route Lab: a dependency-free, exact Euclidean delivery-route demo."""
import argparse
import json
import math
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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
    start = time.perf_counter()
    n = len(points)
    distance = [[math.dist(a, b) for b in points] for a in points]
    baseline = list(range(n)) + [0]
    baseline_distance = sum(distance[a][b] for a, b in zip(baseline, baseline[1:]))
    if n == 1:
        route, total, states = [0, 0], 0.0, 0
    else:
        m = n - 1
        costs, parents = {}, {}
        for j in range(m):
            costs[1 << j, j] = distance[0][j + 1]
            parents[1 << j, j] = None
        for mask in range(1, 1 << m):
            for j in range(m):
                if not mask & (1 << j):
                    continue
                previous = mask ^ (1 << j)
                if not previous:
                    continue
                best, parent = min(
                    (costs[previous, k] + distance[k + 1][j + 1], k)
                    for k in range(m) if previous & (1 << k))
                costs[mask, j], parents[mask, j] = best, parent
        mask = (1 << m) - 1
        total, j = min((costs[mask, j] + distance[j + 1][0], j) for j in range(m))
        reverse = []
        while j is not None:
            reverse.append(j + 1)
            parent = parents[mask, j]
            mask ^= 1 << j
            j = parent
        route, states = [0] + reverse[::-1] + [0], len(costs)
    return {'route': route, 'distance': total, 'baseline': baseline,
            'baseline_distance': baseline_distance,
            'saved_percent': 100 * (1 - total / baseline_distance) if baseline_distance else 0,
            'states': states, 'elapsed_ms': (time.perf_counter() - start) * 1000}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path not in ('/', '/index.html'):
            return self.send(404, b'Not found', 'text/plain')
        self.send(200, Path(__file__).with_name('index.html').read_bytes(), 'text/html; charset=utf-8')

    def do_POST(self):
        if self.path != '/solve':
            return self.send(404, b'Not found', 'text/plain')
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 8192:
                raise ValueError('Request must contain 1–8192 bytes of JSON.')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Expected an object with a points array.')
            result = solve(data.get('points'))
            self.send(200, json.dumps(result).encode(), 'application/json')
        except (ValueError, TypeError, OverflowError) as exc:
            self.send(400, json.dumps({'error': str(exc)}).encode(), 'application/json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--example', action='store_true', help='Print the sample result and exit')
    args = parser.parse_args()
    if args.example:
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
