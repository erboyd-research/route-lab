import itertools
import json
import math
import random
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from app import DEFAULT_POINTS, Handler, solve


class SolverTests(unittest.TestCase):
    def check_tour(self, points, result):
        route = result['route']
        self.assertEqual(route[0], 0)
        self.assertEqual(route[-1], 0)
        self.assertEqual(sorted(route[1:-1]), list(range(1, len(points))))
        length = sum(math.dist(points[a], points[b]) for a, b in zip(route, route[1:]))
        self.assertAlmostEqual(length, result['distance'])
        self.assertLessEqual(result['distance'], result['baseline_distance'] + 1e-9)

    def test_matches_exhaustive_search(self):
        rng = random.Random(42)
        for count in range(1, 8):
            for _ in range(4):
                points = [[rng.randrange(801), rng.randrange(501)] for _ in range(count)]
                result = solve(points)
                self.check_tour(points, result)
                best = min(sum(math.dist(points[a], points[b]) for a, b in zip(route, route[1:]))
                           for order in itertools.permutations(range(1, count))
                           for route in [[0, *order, 0]])
                self.assertAlmostEqual(result['distance'], best)

    def test_square(self):
        self.assertAlmostEqual(solve([[0, 0], [1, 1], [0, 1], [1, 0]])['distance'], 4)

    def test_duplicate_stops(self):
        points = [[100, 100]] * 5
        result = solve(points)
        self.check_tour(points, result)
        self.assertEqual(result['distance'], 0)
        self.assertEqual(result['saved_percent'], 0)

    def test_capacity(self):
        points = [[i * 30, i * 20] for i in range(12)]
        result = solve(points)
        self.check_tour(points, result)
        self.assertEqual(result['states'], 11 * 2**10)

    def test_invalid_input(self):
        for points in [None, [], [[0, 0]] * 13, [[-1, 0]], [[0, 501]], [[True, 2]],
                       [[float('nan'), 2]], [[float('inf'), 2]], [['3', 4]], [[1]], [None]]:
            with self.subTest(points=points), self.assertRaises(ValueError):
                solve(points)

    def test_example(self):
        result = solve(DEFAULT_POINTS)
        self.check_tour(DEFAULT_POINTS, result)
        self.assertGreater(result['saved_percent'], 30)


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, method, path, data=None):
        conn = HTTPConnection('127.0.0.1', self.server.server_port)
        conn.request(method, path, body=data, headers={'Content-Type': 'application/json'})
        response = conn.getresponse()
        status, body = response.status, response.read()
        conn.close()
        return status, body

    def test_page(self):
        status, body = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn(b'Your stops. A better order.', body)
        self.assertIn(b'A shorter way around.', self.request('GET', '/sandbox.html')[1])

    def test_solve(self):
        status, body = self.request('POST', '/solve', json.dumps({'points': DEFAULT_POINTS}))
        self.assertEqual(status, 200)
        self.assertAlmostEqual(json.loads(body)['distance'], solve(DEFAULT_POINTS)['distance'])

    def test_bad_requests(self):
        for payload in ['{', 'null', '{}', '{"points": [[900, 0]]}']:
            status, body = self.request('POST', '/solve', payload)
            self.assertEqual(status, 400)
            self.assertIn('error', json.loads(body))
        self.assertEqual(self.request('GET', '/missing')[0], 404)
        self.assertEqual(self.request('POST', '/missing', '{}')[0], 404)


if __name__ == '__main__':
    unittest.main()
