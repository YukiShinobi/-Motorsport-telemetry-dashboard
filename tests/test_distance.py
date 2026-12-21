import math
import unittest

from motorsport.distance import compare


def trace(lap, *points):
    return [dict(lap=lap, elapsed_s=t, speed_kph=v) for t, v in points]


class DistanceTests(unittest.TestCase):
    def test_linear_speed_not_linear_distance(self):
        rows = trace(1, (4,0), (5,144)) + trace(2, (11,144), (12,0))
        first, second = compare(rows, 1, 2, 10)["marks"]
        self.assertAlmostEqual(first["baseline_s"], math.sqrt(.5))
        self.assertAlmostEqual(first["candidate_s"], 1-math.sqrt(.5))
        self.assertAlmostEqual(first["delta_s"], 1-math.sqrt(2))
        self.assertEqual(second["delta_s"], 0)

    def test_stop_at_first_gap_and_keep_stationary_time(self):
        rows = trace(3, (0,0), (1,0), (2,72), (4,72), (5,72)) + trace(5, (6,108), (7,108))
        report = compare(rows, 3, 5, 10)
        self.assertEqual(report["limits"][3], dict(end="gap", elapsed_s=2))
        mark, = report["marks"]
        self.assertEqual(mark["baseline_s"], 2)
        self.assertAlmostEqual(mark["candidate_s"], 1/3)
        self.assertEqual(compare(rows, 5, 3, 100)["marks"], [])
        for args in [(5,5,100), (3,4,100), (3,5,0)]:
            with self.assertRaises(ValueError):
                compare(rows, *args)
