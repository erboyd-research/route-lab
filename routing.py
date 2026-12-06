"""Road-routing adapter. Coordinates throughout are [longitude, latitude]."""
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

MAX_STOPS = 11
# Local prototype: Thamesmead / Abbey Wood / Belvedere and immediate surrounds.
BOUNDS = [0.06, 51.46, 0.20, 51.53]  # west, south, east, north
DEFAULT_STOPS = [
    {'name': 'Abbey Wood station', 'location': [0.1212826, 51.4910902]},
    {'name': 'Belvedere station', 'location': [0.1524405, 51.4921190]},
    {'name': 'Thamesmead town centre', 'location': [0.1090559, 51.5073954]},
    {'name': 'Lesnes Abbey · nearby road access', 'location': [0.1289555, 51.4889564]},
]
ROUTING_URL = os.environ.get('ROUTING_URL', 'https://routing.openstreetmap.de/routed-car').rstrip('/')
_CACHE = {}
_LOCK = threading.Lock()
_LAST_REQUEST = 0.0


class RoutingError(Exception):
    """An external routing/geocoding service could not provide usable data."""


def validate_stops(stops):
    if not isinstance(stops, list) or not 1 <= len(stops) <= MAX_STOPS + 1:
        raise ValueError('Provide a depot and at most 11 delivery stops.')
    for stop in stops:
        if not isinstance(stop, dict) or not isinstance(stop.get('name'), str) or not 1 <= len(stop['name'].strip()) <= 100:
            raise ValueError('Each stop needs a name of 1–100 characters.')
        point = stop.get('location')
        if (not isinstance(point, list) or len(point) != 2
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in point)):
            raise ValueError('Each location must contain finite [longitude, latitude] numbers.')
        if not BOUNDS[0] <= point[0] <= BOUNDS[2] or not BOUNDS[1] <= point[1] <= BOUNDS[3]:
            raise ValueError('Keep stops in the Belvedere / Thamesmead / Abbey Wood demo area.')
    return stops


def optimize_matrix(matrix, return_to_depot=True):
    """Exact directed Held–Karp tour, or open path, starting at index zero."""
    n = len(matrix)
    if not 1 <= n <= MAX_STOPS + 1 or any(not isinstance(row, list) or len(row) != n for row in matrix):
        raise ValueError('Expected a square matrix for up to 12 locations.')
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for row in matrix for v in row):
        raise ValueError('Every stop must be reachable by road from every other stop.')
    started = time.perf_counter()
    baseline = list(range(n)) + ([0] if return_to_depot else [])
    if n == 1:
        return {'route': baseline, 'cost': 0.0, 'states': 0, 'elapsed_ms': 0.0}
    m = n - 1
    costs, parents = {}, {}
    for j in range(m):
        costs[1 << j, j] = matrix[0][j + 1]
        parents[1 << j, j] = None
    for mask in range(1, 1 << m):
        for j in range(m):
            if not mask & (1 << j):
                continue
            previous = mask ^ (1 << j)
            if not previous:
                continue
            costs[mask, j], parents[mask, j] = min(
                (costs[previous, k] + matrix[k + 1][j + 1], k)
                for k in range(m) if previous & (1 << k))
    mask = (1 << m) - 1
    cost, j = min((costs[mask, j] + (matrix[j + 1][0] if return_to_depot else 0), j) for j in range(m))
    reverse = []
    while j is not None:
        reverse.append(j + 1)
        parent = parents[mask, j]
        mask ^= 1 << j
        j = parent
    return {'route': [0] + reverse[::-1] + ([0] if return_to_depot else []),
            'cost': cost, 'states': len(costs), 'elapsed_ms': (time.perf_counter() - started) * 1000}


def fetch_json(url):
    """Cache small provider responses for five minutes; serialize requests politely."""
    global _LAST_REQUEST
    with _LOCK:
        cached = _CACHE.get(url)
        if cached and time.monotonic() - cached[0] < 300:
            return cached[1]
        time.sleep(max(0, 1.05 - (time.monotonic() - _LAST_REQUEST)))
        _LAST_REQUEST = time.monotonic()
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'RouteLab/0.2 (local delivery routing prototype)', 'Accept': 'application/json'})
            with urllib.request.urlopen(request, timeout=20) as response:
                data = json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and url.startswith('https://api.postcodes.io/'):
                raise ValueError('Postcode not found. Check it or place the stop on the map.') from exc
            raise RoutingError('The public map service is unavailable or rate-limiting requests. Please try again later.') from exc
        except (OSError, ValueError) as exc:
            raise RoutingError('Could not reach the public map service. Check your internet connection and try again.') from exc
        if len(_CACHE) >= 128:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[url] = (time.monotonic(), data)
        return data


def osrm(service, points, **options):
    coordinates = ';'.join(f'{lon:.7f},{lat:.7f}' for lon, lat in points)
    options['radiuses'] = ';'.join(['250'] * len(points))
    url = f'{ROUTING_URL}/{service}/v1/driving/{coordinates}?{urllib.parse.urlencode(options)}'
    data = fetch_json(url)
    if not isinstance(data, dict) or data.get('code') != 'Ok':
        code = data.get('code') if isinstance(data, dict) else ''
        if code in ('NoSegment', 'NoRoute', 'NoTable'):
            raise ValueError('A stop has no reachable driving road within 250 m, or no connected route. Move it to a nearby road.')
        raise RoutingError('The routing service returned an unusable result. Try again later.')
    return data


def postcode_location(postcode):
    if not isinstance(postcode, str):
        raise ValueError('Enter a full UK postcode.')
    normalized = re.sub(r'\s+', '', postcode).upper()
    if not re.fullmatch(r'[A-Z]{1,2}[0-9][A-Z0-9]?[0-9][A-Z]{2}', normalized):
        raise ValueError('Enter a full UK postcode, for example SE2 9RH.')
    data = fetch_json('https://api.postcodes.io/postcodes/' + urllib.parse.quote(normalized))
    try:
        result = data['result']
        stop = {'name': result['postcode'], 'location': [result['longitude'], result['latitude']]}
        validate_stops([stop])
        return stop
    except (KeyError, TypeError):
        raise RoutingError('The postcode service returned an unusable result.') from None


def plan_route(stops, return_to_depot=True):
    validate_stops(stops)
    if type(return_to_depot) is not bool:
        raise ValueError('return_to_depot must be true or false.')
    points = [stop['location'] for stop in stops]
    n = len(points)
    if n == 1:
        return {'route': [0, 0] if return_to_depot else [0], 'baseline': [0, 0] if return_to_depot else [0],
                'duration_seconds': 0, 'baseline_duration_seconds': 0, 'distance_meters': 0,
                'baseline_distance_meters': 0, 'saved_percent': 0, 'states': 0, 'elapsed_ms': 0,
                'geometry': {'type': 'LineString', 'coordinates': []}, 'baseline_geometry': {'type': 'LineString', 'coordinates': []},
                'snapped': [{'location': points[0], 'distance': 0, 'name': ''}], 'legs': [], 'warnings': [], 'matrix_duration_seconds': 0}
    table = osrm('table', points, annotations='duration')
    try:
        solution = optimize_matrix(table['durations'], return_to_depot)
        snapped = [{'location': p['location'], 'distance': p['distance'], 'name': p.get('name', '')} for p in table['sources']]
        if len(snapped) != n or len(table['durations']) != n:
            raise KeyError('Wrong matrix size')
        for point in snapped:
            if (not isinstance(point['location'], list) or len(point['location']) != 2
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in point['location'])
                    or type(point['distance']) not in (int, float)
                    or not math.isfinite(point['distance']) or point['distance'] < 0):
                raise KeyError('Invalid road snap')
    except (KeyError, TypeError):
        raise RoutingError('The routing service returned an incomplete travel-time matrix.') from None
    baseline = list(range(n)) + ([0] if return_to_depot else [])

    def road_route(order):
        data = osrm('route', [points[i] for i in order], overview='full', geometries='geojson',
                    steps='false', continue_straight='false')
        try:
            route = data['routes'][0]
            if len(route['legs']) != len(order) - 1:
                raise KeyError('Wrong leg count')
            for item in [route, *route['legs']]:
                for key in ['duration', 'distance']:
                    value = item[key]
                    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                        raise KeyError('Invalid route measurements')
            geom = route['geometry']
            if geom['type'] != 'LineString' or len(geom['coordinates']) < 2:
                raise KeyError('Missing road geometry')
            for point in geom['coordinates']:
                if (not isinstance(point, list) or len(point) != 2
                        or any(type(v) not in (int, float) or not math.isfinite(v) for v in point)):
                    raise KeyError('Invalid road geometry')
            return route
        except (KeyError, IndexError, TypeError):
            raise RoutingError('The routing service returned incomplete road geometry.') from None

    optimal = road_route(solution['route'])
    before = optimal if solution['route'] == baseline else road_route(baseline)
    total, original = optimal['duration'], before['duration']
    warnings = [f"Stop {'D' if i == 0 else i} was snapped {p['distance']:.0f} m to a road. Check the access point."
                for i, p in enumerate(snapped) if p['distance'] > 50]
    if abs(total - solution['cost']) > max(5, total * .01):
        warnings.append('Continuous-route timing differs from the pairwise matrix. The order is optimal for the matrix, not guaranteed for continuous-route constraints.')
    return {'route': solution['route'], 'baseline': baseline, 'duration_seconds': total,
            'baseline_duration_seconds': original, 'distance_meters': optimal['distance'],
            'baseline_distance_meters': before['distance'], 'saved_percent': 100 * (1 - total / original) if original else 0,
            'states': solution['states'], 'elapsed_ms': solution['elapsed_ms'], 'matrix_duration_seconds': solution['cost'],
            'geometry': optimal['geometry'], 'baseline_geometry': before['geometry'], 'snapped': snapped,
            'legs': [{'from': a, 'to': b, 'duration_seconds': leg['duration'], 'distance_meters': leg['distance']}
                     for a, b, leg in zip(solution['route'], solution['route'][1:], optimal['legs'])], 'warnings': warnings}
