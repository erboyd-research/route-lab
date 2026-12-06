"""Deterministic road-planner tests. No external services used."""
import itertools
import json
import random
import unittest
from unittest.mock import patch
import routing
import test_app


def geometry(order):
    return {'type': 'LineString', 'coordinates': [routing.DEFAULT_STOPS[i]['location'] for i in order]}


class MatrixTests(unittest.TestCase):
    def test_directed_closed_and_open_match_exhaustive(self):
        rng = random.Random(81)
        for n in range(1, 8):
            for closed in [False, True]:
                matrix = [[rng.randrange(1, 900) if i != j else 0 for j in range(n)] for i in range(n)]
                result = routing.optimize_matrix(matrix, closed)
                candidates = ([0, *p, *([0] if closed else [])] for p in itertools.permutations(range(1, n)))
                best = min(sum(matrix[a][b] for a, b in zip(route, route[1:])) for route in candidates)
                self.assertEqual(best, result['cost'])
                self.assertEqual(result['route'][0], 0)
                interior = result['route'][1:-1] if closed else result['route'][1:]
                self.assertEqual(sorted(interior), list(range(1, n)))
                if closed:
                    self.assertEqual(result['route'][-1], 0)

    def test_directed_not_symmetric(self):
        matrix = [[0, 1, 10], [10, 0, 1], [1, 10, 0]]
        self.assertEqual(routing.optimize_matrix(matrix)['route'], [0, 1, 2, 0])
        self.assertEqual(routing.optimize_matrix(matrix)['cost'], 3)

    def test_maximum_size(self):
        result = routing.optimize_matrix([[0 if a == b else 1 for b in range(12)] for a in range(12)])
        self.assertEqual(result['states'], 11264)
        self.assertEqual(result['cost'], 12)

    def test_invalid_matrix(self):
        for matrix in [[], [[0, 2]], [[0, None], [1, 0]], [[0, -1], [1, 0]], [[float('nan')]], [[float('inf')]], [[True]]]:
            with self.subTest(matrix=matrix), self.assertRaises(ValueError):
                routing.optimize_matrix(matrix)


class RoadTests(unittest.TestCase):
    def test_stop_validation(self):
        for stops in [None, [], routing.DEFAULT_STOPS*4, [{'name': '', 'location': [0.12, 51.49]}],
                      [{'name': 'A', 'location': [0.12, float('nan')]}],
                      [{'name': 'A', 'location': [True, 51.49]}],
                      [{'name': 'A', 'location': [-0.12, 51.49]}],
                      [{'name': 'A', 'location': [0.12, 53]}], [{}]]:
            with self.subTest(stops=stops), self.assertRaises(ValueError):
                routing.validate_stops(stops)

    def test_plan_geometry_and_directionality(self):
        stops = routing.DEFAULT_STOPS[:3]
        matrix = [[0, 100, 10], [10, 0, 100], [100, 10, 0]]
        def fake_osrm(service, points, **options):
            if service == 'table':
                return {'durations': matrix, 'sources': [{'location': s['location'], 'distance': 60 if i==1 else 0, 'name': 'Road'} for i,s in enumerate(stops)]}
            order = [next(i for i,s in enumerate(stops) if s['location']==p) for p in points]
            legs = [{'duration': matrix[a][b], 'distance': 1000} for a,b in zip(order,order[1:])]
            return {'routes': [{'duration': sum(x['duration'] for x in legs), 'distance': len(legs)*1000,
                                'geometry': geometry(order), 'legs': legs}]}
        with patch('routing.osrm', side_effect=fake_osrm):
            result = routing.plan_route(stops)
            self.assertEqual(result['route'], [0, 2, 1, 0])
            self.assertEqual(result['duration_seconds'], 30)
            self.assertEqual(result['baseline_duration_seconds'], 300)
            self.assertEqual(result['saved_percent'], 90)
            self.assertEqual(len(result['legs']), 3)
            self.assertIn('60 m', result['warnings'][0])
            opened = routing.plan_route(stops, False)
            self.assertEqual(opened['route'], [0, 2, 1])
            self.assertEqual(len(opened['legs']), 2)

    def test_depot_only_does_not_contact_service(self):
        with patch('routing.osrm') as service:
            result = routing.plan_route(routing.DEFAULT_STOPS[:1])
            self.assertEqual(result['route'], [0, 0])
            self.assertEqual(result['duration_seconds'], 0)
            service.assert_not_called()

    def test_unreachable_and_invalid_flags(self):
        with patch('routing.osrm', return_value={'durations': [[0, None], [10, 0]]}):
            with self.assertRaisesRegex(ValueError, 'reachable'):
                routing.plan_route(routing.DEFAULT_STOPS[:2])
        with self.assertRaises(ValueError):
            routing.plan_route(routing.DEFAULT_STOPS, 'yes')

    def test_osrm_parameters_and_errors(self):
        with patch('routing.fetch_json', return_value={'code': 'Ok'}) as service:
            routing.osrm('route', [[0.12, 51.49], [0.13, 51.50]], continue_straight='false')
            url = service.call_args.args[0]
            self.assertIn('continue_straight=false', url)
            self.assertIn('radiuses=250%3B250', url)
        for code in ['NoSegment', 'NoRoute', 'NoTable']:
            with patch('routing.fetch_json', return_value={'code': code}), self.assertRaises(ValueError):
                routing.osrm('table', [[0.12, 51.49]])
        with patch('routing.fetch_json', return_value={'code': 'Other'}), self.assertRaises(routing.RoutingError):
            routing.osrm('table', [[0.12, 51.49]])

    def test_incomplete_provider_data_is_explicit(self):
        with patch('routing.osrm', return_value={'durations': [[0, 1], [1, 0]], 'sources': []}):
            with self.assertRaises(routing.RoutingError):
                routing.plan_route(routing.DEFAULT_STOPS[:2])
        table = {'durations': [[0, 1], [1, 0]], 'sources': [
            {'location': s['location'], 'distance': 0} for s in routing.DEFAULT_STOPS[:2]]}
        for bad_route in [ {'routes': []}, {'routes': [{'legs': []}]},
                          {'routes': [{'legs': [{'duration': 1, 'distance': 1}]*2,
                                       'duration': None, 'distance': 1}]} ]:
            with patch('routing.osrm', side_effect=[table, bad_route]):
                with self.assertRaises(routing.RoutingError):
                    routing.plan_route(routing.DEFAULT_STOPS[:2])

    def test_postcode_validation_and_lookup(self):
        with patch('routing.fetch_json', return_value={'result': {'postcode': 'SE2 9RH', 'longitude': .12156, 'latitude': 51.490321}}) as service:
            stop = routing.postcode_location(' se2 9rh ')
            self.assertEqual(stop['name'], 'SE2 9RH')
            self.assertEqual(stop['location'], [.12156, 51.490321])
            self.assertTrue(service.call_args.args[0].endswith('/SE29RH'))
        for postcode in [None, '', '../../etc', 'https://example.com']:
            with self.assertRaises(ValueError):
                routing.postcode_location(postcode)
        with patch('routing.fetch_json', return_value={'result': {'postcode': 'SW1A 1AA', 'longitude': -.14, 'latitude': 51.50}}):
            with self.assertRaisesRegex(ValueError, 'demo area'):
                routing.postcode_location('SW1A 1AA')

    def test_network_error_is_explicit(self):
        with patch('routing.urllib.request.urlopen', side_effect=TimeoutError), patch('routing.time.sleep'):
            with self.assertRaises(routing.RoutingError):
                routing.fetch_json('https://example.test/timeout')

    def test_cache_reuses_provider_data(self):
        from io import BytesIO
        with patch('routing.urllib.request.urlopen', return_value=BytesIO(b'{"code":"Ok"}')) as request, patch('routing.time.sleep'):
            first = routing.fetch_json('https://example.test/cache-test')
            second = routing.fetch_json('https://example.test/cache-test')
            self.assertEqual(first, second)
            self.assertEqual(request.call_count, 1)


class RoadHTTPTests(test_app.HTTPTests):
    def test_config_and_assets(self):
        status, body = self.request('GET', '/api/config')
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)['stops']), 4)
        for path in ['/map.js', '/style.css', '/vendor/leaflet/leaflet.js']:
            self.assertEqual(self.request('GET', path)[0], 200)
        for path in ['/.git/config', '/app.py', '/server.log', '/vendor/leaflet/../../app.py']:
            self.assertEqual(self.request('GET', path)[0], 404)

    def test_road_endpoint(self):
        with patch('app.plan_route', return_value={'route': [0, 1, 0]}) as plan:
            status, body = self.request('POST', '/api/plan', json.dumps({'stops': routing.DEFAULT_STOPS, 'return_to_depot': False}))
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)['route'], [0, 1, 0])
            plan.assert_called_once_with(routing.DEFAULT_STOPS, False)
        for payload in ['null', '{}', '{"stops": []}', '{"stops": "bad"}']:
            self.assertEqual(self.request('POST', '/api/plan', payload)[0], 400)

    def test_service_outage_does_not_fallback(self):
        with patch('app.plan_route', side_effect=routing.RoutingError('Routing unavailable')):
            status, body = self.request('POST', '/api/plan', json.dumps({'stops': routing.DEFAULT_STOPS}))
            self.assertEqual(status, 503)
            self.assertEqual(json.loads(body)['error'], 'Routing unavailable')
        with patch('app.postcode_location', side_effect=routing.RoutingError('Lookup unavailable')):
            self.assertEqual(self.request('GET', '/api/postcode?q=SE29RH')[0], 503)

    def test_postcode_endpoint(self):
        with patch('app.postcode_location', return_value=routing.DEFAULT_STOPS[0]):
            self.assertEqual(self.request('GET', '/api/postcode?q=SE29RH')[0], 200)
        self.assertEqual(self.request('GET', '/api/postcode?q=bad')[0], 400)


if __name__ == '__main__':
    unittest.main()
