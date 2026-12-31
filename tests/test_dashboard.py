import json
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from motorsport.dashboard import Handler, MAX_UPLOAD

class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, path, data=None, headers=None):
        try:
            response = urlopen(Request(self.url + path, data=data, headers=headers or {}), timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.read()

    def test_default_data(self):
        status, body = self.request('/api/telemetry')
        result = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(result['source'], 'synthetic')
        self.assertEqual(result['laps'][0]['min_speed_kph'], 91)
        self.assertEqual(result['quality']['status'], 'clean')

    def test_valid_import_and_no_persistence(self):
        csv = b'lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear\n3,0,42,0,0,1\n'
        status, body = self.request('/api/import', csv, {'Content-Type': 'text/csv'})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['laps'][0]['min_speed_kph'], 42)
        self.assertEqual(json.loads(body)['quality']['sample_count'], 1)
        _, original = self.request('/api/telemetry')
        self.assertEqual(json.loads(original)['source'], 'synthetic')
        self.assertEqual(json.loads(original)['samples'][0]['lap'], 1)

    def test_invalid_import(self):
        status, body = self.request('/api/import', b'bad,data\n1,2', {'Content-Type':'text/csv'})
        self.assertEqual(status, 400)
        self.assertIn('header', json.loads(body)['error'])

    def test_bad_encoding(self):
        self.assertEqual(self.request('/api/import', b'\xff', {'Content-Type':'text/csv'})[0], 400)

    def test_wrong_type(self):
        self.assertEqual(self.request('/api/import', b'abc', {'Content-Type':'application/json'})[0], 415)

    def test_empty_and_oversize(self):
        for size in (0, MAX_UPLOAD + 1):
            with self.subTest(size=size):
                self.assertEqual(self.request('/api/import', b'', {'Content-Type':'text/csv', 'Content-Length':str(size)})[0], 413)

    def test_assets_and_missing_path(self):
        for path in ('/', '/app.js', '/styles.css'):
            self.assertEqual(self.request(path)[0], 200)
        self.assertEqual(self.request('/../README.md')[0], 404)
        self.assertEqual(self.request('/api/missing', b'x')[0], 404)

    def test_bad_csv_quoting(self):
        body = b'lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear\n1,0,91,10,0,"2'
        self.assertEqual(self.request('/api/import', body, {'Content-Type':'text/csv'})[0], 400)

    def test_reject_numbers_too_large_to_plot(self):
        body = b'lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear\n1,0,1e308,10,0,2'
        self.assertEqual(self.request('/api/import', body, {'Content-Type':'text/csv'})[0], 400)
