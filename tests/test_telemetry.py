import tempfile
import unittest
from pathlib import Path
from motorsport.telemetry import read_samples, summarize, gap_report, FIELDS

class TelemetryTests(unittest.TestCase):
    def read(self, body):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.csv'
            path.write_text(','.join(FIELDS) + '\n' + body)
            return read_samples(path)

    def test_fixture_summary(self):
        rows = read_samples(Path(__file__).resolve().parents[1] / 'data/tiny.csv')
        result = summarize(rows)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]['max_speed_kph'], 120)
        self.assertEqual(result[0]['sample_span_s'], 2)
        self.assertAlmostEqual(result[0]['sample_mean_speed_kph'], 310 / 3)

    def test_minimum_is_per_lap(self):
        rows = self.read('1,0,80,50,0,3\n1,1,120,50,0,3\n2,90,95,50,0,3\n2,91,105,50,0,3\n')
        self.assertEqual([lap['min_speed_kph'] for lap in summarize(rows)], [80, 95])

    def test_stationary_sample_is_valid_minimum(self):
        result = summarize(self.read('1,0,0,0,0,0\n1,1,30,50,0,1\n'))
        self.assertEqual(result[0]['min_speed_kph'], 0)

    def test_single_sample_minimum_equals_maximum(self):
        result = summarize(self.read('1,0,42,50,0,3\n'))[0]
        self.assertEqual(result['min_speed_kph'], 42)
        self.assertEqual(result['max_speed_kph'], 42)

    def test_coverage_ignores_gaps_and_new_laps(self):
        a, b = summarize(self.read("1,0,0,0,0,0\n1,0.5,36,0,0,1\n1,1.5,72,0,0,2\n"
                                   "1,3,140,0,0,4\n2,3.1,90,0,0,3\n"))
        self.assertEqual(a["excluded_gaps"], 1)
        self.assertAlmostEqual(a["estimated_distance_m"], 17.5)
        self.assertAlmostEqual(a["covered_s"], 1.5)
        self.assertAlmostEqual(a["time_mean_speed_kph"], 42)
        self.assertIsNone(b["time_mean_speed_kph"])

    def test_invalid_values(self):
        for row in ['1,0,nan,50,0,3', '1,0,inf,50,0,3', '1,0,-1,50,0,3',
                    '1,0,100,101,0,3', '1,0,100,50,-1,3', '1,0,100,50,0,9',
                    '1.5,0,100,50,0,3', '1,0,100,50,0,3.5', '0,0,100,50,0,3',
                    '1,-1,100,50,0,3', '1,0,100,50,0', '1,0,100,50,0,3,extra']:
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.read(row + '\n')

    def test_empty_file(self):
        with self.assertRaises(ValueError): self.read('')

    def test_duplicate_or_reversed_time(self):
        for timestamp in (0, -1):
            with self.subTest(timestamp=timestamp), self.assertRaises(ValueError):
                self.read(f'1,0,100,50,0,3\n1,{timestamp},100,50,0,3\n')

    def test_reversed_laps(self):
        with self.assertRaises(ValueError):
            self.read('2,0,100,50,0,3\n1,1,100,50,0,3\n')

    def test_wrong_header(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bad.csv'
            path.write_text('speed,lap\n100,1\n')
            with self.assertRaises(ValueError): read_samples(path)

    def test_gap_report_preserves_boundaries_and_duration(self):
        rows = self.read('1,0,80,50,0,3\n1,0.5,120,50,0,3\n2,3,95,50,0,3\n')
        report = gap_report(rows)
        self.assertEqual(report['count'], 1)
        self.assertEqual(report['gaps'][0]['from_lap'], 1)
        self.assertEqual(report['gaps'][0]['to_lap'], 2)
        self.assertAlmostEqual(report['total_missing_s'], 2.5)

    def test_gap_report_threshold_and_validation(self):
        rows = self.read('1,0,80,50,0,3\n1,1.2,120,50,0,3\n')
        self.assertEqual(gap_report(rows, 1.2)['count'], 0)
        with self.assertRaises(ValueError): gap_report(rows, 0)

